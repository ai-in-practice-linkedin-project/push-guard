"""Do names and e-mail addresses in commit author, committer and tagger fields pass the earlier hook?

Every case gets its own throwaway repository and bare remote in the system temporary folder, with the hook of
sources/earlier-hook installed, and is pushed for real. One made-up value is put in one place at a time; the commit
message and the tag message are the twins of the identity fields. Git's system and global settings are switched off,
so no real identity or hook takes part. Nothing outside the temporary folder is written.

The last part shows what guard v5 says about identity lines that Git and GitHub write by themselves.
Needs Git, Gitleaks 8.30.1 and Python 3.11 or newer.
"""

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import evaluate  # noqa: E402
import guard  # noqa: E402

HOOK = HERE.parents[2] / "sources" / "earlier-hook"
NEUTRAL = ("Test Dev", "dev@example.com")
PRIVATE_LIST = "Jan Wiśniak\njwisniak\n"  # made up
VALUES = (("owner's e-mail", "jan.wisniak@poczta-testowa.pl", 1),
          ("another person's e-mail", "anna.nowak@firma-testowa.pl", 1),
          ("owner's name", "Jan Wiśniak", 0))
PLACES = ("commit message", "author field", "committer field", "tag message", "tagger field")
IDENTITY_LINES = (
    "author Test Dev <dev@example.com> 1764860000 +0100",
    "committer GitHub <noreply@github.com> 1764860000 +0100",
    "author somebody <12345678+somebody@users.noreply.github.com> 1764860000 +0100",
    "author dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com> 1764860000 +0100",
    "author somebody <12345678+jwisniak@users.noreply.github.com> 1764860000 +0100",
    "author Jan Wiśniak <12345678+somebody@users.noreply.github.com> 1764860000 +0100",
)


def short_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]


def run(args, env, cwd, check=True):
    done = subprocess.run(args, env=env, cwd=cwd, capture_output=True)
    if check and done.returncode:
        raise SystemExit(f"setup failed: {args[1]}: {done.stderr.decode('utf-8', 'replace')}")
    return done


def push_case(base: Path, env: dict, place: str | None, value: str, field: int) -> str:
    """field: 0 puts the value in the name part of an identity, 1 in the e-mail part."""
    work, remote, outside = base / "work", base / "remote.git", base / "outside"
    outside.mkdir(parents=True)
    for name in ("pre-push", "prepush_scan.py", "pii.toml"):
        (outside / name).write_bytes((HOOK / name).read_bytes().replace(b"\r\n", b"\n"))
    (outside / "private.txt").write_text(PRIVATE_LIST, encoding="utf-8", newline="\n")
    run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], env, base)
    run(["git", "init", "-q", "-b", "main", str(work)], env, base)
    for key, path in (("pii.python", Path(sys.executable)), ("pii.scanner", outside / "prepush_scan.py"),
                      ("pii.config", outside / "pii.toml"), ("pii.private", outside / "private.txt")):
        run(["git", "config", key, path.as_posix()], env, work)
    hook = work / ".git" / "hooks" / "pre-push"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes((outside / "pre-push").read_bytes())
    hook.chmod(0o755)

    def identity(role: str) -> dict:
        who = list(NEUTRAL)
        if place == f"{role} field":
            who[field] = value
        return {"name": who[0], "email": who[1]}

    author, committer, tagger = identity("author"), identity("committer"), identity("tagger")
    commit_env = dict(env, GIT_AUTHOR_NAME=author["name"], GIT_AUTHOR_EMAIL=author["email"],
                      GIT_COMMITTER_NAME=committer["name"], GIT_COMMITTER_EMAIL=committer["email"])
    (work / "notes.md").write_text("A harmless line.\n", encoding="utf-8", newline="\n")
    run(["git", "add", "notes.md"], env, work)
    message = "docs: add a note" + (f"\n\nContact: {value}" if place == "commit message" else "")
    run(["git", "commit", "-q", "-m", message], commit_env, work)
    refs = ["main"]
    if place in ("tag message", "tagger field"):
        tag_env = dict(env, GIT_COMMITTER_NAME=tagger["name"], GIT_COMMITTER_EMAIL=tagger["email"])
        note = "first tag" + (f"\n\nContact: {value}" if place == "tag message" else "")
        run(["git", "tag", "-a", "v1", "-m", note], tag_env, work)
        refs.append("v1")
    done = run(["git", "push", str(remote), *refs], env, work, check=False)
    output = (done.stdout + done.stderr).decode("utf-8", "replace")
    for shown in (str(base), base.as_posix()):
        output = output.replace(shown, "<tmp>")
    arrived = []
    for ref in refs:
        found = run(["git", "--git-dir", str(remote), "cat-file", "-p", ref], env, base, check=False)
        if not found.returncode:
            arrived += [line for line in found.stdout.decode("utf-8").splitlines() if value and value in line]
    if done.returncode and "finding: rule" in output and "SCAN FAILED" not in output:
        verdict = "BLOCKED by a finding"
    elif not done.returncode and (place is None or arrived):
        verdict = "PASSED the hook" + (", the value is now on the remote" if arrived else "")
    else:
        verdict = "UNEXPECTED"
    lines = [f"   exit {done.returncode}: {verdict}"]
    lines += [f"   | {line.rstrip()}" for line in output.splitlines() if line.strip()]
    lines += [f"   remote holds: {line}" for line in arrived]
    return "\n".join(lines)


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        (tmp / "empty.cfg").write_text("")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=str(tmp / "empty.cfg"), GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
                   PYTHONDONTWRITEBYTECODE="1")
        git = run(["git", "--version"], env, tmp).stdout.decode().strip()
        gitleaks = run(["gitleaks", "version"], env, tmp).stdout.decode().strip()
        print(f"Earlier hook: pre-push {short_hash(HOOK / 'pre-push')}, prepush_scan.py "
              f"{short_hash(HOOK / 'prepush_scan.py')}, pii.toml {short_hash(HOOK / 'pii.toml')} (SHA-256, LF).")
        print(f"{git}; Gitleaks {gitleaks}; Python {sys.version.split()[0]}. All data is made up. "
              "<tmp> stands for the case's temporary folder.")
        print("\n== clean control: neutral identity everywhere")
        print(push_case(tmp / "c00", env, None, "", 1))
        number = 0
        for label, value, field in VALUES:
            for place in PLACES:
                number += 1
                print(f"\n== {label} in the {place}: {value}")
                print(push_case(tmp / f"c{number:02d}", env, place, value, field))
    print(f"\n== guard v5 ({short_hash(HERE / 'guard.py')}) on identity lines, if they were read as plain text")
    for line in IDENTITY_LINES:
        found = guard.check(line, evaluate.PROFILE)
        print(f"{'FAIL' if found else 'ok  '} {sorted(found)}  {line}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n", line_buffering=True)
    main()
