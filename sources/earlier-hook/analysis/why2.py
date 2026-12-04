"""Close the gaps of why.py: the two Polish-password misses, and the false alarms, which had no twin.

Password cases: label and length changed alone and together. False alarms: the blocked text beside a twin
with one feature of its shape changed. The approved scanner is not changed. All values are made up.
"""

import concurrent.futures
import random
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
sys.argv = [sys.argv[0], "20261204"]
import fuzz as f  # noqa: E402
import why  # noqa: E402


def main():
    cases = f.build()
    r = random.Random(23)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        state = lambda name, text: "blocked" if why.blocked(tmp, name, text) else "passes"
        print("--- Polish password misses: as missed / English label / 20 characters / both")
        for number in (8, 48):
            value = cases[number - 1][4]
            label, secret = value.split(": ")
            longer = secret + "".join(r.sample([c for c in f.string.ascii_letters + f.string.digits if c not in secret], 10))
            forms = (value, f"password: {secret}", f"{label}: {longer}", f"password: {longer}")
            print(number, " / ".join(state(f"s{number}-{i}", text) for i, text in enumerate(forms)))
        print("--- false alarms: blocked text -> twin with one feature of the shape changed")
        pairs = [("step counter", "Writer 2/4", "writer 2/4", "no capital letter"),
                 ("population", "population;808 647 194", "population;308 647 194", "first digit 3"),
                 ("SVG numbers", 'd="M 100 200 300 400 500 600"', 'd="M 100,200,300,400,500,600"', "commas"),
                 ("image name", '<img src="logo@2x.png">', '<img src="logo-2x.png">', "no @"),
                 ("page range", "See pages 51-413 Appendix B", "See pages 51-413 appendix B", "no capital letter"),
                 ("release.yml", "uses: org/tool@release.yml", "uses: org/tool@v4.2", "no letters after the dot")]
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            def run(item):
                n, (label, before, after, what) = item
                return f"{label:13} {state(f'a{n}', before)} -> {state(f'b{n}', after)} | {what}"
            for line in pool.map(run, enumerate(pairs)):
                print(line)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
