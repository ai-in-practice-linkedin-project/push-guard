"""Push guard, pre-push command: check everything a git push would send. The last line is `<ok>` or `FAIL`.

Run it from the root of the repository that is about to be pushed, before `git push`:

    py -3 -I -B -X utf8 <this folder>/prepush.py [--remote origin] [--ref <branch or tag>] [--all]
        [--no-profile | --profile <profile.json>] [--released <file>] [--approved <file>]

With --no-profile the guard holds none of the owner's data and finds only by type: PESEL numbers, Polish IBANs,
e-mail addresses, passwords, keys and tokens of anyone, the owner included. It then does not look for the owner's
name, login, phone, address and birth date, and no identity is listed: an author, committer or tagger address
outside the example domains is a finding until the owner releases it. `released.txt` and `approved.txt` are then
read from `.push-guard` in the owner's home folder.

Without --no-profile and --profile the profile is the PUSH_GUARD_PROFILE environment variable or `.push-guard/profile.json` in the
owner's home folder. Without --released and --approved, `released.txt` and `approved.txt` beside the profile are
used when they exist. A release line is `kind sha256`; an approval line starts with the sha256 of the file.

Checked: the name of the ref and every commit, tag, folder and file version the remote does not have yet (with
--all the whole history of the ref, for a first publication or a public release): file contents, also inside
Word, Excel, PowerPoint and ZIP files, file and folder names, commit and tag messages, and the author, committer
and tagger fields. Each text goes to guard.check with the owner's profile and to Gitleaks' default rules.

The profile, the release file and the approval file are the owner's and must lie outside every repository.
Values are never printed: a report names the kind of finding, the place and the SHA-256 of the content.
Exit 0 with `<ok>`: everything was read and nothing was found. Any other exit, with `FAIL`: anything else.

The reading of Git objects and containers is taken from the earlier hook (sources/earlier-hook/prepush_scan.py),
unchanged but for one Gitleaks log message that is no longer treated as a skipped item.
"""

import argparse
import hashlib
import html
import importlib
import io
import itertools
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

sys.dont_write_bytecode = True
guard = None  # guard.py beside this file; loaded in main so that a broken guard also ends in FAIL

GITLEAKS_VERSION = "8.30.1"
PIECE_LIMIT = 90_000          # Gitleaks 8.30.1 can miss matches in larger files
PIECE_OVERLAP = 10_000
FIRST_LINE = b"item\n"        # keeps an item's own first bytes away from the file start (binary detection)
ENTRY_LIMIT = 50_000_000
DEEPEST = 3

CONTAINERS = (".docx", ".xlsx", ".pptx", ".zip")
OFFICE = (".docx", ".xlsx", ".pptx")
OFFICE_PARTS = (".xml", ".rels")
NOT_TEXT = (".pdf", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".ico", ".emf", ".wmf",
            ".vml", ".bin", ".doc", ".xls", ".ppt", ".rtf", ".7z", ".rar", ".gz", ".tar")
CONTROL = re.compile("[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f]")  # everything but tab, line feed, form feed, return
LFS = "version https://git-lfs.github.com/spec/"
EMBEDDED = re.compile(r"""(?i)data:[^,\s<>]{0,300};base64,|"(?:image/png|image/jpeg|application/pdf)"\s*:""")

ANSI = re.compile(r"\x1b\[[0-9;]*m")
LOG_LINE = re.compile(r"^\s*\S+\s+(TRC|DBG|INF|WRN|ERR|FTL|PNC)\s+(.*)$")


class Blocked(Exception):
    """A reason to stop that is safe to print: it never quotes a value, a path or a file name."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

OID = re.compile(rb"[0-9a-f]{40,64}")
IDENTITY = re.compile(rb"(?:author|committer|tagger) (.*) -?\d+ [+-]\d{4}")
OWNER_FOLDER = ".push-guard"  # in the owner's home folder: profile.json and, optionally, released.txt and approved.txt
PROFILE_KEYS = ("surname", "first", "logins", "email", "street", "building", "postal", "town", "phone", "account",
                "birth", "pesel")
# Fillers for the fields a profile does not give; load_profile switches each of them off again.
NEUTRAL = {"surname": "x", "first": [], "logins": [], "email": "x@x.xx", "street": "x", "building": "x",
           "postal": "0", "town": "x", "phone": "2", "account": "3", "birth": [2000, 1, 1], "pesel": "1"}
DIGIT_KINDS = {"pesel": "own-pesel", "phone": "own-phone", "account": "own-account", "birth": "own-birth-date"}


# ---------------------------------------------------------------- programs and settings

def find_program(name: str) -> str:
    """Look only in absolute PATH folders. Windows would otherwise try the current folder, which is the repository."""
    endings = (".exe", ".cmd", ".bat") if os.name == "nt" else ("",)
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if folder and os.path.isabs(folder):
            for ending in endings:
                candidate = os.path.join(folder, name + ending)
                if os.path.isfile(candidate):
                    return candidate
    raise Blocked(f"{name} is not installed or not on PATH")


class Git:
    def __init__(self):
        self.program = find_program("git")
        self.batch = None

    def run(self, *args: str, data: bytes | None = None) -> bytes:
        done = subprocess.run([self.program, "--no-replace-objects", *args], input=data if data is not None else b"",
                              capture_output=True)
        if done.returncode:
            raise Blocked(f"git {args[0]} failed")
        return done.stdout

    def setting(self, key: str) -> str | None:
        done = subprocess.run([self.program, "config", "--type=path", "--get", key], capture_output=True)
        if done.returncode == 1:
            return None
        if done.returncode:
            raise Blocked(f"git config could not read {key}")
        return done.stdout.decode("utf-8").rstrip("\r\n")

    def blob(self, oid: str) -> bytes:
        if self.batch is None:
            self.batch = subprocess.Popen([self.program, "--no-replace-objects", "cat-file", "--batch"],
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.batch.stdin.write(oid.encode() + b"\n")
        self.batch.stdin.flush()
        header = self.batch.stdout.readline().split()
        if len(header) != 3 or header[1] != b"blob":
            raise Blocked("git could not give the content of a file")
        size = int(header[2])
        data = self.batch.stdout.read(size + 1)
        if len(data) != size + 1:
            raise Blocked("git gave a file only in part")
        return data[:-1]

    def close(self):
        if self.batch is not None:
            self.batch.stdin.close()
            self.batch.wait()


def inside_repository(path: Path) -> bool:
    return any((folder / ".git").exists() for folder in path.resolve().parents)


def outside_file(value: str, what: str) -> Path:
    """An owner's file: a full path to an existing file outside every repository."""
    path = Path(value)
    if not path.is_absolute():
        raise Blocked(f"{what} is not given as a full path")
    if not path.is_file():
        raise Blocked(f"{what} does not exist")
    if inside_repository(path):
        raise Blocked(f"{what} lies inside a repository")
    return path


def owner_lines(value: str | None, what: str) -> list[list[str]]:
    """The release or approval file: optional; lines of words, # starts a comment line."""
    if not value:
        return []
    lines = outside_file(value, what).read_text(encoding="utf-8-sig").splitlines()
    return [line.split() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def load_profile(path: Path):
    """Return (guard profile, raw data, identities that may stand in author, committer and tagger fields)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise Blocked("the profile is not a readable JSON file") from None
    if not isinstance(data, dict):
        raise Blocked("the profile is not a JSON object")
    # The owner lists only what the guard is to look for: every field is optional.
    given = {key: data[key] for key in PROFILE_KEYS if data.get(key)}
    for key, value in given.items():
        if key in ("first", "logins"):
            if not isinstance(value, list) or not all(isinstance(word, str) and word for word in value):
                raise Blocked(f"the profile's {key} is not a list of words")
        elif key == "birth":
            if not (isinstance(value, list) and len(value) == 3 and all(type(part) is int for part in value)):
                raise Blocked("the profile's birth is not [year, month, day]")
        elif not isinstance(value, str):
            raise Blocked(f"the profile's {key} is not text")
    identities = data.get("identities", [])
    if not isinstance(identities, list) or not all(isinstance(value, str) for value in identities):
        raise Blocked("the profile's identities is not a list of texts")
    if not given and not identities:
        raise Blocked("the profile is empty")
    if ("street" in given) != ("building" in given) or ("postal" in given) != ("town" in given):
        raise Blocked("the profile gives a street without a building or a postal code without a town, or the reverse")
    try:
        profile = guard.Profile({**NEUTRAL, **given})
    except Exception:
        raise Blocked("the profile could not be used") from None
    # Switch off what the profile does not give, so that a neutral filler is never looked for.
    if "surname" not in given:
        profile.surname, profile.surnames = "", set()
    if "email" not in given:
        profile.email = ["\x00"]
    if "street" not in given:
        profile.streets = set()
    if "postal" not in given:
        profile.postal, profile.towns = "\x00", set()
    absent = {kind for key, kind in DIGIT_KINDS.items() if key not in given}
    profile.digits = {digits: kind for digits, kind in profile.digits.items() if kind not in absent}
    return profile, given, {" ".join(value.split()) for value in identities}


class Setup:
    def __init__(self):
        self.gitleaks = find_program("gitleaks")
        version = subprocess.run([self.gitleaks, "version"], capture_output=True)
        if version.returncode or version.stdout.decode(errors="replace").strip() != GITLEAKS_VERSION:
            raise Blocked(f"Gitleaks is not version {GITLEAKS_VERSION}")
        self.secrets = "[extend]\nuseDefault = true\n"


# ---------------------------------------------------------------- matching

def pieces(data: bytes):
    """Cut UTF-8 bytes into overlapping parts small enough for Gitleaks, never inside a character."""
    room = PIECE_LIMIT - len(FIRST_LINE) - 1
    start = 0
    while True:
        end = min(start + room, len(data))
        if end < len(data):
            while data[end] & 0xC0 == 0x80:
                end -= 1
        yield data[start:end]
        if end == len(data):
            return
        start = end - PIECE_OVERLAP
        while data[start] & 0xC0 == 0x80:
            start -= 1


def run_gitleaks(setup: Setup, folder: Path, tmp: Path, config: str, total: int, redact: bool) -> list:
    config_file, report = tmp / "config.toml", tmp / "report.json"
    config_file.write_text(config, encoding="utf-8")
    report.unlink(missing_ok=True)
    done = subprocess.run(
        [setup.gitleaks, "dir", str(folder), "--config", str(config_file), "--no-banner", "--no-color",
         "--log-level=trace", f"--redact={100 if redact else 0}", "--ignore-gitleaks-allow",
         f"--gitleaks-ignore-path={tmp}", "--report-format=json", f"--report-path={report}", "--exit-code=0"],
        capture_output=True,
    )
    if done.returncode:
        raise Blocked("Gitleaks failed")
    scanned = None
    for line in ANSI.sub("", done.stderr.decode("utf-8", errors="replace")).splitlines():
        parsed = LOG_LINE.match(line)
        if not parsed:
            continue
        level, message = parsed.groups()
        if level in ("ERR", "FTL", "PNC") or "partial scan" in message:
            raise Blocked("Gitleaks reported an error")
        # "skipping finding" is an allow list at work on a match; any other skip means something was not read.
        # So is "skipping <rule> finding (...), <rule> rule takes precedence": two rules matched one value and the
        # more specific one is reported. (Changed from the earlier hook, which stopped on that message.)
        if (message.startswith("skipping") and not message.startswith("skipping finding")
                and not re.match(r"skipping \S+ finding \(.*, \S+ rule takes precedence", message)):
            raise Blocked("Gitleaks skipped an item")
        if counted := re.match(r"scanned ~(\d+) bytes", message):
            scanned = int(counted.group(1))
    if scanned != total:
        raise Blocked("Gitleaks did not report that it read every byte")
    return json.loads(report.read_text(encoding="utf-8"))


def secrets(setup: Setup, texts: list[str]) -> list[set]:
    """For each text the Gitleaks default rules that fire on it."""
    results = [set() for _ in texts]
    if not texts:
        return results
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        folder = tmp / "items"
        folder.mkdir()
        owner, total = {}, 0
        for index, text in enumerate(texts):
            for number, piece in enumerate(pieces(text.encode("utf-8"))):
                content = FIRST_LINE + piece + b"\n"
                file_name = f"i{index:07d}-{number:05d}.txt"
                (folder / file_name).write_bytes(content)
                owner[file_name] = index
                total += len(content)
        for found in run_gitleaks(setup, folder, tmp, setup.secrets, total, True):
            results[owner[Path(found["File"]).name]].add("gitleaks:" + found["RuleID"])
    return results


def text_kinds(text: str, profile) -> set:
    """The guard's findings in one text. Without a profile only the findings by type."""
    if profile is not None:
        return guard.check(text, profile)
    found = set()
    for form in guard.forms(text):
        found.update(guard.by_type(guard.fold(form)))
    return found


def kinds_of(setup: Setup, profile, texts: list[str]) -> list[set]:
    """For each text the kinds of findings: the guard's own and Gitleaks' default rules."""
    return [text_kinds(text, profile) | leaks for text, leaks in zip(texts, secrets(setup, texts))]


def check_canaries(setup: Setup, profile, data: dict | None):
    """Known values and a made-up secret must be reported. Silence would prove nothing."""
    if profile is None:  # made-up values, one for each kind found by type
        known = {"pesel": "PESEL 89070312343", "iban": "PL61 1090 1014 0000 0712 1981 2874",
                 "email": "jan.canary" + "@" + "canary-firm.pl", "password": "password: k7Qm2pXw"}
    else:  # every value the profile gives
        known = {"own-" + key: data[key] for key in ("pesel", "phone", "email", "account") if key in data}
        if "surname" in data:
            known["own-name"] = " ".join([*data.get("first", [])[:1], data["surname"]])
        if "birth" in data:
            year, month, day = data["birth"]
            known["own-birth-date"] = f"{day:02d}.{month:02d}.{year}"
        if "postal" in data:
            known["own-address"] = f"{data['postal']} {data['town']}"
    for kind, text in known.items():
        if kind not in text_kinds(f"note: {text}\n", profile):
            raise Blocked(f"the guard does not report a known {kind}: nothing would be proven")
    token = "gh" + "p_" + "q7Rk2ZmX9vLp4TnB8wYc3HsD6fJg1AeU5oQi"  # made up
    if not secrets(setup, ["token " + token])[0]:
        raise Blocked("a test secret was not reported: the default rules do not work")


# ---------------------------------------------------------------- reading

def decodings(data: bytes) -> list[str]:
    """Every acceptable reading of the bytes. An empty list means the content cannot be read."""
    if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        attempts = ["utf-32"]
    elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
        attempts = ["utf-16"]
    else:
        try:
            data.decode("utf-8-sig")
            attempts = ["utf-8-sig"]
        except UnicodeDecodeError:
            attempts = ["cp1250", "iso8859-2", "cp852"]
    texts = []
    for encoding in attempts:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if not CONTROL.search(text):
            texts.append(text)
    return texts


TAG = re.compile(r"""<(?:[^<>"']|"[^"]*"|'[^']*')*>""")
COMMENT = re.compile(r"(?s)<!--.*?-->")
HYPHEN_ELEMENT = re.compile(r"<(?:[\w.\-]+:)?noBreakHyphen\s*/>")
BLOCK_END = re.compile(r"</(?:[\w.\-]+:)?(?:p|si|c|row|tc)\s*>")
SPACE_ELEMENT = re.compile(r"""<(?:[\w.\-]+:)?(?:tab|ptab|br|cr)(?=[\s/>])(?:[^<>"']|"[^"]*"|'[^']*')*>""")


def text_forms(texts: list[str], office_xml: bool) -> list[str]:
    forms = []
    for text in texts:
        plain = text.replace("\r\n", "\n")
        forms.append(plain)
        if office_xml:
            # Comments go first: a quote mark inside one would otherwise make the tag pattern swallow text.
            joined = SPACE_ELEMENT.sub(" ", BLOCK_END.sub("\n", COMMENT.sub("", plain)))
            forms.append(TAG.sub("", HYPHEN_ELEMENT.sub("-", joined)))
    forms += [decoded for form in list(forms) if "&" in form and (decoded := html.unescape(form)) != form]
    return list(dict.fromkeys(forms))


class Entry:
    def __init__(self, raw_name: bytes, comment: bytes, content: bytes):
        self.raw_name, self.comment, self.content = raw_name, comment, content


def open_zip(data: bytes):
    """Return (entries, archive comment, extra fields). Raise unless every byte of the archive is accounted for."""
    def need(condition):
        if not condition:
            raise ValueError("not a plain ZIP archive")

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
    end = data.rfind(b"PK\x05\x06")
    while end >= 0 and not (end + 22 <= len(data) and end + 22 + struct.unpack_from("<H", data, end + 20)[0] == len(data)):
        end = data.rfind(b"PK\x05\x06", 0, end)
    need(end >= 0)
    disk, cd_disk, here, count, cd_size, cd_offset = struct.unpack_from("<HHHHII", data, end + 4)
    need(disk == 0 and cd_disk == 0 and here == count)
    cd_end = end
    if end >= 20 and data[end - 20:end - 16] == b"PK\x06\x07":
        record = struct.unpack_from("<Q", data, end - 12)[0]
        need(data[record:record + 4] == b"PK\x06\x06")
        size = struct.unpack_from("<Q", data, record + 4)[0]
        need(record + 12 + size == end - 20 and size == 44)
        count, cd_size, cd_offset = struct.unpack_from("<QQQ", data, record + 32)
        cd_end = record
    need(cd_offset + cd_size == cd_end and count == len(infos))
    central, position, extras = [], cd_offset, []
    for _ in range(count):
        need(data[position:position + 4] == b"PK\x01\x02")
        name_length, extra_length, comment_length = struct.unpack_from("<HHH", data, position + 28)
        name_at = position + 46
        raw_name = data[name_at:name_at + name_length]
        extras.append(data[name_at + name_length:name_at + name_length + extra_length])
        comment_at = name_at + name_length + extra_length
        central.append((raw_name, data[comment_at:comment_at + comment_length]))
        position = comment_at + comment_length
    need(position == cd_end)
    contents = [b""] * count
    position = 0
    for index in sorted(range(count), key=lambda i: infos[i].header_offset):
        info, (raw_name, _) = infos[index], central[index]
        need(info.header_offset == position and data[position:position + 4] == b"PK\x03\x04")
        need(not info.flag_bits & 1 and info.file_size <= ENTRY_LIMIT)
        name_length, extra_length = struct.unpack_from("<HH", data, position + 26)
        need(data[position + 30:position + 30 + name_length] == raw_name)
        extras.append(data[position + 30 + name_length:position + 30 + name_length + extra_length])
        start = position + 30 + name_length + extra_length
        packed = data[start:start + info.compress_size]
        need(len(packed) == info.compress_size)
        if info.compress_type == zipfile.ZIP_STORED:
            content = packed
        else:
            need(info.compress_type == zipfile.ZIP_DEFLATED)
            engine = zlib.decompressobj(-15)
            content = engine.decompress(packed, ENTRY_LIMIT + 1)
            need(engine.eof and not engine.unused_data and not engine.unconsumed_tail)
        need(len(content) == info.file_size and zlib.crc32(content) == info.CRC)
        need(not (raw_name.endswith(b"/") and content))
        contents[index] = content
        position = start + info.compress_size
        if info.flag_bits & 8:  # a data descriptor follows, with or without signature, 32 or 64 bit sizes
            wanted = (info.CRC, info.compress_size, info.file_size)
            for signature, layout in itertools.product((b"PK\x07\x08", b""), ("<III", "<IQQ")):
                length = len(signature) + struct.calcsize(layout)
                block = data[position:position + length]
                if len(block) == length and block.startswith(signature) and struct.unpack_from(layout, block, len(signature)) == wanted:
                    position += length
                    break
            else:
                need(False)
    need(position == cd_offset)
    entries = [Entry(raw_name, comment, contents[i]) for i, (raw_name, comment) in enumerate(central)]
    return entries, data[end + 22:], b" ".join(extras)


class Item:
    def __init__(self, kind: str, names: list, tail: str, sha: str, forms: list[str], unreadable: str | None = None):
        self.kind, self.names, self.tail = kind, names, tail  # names: list of readings of each printed name part
        self.sha, self.forms, self.unreadable = sha, forms, unreadable


class Collector:
    def __init__(self):
        self.items: list[Item] = []

    def text(self, kind: str, names: list, tail: str, raw: bytes):
        """A name, comment or git object: readable text, or unreadable."""
        texts = decodings(raw)
        if texts:
            self.items.append(Item(kind, names, tail, digest(texts[0].encode("utf-8")), text_forms(texts, False)))
        else:
            self.items.append(Item(kind, names, tail, digest(raw), [], "unreadable"))

    def content(self, names: list, raw_name: bytes, data: bytes, tail: str, office_entry: bool, depth: int):
        low = raw_name.lower().decode("latin-1")
        if low.endswith(CONTAINERS):
            try:
                if depth > DEEPEST:
                    raise ValueError("nested too deeply")
                entries, comment, extras = open_zip(data)
            except Exception:  # whatever stops the reading, the container counts as unreadable
                self.items.append(Item("file", names, tail, digest(data), [], "unreadable container"))
                return
            if comment:
                self.text("archive comment of", names, tail, comment)
            printable = CONTROL.sub(" ", extras.decode("utf-8", errors="replace"))
            if printable.strip():
                self.text("extra fields of", names, tail, printable.encode("utf-8"))
            for entry in entries:
                shown = decodings(entry.raw_name) or [""]
                child = [*names, shown]
                self.text("entry name", child, tail, entry.raw_name)
                if entry.comment:
                    self.text("entry comment of", child, tail, entry.comment)
                if not entry.raw_name.endswith(b"/"):
                    self.content(child, entry.raw_name, entry.content, tail, low.endswith(OFFICE), depth + 1)
            return
        texts = decodings(data)
        part_of_office = office_entry and low.endswith(OFFICE_PARTS)
        forms = text_forms(texts, part_of_office)
        readable = (bool(texts)
                    and not low.endswith(NOT_TEXT)
                    and not data.startswith((b"%PDF", b"{\\rtf"))
                    and not any(text.startswith(("%PDF", "{\\rtf", LFS)) for text in texts)
                    and not any(EMBEDDED.search(form) for form in forms)
                    and (not office_entry or part_of_office))
        # Unreadable content that still decodes is searched too: approval must never hide a finding.
        self.items.append(Item("file", names, tail, digest(data), forms, None if readable else "unreadable"))


def object_text(found: Collector, allowed: set, what: str, oid: str, raw: bytes):
    """A commit or tag object. An identity field passes only when the profile lists exactly that identity."""
    header, separator, body = raw.partition(b"\n\n")
    kept = []
    for line in header.split(b"\n"):
        if not line.startswith((b"author ", b"committer ", b"tagger ")):
            kept.append(line)
            continue
        field = IDENTITY.fullmatch(line)
        who = field.group(1) if field else line
        readings = decodings(who)
        if field and readings and " ".join(readings[0].split()) in allowed:
            continue
        found.text(f"{line.split(b' ', 1)[0].decode()} field of", [], f"{what} {oid}", who)
    found.text(f"{what} object", [], oid, b"\n".join(kept) + separator + body)


def collect(git: Git, ref: str, remote: str, everything: bool, allowed: set):
    """Everything the push of ref would send. Returns (collector, problems, file versions, commits, roots, tip,
    exclusion)."""
    grafts = Path(os.fsdecode(git.run("rev-parse", "--git-path", "info/grafts").rstrip(b"\r\n")))
    if grafts.exists():
        raise Blocked("the repository has a grafts file, so the real history cannot be trusted")
    if ref.startswith("-") or not re.fullmatch(r"[\w.\-]+", remote):
        raise Blocked("the ref or the remote name cannot be used")
    if remote.encode() not in git.run("remote").split():
        raise Blocked("the repository has no remote of that name")
    full = git.run("rev-parse", "--symbolic-full-name", ref).decode("utf-8", "surrogateescape").strip()
    if not full.startswith(("refs/heads/", "refs/tags/")):
        raise Blocked("the ref is not a local branch or tag")
    found, problems, roots = Collector(), [], {}
    found.text("ref name", [], "", os.fsencode(full))
    oid = git.run("rev-parse", "--verify", full).decode().strip()
    kind = git.run("cat-file", "-t", oid).strip()
    seen_tags = set()
    while kind == b"tag" and oid not in seen_tags:
        seen_tags.add(oid)
        raw = git.run("cat-file", "tag", oid)
        object_text(found, allowed, "tag", oid, raw)
        target = re.match(rb"object ([0-9a-f]{40,64})\n", raw)
        if not target:
            raise Blocked("a tag object cannot be understood")
        oid = target.group(1).decode()
        kind = git.run("cat-file", "-t", oid).strip()
    if kind != b"commit":
        problems.append("the ref leads to something that is not a commit")
        return found, problems, 0, 0, roots, "", []
    exclusion = [] if everything else ["--not", f"--remotes={remote}"]
    objects = []
    for line in git.run("rev-list", "--objects", oid, *exclusion).split(b"\n"):
        if not line:
            continue
        name, _, path = line.partition(b" ")
        if not OID.fullmatch(name):
            raise Blocked("git listed an object that cannot be understood")
        objects.append((name.decode(), path))
    kinds = {}
    if objects:
        described = git.run("cat-file", "--batch-check", data=b"".join(o.encode() + b"\n" for o, _ in objects))
        lines = described.split(b"\n")
        if len(lines) < len(objects):
            raise Blocked("git did not describe every object")
        for (name, _), line in zip(objects, lines):
            fields = line.split()
            if len(fields) != 3 or fields[0].decode() != name:
                raise Blocked("git could not describe an object")
            kinds[name] = fields[1]
    versions = commits = 0
    names = set()
    for name, path in objects:
        if kinds[name] == b"commit":
            commits += 1
            raw = git.run("cat-file", "commit", name)
            tree = re.match(rb"tree ([0-9a-f]{40,64})\n", raw)
            if tree:
                roots.setdefault(tree.group(1).decode(), name)
            object_text(found, allowed, "commit", name, raw)
        elif kinds[name] == b"tree":
            for record in git.run("ls-tree", "-z", name).split(b"\0"):
                if not record:
                    continue
                whole = record.split(b"\t", 1)[1]
                whole = path + b"/" + whole if path else whole
                if whole not in names:
                    names.add(whole)
                    found.text("path name", [decodings(whole) or [""]], f"tree {name}", whole)
        elif kinds[name] == b"blob":
            versions += 1
            found.content([decodings(path) or [""]], path, git.blob(name), f"blob {name}", False, 0)
        else:
            problems.append("an object of an unexpected kind is listed")
    return found, problems, versions, commits, roots, oid, exclusion


# ---------------------------------------------------------------- report

def labels(setup: Setup, profile, rows: list) -> list[str]:
    """Printable source of each reported (number, item). A name that is itself a finding is never printed."""
    def candidates(item):
        whole = ["!".join(reading) for reading in itertools.islice(itertools.product(*item.names), 27)]
        return [reading for readings in item.names for reading in readings] + (whole if item.names else [])

    unique = list(dict.fromkeys(c for _, item in rows for c in candidates(item) if c))
    private = {c for c, kinds in zip(unique, kinds_of(setup, profile, unique)) if kinds}
    shown = []
    for number, item in rows:
        if not item.names:
            shown.append(f"{item.kind} {item.tail}".strip())
            continue
        parts = [f"(name hidden, item {number})" if not readings[0] or private.intersection(readings) else readings[0]
                 for readings in item.names]
        whole = "!".join(parts)
        if "(name hidden" not in whole and private.intersection(candidates(item)):
            whole = f"(name hidden, item {number})"
        whole = "".join(c if c.isprintable() else "?" for c in whole)
        shown.append(f"{item.kind} {whole} | {item.tail}")
    return shown


def introduced(git: Git, tail: str, roots: dict, tip: str, exclusion: list) -> str:
    """The oldest commit to be pushed that brings in the blob or tree named in the tail."""
    kind, _, oid = tail.partition(" ")
    if kind not in ("blob", "tree") or not tip:
        return ""
    if oid in roots:
        return f" | commit {roots[oid]}"
    commits = git.run("log", "--format=%H", f"--find-object={oid}", tip, *exclusion).decode().split()
    return f" | commit {commits[-1]}" if commits else ""


def scan(git: Git, options) -> int:
    if sys.version_info < (3, 11):
        raise Blocked("Python 3.11 or newer is needed")
    setup = Setup()
    if options.no_profile:
        if options.profile:
            raise Blocked("--no-profile is given together with a profile")
        profile, data, allowed, folder = None, None, set(), Path.home() / OWNER_FOLDER
        print("mode: by type only, no profile. Looked for: PESEL numbers, Polish IBANs, e-mail addresses, passwords, "
              "keys and tokens of anyone. NOT looked for: the owner's name, login, phone, address and birth date.")
    else:
        place = outside_file(options.profile or str(Path.home() / OWNER_FOLDER / "profile.json"), "the profile")
        profile, data, allowed = load_profile(place)
        folder = place.parent
    # The owner's release and approval files lie beside the profile unless the command names others.
    beside = {name: folder / name for name in ("released.txt", "approved.txt")}
    releases = owner_lines(options.released or (str(beside["released.txt"]) if beside["released.txt"].is_file() else None),
                           "the release file")
    approvals = owner_lines(options.approved or (str(beside["approved.txt"]) if beside["approved.txt"].is_file() else None),
                            "the approval file")
    if any(len(line) != 2 or not re.fullmatch(r"[0-9a-fA-F]{64}", line[1]) for line in releases):
        raise Blocked("a line of the release file is not: kind sha256")
    if any(not re.fullmatch(r"[0-9a-fA-F]{64}", line[0]) for line in approvals):
        raise Blocked("a line of the approval file does not start with a sha256")
    released_pairs = {(line[0], line[1].lower()) for line in releases}
    approved_hashes = {line[0].lower() for line in approvals}
    check_canaries(setup, profile, data)
    ref = options.ref or git.run("symbolic-ref", "--short", "HEAD").decode("utf-8", "surrogateescape").strip()
    found, problems, versions, commits, roots, tip, exclusion = collect(git, ref, options.remote, options.all, allowed)
    unique = list(dict.fromkeys(form for item in found.items for form in item.forms))
    results = dict(zip(unique, kinds_of(setup, profile, unique)))
    rows, released, approved = [], 0, 0
    for number, item in enumerate(found.items):
        for kind in sorted({kind for form in item.forms for kind in results[form]}):
            if (kind, item.sha) in released_pairs:
                released += 1
            else:
                rows.append((number, item, f"finding: {kind} in"))
        if item.unreadable == "unreadable" and item.sha in approved_hashes:
            approved += 1
        elif item.unreadable:
            rows.append((number, item, f"{item.unreadable}:"))
    shown = labels(setup, profile, [(number, item) for number, item, _ in rows])
    findings = sum(what.startswith("finding") for _, _, what in rows)
    print(f"checked: {commits} commits, {versions} file versions, {len(found.items)} items; findings: {findings}; "
          f"unreadable: {len(rows) - findings}; released: {released}; approved: {approved}")
    for (_, item, what), source in zip(rows, shown):
        print(f"  {what} {source}{introduced(git, item.tail, roots, tip, exclusion)} | sha256 {item.sha}")
    for problem in problems:
        print(f"  problem: {problem}")
    return 1 if rows or problems else 0


class Arguments(argparse.ArgumentParser):
    def error(self, message):
        raise Blocked("the command line cannot be understood")


def main() -> int:
    global guard
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")
    git, code = None, 2
    try:
        parser = Arguments(add_help=False)
        parser.add_argument("--profile", default=os.environ.get("PUSH_GUARD_PROFILE") or None)
        parser.add_argument("--no-profile", action="store_true")
        parser.add_argument("--remote", default="origin")
        parser.add_argument("--ref")
        parser.add_argument("--all", action="store_true")
        parser.add_argument("--released")
        parser.add_argument("--approved")
        options = parser.parse_args()
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        guard = importlib.import_module("guard")
        git = Git()
        code = scan(git, options)
    except Blocked as reason:
        print(f"GUARD FAILED: {reason}")
    except BaseException as error:  # a check that cannot finish must never look like a pass
        # Only the type is shown: a message could quote a file name or content.
        print(f"GUARD FAILED: {type(error).__name__}")
        code = 2
    finally:
        if git is not None:
            try:
                git.close()
            except BaseException:
                code = code or 2
    print("<ok>" if code == 0 else "FAIL")
    return code


if __name__ == "__main__":
    sys.exit(main())
