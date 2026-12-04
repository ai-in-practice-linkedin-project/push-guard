# Test runs

Raw output of every test run, in the order they happened. All data is made up. Versions are the first characters
of the SHA-256 of `drafts/guard/proto/guard.py` as stored in Git (LF line endings); no AI model takes part in the guard's decisions.

| File | Version | Input | Written by | How verified |
|---|---|---|---|---|
| `00-earlier-hook-own-tests.txt` | earlier hook | its author's 103 designed tests | the hook's author (Creator) | log written after the hook's last change; not independent |
| `01-earlier-hook-random-100.txt` | earlier hook | 100 random cases | the hook's author (Creator) | `01-...-verify.txt` re-runs every case |
| `02-earlier-hook-miss-causes*.txt` | earlier hook | each miss beside a twin with one thing changed | Creator | the twin is caught, the miss is not |
| `03-earlier-hook-on-tester1-cases.txt` | earlier hook | `cases-breaker.jsonl`, 160 cases | independent AI tester, requirements only | re-run on 2026-12-04; same numbers as the first, unsaved run |
| `03-tester1-first-run-guard-v1.txt` | `309cfc38` | `cases-breaker.jsonl`, 160 cases | independent AI tester, requirements only | first run, code unchanged |
| `04-tester2-single-run-guard-v2.txt` | `42ce2bf4` | `cases-breaker2.jsonl`, 200 cases | second independent AI tester | single run, code unchanged |
| `05-guard-v3-all-sets.txt` | `f218eac7` | requirement examples, testers 1 and 2 | as above | tuned sets: not proof |
| `06-variants-guard-v4.txt` | `d1be0f50` | 1,518 variants, 137 near misses | `variants.py`, from the requirement's transformations | generated, not independent |
| `07-real-files-before-password-fix.txt` | before `d1be0f50` | copies of the owner's repositories | real files, made-up profile | counts only, no values |
| `08-real-files-guard-v4.txt` | `d1be0f50` | the same copies | real files, made-up profile | counts only, no values |
| `09-tester3-single-run-guard-v4.txt` | `d1be0f50` | `cases-breaker3.jsonl`, 250 cases | third independent AI tester | single run, code unchanged |
| `10-causes-before-guard-v5.txt` | `d1be0f50` | five missed cases of tester 3 with their twins; a crash probe | author of v5 | the twin is caught, the miss is not |
| `11-guard-v5-all-sets.txt` | `29153e15` | all sets, `variants.py`, `escapes.py` | as above; `escapes.py` by the author of v5 | tuned and generated sets: not independent |
| `12-escape-variants-on-guard-v4.txt` | `d1be0f50` | `escapes.py` | author of v5 | shows the new variants did fail before the fix |
| `13-real-files-guard-v4-and-v5.txt` | `d1be0f50`, `29153e15` | copies of the owner's repositories | real files, made-up profile | `compare_versions.py`; counts only |
| `14-email-file-endings-gap-guard-v5.txt` | `29153e15` | five made-up addresses that differ only in the domain ending | author of v5, checking a report | `.pl` and `.com` are caught; `.md`, `.py` and `.zip` pass |
| `15-commit-identity-fields-earlier-hook.txt` | earlier hook; last part `29153e15` | a made-up name and two made-up addresses, each in the commit message, tag message, author, committer and tagger field | `identity_fields.py`, written while planning the next round, checking a report | real pushes to throwaway remotes: the message twins are blocked, the identity fields reach the remote |
| `16-real-history-identities-and-endings.txt` | `29153e15` | temporary mirror clones of the owner's repositories, all history | `measure_open_items.py` | counts and categories only, no values or names |
| `17-candidate-fixes-probe.txt` | `29153e15`, patched in memory | candidate fixes on all known cases, real file versions and hard cases | `probe_candidates.py`; hard cases by the candidates' author | not independent; `guard.py` itself is unchanged |

The scripts that produced files 00 to 03 for the earlier hook ran only in the session folder layout. They were
removed from the working tree and stay in Git history (commits `f34ac99` and `bd38340`).

In `01-earlier-hook-random-100.txt`, the values of three made-up tokens are replaced so the secret scan needs no
exception (ADR-0005).
