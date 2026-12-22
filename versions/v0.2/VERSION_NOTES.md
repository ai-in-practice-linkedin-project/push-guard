# Version v0.2

Date: 2026-12-22
Files in this snapshot: guard.py, prepush.py, profile.example.json, requirements.md, not-required.json
Models tested: the guard runs no model; no model compatibility claim.

## Version delta

`prepush.py` gains `--no-profile` (the guard holds none of the owner's data and finds by type only) and accepts a
profile that gives only some fields. `guard.py` (v5, SHA-256 starts `29153e15`), `requirements.md`,
`not-required.json` and `profile.example.json` are unchanged from v0.1.

## Architectural rationale

The owner decided that none of their data goes into the guard (ADR-0008). Version v0.1 could not run without a
full profile, so it was never used for a push.

## Resolved issues

- Without a profile the command always answered `FAIL`.
- A profile had to give every field.

## Approval
Approved by the owner on 2026-12-22.

The owner told the assistant on that day to approve the push guard version, then decided that it must hold none of
their data, that their public name needs no protection and that GitHub's no-reply commit address may pass. This
version carries out those decisions; the owner did not review the code.

## Known limits

- With `--no-profile` the owner's name, login, phone, address and birth date are not looked for. Other people's
  names, phone numbers, addresses and birth dates are not looked for in any mode.
- `requirements.md` is unchanged: its part A (the owner's data in any form) describes the guard with a full
  profile, not the `--no-profile` mode.
- `prepush.py` was tested only by its author: 34 runs in throwaway repositories
  (`examples/test-runs/19-prepush-no-profile-and-partial-profiles.txt`). By this project's own rule that is not
  proof; no fresh tester has run it.
- Guard v5 misses the 20 cases of tester 3 listed in `not-required.json` and lets another person's e-mail pass
  when the domain ends in `.md`, `.py` or `.zip`. It protects against accidental leaks in ordinary forms, not
  against deliberate disguise.
- The test cases and test programs are not in this snapshot; they are in `drafts/guard/` at the commit that adds
  this folder.
- Pictures, PDF files and other content that cannot be read give `FAIL` until the owner approves the exact file.
- A push of this repository itself gives `FAIL` until its made-up test data is released in `released.txt`.
- The time for a large first publication is not measured.
