# Version v0.1

Date: 2026-12-22
Files in this snapshot: guard.py, prepush.py, profile.example.json, requirements.md, not-required.json
Models tested: the guard runs no model; no model compatibility claim.

## Version delta

First approved version. `guard.py` is guard v5 (SHA-256 starts `29153e15`), unchanged. New: `prepush.py`, the
pre-push command that reads everything a push would send and gives it to the guard and to Gitleaks' default
rules, and `profile.example.json`, the form of the owner's profile with made-up values.

## Architectural rationale

The orchestrator's Git procedure v0.2 runs only the version approved here with the command the README names.
The reading of Git objects and containers comes from the earlier hook; the finding of values comes from the guard
(ADR-0007). The profile and the owner's release and approval files stay in `.push-guard` in the owner's home
folder, outside every repository.

## Resolved issues

- The guard was not joined to anything that reads a push, so the procedure stopped with `push guard: not available`.
- Author, committer and tagger fields were not read by the earlier hook; they are read now.
- A Gitleaks log message about rule precedence stopped the earlier hook's reading without a report.

## Approval
Approved by the owner on 2026-12-22.

The owner told the assistant on that day to approve the push guard version; `prepush.py` was written the same day.

## Known limits

- The test cases (`drafts/guard/cases-*.jsonl`) and test programs are not in this snapshot: the secret scan's one
  exception covers the cases only in `drafts/guard/`. They are in Git at the commit that adds this folder.
- `prepush.py` was tested only by its author: 24 runs in throwaway repositories
  (`examples/test-runs/18-prepush-throwaway-repositories.txt`). By this project's own rule that is not proof; no
  fresh tester has run it, and it has not yet run with the owner's real profile.
- Guard v5 misses the 20 cases of tester 3 listed in `not-required.json` (values joined or reversed by code,
  scanning errors, numbers and dates in words, other scripts, an SQL password, a bot's no-reply address) and lets
  another person's e-mail pass when the domain ends in `.md`, `.py` or `.zip`. It protects against accidental
  leaks in ordinary forms, not against deliberate disguise.
- Pictures, PDF files and other content that cannot be read give `FAIL` until the owner approves the exact file.
- A push of this repository itself gives `FAIL`: it holds made-up personal data and secrets on purpose.
- The time for a large first publication is not measured.
