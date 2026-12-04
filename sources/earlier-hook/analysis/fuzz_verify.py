"""Check every failure of fuzz.py: does it repeat, is the made-up value valid, and what causes it?

For a miss: push the same case again, then push the same value as plain text. Both pass = the spelling is
missed; only the first passes = the hiding place is the cause. For a false alarm: push each line alone.
Then a few controls that isolate a suspected cause. All values are made up.
"""

import concurrent.futures
import random
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
SEED = 20261204
sys.argv = [sys.argv[0], str(SEED)]
import fuzz as f  # noqa: E402

t = f.t


def passes(root, name, case):
    code, errors = case(t.Repo(Path(root, name)))
    if code == 0:
        assert "files:" in errors, "hook printed nothing"
        return True, ""
    return False, ", ".join(sorted(set(f.re.findall(r"finding: rule (\S+)", errors)))) or errors[-200:]


def valid(kind, variant, value):
    only = "".join(c for c in value if c.isdigit())
    if kind == "pesel":
        return len(only) == 11 and sum(w * int(d) for w, d in zip((1, 3, 7, 9, 1, 3, 7, 9, 1, 3, 1), only)) % 10 == 0
    if kind == "iban":
        return len(only) == 26 and int(only[2:] + "2521" + only[:2]) % 97 == 1
    return None


def main():
    cases = f.build()
    first = Path(__file__).parent.parent / "evidence" / "fuzz.txt"
    failed = {int(line.split()[0]): line.split("|")[0].split(None, 1)[1].strip()
              for line in first.read_text(encoding="utf-8").splitlines()
              if " MISS " in line or " FALSE ALARM " in line}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        def check(number):
            group, kind, variant, carrier, value, case = cases[number - 1]
            again, _ = passes(tmp, f"{number}-again", case)
            if group == "leak":
                plain, rules = passes(tmp, f"{number}-plain", f.files({"a.txt": value + "\n"}))
                cause = "spelling (passes as plain text too)" if plain else f"hiding place (plain text blocked: {rules})"
                return (f"{number:3} miss  repeats={again} valid={valid(kind, variant, value)} | {kind} | {variant} | "
                        f"{carrier} | {cause}")
            # the clean content is held by the closure of files()
            data = case.__closure__[0].cell_contents
            (name, content), = data.items()
            found = []
            for i, line in enumerate(content.splitlines()[:12]):
                ok, rules = passes(tmp, f"{number}-{i}", f.files({name: line + "\n"}))
                if not ok:
                    found.append(f"{line!r} -> {rules}")
            return f"{number:3} alarm repeats={not again} | {variant} | " + "; ".join(found)

        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            for line in pool.map(check, sorted(failed)):
                print(line)

        r = random.Random(7)
        word = lambda n: "".join(r.sample(f.string.ascii_letters + f.string.digits, n))
        controls = [
            ("password, 10 different characters", "password: " + word(10)),
            ("password, 11 different characters", "password: " + word(11)),
            ("password, 20 different characters", "password: " + word(20)),
            ("database URL, IP host", f"postgres://admin:{word(14)}@10.1.2.3:5432/app"),
            ("database URL, one-word host", f"postgres://admin:{word(14)}@db:5432/app"),
            ("workflow reference in its usual form", "uses: org/tool/.github/workflows/release.yml@main"),
            ("phone, tel. bare", "tel. 601234567"),
            ("name, initial only", "J. Testowy"),
        ]
        print("--- controls")
        for n, (label, text) in enumerate(controls):
            ok, rules = passes(tmp, f"c{n}", f.files({"a.txt": text + "\n"}))
            print(f"{label}: {'passes' if ok else 'blocked by ' + rules}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
