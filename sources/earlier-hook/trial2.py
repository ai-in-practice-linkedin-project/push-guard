"""Push made-up data from throwaway repositories to local bare repositories, through the pre-push hook.

E1: the situations of ../hooktrial/trial.py. E2: the new cases of msg/M03.md. X: extra cases for the build.
A blocked case passes only if one printed line holds every expected text. An allowed case passes only if
the push succeeds and the completion line was printed.
"""

import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import prepush_scan  # noqa: E402

HERE = Path(__file__).parent
EMAIL = "jan.testowy@firma-testowa.pl"  # all personal data below is made up
EMAIL_RULE = "rule pii-email "
NAME_RULE = "rule pii-private-1 "
PRIVATE = "Jan Testowy\nJan Wiśniak\n"
PICTURE = b"\x89PNG\x00\x01"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def zipped(entries: dict, comment: bytes = b"") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
        archive.comment = comment
    return buffer.getvalue()


def streamed_zip(entries: dict) -> bytes:
    """A ZIP written to a stream that cannot seek: it uses data descriptors, as many real tools do."""
    class Stream(io.RawIOBase):
        def __init__(self):
            self.data = bytearray()

        def writable(self):
            return True

        def write(self, block):
            self.data += block
            return len(block)

    stream = Stream()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return bytes(stream.data)


def docx(body: str, extra: dict | None = None) -> bytes:
    return zipped({
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?>\n<Types/>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships/>',
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8"?>\n<w:document><w:body>{body}</w:body></w:document>',
        **(extra or {}),
    })


def paragraph(*runs: str) -> str:
    return "<w:p>" + "".join(f"<w:r><w:t xml:space=\"preserve\">{run}</w:t></w:r>" for run in runs) + "</w:p>"


def split_by(element: str) -> bytes:
    return docx(f"<w:p><w:r><w:t>Jan</w:t>{element}<w:t>Testowy</w:t></w:r></w:p>")


class Repo:
    def __init__(self, root: Path):
        self.root, self.work, self.bare = root, root / "work", root / "remote.git"
        root.mkdir(parents=True)
        (root / "global.cfg").write_text("")
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=str(root / "global.cfg"))
        self.run("init", "--bare", "-q", str(self.bare), cwd=root)
        self.run("init", "-q", "-b", "main", str(self.work), cwd=root)
        rules = root / "rules.toml"
        shutil.copyfile(HERE.parent / "pii.toml", rules)
        (root / "private.txt").write_text(PRIVATE, encoding="utf-8")
        for key, value in (("user.name", "Tester"), ("user.email", "tester@example.com"),
                           ("pii.python", Path(sys.executable).as_posix()),
                           ("pii.scanner", (HERE / "prepush_scan.py").as_posix()),
                           ("pii.config", rules.as_posix()), ("pii.private", (root / "private.txt").as_posix()),
                           ("core.hooksPath", ".git/hooks"), ("core.autocrlf", "false")):
            self.run("config", key, value)
        self.run("remote", "add", "origin", str(self.bare))
        shutil.copyfile(HERE / "pre-push", self.work / ".git" / "hooks" / "pre-push")

    def run(self, *args: str, cwd: Path | None = None, check: bool = True, data: bytes | None = None):
        done = subprocess.run(["git", *args], cwd=cwd or self.work, env=self.env, input=data, capture_output=True,
                              timeout=600)
        if check and done.returncode:
            raise RuntimeError(f"git {args[0]}: {done.stderr.decode(errors='replace')}")
        return done

    def commit(self, files: dict, message: str = "change"):
        for name, data in files.items():
            path = self.work / name
            if data is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data.encode() if isinstance(data, str) else data)
        self.run("add", "-A")
        self.run("commit", "-q", "--allow-empty", "-m", message)

    def push(self, *refs: str):
        done = self.run("push", "-q", "origin", *(refs or ("main",)), check=False)
        return done.returncode, done.stderr.decode("utf-8", errors="replace")

    def owner_file(self, key: str, *lines: str):
        path = self.root / f"{key}.txt"  # beside the work tree, so outside every repository
        path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        self.run("config", f"pii.{key}", path.as_posix())


def one(files, message="change"):
    def case(repo):
        repo.commit(files, message)
        return repo.push()
    return case


def with_owner(key, lines, files):
    def case(repo):
        repo.owner_file(key, *lines)
        repo.commit(files)
        return repo.push()
    return case


def setting(key, value, files=None):
    """value None removes the setting."""
    def case(repo):
        if value is None:
            repo.run("config", "--unset", key)
        else:
            repo.run("config", key, value(repo) if callable(value) else value)
        repo.commit(files or {"a.txt": "hello\n"})
        return repo.push()
    return case


def private_list(text):
    def case(repo):
        (repo.root / "private.txt").write_text(text, encoding="utf-8")
        repo.commit({"a.txt": "hello\n"})
        return repo.push()
    return case


def rules_text(text):
    def case(repo):
        (repo.root / "rules.toml").write_text(text, encoding="utf-8")
        repo.commit({"a.txt": "hello\n"})
        return repo.push()
    return case


def gitleaks_path(fake_version):
    """fake_version None: PATH without any Gitleaks. Otherwise a stand-in that reports that version."""
    def case(repo):
        repo.commit({"a.txt": "hello\n"})
        folders = repo.env.get("PATH", os.environ["PATH"]).split(os.pathsep)
        if fake_version is None:
            folders = [f for f in folders if not any(Path(f, "gitleaks" + e).is_file() for e in ("", ".exe", ".cmd", ".bat"))]
        else:
            fake = repo.root / "fake"
            fake.mkdir()
            (fake / "gitleaks.cmd").write_text(f"@echo {fake_version}\n")
            folders.insert(0, str(fake))
        for key in [k for k in repo.env if k.upper() == "PATH"]:
            del repo.env[key]
        repo.env["PATH"] = os.pathsep.join(folders)
        return repo.push()
    return case


def removed_later(repo):
    repo.commit({"a.txt": EMAIL + "\n"})
    repo.commit({"a.txt": None})
    return repo.push()


def tag(message):
    def case(repo):
        repo.commit({"a.txt": "hello\n"})
        assert repo.push()[0] == 0, "setup push failed"
        repo.run("tag", "-a", "v1", "-m", message)
        return repo.push("v1")
    return case


def merge_only(repo):
    repo.commit({"a.txt": "base\n"})
    repo.run("switch", "-q", "-c", "side")
    repo.commit({"b.txt": "side\n"})
    repo.run("switch", "-q", "main")
    repo.commit({"c.txt": "main\n"})
    repo.run("merge", "-q", "--no-commit", "--no-ff", "side")
    (repo.work / "m.txt").write_text(EMAIL + "\n")
    repo.run("add", "-A")
    repo.run("commit", "-q", "-m", "merge")
    return repo.push()


def at_line_removed(repo):
    repo.commit({"a.md": "@AGENTS.md\n"})
    repo.commit({"a.md": "plain\n"})
    return repo.push()


def delete_branch(repo):
    repo.commit({"a.txt": "hello\n"})
    assert repo.push("main", "main:other")[0] == 0, "setup push failed"
    return repo.push(":other")


def name_in_temporary_path(files):
    def case(repo):
        folder = repo.root / "Jan Testowy"
        folder.mkdir()
        repo.env.update(TMPDIR=folder.as_posix(), TEMP=str(folder), TMP=str(folder))
        repo.commit(files)
        return repo.push()
    return case


def second_clean_push(repo):
    repo.commit({"a.txt": "hello\n"})
    assert repo.push()[0] == 0, "setup push failed"
    repo.commit({"a.txt": "hello again\n", "d.docx": docx(paragraph("only plain words"))})
    return repo.push()


def mergetag_only(repo):
    repo.commit({"a.txt": "hello\n"})
    tree = repo.run("rev-parse", "HEAD^{tree}").stdout.decode().strip()
    parent = repo.run("rev-parse", "HEAD").stdout.decode().strip()
    who = "Tester <tester@example.com> 1700000000 +0000"
    commit = (f"tree {tree}\nparent {parent}\nauthor {who}\ncommitter {who}\n"
              f"mergetag object {parent}\n type commit\n tag v9\n tagger {who}\n \n ask {EMAIL}\n\nclean message\n")
    oid = repo.run("hash-object", "-t", "commit", "-w", "--stdin", data=commit.encode()).stdout.decode().strip()
    repo.run("update-ref", "refs/heads/main", oid)
    return repo.push()


def older_commit(repo):
    """The report must lead to the old version: the blob holds the e-mail and the commit holds that blob."""
    repo.commit({"a.txt": EMAIL + "\n"})
    repo.commit({"a.txt": "clean now\n"})
    code, errors = repo.push()
    line = next(line for line in errors.splitlines() if EMAIL_RULE in line and "file a.txt |" in line)
    parts = dict(part.strip().split(" ", 1) for part in line.split("|")[1:])
    assert EMAIL.encode() in repo.run("cat-file", "-p", parts["blob"]).stdout, "blob id does not lead to the finding"
    assert parts["blob"] in repo.run("ls-tree", parts["commit"], "a.txt").stdout.decode(), "commit id does not hold it"
    return code, errors


def changed_after(key, line_for, old, new):
    def case(repo):
        repo.owner_file(key, line_for(old))
        repo.commit(new)
        return repo.push()
    return case


def replaced_object(repo):
    """git replace must not hide what is really pushed."""
    repo.commit({"a.txt": EMAIL + "\n"})
    bad = repo.run("rev-parse", "HEAD:a.txt").stdout.decode().strip()
    good = repo.run("hash-object", "-w", "--stdin", data=b"clean\n").stdout.decode().strip()
    repo.run("replace", bad, good)
    return repo.push()


def tag_of_blob(repo):
    repo.commit({"a.txt": "hello\n"})
    repo.run("tag", "-a", "b1", "-m", "a blob", "HEAD:a.txt")
    return repo.push("b1")


def both(*wanted_lines):
    return list(wanted_lines)


def line(*texts):
    return [texts]


ALLOWED = None
RELEASED = ("released: 1",)
EMAIL_FILE = {"a.txt": EMAIL + "\n"}
OTHER = "biuro.kontakt@firma-testowa.pl\n"  # made up
PICTURE_DOC = {"d.docx": docx(paragraph("only plain words"), {"word/media/i.png": PICTURE})}
LEAK_AND_PICTURE = {"d.docx": docx(paragraph(EMAIL), {"word/media/i.png": PICTURE})}
UNPACKABLE = b"not a zip at all"
PHONE_LINE = line(EMAIL_RULE, "file a.txt |")

# name -> (case, expected). expected: None or a tuple of texts for an allowed push (all must be printed);
# a list of tuples for a blocked push (for each tuple one printed line must hold all its texts).
CASES = {
    # E1
    "E1 clean text": (one({"a.txt": "hello world\n"}), ALLOWED),
    "E1 line starting with @": (one({"CLAUDE.md": "@AGENTS.md\n", "b.py": "@functools.cache\n"}), ALLOWED),
    "E1 line starting with @ removed later": (at_line_removed, ALLOWED),
    "E1 +48 phone in a file": (one({"a.txt": "+48 600 000 000\n"}), line("pii-pl-phone-international", "file a.txt |")),
    "E1 +48 phone in a commit message": (one({"a.txt": "x\n"}, "+48 600 000 000"), line("pii-pl-phone-international", "commit object")),
    "E1 e-mail removed in a later commit only": (removed_later, PHONE_LINE),
    "E1 clean Word file": (one({"d.docx": docx(paragraph("only plain words"))}), ALLOWED),
    "E1 second clean push": (second_clean_push, ALLOWED),
    "E1 own name only in temporary path, Word": (name_in_temporary_path({"d.docx": docx(paragraph("plain"))}), ALLOWED),
    "E1 own name only in temporary path, ZIP": (name_in_temporary_path({"z.zip": zipped({"a.txt": "plain\n"})}), ALLOWED),
    "E1 clean tag": (tag("release one"), ALLOWED),
    "E1 branch deletion": (delete_branch, ALLOWED),
    "E1 e-mail in text": (one(EMAIL_FILE), PHONE_LINE),
    "E1 own name in text": (one({"a.txt": "Jan Testowy\n"}), line(NAME_RULE, "file a.txt |")),
    "E1 own name in Word": (one({"d.docx": docx(paragraph("Jan Testowy"))}), line(NAME_RULE, "d.docx!word/document.xml")),
    "E1 name split by formatting": (one({"d.docx": docx(paragraph("Jan Tes", "towy"))}), line(NAME_RULE, "d.docx!word/document.xml")),
    "E1 name in capital .DOCX": (one({"D.DOCX": docx(paragraph("Jan Tes", "towy"))}), line(NAME_RULE, "D.DOCX!word/document.xml")),
    "E1 added then removed": (removed_later, PHONE_LINE),
    "E1 e-mail in commit message": (one({"a.txt": "x\n"}, "ask " + EMAIL), line(EMAIL_RULE, "commit object")),
    "E1 e-mail in tag message": (tag("ask " + EMAIL), line(EMAIL_RULE, "tag object")),
    "E1 e-mail only in a merge": (merge_only, line(EMAIL_RULE, "file m.txt |")),
    "E1 e-mail in ZIP": (one({"z.zip": zipped({"inner.txt": EMAIL + "\n"})}), line(EMAIL_RULE, "file z.zip!inner.txt |")),
    "E1 street on two lines": (one({"a.txt": "ul. Długa\n12\n"}), line("pii-pl-street", "file a.txt |")),
    "E1 item after 400 KB": (one({"a.txt": "plain words here\n" * 25000 + EMAIL + "\n"}), PHONE_LINE),
    "E1 Polish file name": (one({"Jan Testowy ż.txt": "x\n"}), line(NAME_RULE, "path name (name hidden")),
    "E1 picture in Word": (one({"d.docx": docx(paragraph("x"), {"word/media/i.png": PICTURE})}), line("unreadable:", "d.docx!word/media/i.png")),
    "E1 spreadsheet inside Word": (one({"d.docx": docx(paragraph("x"), {"word/embeddings/s.xlsx": b"PK"})}), line("unreadable container:", "word/embeddings/s.xlsx")),
    "E1 e-mail only in a Word link": (one({"d.docx": docx(paragraph("write to us"), {
        "word/_rels/document.xml.rels": f'<Relationships><Relationship Target="mailto:{EMAIL}"/></Relationships>'})}),
        line(EMAIL_RULE, "word/_rels/document.xml.rels")),
    "E1 name only in a Word header": (one({"d.docx": docx(paragraph("x"), {
        "word/header1.xml": f'<w:hdr>{paragraph("Jan Tes", "towy")}</w:hdr>'})}), line(NAME_RULE, "word/header1.xml")),
    "E1 ZIP inside ZIP": (one({"z.zip": zipped({"in.zip": zipped({"a.txt": EMAIL})})}), line(EMAIL_RULE, "z.zip!in.zip!a.txt")),
    "E1 damaged Word file": (one({"d.docx": UNPACKABLE}), line("unreadable container:", "file d.docx |")),
    "E1 binary file": (one({"b.bin": b"\x00\x01\x02" * 100}), line("unreadable:", "file b.bin |")),
    "E1 UTF-16 file": (one({"u.txt": EMAIL.encode("utf-16")}), line(EMAIL_RULE, "file u.txt |")),
    "E1 Polish Windows encoding (now allowed)": (one({"w.txt": "Zażółć\n".encode("cp1250")}), ALLOWED),
    "E1 text-like PDF": (one({"p.pdf": "%PDF-1.4\nplain\n"}), line("unreadable:", "file p.pdf |")),
    "E1 empty rules file": (rules_text(""), line("the rules file is empty")),
    "E1 clean UTF-16 file": (one({"u.txt": "plain words\n".encode("utf-16")}), ALLOWED),
    # E2
    "E2 PESEL": (one({"a.txt": "id 90010112349\n"}), line("pii-pl-pesel", "file a.txt |")),
    "E2 IBAN": (one({"a.txt": "PL61109010140000071219812874\n"}), line("pii-pl-iban", "file a.txt |")),
    "E2 mobile without +48": (one({"a.txt": "call 600 123 456\n"}), line("pii-pl-phone-mobile", "file a.txt |")),
    "E2 birth date": (one({"a.txt": "ur. 12.03.1990\n"}), line("pii-birth-date", "file a.txt |")),
    "E2 declined private name": (one({"a.txt": "list do Janowi Testowemu\n"}), line(NAME_RULE, "file a.txt |")),
    "E2 Word with picture and leak reports both": (one(LEAK_AND_PICTURE),
        both((EMAIL_RULE, "word/document.xml"), ("unreadable:", "word/media/i.png"))),
    "E2 approved picture, clean text": (with_owner("approved", [sha(PICTURE)], PICTURE_DOC), ("approved: 1",)),
    "E2 approved picture, leak": (with_owner("approved", [sha(PICTURE)], LEAK_AND_PICTURE), line(EMAIL_RULE, "word/document.xml")),
    "E2 approved text-like picture, leak inside it": (with_owner("approved", [sha(EMAIL.encode())], {"p.png": EMAIL}), line(EMAIL_RULE, "file p.png |")),
    "E2 changed approved picture": (changed_after("approved", sha, PICTURE, {"p.png": PICTURE + b"\x02"}), line("unreadable:", "file p.png |")),
    "E2 approval of unreadable container": (with_owner("approved", [sha(UNPACKABLE)], {"d.docx": UNPACKABLE}), line("unreadable container:", "file d.docx |")),
    "E2 prefix MZ": (one({"a.txt": "MZ " + EMAIL}), PHONE_LINE),
    "E2 prefix rtf": (one({"a.txt": "{\\rtf1\\ansi " + EMAIL}), both((EMAIL_RULE, "file a.txt |"), ("unreadable:", "file a.txt |"))),
    "E2 prefix PK": (one({"a.txt": "PK\x03\x04" + EMAIL}), line("unreadable:", "file a.txt |")),
    "E2 prefix %!PS": (one({"a.txt": "%!PS " + EMAIL}), PHONE_LINE),
    "E2 prefix FWS": (one({"a.txt": "FWS " + EMAIL}), PHONE_LINE),
    "E2 file name starting MZ with private name": (one({"MZ Jan Testowy.txt": "x\n"}), line(NAME_RULE, "path name (name hidden")),
    "E2 RTF file": (one({"cv.rtf": "{\\rtf1\\ansi plain}"}), line("unreadable:", "file cv.rtf |")),
    "E2 Word name split by tab element": (one({"d.docx": split_by("<w:tab/>")}), line(NAME_RULE, "word/document.xml")),
    "E2 Word name split by break element": (one({"d.docx": split_by('<w:br w:type="textWrapping"/>')}), line(NAME_RULE, "word/document.xml")),
    "E2 character reference": (one({"a.html": "Jan&#32;Testowy\n"}), line(NAME_RULE, "file a.html |")),
    "E2 ZIP archive comment": (one({"z.zip": zipped({"a.txt": "x"}, EMAIL.encode())}), line(EMAIL_RULE, "archive comment of z.zip")),
    "E2 ZIP directory entry name": (one({"z.zip": zipped({"a.txt": "x", EMAIL + "/": ""})}), line(EMAIL_RULE, "entry name z.zip!(name hidden")),
    "E2 concatenated ZIP": (one({"z.zip": zipped({"a.txt": EMAIL}) + zipped({"b.txt": "x"})}), line("unreadable container:", "file z.zip |")),
    "E2 private name joined by underscore": (one({"CV_Jan_Testowy.txt": "x\n"}), line(NAME_RULE, "path name (name hidden")),
    "E2 private name joined by dot": (one({"a.txt": "jan.testowy\n"}), line(NAME_RULE, "file a.txt |")),
    "E2 private name joined by hyphen": (one({"a.txt": "profile: jan-testowy\n"}), line(NAME_RULE, "file a.txt |")),
    "E2 ISO-8859-2 private name": (one({"a.txt": "Jan Wiśniak\n".encode("iso-8859-2")}), line("rule pii-private-2 ", "file a.txt |")),
    "E2 SVG with base64 data URI": (one({"p.svg": '<svg><image href="data:image/png;base64,iVBORw0KGgo="/></svg>\n'}), line("unreadable:", "file p.svg |")),
    "E2 e-mail only in a mergetag header": (mergetag_only, line(EMAIL_RULE, "commit object")),
    # OTHER matches the e-mail rule only; EMAIL also matches the private name "Jan Testowy".
    "E2 released false alarm": (with_owner("released", [f"pii-email {sha(OTHER.encode())}"], {"a.txt": OTHER}), RELEASED),
    "E2 release for another rule": (with_owner("released", [f"pii-pl-pesel {sha(OTHER.encode())}"], {"a.txt": OTHER}), PHONE_LINE),
    "E2 release after a content change": (changed_after("released", lambda old: f"pii-email {sha(old)}",
        OTHER.encode(), {"a.txt": OTHER + "more\n"}), PHONE_LINE),
    "X release of one rule leaves the other rule blocking": (with_owner("released", [f"pii-email {sha(EMAIL.encode())}"], {"a.txt": EMAIL}),
        both(("released: 1",), (NAME_RULE, "file a.txt |"))),
    "E2 pii.python not set": (setting("pii.python", None), line("pii.python is not set")),
    "E2 pii.python missing file": (setting("pii.python", lambda r: (r.root / "no.exe").as_posix()), line("pii.python names a file that does not exist")),
    "E2 pii.scanner not set": (setting("pii.scanner", None), line("pii.scanner is not set")),
    "E2 pii.scanner missing file": (setting("pii.scanner", lambda r: (r.root / "no.py").as_posix()), line("pii.scanner names a file that does not exist")),
    "E2 pii.config not set": (setting("pii.config", None), line("SCAN FAILED: pii.config is not set")),
    "E2 pii.config missing file": (setting("pii.config", lambda r: (r.root / "no.toml").as_posix()), line("pii.config names a file that does not exist")),
    "E2 pii.private not set": (setting("pii.private", None), line("pii.private is not set")),
    "E2 pii.private missing file": (setting("pii.private", lambda r: (r.root / "no.txt").as_posix()), line("pii.private names a file that does not exist")),
    "E2 private list empty": (private_list(""), line("the private list holds no entry")),
    "E2 private list without entry": (private_list("\n  \n"), line("the private list holds no entry")),
    "E2 approval file missing": (setting("pii.approved", lambda r: (r.root / "no.a").as_posix()), line("pii.approved names a file that does not exist")),
    "E2 release file missing": (setting("pii.released", lambda r: (r.root / "no.r").as_posix()), line("pii.released names a file that does not exist")),
    "E2 Gitleaks missing": (gitleaks_path(None), line("gitleaks is not installed")),
    "E2 other Gitleaks version": (gitleaks_path("8.30.0"), line("Gitleaks is not version 8.30.1")),
    "E2 single e-mail at byte 153653": (one({"a.txt": ("plain words here\n" * 9100)[:153652] + "\n" + EMAIL + "\n" + "plain words here\n" * 3000}), PHONE_LINE),
    "E2 single e-mail at byte 182333": (one({"a.txt": ("plain words here\n" * 10800)[:182332] + "\n" + EMAIL + "\n" + "plain words here\n" * 3000}), PHONE_LINE),
    "E2 finding only in an older commit": (older_commit, PHONE_LINE),
    # X: extra cases
    "X PESEL-shaped digits inside a lock file hash": (one({"uv.lock": 'hash = "sha256:' + "ab" * 10 + "90010112349" + "cd" * 16 + 'e"\n'}), ALLOWED),
    "X PESEL glued to a short word": (one({"a.txt": "ade90010112349bad\n"}), line("pii-pl-pesel", "file a.txt |")),
    "X PESEL standing next to a hash": (one({"a.txt": "ab" * 20 + " 90010112349 " + "cd" * 20 + "\n"}), line("pii-pl-pesel", "file a.txt |")),
    "X rules that miss the test address": (rules_text("[[rules]]\nid = \"other\"\nregex = '''zzz-nothing'''\n"), line("a test item was not reported")),
    "X made-up secret": (one({"a.txt": "token gh" + "p_" + "Zk3mQ9vR2tLp7XnB4wHc8YsD1fJg6AeU0oTi\n"}), line("rule github-pat ", "file a.txt |")),
    "X address the default allow list hid": (one({"a.txt": "jan.falsetti@firma-testowa.pl\n"}), PHONE_LINE),
    "X git replace does not hide": (replaced_object, PHONE_LINE),
    "X tag of a blob": (tag_of_blob, line("leads to something that is not a commit")),
    "X clean ZIP with data descriptors": (one({"z.zip": streamed_zip({"a.txt": "plain words\n" * 50})}), ALLOWED),
    "X leak in ZIP with data descriptors": (one({"z.zip": streamed_zip({"a.txt": EMAIL})}), line(EMAIL_RULE, "z.zip!a.txt")),
    "X bytes after a ZIP entry": (one({"z.zip": b"junk" + zipped({"a.txt": "x"})}), line("unreadable container:", "file z.zip |")),
    "X release file inside a repository": (setting("pii.released", lambda r: (r.work / "released.txt").as_posix(), {"released.txt": "x\n"}), line("pii.released names a file inside a repository")),
}


def dense(separator: str) -> bool:
    """E2: every address of a large dense text must be among the values the scanner's own matching function returns."""
    addresses = [f"osoba{n:05d}@firma-testowa.pl" for n in range(8000)]
    text = separator.join(addresses)
    assert len(text.encode()) > 200_000
    with tempfile.TemporaryDirectory() as tmp:
        repo = Repo(Path(tmp, "r"))
        before = os.getcwd()
        os.chdir(repo.work)
        try:
            git = prepush_scan.Git()
            setup = prepush_scan.Setup(git)
            found = prepush_scan.match(setup, [text], [setup.personal], redact=False)[0]
        finally:
            os.chdir(before)
    values = {value.strip() for rule, value in found if rule == "pii-email"}
    missing = [a for a in addresses if a not in values]
    print(f"      {len(text.encode())} bytes, {len(addresses)} addresses, {len(missing)} missing")
    return not missing


def skipped_item_noticed() -> bool:
    """X: without the fixed first line Gitleaks skips this file; the scanner must notice that from the log."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Repo(Path(tmp, "r"))
        before = os.getcwd()
        os.chdir(repo.work)
        try:
            setup = prepush_scan.Setup(prepush_scan.Git())
            folder = Path(tmp, "items")
            folder.mkdir()
            content = f"MZ {EMAIL}\n".encode()
            (folder / "i0.txt").write_bytes(content)
            try:
                prepush_scan.run_gitleaks(setup, folder, Path(tmp), setup.personal, len(content), True)
            except prepush_scan.Blocked as reason:
                print(f"      blocked: {reason}")
                return "skipped" in str(reason)
            return False
        finally:
            os.chdir(before)


def judge(code: int, errors: str, expected) -> bool:
    lines = errors.splitlines()
    if expected is None or isinstance(expected, tuple):
        return code == 0 and any(l.startswith("files:") for l in lines) and all(t in errors for t in expected or ())
    return code != 0 and "BLOCKED" in errors and all(any(all(t in l for t in texts) for l in lines) for texts in expected)


def main() -> int:
    wanted = sys.argv[1:]
    failed = total = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for number, (name, (case, expected)) in enumerate(CASES.items()):
            if wanted and not any(w in name for w in wanted):
                continue
            total += 1
            try:
                code, errors = case(Repo(Path(tmp, str(number))))
                ok = judge(code, errors, expected) and EMAIL not in errors
                detail = f"exit {code}\n" + errors.strip().replace(EMAIL, "<VALUE PRINTED>")[-900:]
            except Exception as error:
                ok, detail = False, f"{type(error).__name__}: {str(error)[-900:]}"
            failed += not ok
            print(("ok   " if ok else "FAIL ") + name + ("" if ok else "\n      " + detail.replace("\n", "\n      ")), flush=True)
    direct = (("E2 dense addresses on one line", lambda: dense(" ")),
              ("E2 dense addresses, single line breaks", lambda: dense("\n")),
              ("X a skipped item is noticed", skipped_item_noticed))
    for name, check in direct:
        if wanted and not any(w in name for w in wanted):
            continue
        total += 1
        try:
            ok = check()
        except Exception as error:
            ok = False
            print(f"      {type(error).__name__}: {error}")
        failed += not ok
        print(("ok   " if ok else "FAIL ") + name, flush=True)
    print(f"passed {total - failed} of {total}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
