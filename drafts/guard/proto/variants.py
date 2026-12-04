"""Thousands of systematic variants of the made-up profile, built from the requirement's transformations.

Must FAIL: each profile value, in each spelling, under each hiding, alone and combined with a second hiding.
Must pass: near misses (one digit changed, a date one day away, the first name alone, other surnames).
Prints counts and the first misses and false alarms. All values are made up.
"""

import base64
import html
import itertools
import json
import quopri
import random
import sys
import urllib.parse
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import evaluate  # noqa: E402
import guard  # noqa: E402

R = random.Random(5)

SPELLINGS = {
    "name": ["Jan Wiśniak", "Jan Wisniak", "JAN WIŚNIAK", "Wiśniak Jan", "Wiśniak, Jan", "Janem Wiśniakiem",
             "Jan Paweł Wiśniak", "J. Wiśniak", "jan_wisniak", "JanWisniak", "Wiśniak"],
    "login": ["jwisniak", "JWisniak"],
    "pesel": ["89070312343", "890703 12343", "890703-12343", "890 703 123 43", "8907 0312 343"],
    "birth": ["03.07.1989", "3.7.1989", "1989-07-03", "03/07/1989", "3 lipca 1989 r.", "July 3, 1989"],
    "phone": ["601 234 567", "601234567", "601-234-567", "+48 601 234 567", "0048601234567", "(+48) 601234567"],
    "email": ["jan.wisniak@poczta-testowa.pl", "JAN.WISNIAK@POCZTA-TESTOWA.PL", "jan.wisniak [at] poczta-testowa.pl",
              "jan.wisniak (at) poczta-testowa (dot) pl", "jan.wisniak at poczta-testowa dot pl"],
    "address": ["ul. Polna 12/4", "Polna 12 m. 4", "UL. POLNA 12", "80-123 Gdańsk", "Gdańsk 80-123", "80123 Gdansk"],
    "account": ["PL61 1090 1014 0000 0712 1981 2874", "PL61109010140000071219812874", "61 1090 1014 0000 0712 1981 2874",
                "pl61109010140000071219812874", "PL61-1090-1014-0000-0712-1981-2874"],
}


def rtf(text):
    out = ""
    for ch in text:
        if ord(ch) < 128:
            out += ch
        else:
            try:
                out += "\\'%02x" % ch.encode("cp1250")[0]
            except UnicodeEncodeError:
                out += "\\u%d?" % ord(ch)
    return "{\\rtf1\\ansi\\ansicpg1250 " + out + "\\par}"


HIDINGS = {
    "plain": lambda v: v,
    "sentence PL": lambda v: f"W razie pytań: {v}. Dziękuję.",
    "sentence EN": lambda v: f"For questions contact {v} today.",
    "JSON": lambda v: json.dumps({"value": v}),
    "JSON ascii": lambda v: json.dumps({"value": v}, ensure_ascii=True),
    "CSV": lambda v: f"id;value;ok\n7;{v};tak\n",
    "Markdown table": lambda v: f"| pole | wartość |\n|---|---|\n| x | {v} |\n",
    "YAML": lambda v: f"contact:\n  value: \"{v}\"\n",
    "HTML entities": lambda v: "<p>" + "".join(f"&#{ord(c)};" for c in v) + "</p>",
    "HTML hex entities": lambda v: "".join(f"&#x{ord(c):x};" for c in v),
    "URL encoded": lambda v: "https://x.test/?q=" + urllib.parse.quote(v, safe=""),
    "base64": lambda v: base64.b64encode(v.encode()).decode(),
    "quoted-printable": lambda v: "Content-Transfer-Encoding: quoted-printable\n\n" + quopri.encodestring(v.encode()).decode(),
    "RTF": rtf,
    "line break": lambda v: v.replace(" ", "\n", 1),
    "tab": lambda v: v.replace(" ", "\t"),
    "non-breaking spaces": lambda v: v.replace(" ", " "),
    "zero-width": lambda v: v[:2] + "​" + v[2:],
    "tags": lambda v: f"<b>{v[:3]}</b>{v[3:]}",
    "split literal": lambda v: f'X = ("{v[:len(v) // 2]}" "{v[len(v) // 2:]}")',
    "SQL": lambda v: f"INSERT INTO people VALUES (1, '{v}');",
}


def leaks():
    cases = []
    for kind, spellings in SPELLINGS.items():
        for value, (name, hide) in itertools.product(spellings, HIDINGS.items()):
            cases.append((kind, f"{name}", hide(value)))
        # Second hiding on top of the first, sampled.
        for value in spellings:
            for a, b in R.sample(list(itertools.permutations(HIDINGS, 2)), 12):
                cases.append((kind, f"{a} + {b}", HIDINGS[b](HIDINGS[a](value))))
    return cases


def near_misses():
    def one_digit(text):
        positions = [i for i, c in enumerate(text) if c.isdigit()]
        i = R.choice(positions)
        return text[:i] + str((int(text[i]) + R.randint(1, 9)) % 10) + text[i + 1:]
    cases = []
    for _ in range(40):
        # The two check digits of the account are left alone: the other 24 digits still identify the account.
        cases += [("pesel one digit", one_digit("89070312343")), ("phone one digit", one_digit("601 234 567")),
                  ("account one digit", "PL61 " + one_digit("1090 1014 0000 0712 1981 2874"))]
    cases += [("date one day away", d) for d in ("04.07.1989", "02.07.1989", "1989-07-04", "3 sierpnia 1989", "03.07.1998")]
    cases += [("first name", t) for t in ("Jan", "Paweł", "Jan Kowalski", "Jan Paweł II", "Anna Wiśniewska")]
    cases += [("other surname", t) for t in ("Tomasz Wiśniakowski", "Wiśniewski", "Wiśniakiewicz Adam")]
    cases += [("other street", t) for t in ("ul. Polna 13/4", "ul. Leśna 12/4", "80-124 Gdańsk", "80-123 Gdynia")]
    return [(kind, "near miss", text) for kind, text in cases]


def main():
    profile = evaluate.PROFILE
    for title, cases, expect in (("variants that must FAIL", leaks(), True), ("near misses that must pass", near_misses(), False)):
        wrong = [(k, h, t) for k, h, t in cases if bool(guard.check(t, profile)) != expect]
        print(f"== {title}: {len(cases)} cases, {len(cases) - len(wrong)} right, {len(wrong)} wrong")
        by = {}
        for kind, hide, text in wrong:
            by.setdefault((kind, hide.split(" + ")[-1] if expect else hide), []).append(text)
        for (kind, hide), texts in sorted(by.items(), key=lambda x: -len(x[1])):
            print(f"   {len(texts):4} x {kind} | {hide} | e.g. {texts[0][:90]!r}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
