"""Candidate fixes for the open items, tried before any change to guard.py: each is patched in memory only.

For each candidate: its own hard cases, what it changes in the test sets that already exist, and, on temporary
mirror clones of the owner's repositories (this project left out), how many file versions get a new finding from the
plain text. Real files: counts only. All values in cases and profile are made up.

These are probes of an idea, not fixes: the cases were written by the probe's author and prove nothing.

Usage: probe_candidates.py <folder that holds the repositories>
"""

import contextlib
import copy
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import evaluate  # noqa: E402
import guard  # noqa: E402
import variants  # noqa: E402

BASE = evaluate.PROFILE
PHONE, PESEL, ACCOUNT = "601234567", "89070312343", "61109010140000071219812874"


@contextlib.contextmanager
def patched(**changes):
    kept = {name: getattr(guard, name) for name in changes}
    for name, value in changes.items():
        setattr(guard, name, value)
    try:
        yield
    finally:
        for name, value in kept.items():
            setattr(guard, name, value)


# -- endings: .md, .py and .zip are also real domain endings
FEWER_ENDINGS = guard.FILE_ENDINGS - {"md", "py", "zip"}
VERSIONED = re.compile(guard.EMAIL.pattern.replace(
    r"\s?@\s?", r"(?:@(?!(?:v?\d+x?)(?:[.\-]v?\d+x?)*\.(?:md|py|zip)\b)"  # a version before the ending: a file
                r"|(?:\s@\s?|@\s)(?![a-z0-9.\-]*\.(?:md|py|zip)\b))"))     # spaces round @ and such an ending: a file

# -- SQL password: only after CREATE or ALTER ROLE, USER, LOGIN or GROUP, or after SET PASSWORD
SQL = re.compile(r"\b(?:(?:create|alter)\s+(?:role|user|login|group)\s+\S+"
                 r"(?:\s+(?:with|login|nologin|superuser|createdb|createrole|inherit|replication|encrypted|unencrypted))*"
                 r"\s+(?:password|identified(?:\s+with\s+\S+)?\s+by)\s+"
                 r"|set\s+password(?:\s+for\s+\S+)?\s*=\s*)'([^'<>{}\n]{4,})'")
base_by_type, base_own = guard.by_type, guard.own_values


def with_sql(folded):
    yield from base_by_type(folded)
    for match in SQL.finditer(folded):
        if not (guard.PLACEHOLDER.fullmatch(match[1]) or match[1].startswith("$")):
            yield "password"


# -- literals joined by ||, & or . as well as + and plain adjacency
OPERATORS = re.compile(r"[\"']\s*(?:\+|\|\||&|\.\.?)?\s*[\"']")


# -- the owner's long numbers written backwards; the account split into bank code and account number
def other_profile(reverse=False, split=False):
    profile = copy.copy(BASE)
    profile.digits = dict(BASE.digits)
    if reverse:
        for value, kind in ((PHONE, "own-phone"), (PESEL, "own-pesel"), (ACCOUNT, "own-account"),
                            (ACCOUNT[2:], "own-account")):
            profile.digits[value[::-1]] = kind
    return profile


def with_split_account(folded, profile):
    yield from base_own(folded, profile)
    groups = set(re.findall(r"\d+", folded))
    if ACCOUNT[2:10] in groups and ACCOUNT[10:] in groups:
        yield "own-account"


# -- CJK date characters as separators
CJK_SEP = re.compile(guard.SEP.pattern.replace(r"\s\-", "年月日" + r"\s\-"))

# -- scanning errors in digits (own values only): o, l and i read as 0 and 1 inside mostly numeric stretches
CHUNK = re.compile(r"[0-9oli]+(?:[ \-./]{1,2}[0-9oli]+)*")


def ocr_digits(folded):
    def one(match):
        signs = [c for c in match[0] if c.isalnum()]
        return match[0].translate(str.maketrans("oli", "011")) if 2 * sum(map(str.isdigit, signs)) >= len(signs) else match[0]
    return CHUNK.sub(one, folded)


def with_ocr_digits(folded, profile):
    yield from base_own(folded, profile)
    if (reading := ocr_digits(folded)) != folded:
        yield from base_own(reading, profile)


# -- scanning errors in letters (own name and address only)
def with_ocr_letters(folded, profile):
    yield from base_own(folded, profile)

    def word(match):
        found = match[0]
        if sum(map(str.isalpha, found)) < 3:
            return found
        return found.replace("vv", "w").translate(str.maketrans("501", "sol"))
    for reading in (re.sub(r"[a-z0-9]+", word, folded), folded.replace("ri", "n")):
        if reading != folded:
            yield from (k for k in base_own(reading, profile) if k in ("own-name", "own-address"))


CANDIDATES = (
    ("A. drop .md .py .zip from the file endings", dict(FILE_ENDINGS=FEWER_ENDINGS), BASE),
    ("B. as A, but a version before the ending, or spaces round @, still mean a file",
     dict(FILE_ENDINGS=FEWER_ENDINGS, EMAIL=VERSIONED), BASE),
    ("C. SQL password after CREATE, ALTER or SET PASSWORD", dict(by_type=with_sql), BASE),
    ("D. literals joined by || & . too", dict(JOINED_LITERALS=OPERATORS), BASE),
    ("E. the owner's long numbers backwards", {}, other_profile(reverse=True)),
    ("F. account split into bank code and account number", dict(own_values=with_split_account), BASE),
    ("G. CJK date characters as separators", dict(SEP=CJK_SEP), BASE),
    ("H. scanning errors in digits", dict(own_values=with_ocr_digits), BASE),
    ("I. scanning errors in letters", dict(own_values=with_ocr_letters), BASE),
)

ENDINGS_CASES = (
    ("FAIL", "Kontakt: anna.nowak@firma-testowa.md"), ("FAIL", "anna.nowak@firma-testowa.py"),
    ("FAIL", "ion.popa@mail-testowy.zip"), ("ok", "logo@2x.zip"), ("ok", "myapp@2.0.1.zip"), ("ok", "docs/api@v2.md"),
    ("ok", "backup@2026-12-04.zip"), ("ok", "types@3.11.py"), ("ok", "ranking@final.md"), ("ok", "icons@dark.zip"),
    ("ok", "result = weights @ self.py"),
)
CASES = {
    "A": ENDINGS_CASES,
    "B": ENDINGS_CASES,
    "C": (("FAIL", "CREATE ROLE report LOGIN PASSWORD 'Yt6pQm2Lx';"),
          ("FAIL", "ALTER USER app WITH ENCRYPTED PASSWORD 'Zk9q-Lm2x';"),
          ("FAIL", "CREATE USER 'app'@'%' IDENTIFIED BY 'Qw8!rt2Lm';"),
          ("FAIL", "alter role r\n  with login\n  password 'mN4$kPq9';"),
          ("FAIL", "SET PASSWORD FOR 'app'@'%' = 'Qw8!rt2Lm';"),
          ("ok", "CREATE ROLE report LOGIN PASSWORD 'changeme';"), ("ok", "ALTER ROLE r PASSWORD NULL;"),
          ("ok", "CREATE USER app IDENTIFIED BY :password;"), ("ok", "CREATE USER app IDENTIFIED BY '<your-password>';"),
          ("ok", "CREATE ROLE report LOGIN PASSWORD '${DB_PASSWORD}';"),
          ("ok", "To create user accounts, type your password 'carefully'."), ("ok", "Each row is identified by 'order_id'."),
          ("ok", "SET password_encryption = 'scram-sha-256';")),
    "D": (("FAIL", "SET phone = '+48' || '601' || '234' || '567';"), ("FAIL", 'Telefon;="601"&"234"&"567"'),
          ("FAIL", "$t = '601' . '234' . '567';"), ("FAIL", "t = '601' .. '234' .. '567'"),
          ("FAIL", "t = concat('601', '234', '567')"), ("ok", "SET code = '601' || '234' || '568';")),
    "E": (("FAIL", 'pesel = "34321307098"[::-1]'), ("FAIL", "const t = '765432106'.split('').reverse()"),
          ("FAIL", "['567', '234', '601'].reverse().join(' ')"), ("ok", "id 765432107")),
    "F": (("FAIL", '{"check":"61","bank":"10901014","account":"0000071219812874"}'),
          ("FAIL", "bank,10901014\nnumber,0000071219812874"), ("ok", '{"account":"0000071219812874"}'),
          ("ok", '{"bank":"10901015","account":"0000071219812874"}')),
    "G": (("FAIL", "生日：1989年7月3日"), ("FAIL", "1989年07月03日"), ("ok", "1989年7月4日"), ("ok", "2019年7月3日")),
    "H": (("FAIL", "PESEL: 89O7O3l2343"), ("FAIL", "kom. 6O1-234-567"),
          ("FAIL", "Rachunek: PL6l 1O9O 1O14 OOOO O712 l981 2874"), ("FAIL", "kom. 60I 2З4 567"),
          ("ok", "kom. 6O1-234-568"), ("ok", "oil 2019, lot 3"), ("ok", "Olo 7, sala 12")),
    "I": (("FAIL", "1. VVi5niak Jan"), ("FAIL", "Korespondencja: 80-123 Gdarisk"), ("FAIL", "Wisrliak Jan"),
          ("ok", "80-124 Gdarisk"), ("ok", "Marian Nowak, ul. Leśna 5")),
}


def verdict(text, profile):
    return "FAIL" if guard.check(text, profile) else "ok"


def own_cases(letter, profile, today):
    for (expect, text), was in zip(CASES[letter], today):
        got = verdict(text, profile)
        shown = text.replace("\n", "\\n")
        print(f"   {'right' if got == expect else 'WRONG'}  expected {expect:4} today {was:4} candidate {got:4}  {shown}")


def known_sets():
    sets = [("requirement examples", evaluate.requirement_examples())]
    for number, file in ((1, "cases-breaker.jsonl"), (2, "cases-breaker2.jsonl"), (3, "cases-breaker3.jsonl")):
        sets.append((f"tester {number}", evaluate.breaker_cases(file)))
    for title, cases, expect in (("variants", variants.leaks(), "FAIL"), ("near misses", variants.near_misses(), "ok")):
        sets.append((title, [{"id": f"{title[0]}{n}", "text": c[2], "expect": expect} for n, c in enumerate(cases)]))
    return [(title, case["id"], case["expect"], case["text"]) for title, cases in sets for case in cases]


def plain(text, profile):
    found = set()
    for reading in {text, guard.JOINED_LITERALS.sub("", text)}:
        folded = guard.fold(reading)
        found.update(guard.own_values(folded, profile))
        found.update(guard.by_type(folded))
    return found


def real_texts(source: Path):
    texts = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        Path(tmp, "empty.cfg").write_text("")
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(Path(tmp, "empty.cfg")), GIT_CONFIG_NOSYSTEM="1")
        repositories = sorted(p for p in source.iterdir() if (p / ".git").is_dir() and p.name != "push-guard")
        for number, repo in enumerate(repositories):
            clone = Path(tmp, str(number))

            def git(*args, data=None, cwd=clone):
                done = subprocess.run(["git", "-c", "core.longpaths=true", *args], cwd=cwd, env=env, input=data,
                                      capture_output=True)
                if done.returncode:
                    raise RuntimeError(f"git {args[0]} failed")
                return done.stdout

            git("clone", "-q", "--mirror", "--no-hardlinks", str(repo), str(clone), cwd=tmp)
            listed = git("rev-list", "--all", "--objects", "--no-object-names")
            checked = git("cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)", data=listed)
            for line in checked.decode().splitlines():
                oid, kind, size = line.split()
                if kind == "blob" and int(size) <= 3_000_000:
                    with contextlib.suppress(UnicodeDecodeError):
                        texts.append(git("cat-file", "blob", oid).decode("utf-8-sig"))
    return texts


def main(source: Path):
    cases = known_sets()
    before = [bool(guard.check(text, BASE)) for *_, text in cases]
    texts = real_texts(source)
    real_before = [plain(text, BASE) for text in texts]
    print(f"guard.py unchanged on disk; {len(cases)} known cases; {len(texts)} real file versions (counts only)")
    for title, changes, profile in CANDIDATES:
        print(f"\n== {title}")
        today = [verdict(text, BASE) for _, text in CASES[title[0]]]
        with patched(**changes):
            own_cases(title[0], profile, today)
            gained, alarms, lost = [], [], []
            for (name, ident, expect, text), was in zip(cases, before):
                now = bool(guard.check(text, profile))
                if now != was:
                    (gained if now and expect == "FAIL" else alarms if now else lost).append(f"{name} {ident}")
            new = sum(bool(plain(text, profile) - was) for text, was in zip(texts, real_before))
        print(f"   known cases: newly caught {len(gained)} {gained[:8]}")
        print(f"   known cases: new false alarms {len(alarms)} {alarms[:8]}")
        print(f"   known cases: no longer caught {len(lost)} {lost[:8]}")
        print(f"   real file versions with a new finding: {new}")
    print("\n== a commit hash that holds one of the owner's digit values by chance (upper bound per 40-sign hash)")
    for kind in ("own-phone", "own-birth-date", "own-pesel"):
        sizes = [len(v) for v, k in BASE.digits.items() if k == kind and len(v) <= 40]
        print(f"   {kind}: at most 1 in {1 / sum((41 - n) * 16.0 ** -n for n in sizes):,.0f}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n", line_buffering=True)
    try:
        main(Path(sys.argv[1]))
    except Exception as error:  # a message could quote real content
        print(f"probe failed: {type(error).__name__}")
        sys.exit(1)
