"""Two versions of the guard side by side on temporary clones of the repositories under C:/projects/ai-in-practice,
with the made-up profile. The made-up values do not occur in those files, so every own-* finding is a false alarm.
This project's own repository is left out: it holds the made-up test data on purpose.

Usage: compare_versions.py <older guard.py>. Prints counts and timings only, never file names or values.
"""

import collections
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import evaluate  # noqa: E402
import guard  # noqa: E402

SOURCE = Path("C:/projects/ai-in-practice")
DATA = {"surname": "Wiśniak", "first": ["Jan", "Paweł"], "logins": ["jwisniak"], "email": "jan.wisniak@poczta-testowa.pl",
        "street": "Polna", "building": "12", "postal": "80-123", "town": "Gdańsk", "phone": "601 234 567",
        "account": "PL61 1090 1014 0000 0712 1981 2874", "birth": (1989, 7, 3), "pesel": "89070312343"}


def load(path):
    spec = importlib.util.spec_from_file_location("guard_older", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(older):
    versions = {"older": (older, older.Profile(DATA)), "current": (guard, evaluate.PROFILE)}
    files = skipped = repos = 0
    found_files = {label: collections.Counter() for label in versions}
    added, removed, seconds, slowest = (collections.Counter() for _ in range(4))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(Path(tmp, "empty.cfg")))
        Path(tmp, "empty.cfg").write_text("")
        own_repository = HERE.parents[2]
        sources = sorted(p for p in SOURCE.iterdir() if (p / ".git").exists() and p.resolve() != own_repository)
        for number, repo in enumerate(sources):
            clone = Path(tmp, str(number))
            if subprocess.run(["git", "-c", "core.longpaths=true", "clone", "-q", "--no-hardlinks", str(repo),
                               str(clone)], env=env, capture_output=True).returncode:
                print(f"repository {number}: clone failed")
                continue
            repos += 1
            listed = subprocess.run(["git", "ls-files", "-z"], cwd=clone, capture_output=True).stdout.split(b"\0")
            for name in filter(None, listed):
                try:
                    data = (clone / name.decode("utf-8", "surrogateescape")).read_bytes()
                    text = data.decode("utf-8-sig")
                except (OSError, UnicodeDecodeError):
                    skipped += 1
                    continue
                if len(data) > 3_000_000:
                    skipped += 1
                    continue
                files += 1
                found = {}
                for label, (module, profile) in versions.items():
                    started = time.monotonic()
                    found[label] = module.check(text, profile)
                    took = time.monotonic() - started
                    seconds[label] += took
                    slowest[label] = max(slowest[label], took)
                    found_files[label].update(found[label])
                added.update(found["current"] - found["older"])
                removed.update(found["older"] - found["current"])
    print(f"repositories: {repos}, text files: {files}, skipped (not text or very large): {skipped}")
    for label in versions:
        own = {k: v for k, v in found_files[label].items() if k.startswith("own-")}
        other = {k: v for k, v in found_files[label].items() if not k.startswith("own-")}
        print(f"{label}: files with owner-data findings (false alarms) {own or 0}; by type {other}; "
              f"time {seconds[label]:.0f} s, slowest file {slowest[label]:.1f} s")
    print(f"findings only in current: {dict(added) or 0}; only in older: {dict(removed) or 0}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main(load(sys.argv[1]))
