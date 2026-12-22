# Changelog

## v0.2 - 2026-12-22

The pre-push command runs without any data of the owner (`--no-profile`, ADR-0008) and then finds personal data
and secrets by type only; a profile is optional and may give only some fields. The frozen snapshot is
`versions/v0.2/`; the files to run are in `deliverables/`. Known limits are in `versions/v0.2/VERSION_NOTES.md`.

## v0.1 - 2026-12-22

First approved version: guard v5 (`29153e15`) joined to the pre-push command `prepush.py`, which reads everything
a push would send, including author, committer and tagger fields (ADR-0007). The frozen snapshot is
`versions/v0.1/`; the files to run are in `deliverables/`. The pre-push command was tested only by its author;
known limits are in `versions/v0.1/VERSION_NOTES.md`.

## Unreleased

### Version delta
Project created from AI Chat Blueprint 0.4.0.

- Earlier pre-push hook and its random test added as a source.
- Requirements by example and the pass mark (zero misses of the owner's data) written before the code.
- Guard v1 to v4 (`309cfc38`, `42ce2bf4`, `f218eac7`, `d1be0f50`) with the evaluation, variant and real-file
  test programs.
- Test cases of three independent testers (160, 200 and 250 cases) and the raw output of every run.
- Guard v5 (`29153e15`): reads escapes of Python, JavaScript, CSS and LaTeX and the right-to-left override;
  `escapes.py` (generated variants) and `compare_versions.py` added.

- The copy of the shared Git procedure, the GitHub agent, `orchestrator.lock` and the sync script are removed:
  this project holds no Git or GitHub rules (ADR-0009).

### Architectural rationale
- The guard knows the owner's values and searches for them in every form instead of guessing what private data
  looks like; secrets and other people's data are found by type and by the Gitleaks default rules (ADR-0004).
- Only an independent tester's first run on unchanged code counts as proof (ADR-0004).
- Test cases hold fake secrets on purpose; the secret scan exempts only those files (ADR-0005).

### Resolved issues
- The earlier hook missed 23 of 70 random leaks: replaced by the value-based guard (v1).
- Tester 1's nine misses and one false alarm (v2); tester 2's two misses and one false alarm (v3); 13 variant
  misses and 24 password false alarms on real files (v4).
- The earlier hook's results on tester 1's cases (48 of 90, 57 of 70) had no saved output: re-run on
  2026-12-04 with the same numbers and saved. The log of its own 103 tests was added.
- Scripts that ran only in the session folder layout were removed; Git history keeps them.
- Open: tester 3's 25 misses and one false alarm against guard v4; see `drafts/guard/solution.md`, section 6.
  Of these, the five misses by code escapes and the right-to-left override are fixed in v5, together with a crash
  on an escaped emoji beside quoted-printable; 20 misses and the false alarm stay open (section 7).
- Open: another person's e-mail passes guard v5 when the domain ends in `.md`, `.py` or `.zip`; all open items for
  the next round are listed in `drafts/guard/solution.md`, section 8.
