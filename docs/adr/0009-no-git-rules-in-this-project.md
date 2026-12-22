# ADR-0009: This project holds no Git or GitHub rules

- **Status:** Accepted by the owner on 2026-12-23

## Context
Since pull request 4 this project carried a pinned copy of the shared Git procedure and of the GitHub agent, a
lock file, a sync script and a CI step that compared them. The copy lagged behind the source after every change
there. The owner decided: the rules for sending live in one place only, the assistant that pushes follows them,
and the guard only looks for personal data and secrets and stops a push that is not `<ok>`; it does not need to
know who runs it.

## Decision
`deliverables/git-github.md`, `agents/github-agent.md`, `orchestrator.lock`, `scripts/sync-orchestrator.ps1`, the
CI step and the sections of `AGENTS.md` and the README about saving, installing and syncing are removed. `AGENTS.md`
keeps this project's own checks, CI workflow and pull request template.

## Consequences
An assistant working here finds no Git rules in this repository; the owner's own assistant settings point it to
the shared procedure. Earlier decision records and `drafts/guard/solution.md` still name that procedure where they
explain why the pre-push command exists. Row E1 of `drafts/guard/requirements.md` (this project carries
`agents/github-agent.md`) no longer holds; the file is left unchanged.
