"""Prove the cause of each miss with a twin: the missed value with only the suspected feature changed.

The cause holds when the missed text passes and its twin is blocked. Also tests whether encoded text reaches
every detector, and counts what the earlier 103 tests contained. The approved scanner is not changed.
All values are made up.
"""

import base64
import concurrent.futures
import random
import re
import sys
import tempfile
import urllib.parse
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
sys.argv = [sys.argv[0], "20261204"]
import fuzz as f  # noqa: E402

t = f.t


def month_to_numbers(s):
    s = re.sub(r"(\d+) marca (\d{4}) r\.", lambda m: f"{int(m[1]):02d}.03.{m[2]}", s)
    return re.sub(r"March (\d+), (\d{4})", lambda m: f"{int(m[1]):02d}.03.{m[2]}", s)


def twin(number, kind, variant, carrier, v):
    """Return (what was changed, missed text, twin text)."""
    digits = re.sub(r"\D", "", v)
    if carrier == "URL encoded":
        return "not URL-encoded", urllib.parse.quote(v, safe=""), v
    if carrier == "base64":
        return "not base64", base64.b64encode(v.encode()).decode(), v
    if carrier == "line break inside":
        text = v.replace(" ", "\n", 1)
        if kind == "name":
            return "line break kept, Polish letter restored", text, text.replace("Wisniak", "Wiśniak")
        return "space instead of line break", text, v
    if kind == "pesel":
        return "one space after the birth date only", v, digits[:6] + " " + digits[6:]
    if variant == "without PL":
        return "PL added", v, "PL" + v
    if variant == "dashes" and kind == "iban":
        return "spaces instead of dashes", v, v.replace("-", " ")
    if variant == "lower pl":
        return "PL in capitals", v, v.upper()
    if variant == "word after date":
        return "label before the date", v, "data urodzenia: " + v.split(" - ")[0]
    if variant.endswith("month word"):
        return "month in digits", v, month_to_numbers(v)
    if variant == "without Polish letters":
        return "Polish letter restored", v, v.replace("Wisniak", "Wiśniak")
    if variant == "middle name":
        return "middle name removed", v, v.replace("Maria ", "")
    if kind == "phone":
        return "label 'tel.' instead", v, "tel. " + digits[-9:]
    if variant == "at ... dot, no brackets":
        return "(dot) in brackets", v, v.replace(" dot ", " (dot) ")
    if variant == "Polish password":
        return "label 'password' instead", v, "password: " + v.split(": ")[1]
    if variant == "password in text":
        return "same label, 20 characters", v, v + "Qz7Wm2Kp9X"
    raise AssertionError(f"no twin for {number}")


def blocked(root, name, text):
    code, errors = f.files({"a.txt": text + "\n"})(t.Repo(Path(root, name)))
    if code == 0:
        assert "files:" in errors, "hook printed nothing"
    else:
        assert "finding: rule" in errors, errors[-300:]
    return code != 0


def main():
    cases = f.build()
    log = (Path(__file__).parent.parent / "evidence" / "fuzz.txt").read_text(encoding="utf-8")
    missed = [int(line.split()[0]) for line in log.splitlines() if " MISS " in line]
    r = random.Random(11)
    chars = f.string.ascii_letters + f.string.digits
    word = lambda n: "".join(r.sample(chars, n))
    pesel, iban, email = f.pesel(), f.iban(), "anna.qwzrty@bvnmkl.pl"
    encoded = [("e-mail", email), ("PESEL", pesel), ("bank account", iban), ("phone", "tel. 601234567"),
               ("birth date", "ur. 03.07.1989"), ("private name", "Jan Testowy")]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        def prove(number):
            _, kind, variant, carrier, value, _ = cases[number - 1]
            what, before, after = twin(number, kind, variant, carrier, value)
            a, b = blocked(tmp, f"{number}a", before), blocked(tmp, f"{number}b", after)
            verdict = "PROVEN" if not a and b else "NOT PROVEN"
            return f"{number:3} {kind:8} {verdict:10} | {what} | missed blocked={a}, twin blocked={b}"

        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            for line in pool.map(prove, missed):
                print(line)
        print("--- encoded text: which detectors see it (plain / base64 / URL-encoded)")
        for n, (label, value) in enumerate(encoded):
            forms = (value, base64.b64encode(value.encode()).decode(), urllib.parse.quote(value, safe=""))
            results = ["blocked" if blocked(tmp, f"e{n}-{i}", text) else "PASSES" for i, text in enumerate(forms)]
            print(f"{label:13} {' / '.join(results)}")
        print("--- passwords")
        for n, (label, text) in enumerate([("password:, 11 distinct", "password: " + word(11)),
                                           ("password:, 12 distinct", "password: " + word(12)),
                                           ("password:, 16 distinct", "password: " + word(16)),
                                           ("hasło:, 20 distinct", "hasło: " + word(20))]):
            print(f"{label}: {'blocked' if blocked(tmp, f'p{n}', text) else 'PASSES'}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
