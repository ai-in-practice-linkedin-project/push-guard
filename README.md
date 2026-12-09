# push-guard

## Project overview

Pre-push guard that stops the owner's personal data and secrets before git push, with its requirements, versions and independent test results.

The guard is a program, not an agent: a Python script that reads the text about to be pushed and answers `FAIL`
(stop the push) or `<ok>`. It uses no AI model. It knows the owner's own values (from a profile file kept outside
every repository) and looks for them in every form, adds rules by type for secrets and other people's data, and
runs the Gitleaks default rules beside them.

**State: prototype, draft, not approved.** It works on text only, is not yet joined to a pre-push hook and is not
installed in any repository. Against the hardest independent test so far it fails the pass mark (zero misses of the
owner's data). All personal data in this repository is made up.

### How it got here

Each step is one commit, so `git log` shows what changed, which conditions were added and which tests came in.

| Step | Version | Test that measured it | Result | Proof? |
|---|---|---|---|---|
| Earlier hook | - | its author's own 103 tests | 103 of 103 passed | no, written by its author |
| Earlier hook, approved by three agents | - | 100 random made-up cases | 47 of 70 leaks stopped, 23 of 30 harmless passed | yes, of its weakness |
| Requirements by example and pass mark written first | - | - | - | - |
| Guard v1 | `309cfc38` | tester 1, first run (160 cases) | 81 of 90 caught, 69 of 70 passed | yes |
| Earlier hook on the same cases | - | tester 1 (160 cases) | 48 of 90 caught, 57 of 70 passed | yes |
| Guard v2: tester 1's nine misses fixed | `42ce2bf4` | tester 2, single run (200 cases) | 108 of 110 caught, 89 of 90 passed | yes |
| Guard v3: RTF, quoted-printable, glued surnames | `f218eac7` | all earlier sets | all right | no, those cases shaped the code |
| Guard v4: variants and real files | `d1be0f50` | 1,518 variants, 137 near misses, 536 real files | all right; 0 false alarms for the owner's data | partly |
| Guard v4, unchanged | `d1be0f50` | tester 3, single run (250 hardest cases) | **125 of 150 caught, 99 of 100 passed: `FAIL`** | yes |
| Guard v5: code escapes, right-to-left override, a crash | `29153e15` | tester 3 again; 1,878 escape variants; 536 real files | 130 of 150 caught, 99 of 100 passed: still `FAIL`; variants all right; 0 false alarms for the owner's data | no for tester 3 (tuned); partly for the rest |

Version numbers are the first characters of the SHA-256 of `guard.py` as stored in Git (LF line endings). The misses of tester 3, by family, and the
next steps are in `drafts/guard/solution.md`, section 6.

## Target LLM compatibility

This project depends on no particular model or vendor. If your AI assistant does not load
`AGENTS.md` automatically, ask it to read that file first. No model is tested yet: record tested
models in each `VERSION_NOTES.md` and summarize them here.

The guard itself runs no model. The test cases of testers 1 to 3 were written by AI assistants that saw only
`drafts/guard/requirements.md`.

## Usage guide

Run the tests from `drafts/guard` (Python 3.11 or newer; Gitleaks 8.30.1 on the `PATH`):

```powershell
py -3 -I -B -X utf8 proto/evaluate.py
```

```powershell
py -3 -I -B -X utf8 proto/variants.py
```

```powershell
py -3 -I -B -X utf8 proto/escapes.py
```

`evaluate.py` takes set names (`requirements`, `breaker`, `breaker2`, `breaker3`); without names it runs them all.
`compare_versions.py <older guard.py>` runs an older and the current guard side by side on the same real files.
`realfiles.py` measures false alarms on temporary copies of the repositories under `C:/projects/ai-in-practice`
and prints counts only, never values. `identity_fields.py` pushes made-up identities through the earlier hook;
`measure_open_items.py` and `probe_candidates.py` (both take the folder of repositories) measure what candidate
fixes would cost, again as counts only. The proposed next round is in `drafts/guard/plan-next-round.md`.

How the work is measured:

1. Requirements are written as examples before the code, with the pass mark fixed in advance.
2. Each tester sees only the requirements. Its first run on unchanged code is the result that counts.
3. After a fix, cases that shaped the code no longer prove anything; only a fresh tester's cases do.

Project rules as for every blueprint project: raw inputs go to `sources/` and `SOURCES.md`; drafts stay in
`drafts/`; after the owner's approval a version is frozen in `versions/`, recorded in `CHANGELOG.md` and copied to
`deliverables/`.

## Supported assistants

The rules are in `AGENTS.md`. Codex reads it directly; `CLAUDE.md` imports it for Claude Code and
`.gemini/settings.json` points Gemini CLI to it. With any other assistant, ask it to read `AGENTS.md` first.

## Install a delivered ZIP

Ask an AI assistant with local filesystem and terminal access to follow the ZIP installation
section of `AGENTS.md` directly from the archive, before extraction, acting as the agent delivered
inside the ZIP. The project is installed
beside the ZIP; after successful verification the original ZIP is moved to the local `release/`
directory. Each project has its own Git repository. The mandatory Environment and GitHub
preflight in `AGENTS.md` covers missing tools, authentication and the mandatory
Gitleaks CLI history scan before any push. The scanner requires no license key.

## Save a copy to GitHub

Ask the AI assistant to **save a copy to GitHub**. It follows `AGENTS.md` and merges into `main` when
CI is green, unless you ask to review first. The project needs a GitHub remote first.

## Development

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check-structure.ps1
```

See `AGENTS.md` for the rules AI assistants follow in this repository.

## Directory map

```text
agents/                 github-agent
.gemini/                points Gemini CLI to AGENTS.md
.github/                CI (secret scan, checks) and pull request template
docs/adr/               decision records
templates/              SPEC_TEMPLATE.md, VERSION_NOTES.md
sources/                raw inputs, never edited
  earlier-hook/         the earlier pre-push hook (the scripts that measured it are in Git history)
drafts/                 working drafts of the next version
  guard/                requirements.md, solution.md, cases-*.jsonl (made-up test cases)
    proto/              guard.py and its test programs
versions/               frozen vX.Y snapshots with notes
deliverables/           current approved documents
examples/               verified outputs
  test-runs/            raw output of every test run, numbered in order
scripts/                check-structure.ps1
.gitleaks.toml          secret-scan settings: default rules plus one exception for the test cases
AGENTS.md  CLAUDE.md  README.md  CHANGELOG.md  SOURCES.md  LICENSE  TEMPLATE_VERSION
```
