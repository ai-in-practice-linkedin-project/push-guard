"""Variants of the made-up profile written with code escapes, LaTeX commands and a right-to-left override.

The encoders follow the published syntax of Python, JavaScript, CSS, LaTeX and Unicode UAX #9. Must FAIL: every
profile spelling under every encoder, alone and inside base64 or a JSON string. Must pass: harmless text that uses
the same notations. Prints counts and the first misses and false alarms. All values are made up.
"""

import base64
import json
import sys
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import evaluate  # noqa: E402
import guard  # noqa: E402
import variants  # noqa: E402

B = chr(92)  # one backslash
RLO, PDF = chr(0x202E), chr(0x202C)
TEX = {"ś": "'{s}", "Ś": "'{S}", "ń": "'{n}", "ó": "'{o}", "ź": "'{z}", "ć": "'{c}", "ż": ".{z}", "ą": "k{a}",
       "ę": "k{e}", "ł": "l{}", "Ł": "L{}"}
TEX_SHORT = {"ś": "'s", "Ś": "'S", "ń": "'n", "ó": "'o", "ł": "l{}", "Ł": "L{}"}


def non_ascii(write):
    """Escape only the characters outside ASCII; values without any are left out."""
    def encode(value):
        return "".join(c if ord(c) < 128 else write(c) for c in value) if not value.isascii() else None
    return encode


def every(write):
    return lambda value: "".join(write(c) for c in value)


def tex(table):
    return lambda value: "".join(B + table[c] if c in table else c for c in value) if set(value) & set(table) else None


def bytes_as(encoding, form):
    return lambda c: "".join(B + form % b for b in c.encode(encoding))


ENCODERS = {
    "JS code point": non_ascii(lambda c: B + "u{%X}" % ord(c)),
    "JS code point, all": every(lambda c: B + "u{%X}" % ord(c)),
    "Python U, all": every(lambda c: B + "U%08X" % ord(c)),
    "Python N": non_ascii(lambda c: B + "N{%s}" % unicodedata.name(c)),
    "u escape, all": every(lambda c: B + "u%04x" % ord(c)),
    "UTF-8 bytes": non_ascii(bytes_as("utf-8", "x%02x")),
    "UTF-8 bytes, all": every(bytes_as("utf-8", "x%02x")),
    "Windows-1250 bytes": non_ascii(bytes_as("cp1250", "x%02x")),
    "octal bytes": non_ascii(bytes_as("utf-8", "%03o")),
    "octal bytes, all": every(bytes_as("utf-8", "%03o")),
    "CSS with space": non_ascii(lambda c: B + "%X " % ord(c)),
    "CSS six digits": non_ascii(lambda c: B + "%06X" % ord(c)),
    "CSS, all": every(lambda c: B + "%x " % ord(c)),
    "LaTeX braces": tex(TEX),
    "LaTeX short": tex(TEX_SHORT),
    "LaTeX grouped": lambda v: "".join("{" + B + TEX[c] + "}" if c in TEX else c for c in v) if set(v) & set(TEX) else None,
    "override closed": lambda v: RLO + v[::-1] + PDF,
    "override to line end": lambda v: "Name: " + RLO + v[::-1] + "\nnext line",
}

OUTER = {
    "plain": lambda v: v,
    "in source": lambda v: f"export const value = '{v}';",
    "JSON string": lambda v: json.dumps({"value": v}),
    "base64": lambda v: base64.b64encode(v.encode()).decode(),
}


def leaks():
    cases = []
    for kind, spellings in variants.SPELLINGS.items():
        for value in spellings:
            for name, encode in ENCODERS.items():
                encoded = encode(value)
                if encoded is None:
                    continue
                for outer, wrap in OUTER.items():
                    cases.append((kind, f"{name} | {outer}", wrap(encoded)))
    # A value whose escaped part and plain part stand on different lines.
    town = "Gda" + B + "u{144}sk"
    for gap in ("\n", "\n\n", "\nPomorskie\n"):
        cases.append(("address", f"escaped town below the postal code {gap!r}", "80-123" + gap + town))
        cases.append(("address", f"escaped town above the postal code {gap!r}", town + gap + "80-123"))
    return cases


def near_misses():
    texts = [
        'PATTERN = r"' + B + 'd{11}"', 'r"' + B + 'b' + B + 'w+' + B + 's' + B + 'd{3}-' + B + 'd{3}' + B + 'b"',
        "C:" + B + "Users" + B + "public" + B + "new" + B + "tools" + B + "2026" + B + "report.txt",
        "print('" + B + "x1b[31mFAIL" + B + "x1b[0m')", 'content: "' + B + 'f101"; quotes: "' + B + '201C";',
        "$" + B + "frac{a}{b} + " + B + "vec{v} + " + B + "hat{x}$", B + "L{}" + B + "'od" + B + "'z, ul. Leśna 3",
        "Tomasz Wi" + B + "'{s}niewski", "Pawe" + B + "l{} Wi" + B + "'{s}niakowski", "Wi" + B + "u{15B}niewski",
        "b'Wi" + B + "xc5" + B + "x9bniewski'", 'content: "Wi' + B + '015B niewska"',
        "emoji " + B + "ud83d" + B + "ude00 a=3D b", "half " + B + "ud83d alone =3D", B + "U00110000 " + B + "N{NO SUCH NAME}",
        B + "u{FFFFFFFFFFFF} " + B + "400 " + B + "777", RLO + "ikslawoK naJ" + PDF, RLO + "שלום" + PDF,
        "PESEL " + "".join(B + "x%02x" % ord(c) for c in "89070312342"),
        "tel " + "".join(B + "u{%X}" % ord(c) for c in "601 234 568"),
    ]
    return [("near miss", str(n), text) for n, text in enumerate(texts)]


def main():
    for title, cases, expect in (("escape variants that must FAIL", leaks(), True),
                                 ("escape near misses that must pass", near_misses(), False)):
        wrong = []
        for kind, how, text in cases:
            try:
                right = bool(guard.check(text, evaluate.PROFILE)) == expect
            except Exception as error:  # noqa: BLE001
                right, how = False, f"{how} | CRASH {type(error).__name__}"
            if not right:
                wrong.append((kind, how, text))
        print(f"== {title}: {len(cases)} cases, {len(cases) - len(wrong)} right, {len(wrong)} wrong")
        by = {}
        for kind, how, text in wrong:
            by.setdefault((kind, how), []).append(text)
        for (kind, how), texts in sorted(by.items(), key=lambda x: -len(x[1]))[:40]:
            found = sorted(guard.check(texts[0], evaluate.PROFILE)) if not expect and "CRASH" not in how else ""
            print(f"   {len(texts):4} x {kind} | {how} | {found} e.g. {texts[0][:90]!r}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
