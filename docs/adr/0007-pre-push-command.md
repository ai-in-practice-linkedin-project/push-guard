# ADR-0007: The guard is joined to a pre-push command and approved as v0.1

- **Status:** Accepted by the owner on 2026-12-22

## Context
The orchestrator's Git procedure v0.2 requires the push guard before every push and uses only the version approved
in this project and the pre-push command its README names. Guard v5 checked only text handed to it by the test
programs; nothing read a real push, so every push stopped with `push guard: not available`.

## Decision
`prepush.py` joins guard v5 to the earlier hook's reading of Git objects and containers. It is a command the
GitHub agent runs before `git push`, not an installed hook. It checks exactly what the push would send, including
author, committer and tagger fields; an identity passes only when the owner's profile lists it. The profile is
`.push-guard/profile.json` in the owner's home folder. On 2026-12-22 the owner told the assistant to approve the
push guard version so that the procedure can run it; this state is frozen as v0.1. The steps of the next-round
plan (text fixes, a fourth fresh tester) are not done.

## Consequences
The procedure can run the guard. The approval rests on the author's own tests of the pre-push command and on the
earlier measurements of guard v5 with its known limits (ADR-0006), not on a fresh tester's first run. A push of
this repository itself answers `FAIL` until the owner releases its made-up test data.
