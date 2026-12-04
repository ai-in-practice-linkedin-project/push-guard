"""Scan everything a git push would send for secrets and Polish personal data. Run by the pre-push hook.

Standard input: the ref lines git gives to pre-push. Settings come from git config (pii.*).
Exit 0: everything was read and nothing blocks. 1: findings or unreadable items. 2: the scan failed.
A completed scan prints a line starting with "files:". Matched values are never printed.
"""

import bisect
import hashlib
import html
import io
import itertools
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import tomllib
import zipfile
import zlib
from pathlib import Path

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

# PESEL: pattern and weights as in Presidio's PlPeselRecognizer and Wikipedia (month also encodes the century).
# One space or dash may follow the birth date: separators are a known cause of missed numbers.
PESEL = re.compile(r"(?<!\d)\d{2}(?:[02468][1-9]|[13579][012])(?:0[1-9]|[12]\d|3[01])(?:[^\S\n]|[\-‐-―])?\d{5}(?!\d)")
WEIGHTS = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
HASH_RUN = re.compile(r"[0-9A-Fa-f]{32,}")
# Wikipedia: Polish mobiles are 9 digits starting 4-8, written 3-3-3. An amount with a currency is not a phone.
MOBILE = re.compile(r"(?<![\d.])[4-8]\d{2}([  .\-])\d{3}\1\d{3}(?![\d.])(?!\s*(?:PLN|EUR|USD|zł)\b)")
# Weak patterns count only next to a context word (the approach Presidio documents for weak patterns).
PHONE_CONTEXT = re.compile(r"(?i)\b(?:tel|telefon|kom|phone|mobile)\b\.?:?\s{0,3}[4-8]\d{8}(?!\d)")
BIRTH = re.compile(r"(?i)(?:\bur\.|\burodz\w*|\bborn\b|\bdob\b|date of birth)[^\n\d]{0,20}"
                   r"(?:\d{1,2}[.\-/]\d{1,2}[.\-/](?:19|20)\d\d|(?:19|20)\d\d-\d\d-\d\d)")
# ISO 13616 format, ISO 7064 mod 97 check; a Polish IBAN has 28 characters.
IBAN = re.compile(r"\bPL[  ]?\d{2}(?:[  ]?\d{4}){6}(?!\d)")

# Case endings of Polish names, from the Wiktionary declension tables.
SKI = ("i", "iego", "iemu", "im", "imi", "ich", "a", "iej", "ą", "ie")
SKA = ("a", "iej", "ą", "ie", "ich", "im", "imi")
ADJECTIVE = ("y", "ego", "emu", "ym", "ymi", "ych", "a", "ej", "ą", "e")
FEMININE = ("a", "y", "i", "ie", "ę", "ą", "o", "om", "ami", "ach")
CONSONANT = ("", "a", "owi", "em", "iem", "u", "ie", "owie", "i", "y", "ów", "om", "ami", "ach")

ANSI = re.compile(r"\x1b\[[0-9;]*m")
LOG_LINE = re.compile(r"^\s*\S+\s+(TRC|DBG|INF|WRN|ERR|FTL|PNC)\s+(.*)$")


class Blocked(Exception):
    """A reason to stop that is safe to print: it never quotes a value, a path or a file name."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


def required_file(git: Git, key: str) -> Path:
    value = git.setting(key)
    if not value:
        raise Blocked(f"{key} is not set")
    path = Path(value)
    if not path.is_absolute():
        raise Blocked(f"{key} is not a full path")
    if not path.is_file():
        raise Blocked(f"{key} names a file that does not exist")
    return path


def owner_lines(git: Git, key: str) -> list[list[str]]:
    """The approval or release file: optional, but a named file must exist and sit outside every repository."""
    if git.setting(key) is None:
        return []
    path = required_file(git, key)
    if inside_repository(path):
        raise Blocked(f"{key} names a file inside a repository")
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    return [line.split() for line in lines if line.strip() and not line.lstrip().startswith("#")]


# ---------------------------------------------------------------- rules

def word_forms(word: str) -> str:
    """A pattern for a word and, when it looks like a name, its declined forms."""
    if len(word) < 3 or not word.isalpha():
        return re.escape(word)
    low = word.lower()
    plural = []
    if low.endswith(("ski", "cki", "dzki")):
        stem, endings = word[:-1], SKI
        plural = [stem[:-1] + "cy"]  # Kowalski -> Kowalscy
    elif low.endswith(("ska", "cka", "dzka")):
        stem, endings = word[:-1], SKA
    elif low.endswith("y"):
        stem, endings = word[:-1], ADJECTIVE
    elif low.endswith("a"):
        stem, endings = word[:-1], FEMININE
    elif low[-1] not in "eiouóąę":
        stem, endings = word, CONSONANT
    else:
        return re.escape(word)
    options = [stem + ending for ending in endings] + plural + [word]
    return "(?:" + "|".join(re.escape(option) for option in dict.fromkeys(options)) + ")"


def private_rules(entries: list[list[str]]) -> str:
    rules = ""
    for number, words in enumerate(entries, 1):
        # Short entries match in any word order (surname first).
        patterns = [word_forms(word) for word in words]
        orders = itertools.permutations(patterns) if len(words) <= 3 else [patterns]
        pattern = "(?:" + "|".join(r"[\s\p{Zs},_.\-]+".join(order) for order in orders) + ")"
        if "'''" in pattern:
            raise Blocked("a private list entry holds three quote marks in a row")
        rules += (f"\n[[rules]]\nid = \"pii-private-{number}\"\ndescription = \"entry {number} of the private list\"\n"
                  f"regex = '''(?i){pattern}'''\n")
    return rules


def without_extend(text: str) -> str:
    """The personal-data rules without the default configuration: its allow lists silently hide some addresses."""
    original = tomllib.loads(text)
    if original.get("extend") not in (None, {"useDefault": True}):
        raise Blocked("the rules file extends something other than the default rules")
    stripped = re.sub(r"(?m)^[ \t]*\[extend\][ \t]*(?:#.*)?\r?\n(?:(?![ \t]*\[).*(?:\r?\n|$))*", "", text)
    result = tomllib.loads(stripped)
    if "extend" in result or result.get("rules") != original.get("rules"):
        raise Blocked("the [extend] part could not be taken out of the rules file")
    if not result.get("rules"):
        raise Blocked("the rules file holds no rules")
    return stripped


class Setup:
    def __init__(self, git: Git):
        required_file(git, "pii.python")
        required_file(git, "pii.scanner")
        rules = required_file(git, "pii.config").read_text(encoding="utf-8-sig")
        if not rules.strip():
            raise Blocked("the rules file is empty")
        private = required_file(git, "pii.private").read_text(encoding="utf-8-sig")
        self.entries = [line.split() for line in private.splitlines() if line.strip()]
        if not self.entries:
            raise Blocked("the private list holds no entry")
        self.personal = without_extend(rules) + private_rules(self.entries)
        self.secrets = "[extend]\nuseDefault = true\n"
        self.gitleaks = find_program("gitleaks")
        version = subprocess.run([self.gitleaks, "version"], capture_output=True)
        if version.returncode or version.stdout.decode(errors="replace").strip() != GITLEAKS_VERSION:
            raise Blocked(f"Gitleaks is not version {GITLEAKS_VERSION}")


# ---------------------------------------------------------------- matching

def valid_pesel(found: str) -> bool:
    number = re.sub(r"\D", "", found)
    total = sum(w * int(d) for w, d in zip(WEIGHTS, number))
    return (10 - total % 10) % 10 == int(number[10])


def valid_iban(value: str) -> bool:
    compact = re.sub(r"\s", "", value)
    return int(compact[4:] + "2521" + compact[2:4]) % 97 == 1


def outside_hashes(text: str, matches):
    """Drop matches lying inside a hexadecimal hash: 32 or more hex characters in one run."""
    spans = [m.span() for m in HASH_RUN.finditer(text)]
    starts = [start for start, _ in spans]
    for match in matches:
        index = bisect.bisect_right(starts, match.start()) - 1
        if index < 0 or match.end() > spans[index][1]:
            yield match


def code_checks(text: str):
    """Findings that need code: checksums, surroundings, context words."""
    # Lock files and git objects are full of hashes, and some hold 11 digits that pass the PESEL checksum.
    for match in outside_hashes(text, PESEL.finditer(text)):
        if valid_pesel(match.group()):
            yield "pii-pl-pesel", match.group()
    for match in IBAN.finditer(text):
        if valid_iban(match.group()):
            yield "pii-pl-iban", match.group()
    for pattern in (MOBILE, PHONE_CONTEXT):
        for match in pattern.finditer(text):
            yield "pii-pl-phone-mobile", match.group()
    for match in BIRTH.finditer(text):
        yield "pii-birth-date", match.group()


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
        if message.startswith("skipping") and not message.startswith("skipping finding"):
            raise Blocked("Gitleaks skipped an item")
        if counted := re.match(r"scanned ~(\d+) bytes", message):
            scanned = int(counted.group(1))
    if scanned != total:
        raise Blocked("Gitleaks did not report that it read every byte")
    return json.loads(report.read_text(encoding="utf-8"))


def match(setup: Setup, texts: list[str], configs: list[str], redact: bool = True) -> list[set]:
    """For each text the set of (rule, value). Gitleaks values are the word REDACTED unless redact is False."""
    results = [set() for _ in texts]
    if not texts:
        return results
    for index, text in enumerate(texts):
        results[index].update((rule, None if redact else value) for rule, value in code_checks(text))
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
        for config in configs:
            for found in run_gitleaks(setup, folder, tmp, config, total, redact):
                results[owner[Path(found["File"]).name]].add((found["RuleID"], None if redact else found["Match"]))
    return results


def check_canaries(setup: Setup):
    """Made-up content that must be reported, sent the same way as real items. Silence means nothing is proven."""
    address = "jan.canary" + "@" + "canary-firm.pl"
    texts = [prefix + address for prefix in ("", "MZ ", "{\\rtf1\\ansi ", "PK\x03\x04", "%!PS", "FWS ")]
    texts += [" ".join(words) for words in setup.entries]
    for index, found in enumerate(match(setup, texts, [setup.personal])):
        rules = {rule for rule, _ in found}
        entry = index - 5
        if not rules or (entry > 0 and f"pii-private-{entry}" not in rules):
            raise Blocked("a test item was not reported: the rules do not work")
    token = "gh" + "p_" + "q7Rk2ZmX9vLp4TnB8wYc3HsD6fJg1AeU5oQi"  # made up
    if not match(setup, ["token " + token], [setup.secrets])[0]:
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


def object_without(raw: bytes, *keys: bytes) -> bytes:
    header, separator, body = raw.partition(b"\n\n")
    kept = [line for line in header.split(b"\n") if not line.startswith(keys)]
    return b"\n".join(kept) + separator + body


def collect(git: Git, ref_lines: list[bytes]):
    """Turn the ref lines into items. Returns (collector, problems, number of file versions, number of commits)."""
    grafts = Path(os.fsdecode(git.run("rev-parse", "--git-path", "info/grafts").rstrip(b"\r\n")))
    if grafts.exists():
        raise Blocked("the repository has a grafts file, so the real history cannot be trusted")
    found, problems, tips, seen_tags = Collector(), [], [], set()
    for number, line in enumerate(ref_lines, 1):
        fields = line.rsplit(b" ", 3)
        if len(fields) != 4 or not re.fullmatch(rb"[0-9a-f]{40,64}", fields[1]):
            raise Blocked("git gave a ref line that cannot be understood")
        _, local, remote_ref, _ = fields
        if not local.strip(b"0"):
            continue  # deleting a remote ref sends no content
        found.text("ref", [], str(number), remote_ref)
        oid = local.decode()
        kind = git.run("cat-file", "-t", oid).strip()
        while kind == b"tag":
            raw = git.run("cat-file", "tag", oid)
            if oid not in seen_tags:
                seen_tags.add(oid)
                found.text("tag object", [], oid, object_without(raw, b"tagger "))
            target = re.match(rb"object ([0-9a-f]{40,64})\n", raw)
            if not target:
                raise Blocked("a tag object cannot be understood")
            oid = target.group(1).decode()
            kind = git.run("cat-file", "-t", oid).strip()
        if kind == b"commit":
            tips.append(oid)
        else:
            problems.append(f"ref {number} leads to something that is not a commit")
    commits = []
    if tips:
        commits = git.run("rev-list", "--stdin", data="\n".join(tips).encode() + b"\n").decode().split()
    versions, paths = set(), set()
    for commit in commits:
        found.text("commit object", [], commit, object_without(git.run("cat-file", "commit", commit), b"author ", b"committer "))
        for record in git.run("ls-tree", "-r", "-t", "-z", "--full-tree", commit).split(b"\0"):
            if not record:
                continue
            meta, path = record.split(b"\t", 1)
            _, kind, oid = meta.split()
            oid = oid.decode()
            shown = decodings(path) or [""]
            tail = f"{'blob' if kind == b'blob' else 'object'} {oid} | commit {commit}"
            if path not in paths:
                paths.add(path)
                found.text("path name", [shown], tail, path)
            if kind == b"blob" and (oid, path) not in versions:
                versions.add((oid, path))
                found.content([shown], path, git.blob(oid), tail, False, 0)
    return found, problems, len(versions), len(commits)


# ---------------------------------------------------------------- report

def labels(setup: Setup, rows: list) -> list[str]:
    """Printable source of each reported (number, item). A name that matches a rule is never printed."""
    candidates = []
    for _, item in rows:
        for readings in item.names:
            candidates += readings
        candidates += ["!".join(reading) for reading in itertools.islice(itertools.product(*item.names), 27) if item.names]
    unique = list(dict.fromkeys(c for c in candidates if c))
    results = match(setup, [html.unescape(c) for c in unique] + unique, [setup.personal, setup.secrets])
    private = {c for i, c in enumerate(unique) if results[i] or results[len(unique) + i]}
    shown = []
    for number, item in rows:
        if not item.names:
            shown.append(f"{item.kind} {item.tail}")
            continue
        parts = [f"(name hidden, item {number})" if not readings[0] or private.intersection(readings) else readings[0]
                 for readings in item.names]
        whole = "!".join(parts)
        if any("!".join(reading) in private for reading in itertools.islice(itertools.product(*item.names), 27)) \
                and "(name hidden" not in whole:
            whole = f"(name hidden, item {number})"
        whole = "".join(c if c.isprintable() else "?" for c in whole)
        shown.append(f"{item.kind} {whole} | {item.tail}")
    return shown


def scan(git: Git, ref_lines: list[bytes]) -> int:
    if sys.version_info < (3, 11):
        raise Blocked("Python 3.11 or newer is needed")
    setup = Setup(git)
    releases = owner_lines(git, "pii.released")
    approvals = owner_lines(git, "pii.approved")
    if any(len(line) < 2 or not re.fullmatch(r"[0-9a-fA-F]{64}", line[1]) for line in releases):
        raise Blocked("a line of the release file is not: rule sha256")
    if any(not re.fullmatch(r"[0-9a-fA-F]{64}", line[0]) for line in approvals):
        raise Blocked("a line of the approval file does not start with a sha256")
    released_pairs = {(line[0], line[1].lower()) for line in releases}
    approved_hashes = {line[0].lower() for line in approvals}
    check_canaries(setup)
    found, problems, versions, commits = collect(git, ref_lines)
    unique = list(dict.fromkeys(form for item in found.items for form in item.forms))
    results = dict(zip(unique, match(setup, unique, [setup.personal, setup.secrets])))
    rows, released, approved = [], 0, 0
    for number, item in enumerate(found.items):
        rules = {rule for form in item.forms for rule, _ in results[form]}
        for rule in sorted(rules):
            if (rule, item.sha) in released_pairs:
                released += 1
            else:
                rows.append((number, item, f"finding: rule {rule}"))
        if item.unreadable == "unreadable" and item.sha in approved_hashes:
            approved += 1
        elif item.unreadable:
            rows.append((number, item, f"{item.unreadable}:"))
    shown = labels(setup, [(number, item) for number, item, _ in rows])
    findings = sum(what.startswith("finding") for _, _, what in rows)
    print(f"files: {versions}; commits: {commits}; items: {len(found.items)}; findings: {findings}; "
          f"unreadable: {len(rows) - findings}; released: {released}; approved: {approved}")
    for (_, item, what), source in zip(rows, shown):
        print(f"  {what} {source} | sha256 {item.sha}")
    for problem in problems:
        print(f"  problem: {problem}")
    return 1 if rows or problems else 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")
    git = None
    try:
        git = Git()
        return scan(git, sys.stdin.buffer.read().splitlines())
    except Blocked as reason:
        print(f"SCAN FAILED: {reason}")
    except BaseException as error:  # a scan that cannot finish must never look like a pass
        # Only the type is shown: a message could quote a file name or content.
        print(f"SCAN FAILED: {type(error).__name__}")
    finally:
        if git is not None:
            git.close()
    return 2


if __name__ == "__main__":
    sys.exit(main())
