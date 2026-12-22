"""Real runs of prepush.py in throwaway repositories with the made-up profile. Written by the author of prepush.py,
so a pass here is not proof; only a fresh tester's first run is. Usage: test_prepush.py
"""

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).parent
PROFILE = json.loads((HERE.parent / "profile.example.json").read_text(encoding="utf-8"))
ROBOT = ("Build Robot", "robot@builds-testowe.pl")
VALUES = ("wisniak", "wiśniak", "89070312343", "601234567", "601 234 567", "poczta-testowa", "80-123")
results = []


class Sandbox:
    def __init__(self, tmp: Path, name: str):
        self.root = tmp / name
        self.remote, self.work = self.root / "remote.git", self.root / "work"
        self.root.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=str(tmp / "empty.cfg"), GIT_CONFIG_NOSYSTEM="1")
        self.identity(*ROBOT)
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote), cwd=self.root)
        self.git("init", "-q", "-b", "main", str(self.work), cwd=self.root)
        self.git("remote", "add", "origin", str(self.remote))
        self.commit({"README.md": "# Project\n\nOrdinary text, pages 51-413.\n"}, "chore: start")
        self.git("push", "-q", "origin", "main")

    def identity(self, name: str, mail: str):
        self.env.update(GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=mail, GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=mail)

    def git(self, *args, cwd=None):
        done = subprocess.run(["git", *args], cwd=cwd or self.work, env=self.env, capture_output=True)
        if done.returncode:
            raise RuntimeError(f"git {args[0]} failed: {done.stderr.decode(errors='replace')}")
        return done.stdout.decode(errors="replace")

    def commit(self, files: dict, message: str):
        for name, content in files.items():
            path = self.work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def guard(self, *extra, profile=None):
        command = [sys.executable, "-I", "-B", "-X", "utf8", str(HERE / "prepush.py"), *extra]
        if profile is not False:  # False: let the command find the profile in the home folder
            command += ["--profile", str(profile or self.root.parent / "profile.json")]
        done = subprocess.run(command, cwd=self.work, env=self.env, capture_output=True, timeout=600)
        return done.returncode, done.stdout.decode("utf-8", errors="replace"), done.stderr.decode(errors="replace")


def expect(name: str, run, verdict: str, *needles: str, hidden: bool = True):
    code, out, err = run
    last = out.strip().splitlines()[-1] if out.strip() else ""
    problems = []
    if last != verdict or (code == 0) != (verdict == "<ok>"):
        problems.append(f"verdict {last!r}, exit {code}")
    problems += [f"report lacks {needle!r}" for needle in needles if needle not in out]
    if hidden:
        problems += [f"report shows a value ({value})" for value in VALUES if value in (out + err).casefold()]
    if err.strip():
        problems.append("something was written to standard error")
    results.append((name, problems))
    print(f"{'ok  ' if not problems else 'WRONG'} {name}" + "".join(f"\n      {p}" for p in problems))
    if problems:
        print("      --- report ---\n      " + out.strip().replace("\n", "\n      "))


def docx(text_runs: list[str]) -> bytes:
    body = "".join(f"<w:r><w:t>{run}</w:t></w:r>" for run in text_runs)
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", f'<?xml version="1.0"?><w:document><w:body><w:p>{body}</w:p></w:body></w:document>')
    return data.getvalue()


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        (tmp / "empty.cfg").write_text("")
        (tmp / "profile.json").write_text(json.dumps(PROFILE), encoding="utf-8")

        box = Sandbox(tmp, "clean")
        box.git("switch", "-q", "-c", "feat/ordinary")
        box.commit({"docs/notes.md": "Etap 1/4. Writer 2/4. user@example.com\n"}, "docs: add notes")
        expect("ordinary push passes", box.guard(), "<ok>", "checked: 1 commits, 1 file versions")
        expect("nothing new to push passes", Sandbox(tmp, "nothing").guard(), "<ok>", "checked: 0 commits")

        box = Sandbox(tmp, "content")
        box.commit({"a.md": "Kontakt: Jan Wiśniak\n"}, "docs: add contact")
        expect("name in a file", box.guard(), "FAIL", "finding: own-name in file a.md | blob", "| commit ")

        box = Sandbox(tmp, "message")
        box.commit({"a.md": "text\n"}, "fix: PESEL 890703-12343 removed")
        expect("PESEL in a commit message", box.guard(), "FAIL", "finding: own-pesel in commit object")

        box = Sandbox(tmp, "branch")
        box.git("switch", "-q", "-c", "feat/jwisniak-notes")
        box.commit({"a.md": "text\n"}, "docs: add")
        expect("login in the branch name", box.guard(), "FAIL", "finding: own-login in ref name")

        box = Sandbox(tmp, "filename")
        box.commit({"cv/Jan_Wisniak.md": "text\n"}, "docs: add")
        expect("name in a file name", box.guard(), "FAIL", "finding: own-name in path name (name hidden")

        box = Sandbox(tmp, "author")
        box.identity("Jan Wiśniak", "jan.wisniak@poczta-testowa.pl")
        box.commit({"a.md": "text\n"}, "docs: add")
        expect("owner as author and committer", box.guard(), "FAIL", "in author field of commit",
               "in committer field of commit")

        box = Sandbox(tmp, "stranger")
        box.identity("Ordinary Person", "someone@firma-testowa.pl")
        box.commit({"a.md": "text\n"}, "docs: add")
        expect("an identity the profile does not list", box.guard(), "FAIL", "finding: email in author field of commit")

        box = Sandbox(tmp, "removed")
        box.commit({"a.md": "tel. 601-234-567\n"}, "docs: add")
        box.commit({"a.md": "tel. removed\n"}, "docs: remove the phone")
        expect("value added and removed before the push", box.guard(), "FAIL", "finding: own-phone in file a.md")

        box = Sandbox(tmp, "word")
        box.commit({"letter.docx": docx(["Jan Wiś", "niak"])}, "docs: add a letter")
        expect("name split over runs in a Word file", box.guard(), "FAIL", "finding: own-name in file letter.docx!word/document.xml")

        box = Sandbox(tmp, "picture")
        picture = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
        box.commit({"logo.png": picture}, "docs: add a logo")
        expect("a picture is unreadable", box.guard(), "FAIL", "unreadable: file logo.png")
        (box.root / "approved.txt").write_text(hashlib.sha256(picture).hexdigest() + " logo\n")
        expect("the owner approved that picture", box.guard("--approved", str(box.root / "approved.txt")), "<ok>", "approved: 1")

        box = Sandbox(tmp, "release")
        content = "Wiśnia w ogrodzie\n"
        box.commit({"garden.md": content}, "docs: add")
        expect("a word one letter from the surname", box.guard(), "FAIL", "finding: own-name in file garden.md", hidden=False)
        (box.root / "released.txt").write_text("own-name " + hashlib.sha256(content.encode()).hexdigest() + "\n")
        expect("the owner released that false alarm", box.guard("--released", str(box.root / "released.txt")), "<ok>", "released: 1", hidden=False)

        box = Sandbox(tmp, "secret")
        box.commit({"deploy.sh": "TOKEN=" + "gh" + "p_" + "q7Rk2ZmX9vLp4TnB8wYc3HsD6fJg1AeU5oQi\n"}, "chore: add")
        expect("a service token", box.guard(), "FAIL", "finding: gitleaks:")

        box = Sandbox(tmp, "history")
        box.commit({"old.md": "Jan Wiśniak\n"}, "docs: old")
        box.git("push", "-q", "origin", "main")
        box.commit({"new.md": "text\n"}, "docs: new")
        expect("what the remote already has is not checked again", box.guard(), "<ok>", "checked: 1 commits, 1 file versions")
        expect("--all checks the whole history", box.guard("--all"), "FAIL", "finding: own-name in file old.md")

        box = Sandbox(tmp, "tag")
        box.git("tag", "-a", "v1", "-m", "release for Jan Wiśniak")
        expect("name in a tag message", box.guard("--ref", "v1"), "FAIL", "finding: own-name in tag object")

        box = Sandbox(tmp, "profiles")
        box.commit({"a.md": "text\n"}, "docs: add")
        (box.work / "profile.json").write_text(json.dumps(PROFILE), encoding="utf-8")
        expect("profile inside a repository", box.guard(profile=box.work / "profile.json"), "FAIL", "the profile lies inside a repository")
        expect("profile missing", box.guard(profile=tmp / "none.json"), "FAIL", "the profile does not exist")
        (tmp / "empty.json").write_text("{}", encoding="utf-8")
        expect("profile that gives nothing", box.guard(profile=tmp / "empty.json"), "FAIL", "the profile is empty")

        # A profile may give only some fields, for example the name alone.
        (tmp / "name.json").write_text(json.dumps({"surname": PROFILE["surname"], "first": PROFILE["first"],
                                                   "identities": PROFILE["identities"]}), encoding="utf-8")
        box = Sandbox(tmp, "name-only-name")
        box.commit({"a.md": "Autor: Janowi Wiśniakowi dziękujemy\n"}, "docs: add")
        expect("name-only profile: the name", box.guard(profile=tmp / "name.json"), "FAIL", "finding: own-name in file a.md")
        box = Sandbox(tmp, "name-only-rest")
        box.commit({"a.md": "tel. 601 234 567, ul. Polna 12, 80-123 Gdańsk, 03.07.1989, x 2 x 3 x 1 x 0 x\n"}, "docs: add")
        expect("name-only profile: values it does not give pass", box.guard(profile=tmp / "name.json"), "<ok>", hidden=False)
        box = Sandbox(tmp, "name-only-pesel")
        box.commit({"a.md": "PESEL 89070312343\n"}, "docs: add")
        expect("name-only profile: a PESEL is still found by type", box.guard(profile=tmp / "name.json"), "FAIL",
               "finding: pesel in file a.md")

        box = Sandbox(tmp, "home")
        box.commit({"garden.md": content}, "docs: add")
        home = tmp / "home-folder"
        (home / ".push-guard").mkdir(parents=True)
        box.env.update(USERPROFILE=str(home), HOME=str(home))
        box.env.pop("PUSH_GUARD_PROFILE", None)
        expect("no profile in the home folder", box.guard(profile=False), "FAIL", "the profile does not exist")
        (home / ".push-guard" / "profile.json").write_text(json.dumps(PROFILE), encoding="utf-8")
        expect("profile found in the home folder", box.guard(profile=False), "FAIL", "finding: own-name in file garden.md", hidden=False)
        (home / ".push-guard" / "released.txt").write_text("own-name " + hashlib.sha256(content.encode()).hexdigest() + "\n")
        expect("release file found beside the profile", box.guard(profile=False), "<ok>", "released: 1", hidden=False)

        # --no-profile: the guard holds none of the owner's data and finds only by type.
        home = tmp / "home-without-profile"
        (home / ".push-guard").mkdir(parents=True)

        def bare(name: str):
            box = Sandbox(tmp, name)
            box.env.update(USERPROFILE=str(home), HOME=str(home))
            box.env.pop("PUSH_GUARD_PROFILE", None)
            box.identity("CI", "ci@example.com")
            return box

        box = bare("bare-clean")
        box.commit({"a.md": "Etap 1/4, pages 51-413.\n"}, "docs: add")
        expect("no profile: ordinary push passes", box.guard("--no-profile", profile=False), "<ok>", "mode: by type only")
        expect("no profile and a profile together", box.guard("--no-profile"), "FAIL", "--no-profile is given together")

        box = bare("bare-pesel")
        box.commit({"a.md": "Klient: PESEL 44051401359\n"}, "docs: add")
        expect("no profile: anyone's PESEL", box.guard("--no-profile", profile=False), "FAIL", "finding: pesel in file a.md")

        box = bare("bare-mail")
        box.commit({"a.md": "kontakt: ktos@firma-testowa.pl\n"}, "docs: add")
        expect("no profile: anyone's e-mail", box.guard("--no-profile", profile=False), "FAIL", "finding: email in file a.md")

        box = bare("bare-name")
        box.commit({"a.md": "Kontakt: Jan Wiśniak, tel. 601 234 567\n"}, "docs: add")
        expect("no profile: a name and a phone pass (stated limit)", box.guard("--no-profile", profile=False), "<ok>",
               "NOT looked for", hidden=False)

        box = bare("bare-identity")
        box.identity(*ROBOT)
        box.commit({"a.md": "text\n"}, "docs: add")
        run = box.guard("--no-profile", profile=False)
        expect("no profile: an identity outside the example domains", run, "FAIL", "finding: email in author field of commit")
        (home / ".push-guard" / "released.txt").write_text("email " + run[1].split("sha256 ")[1].split()[0] + "\n")
        expect("no profile: the owner released that identity", box.guard("--no-profile", profile=False), "<ok>", "released: 2")

    wrong = sum(bool(problems) for _, problems in results)
    print(f"== {len(results)} runs, {wrong} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
