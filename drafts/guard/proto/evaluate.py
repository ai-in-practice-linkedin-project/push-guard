"""Run the prototype and Gitleaks' default rules on test sets; print every miss and false alarm.

Sets: the examples of requirements.md (written before the code) and cases-breaker.jsonl (written by a tester who
saw only requirements.md). All data is made up. Usage: evaluate.py [set ...]
"""

import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import guard  # noqa: E402

NOT_REQUIRED = json.loads((ROOT / "not-required.json").read_text(encoding="utf-8"))["cases"]

PROFILE = guard.Profile({
    "surname": "Wiśniak", "first": ["Jan", "Paweł"], "logins": ["jwisniak"], "email": "jan.wisniak@poczta-testowa.pl",
    "street": "Polna", "building": "12", "postal": "80-123", "town": "Gdańsk", "phone": "601 234 567",
    "account": "PL61 1090 1014 0000 0712 1981 2874", "birth": (1989, 7, 3), "pesel": "89070312343"})


def requirement_examples():
    cases, section = [], None
    for line in (ROOT / "requirements.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3]
        row = re.match(r"\| ([ABC]\d) \|", line)
        if not row or section not in "ABC":
            continue
        for text in re.findall(r"`([^`]+)`", "|".join(line.split("|")[2:])):
            if text in ("Jan", "mailto:", "PL", "pl", "\\u") and section == "A" or text in ("\\u",):
                continue
            cases.append({"id": f"r{len(cases) + 1:03d}", "text": text, "req": row[1],
                          "expect": "ok" if section == "C" else "FAIL"})
    return cases


def breaker_cases(file="cases-breaker.jsonl"):
    path = ROOT / file
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def gitleaks(cases):
    with tempfile.TemporaryDirectory() as tmp:
        for case in cases:
            Path(tmp, case["id"] + ".txt").write_text(case["text"], encoding="utf-8")
        config, report = Path(tmp).parent / "pg-default.toml", Path(tmp).parent / "pg-report.json"
        config.write_text("[extend]\nuseDefault = true\n")
        subprocess.run(["gitleaks", "dir", tmp, "-c", str(config), "--no-banner", "--exit-code", "0", "-l", "error",
                        "--report-format", "json", "--report-path", str(report)], check=True)
        found = {}
        for item in json.loads(report.read_text(encoding="utf-8") or "[]"):
            found.setdefault(Path(item["File"]).stem, set()).add("gitleaks:" + item["RuleID"])
        config.unlink()
        report.unlink()
    return found


def run(name, cases):
    started = time.monotonic()
    leaks = gitleaks(cases)
    tally = {"FAIL": [0, 0], "ok": [0, 0]}
    wrong, known = [], 0
    for case in cases:
        kinds = guard.check(case["text"], PROFILE) | leaks.get(case["id"], set())
        got = "FAIL" if kinds else "ok"
        tally[case["expect"]][got == case["expect"]] += 1
        if got != case["expect"]:
            wrong.append((case, kinds))
            known += case["id"] in NOT_REQUIRED.get(name, {}) and case["expect"] == "FAIL"
    print(f"== {name}: {len(cases)} cases, {time.monotonic() - started:.1f} s")
    print(f"   must FAIL: {tally['FAIL'][1]} caught, {tally['FAIL'][0]} MISSED "
          f"({known} not required, {tally['FAIL'][0] - known} required)")
    print(f"   must pass: {tally['ok'][1]} passed, {tally['ok'][0]} FALSE ALARMS")
    for case, kinds in wrong:
        label = "ALARM" if case["expect"] == "ok" else (
            "KNOWN" if case["id"] in NOT_REQUIRED.get(name, {}) else "MISS ")
        text = case["text"].replace("\n", "\\n")[:110]
        print(f"   {label} {case['id']} {case.get('req', '')} {sorted(kinds) or ''} | {text}"
              + (f" | why: {case['why']}" if case.get("why") else ""))
    return tally["FAIL"][0] - known


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sets = {"requirements": requirement_examples, "breaker": breaker_cases,
            "breaker2": lambda: breaker_cases("cases-breaker2.jsonl"),
            "breaker3": lambda: breaker_cases("cases-breaker3.jsonl")}
    required = sum(run(name, sets[name]()) for name in sys.argv[1:] or sets)
    print(f"== required misses (A and B must FAIL cases, without the not-required list): {required}")
