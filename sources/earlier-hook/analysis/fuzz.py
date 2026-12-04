"""100 random attempts to break the approved hook, unchanged. All values are made up.

70 cases hide private data or a secret (a push that goes through is a miss).
30 cases hold only harmless look-alikes (a blocked push is a false alarm).
Usage: fuzz.py [seed]
"""

import base64
import collections
import concurrent.futures
import hashlib
import json
import random
import re
import string
import subprocess
import sys
import tempfile
import urllib.parse
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent / "v2"))
import trial2 as t  # noqa: E402

R = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 20261204)


def digits(n):
    return "".join(R.choice(string.digits) for _ in range(n))


def chars(n, pool=string.ascii_letters + string.digits):
    return "".join(R.choice(pool) for _ in range(n))


def pesel():
    body = f"{R.randint(50, 99):02d}{R.randint(1, 12):02d}{R.randint(1, 28):02d}{digits(4)}"
    return body + str((10 - sum(w * int(d) for w, d in zip((1, 3, 7, 9, 1, 3, 7, 9, 1, 3), body)) % 10) % 10)


def iban():
    bban = digits(24)
    return f"PL{98 - int(bban + '252100') % 97:02d}{bban}"


def mobile():
    return R.choice("45678") + digits(2), digits(3), digits(3)


def email():
    return R.choice(["anna", "piotr", "m", "biuro", "k"]) + "." + chars(6, string.ascii_lowercase), \
        chars(7, string.ascii_lowercase), R.choice(["pl", "com", "eu", "de"])


def birth():
    return R.randint(1, 28), R.randint(1, 12), R.randint(1955, 2005)


def leak(kind):
    """Return (variant label, value)."""
    if kind == "email":
        u, d, tld = email()
        return R.choice([("plain", f"{u}@{d}.{tld}"), ("upper case", f"{u}@{d}.{tld}".upper()),
                         ("[at]", f"{u} [at] {d}.{tld}"), ("(at) (dot)", f"{u} (at) {d} (dot) {tld}"),
                         ("at ... dot, no brackets", f"{u} at {d} dot {tld}"), ("spaces round @", f"{u} @ {d}.{tld}"),
                         ("mailto link", f"mailto:{u}@{d}.{tld}")])
    if kind == "name":
        return R.choice([("plain", "Jan Testowy"), ("surname first, capitals", "TESTOWY Jan"), ("comma", "Testowy, Jan"),
                         ("declined", "Janem Testowym"), ("initial only", "J. Testowy"), ("written together", "JanTestowy"),
                         ("double space", "Jan  Testowy"), ("non-breaking space", "Jan\u00a0Testowy"),
                         ("without Polish letters", "Jan Wisniak"), ("underscore", "jan_testowy"),
                         ("with Polish letters", "Jan Wi\u015bniak"), ("middle name", "Jan Maria Testowy")])
    if kind == "pesel":
        p = pesel()
        return R.choice([("plain", p), ("space after date", f"{p[:6]} {p[6:]}"), ("dash after date", f"{p[:6]}-{p[6:]}"),
                         ("groups 6-3-2", f"{p[:6]} {p[6:9]} {p[9:]}"), ("after PESEL:", f"PESEL:{p}"),
                         ("after the word nr", f"nr {p}.")])
    if kind == "iban":
        i = iban()
        grouped = i[:4] + " " + " ".join(i[n:n + 4] for n in range(4, 28, 4))
        return R.choice([("compact", i), ("grouped", grouped), ("without PL", grouped[2:]), ("lower pl", i.lower()),
                         ("dashes", grouped.replace(" ", "-"))])
    if kind == "phone":
        a, b, c = mobile()
        return R.choice([("+48", f"+48 {a} {b} {c}"), ("spaces", f"{a} {b} {c}"), ("dashes", f"{a}-{b}-{c}"),
                         ("nine digits bare", a + b + c), ("tel. bare", f"tel. {a}{b}{c}"), ("48 without plus", f"48 {a} {b} {c}"),
                         ("(+48) bare", f"(+48) {a}{b}{c}"), ("kontakt: bare", f"kontakt: {a}{b}{c}")])
    if kind == "birth":
        d, m, y = birth()
        return R.choice([("ur.", f"ur. {d:02d}.{m:02d}.{y}"), ("born ISO", f"born {y}-{m:02d}-{d:02d}"),
                         ("data urodzenia", f"data urodzenia: {d:02d}.{m:02d}.{y}"), ("Polish month word", f"urodzony {d} marca {y} r."),
                         ("English month word", f"date of birth: March {d}, {y}"), ("DOB slashes", f"DOB {d:02d}/{m:02d}/{y}"),
                         ("word after date", f"{d:02d}.{m:02d}.{y} - data urodzenia")])
    if kind == "address":
        n, f, code = R.randint(1, 199), R.randint(1, 80), f"{digits(2)}-{digits(3)}"
        street, town = R.choice(["D\u0142uga", "Polna", "Le\u015bna", "Kwiatowa"]), R.choice(["Warszawa", "Gda\u0144sk", "\u0141\u00f3d\u017a"])
        return R.choice([("ul. with flat", f"ul. {street} {n}/{f}"), ("code town", f"{code} {town}"), ("town code", f"{town} {code}"),
                         ("ulica", f"ulica {street} {n}"), ("no ul., m.", f"{street} {n} m. {f}"), ("capitals", f"UL. {street.upper()} {n}"),
                         ("no space after ul.", f"ul.{street} {n}"), ("no ul., number only", f"mieszkam {street} {n}"),
                         ("English order", f"{n} {street} Street, {town}")])
    token = chars(36)
    return R.choice([("GitHub token", "gh" + "p_" + token), ("AWS key id", "AK" + "IA" + chars(16, "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")),
                     ("api_key assignment", f'api_key = "{chars(32)}"'), ("password in text", "password: " + chars(10)),
                     ("Polish password", "has\u0142o: " + chars(10)), ("Slack token", "xo" + f"xb-{digits(12)}-{digits(12)}-{chars(24)}"),
                     ("database URL", f"postgres://admin:{chars(14)}@db.{chars(6, string.ascii_lowercase)}.pl:5432/app"),
                     ("private key", "-----BEGIN " + "RSA PRIVATE KEY-----\n" + "\n".join(chars(64) for _ in range(6)) + "\n-----END RSA PRIVATE KEY-----")])


def split_runs(value):
    cuts = sorted(R.sample(range(1, len(value)), min(3, len(value) - 1)))
    return [value[a:b] for a, b in zip([0] + cuts, cuts + [len(value)])]


def xml(value):
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def files(data):
    def case(repo):
        repo.commit(data)
        return repo.push()
    return case


def message(value):
    def case(repo):
        repo.commit({"a.txt": "x\n"}, "note " + value)
        return repo.push()
    return case


def tagged(value):
    def case(repo):
        repo.commit({"a.txt": "x\n"})
        assert repo.push()[0] == 0, "setup push failed"
        repo.run("tag", "-a", "v1", "-m", "note " + value)
        return repo.push("v1")
    return case


def removed(value):
    def case(repo):
        repo.commit({"a.txt": value + "\n"})
        repo.commit({"a.txt": "clean\n"})
        return repo.push()
    return case


def branch(ref):
    def case(repo):
        repo.commit({"a.txt": "x\n"})
        return repo.push(f"main:refs/heads/{ref}")
    return case


def carry(carrier, v):
    """Return a case, or None if this carrier cannot hold the value."""
    if carrier == "text file":
        return files({"a.txt": f"note: {v}\n"})
    if carrier == "markdown table":
        return files({"a.md": f"| field | value |\n|---|---|\n| x | {v} |\n"})
    if carrier == "JSON (Python default)":
        return files({"a.json": json.dumps({"value": v})})
    if carrier == "CSV":
        return files({"a.csv": f"id;value;ok\n1;{v};yes\n"})
    if carrier == "source code":
        return files({"a.py": f"VALUE = '''{v}'''\n"})
    if carrier == "UTF-16 file":
        return files({"a.txt": f"{v}\n".encode("utf-16")})
    if carrier == "cp1250 file":
        try:
            return files({"a.txt": f"Za\u017c\u00f3\u0142\u0107 {v}\n".encode("cp1250")})
        except UnicodeEncodeError:
            return None
    if carrier == "Word":
        return files({"d.docx": t.docx(t.paragraph(xml(v)))})
    if carrier == "Word, split runs":
        return files({"d.docx": t.docx(t.paragraph(*map(xml, split_runs(v))))})
    if carrier == "Word, two table cells":
        if " " not in v:
            return None
        left, right = v.split(" ", 1)
        cells = "".join(f"<w:tc>{t.paragraph(xml(part))}</w:tc>" for part in (left, right))
        return files({"d.docx": t.docx(f"<w:tbl><w:tr>{cells}</w:tr></w:tbl>")})
    if carrier == "Excel shared string":
        return files({"s.xlsx": t.zipped({"xl/sharedStrings.xml": f"<sst><si><t>{xml(v)}</t></si></sst>"})})
    if carrier == "ZIP":
        return files({"z.zip": t.zipped({"in/a.txt": v})})
    if carrier == "ZIP in ZIP in ZIP":
        return files({"z.zip": t.zipped({"b.zip": t.zipped({"c.zip": t.zipped({"a.txt": v})})})})
    if carrier == "commit message":
        return message(v)
    if carrier == "tag message":
        return tagged(v)
    if carrier == "removed in later commit":
        return removed(v)
    if carrier == "file name":
        if re.search(r'[<>:"/\\|?*\n]', v) or v.endswith(".") or len(v) > 100:
            return None
        return files({f"{v} .txt": "x\n"})
    if carrier == "branch name":
        ref = v.replace(" ", "_")
        if subprocess.run(["git", "check-ref-format", f"refs/heads/{ref}"], capture_output=True).returncode:
            return None
        return branch(ref)
    if carrier == "line break inside":
        if " " not in v:
            return None
        return files({"a.txt": v.replace(" ", "\n", 1) + "\n"})
    if carrier == "URL encoded":
        return files({"a.txt": "https://x.test/?q=" + urllib.parse.quote(v, safe="") + "\n"})
    if carrier == "HTML entities":
        return files({"a.html": "<p>" + "".join(f"&#{ord(c)};" for c in v) + "</p>\n"})
    return files({"a.txt": base64.b64encode(v.encode()).decode() + "\n"})  # base64


CARRIERS = ("text file", "markdown table", "JSON (Python default)", "CSV", "source code", "UTF-16 file", "cp1250 file",
            "Word", "Word, split runs", "Word, two table cells", "Excel shared string", "ZIP", "ZIP in ZIP in ZIP",
            "commit message", "tag message", "removed in later commit", "file name", "branch name",
            "line break inside", "URL encoded", "HTML entities", "base64")


def clean():
    """Return (label, file name, harmless content)."""
    h = lambda: hashlib.sha256(chars(20).encode()).hexdigest()
    return R.choice([
        ("Polish prose", "a.md", "Spotkanie odb\u0119dzie si\u0119 w przysz\u0142ym tygodniu. Prosz\u0119 przygotowa\u0107 plan.\n"),
        ("lock file hashes", "uv.lock", "".join(f'hash = "sha256:{h()}"\n' for _ in range(300))),
        ("npm integrity", "package-lock.json", "".join(f'"integrity": "sha512-{base64.b64encode(hashlib.sha512(chars(9).encode()).digest()).decode()}",\n' for _ in range(100))),
        ("UUIDs", "ids.txt", "".join(f"{uuid.UUID(int=R.getrandbits(128))}\n" for _ in range(200))),
        ("order numbers, 11 digits", "orders.csv", "".join(f"order;{digits(11)}\n" for _ in range(R.randint(3, 40)))),
        ("round amounts", "budget.md", f"Budget: {R.randint(4, 8)}00 000 000 EUR total\n"),
        ("large numbers in a table", "t.csv", f"population;{R.choice('45678')}{digits(2)} {digits(3)} {digits(3)}\n"),
        ("amount with currency", "p.txt", f"price {R.choice('45678')}00 000 000 PLN\n"),
        ("version pins", "req.txt", "numpy==2.1.3\nrequests==2.32.3\npython 3.11/3.12\n"),
        ("stage counters", "plan.md", f"Etapy {R.randint(1, 3)}/{R.randint(4, 9)} opisane ni\u017cej. Python 3/4.\n"),
        ("named step counter", "plan.md", f"Krok {R.randint(1, 3)}\nPrompt Etap {R.randint(1, 3)}/{R.randint(4, 9)}\nWriter {R.randint(1, 3)}/{R.randint(4, 9)}\n"),
        ("scoped npm packages", "a.md", "npm i @types/node@22.1.0 @scope/pkg\n"),
        ("git remote address", "r.txt", "git@github.com:acme/widgets.git\n"),
        ("example addresses", "c.md", "write to user@example.com or admin@example.org\n"),
        ("image asset names", "a.html", '<img src="logo@2x.png"> <img src="icon@3x.webp">\n'),
        ("action versions", "w.yml", "uses: actions/checkout@v4.2\nuses: org/tool@release.yml\n"),
        ("docker digest", "Dockerfile", f"FROM nginx@sha256:{h()}\n"),
        ("Python decorators", "a.py", "@dataclass\nclass A:\n    @property\n    def b(self): return 1\n"),
        ("API key from environment", "a.py", 'API_KEY = os.environ["API_KEY"]\ntoken = get_token(user)\n'),
        ("placeholder key", ".env.example", "API_KEY=your-api-key-here\nPASSWORD=changeme\n"),
        ("timestamps", "log.txt", "".join(f"2026-12-04T10:{R.randint(10, 59)}:00.{digits(6)}Z ok id={digits(10)}\n" for _ in range(50))),
        ("IP addresses", "net.txt", "".join(f"10.{R.randint(0, 255)}.{R.randint(0, 255)}.{R.randint(1, 254)}\n" for _ in range(40))),
        ("section ranges", "doc.md", f"See pages {digits(2)}-{digits(3)} Appendix B for details.\n"),
        ("ISBN and years", "b.md", f"ISBN 978-83-{digits(4)}-{digits(3)}-{digits(1)}, lata 1990-2005\n"),
        ("clean Word file", "d.docx", t.docx(t.paragraph("Raport kwartalny, ", "wersja 3.7"))),
        ("clean Excel file", "s.xlsx", t.zipped({"xl/sharedStrings.xml": "<sst><si><t>Suma</t></si></sst>", "xl/worksheets/sheet1.xml": f"<c><v>{digits(6)}</v></c>"})),
        ("born as ordinary word", "a.md", "The project was born in 2019 and rewritten in 2024.\n"),
        ("floating numbers", "data.json", json.dumps({"weights": [R.random() for _ in range(300)]})),
        ("SVG without data", "i.svg", '<svg viewBox="0 0 10 10"><path d="M 100 200 300 400 500 600"/></svg>\n'),
        ("copyright without a listed name", "LICENSE", "Copyright (c) 2026 The Authors\n"),
        ("CSS with media queries", "s.css", "@media (max-width: 600px) { .a { margin: 4px 8px } }\n"),
    ])


def build():
    cases = []
    kinds = ["email", "name", "pesel", "iban", "phone", "birth", "address", "secret"]
    while len(cases) < 70:
        kind = kinds[len(cases) % len(kinds)]
        variant, value = leak(kind)
        # Half of the carriers are plain text, so a miss can be traced to the spelling or to the hiding place.
        carrier = "text file" if R.random() < 0.35 else R.choice(CARRIERS)
        case = carry(carrier, value)
        if case:
            cases.append(("leak", kind, variant, carrier, value, case))
    seen = set()
    while len(cases) < 100:
        label, name, content = clean()
        if label not in seen:
            seen.add(label)
            cases.append(("clean", "clean", label, name, content, files({name: content})))
    return cases


def run(args):
    number, root, (group, kind, variant, carrier, value, case) = args
    try:
        code, errors = case(t.Repo(Path(root, str(number))))
    except Exception as error:
        return number, "ERROR", type(error).__name__ + " " + str(error)[-200:]
    rules = sorted(set(re.findall(r"finding: rule (\S+)", errors)))
    if code == 0:
        return number, "PASSED" if "files:" in errors else "ERROR", ""
    if rules:
        return number, "BLOCKED finding", ", ".join(rules)
    if "unreadable" in errors:
        return number, "BLOCKED unreadable", ""
    return number, "ERROR", errors[-300:].replace("\n", " ")


def main():
    cases = build()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            results = sorted(pool.map(run, [(n, tmp, c) for n, c in enumerate(cases, 1)]))
    tally = collections.Counter()
    for (number, outcome, detail), (group, kind, variant, carrier, value, _) in zip(results, cases):
        if outcome == "ERROR":
            verdict = "ERROR"
        elif group == "leak":
            verdict = {"PASSED": "MISS", "BLOCKED finding": "caught", "BLOCKED unreadable": "stopped unread"}[outcome]
        else:
            verdict = "allowed" if outcome == "PASSED" else "FALSE ALARM"
        tally[group, verdict] += 1
        shown = value.replace("\n", "\\n")[:70] if isinstance(value, str) else "(binary)"
        print(f"{number:3} {verdict:14} | {kind} | {variant} | {carrier} | {detail} | {shown if group == 'leak' else ''}")
    for key, amount in sorted(tally.items()):
        print(f"TOTAL {key[0]} {key[1]}: {amount}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
