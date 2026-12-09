"""What two candidate fixes would cost on real history, measured on temporary mirror clones of the owner's
repositories. Counts only: no value, no file name and no repository name is printed.

1. If the hook read author, committer and tagger fields: which kinds of address would it meet?
2. If .md, .py and .zip stopped counting as file endings: how many e-mail findings would appear in real files?
   (This project is left out of the second count, because it holds made-up addresses on purpose.)

Usage: measure_open_items.py <folder that holds the repositories>
"""

import collections
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import guard  # noqa: E402

NEW_ENDINGS = ("md", "py", "zip")
PUBLIC_MAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "icloud.com", "yahoo.com",
               "proton.me", "protonmail.com", "wp.pl", "o2.pl", "onet.pl", "op.pl", "interia.pl", "gazeta.pl"}


def traits(address: str) -> str:
    """What sort of address it is, without any part of it."""
    local, _, domain = address.lower().rpartition("@")
    if local.replace("-", "").replace("_", "") in ("noreply", "donotreply"):
        return "a service's no-reply address"
    return "a mailbox at a public mail provider" if domain in PUBLIC_MAIL else "another mailbox"


def kind_of(address: str) -> str:
    address = address.lower()
    if address == "noreply@github.com":
        return "GitHub's own (noreply@github.com)"
    if address.endswith("@users.noreply.github.com"):
        return "bot no-reply" if "[bot]" in address else "GitHub user no-reply"
    if guard.NOT_EMAIL.search(address):
        return "reserved example domain"
    return "any other address"


def addresses(text: str):
    """(ending, address, line) for each address the plain text holds, whatever its ending."""
    folded = guard.fold(text)
    for match in guard.EMAIL.finditer(folded):
        address = "".join(match.group().split())
        if not guard.NOT_EMAIL.search(address):
            start = folded.rfind("\n", 0, match.start()) + 1
            yield match[1], address, folded[start:match.end()]


def main(source: Path):
    identities = {role: collections.Counter() for role in ("author", "committer", "tagger")}
    distinct = {role: set() for role in identities}
    names = {role: set() for role in identities}
    messages = collections.Counter()
    endings = collections.Counter()
    plain = collections.defaultdict(collections.Counter)  # sort of address -> counts
    trailers = collections.Counter()
    repositories = largest = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        Path(tmp, "empty.cfg").write_text("")
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(Path(tmp, "empty.cfg")), GIT_CONFIG_NOSYSTEM="1")
        for number, repo in enumerate(sorted(p for p in source.iterdir() if (p / ".git").is_dir())):
            clone = Path(tmp, str(number))

            def git(*args, data=None, cwd=clone):
                done = subprocess.run(["git", "-c", "core.longpaths=true", *args], cwd=cwd, env=env, input=data,
                                      capture_output=True)
                if done.returncode:
                    raise RuntimeError(f"git {args[0]} failed")
                return done.stdout

            try:
                git("clone", "-q", "--mirror", "--no-hardlinks", str(repo), str(clone), cwd=tmp)
                log = git("log", "--all", "-z", "--format=%an%x1f%ae%x1f%cn%x1f%ce%x1f%B").decode("utf-8", "replace")
                tags = git("for-each-ref", "refs/tags", "--format=%(taggername)%1f%(taggeremail:trim)").decode(
                    "utf-8", "replace")
            except RuntimeError as problem:
                print(f"repository {number}: {problem}")
                continue
            repositories += 1
            for record in filter(None, log.split("\0")):
                author, author_email, committer, committer_email, message = record.split("\x1f", 4)
                for role, name, email in (("author", author, author_email), ("committer", committer, committer_email)):
                    identities[role][kind_of(email)] += 1
                    distinct[role].add((kind_of(email), email.lower()))
                    names[role].add(name)
                found = list(addresses(message))
                found = [f for f in found if f[0] not in guard.FILE_ENDINGS]
                messages["commits"] += 1
                if found:
                    messages["with an address in the message"] += 1
                    if all(f[2].lstrip().startswith(("co-authored-by", "signed-off-by")) for f in found):
                        messages["of these, only in Co-authored-by or Signed-off-by lines"] += 1
                    for f in found:
                        trailers[traits(f[1])] += 1
            # Commits whose author or committer address is neither a GitHub form nor a reserved example, and how many
            # of them are already in a branch fetched from a remote.
            marked = git("log", "--all", "--format=%H%x1f%ae%x1f%ce").decode("utf-8", "replace").splitlines()
            published = set(git("rev-list", "--remotes").decode().split())
            holds = set()
            for line in marked:
                commit, *both = line.split("\x1f")
                for address in {a.lower() for a in both if kind_of(a) == "any other address"}:
                    plain[traits(address)]["commits"] += 1
                    plain[traits(address)]["of them already on a remote"] += commit in published
                    holds.add(traits(address))
            for sort in holds:
                plain[sort]["repositories"] += 1
            for line in filter(None, tags.splitlines()):
                name, email = line.split("\x1f", 1)
                if email:
                    identities["tagger"][kind_of(email)] += 1
                    distinct["tagger"].add((kind_of(email), email.lower()))
                    names["tagger"].add(name)
            if repo.name == "push-guard":
                continue
            listed = git("rev-list", "--all", "--objects", "--no-object-names")
            checked = git("cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)", data=listed)
            blobs = [line.split() for line in checked.decode().splitlines()]
            blobs = [(oid, int(size)) for oid, kind, size in blobs if kind == "blob"]
            largest = max(largest, len(blobs))
            for oid, size in blobs:
                endings["file versions"] += 1
                try:
                    if size > 3_000_000:
                        raise ValueError
                    text = git("cat-file", "blob", oid).decode("utf-8-sig")
                except ValueError:
                    endings["not text or very large"] += 1
                    continue
                found = list(addresses(text))
                for ending in NEW_ENDINGS:
                    hits = [f for f in found if f[0] == ending]
                    endings[f".{ending}: matches"] += len(hits)
                    endings[f".{ending}: file versions"] += bool(hits)
                endings["file versions with an address of another ending (found today)"] += any(
                    f[0] not in guard.FILE_ENDINGS for f in found)
    print(f"repositories read: {repositories}")
    print("\n== identity fields, all history (commits and annotated tags)")
    for role, counted in identities.items():
        print(f"{role}: {sum(counted.values())} in total, {len(names[role])} distinct names")
        for kind, total in sorted(counted.items()):
            print(f"   {kind}: {total} (distinct addresses: {sum(1 for k, _ in distinct[role] if k == kind)})")
    print("\n== commits whose author or committer is 'any other address'")
    for sort, counted in sorted(plain.items()):
        print(f"{sort}: " + ", ".join(f"{key}: {total}" for key, total in counted.items()))
    print("\n== commit messages (read by the hook today)")
    for key, total in messages.items():
        print(f"{key}: {total}")
    for sort, total in sorted(trailers.items()):
        print(f"addresses in messages that are {sort}: {total}")
    print("\n== e-mail shapes in all file versions of all history, plain text only, this project left out")
    for key, total in endings.items():
        print(f"{key}: {total}")
    print(f"most file versions in one repository: {largest}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")
    try:
        main(Path(sys.argv[1]))
    except Exception as error:  # a message could quote a value
        print(f"measurement failed: {type(error).__name__}")
        sys.exit(1)
