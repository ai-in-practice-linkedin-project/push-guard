"""Which files raise the 'password' finding in clones of the owner's repositories? Prints file name, the label
and the shape of the value (length and kinds of characters), never the value itself."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import guard  # noqa: E402


def shape(value):
    return f"{len(value)} chars, " + "".join(k for k, f in (("letters ", str.isalpha), ("digits ", str.isdigit)) if any(f(c) for c in value)) \
        + ("signs" if any(not c.isalnum() for c in value) else "")


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    env = dict(os.environ, GIT_CONFIG_GLOBAL=str(Path(tmp, "e.cfg")))
    Path(tmp, "e.cfg").write_text("")
    for n, repo in enumerate(sorted(p for p in Path("C:/projects/ai-in-practice").iterdir() if (p / ".git").exists())):
        clone = Path(tmp, str(n))
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(repo), str(clone)], env=env, capture_output=True)
        for name in subprocess.run(["git", "ls-files"], cwd=clone, capture_output=True, text=True, encoding="utf-8").stdout.splitlines():
            try:
                text = (clone / name).read_text(encoding="utf-8-sig")
            except (OSError, UnicodeDecodeError):
                continue
            for form in guard.forms(text):
                folded = guard.fold(form)
                for m in guard.PASSWORD.finditer(folded):
                    if "password" in guard.by_type(m.group()):
                        label = m.group()[:m.start(2) - m.start()].strip()[:40]
                        print(f"{repo.name} | {name} | label {label!r} | value {shape(m[2])}")
                        break
                else:
                    continue
                break
