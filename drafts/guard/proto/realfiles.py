"""False alarms on real text: the prototype with the MADE-UP profile on temporary clones of the owner's repositories.

The made-up profile values do not occur in the owner's files, so every own-* finding is a false alarm. Findings by
type (e-mail, password, PESEL, IBAN) may be real or false; only their counts are shown. Originals are only cloned;
no value and no file name is printed.
"""

import collections
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import evaluate  # noqa: E402
import guard  # noqa: E402

SOURCE = Path("C:/projects/ai-in-practice")


def main():
    totals = collections.Counter()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(Path(tmp, "empty.cfg")))
        Path(tmp, "empty.cfg").write_text("")
        for number, repo in enumerate(sorted(p for p in SOURCE.iterdir() if (p / ".git").exists())):
            clone = Path(tmp, str(number))
            done = subprocess.run(["git", "-c", "core.longpaths=true", "clone", "-q", "--no-hardlinks", str(repo),
                                   str(clone)], env=env, capture_output=True)
            if done.returncode:
                print(f"repository {number}: clone failed")
                continue
            names = subprocess.run(["git", "ls-files", "-z"], cwd=clone, capture_output=True).stdout.split(b"\0")
            started, files, kinds, skipped = time.monotonic(), 0, collections.Counter(), 0
            for name in filter(None, names):
                path = clone / name.decode("utf-8", "surrogateescape")
                try:
                    data = path.read_bytes()
                    text = data.decode("utf-8-sig")
                except (OSError, UnicodeDecodeError):
                    skipped += 1
                    continue
                if len(data) > 3_000_000:
                    skipped += 1
                    continue
                files += 1
                for kind in guard.check(text, evaluate.PROFILE):
                    kinds[kind] += 1
            totals.update(kinds)
            own = sum(v for k, v in kinds.items() if k.startswith("own-"))
            print(f"{repo.name}: {files} text files, {skipped} not text, {time.monotonic() - started:.0f} s, "
                  f"FALSE ALARMS (own-*) in {own} files; by type: {dict(sorted((k, v) for k, v in kinds.items() if not k.startswith('own-')))}")
    print("TOTAL files with each kind:", dict(sorted(totals.items())))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
