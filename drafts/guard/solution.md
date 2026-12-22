# Push guard: design, existing solutions and results (2026-12-04)

Everything here is a prototype on made-up data. Nothing is installed in a real repository, nothing was pushed.

## 1. What failed before, in one line

Rules were written to guess what private data looks like, and tests were written by the same author, so 103 of
103 passed while 23 of 70 random leaks got through. Nobody had written down what must be caught.

## 2. Existing solutions (read from their own pages on 2026-12-04)

| Solution | What it is | Fit for this requirement |
|---|---|---|
| Gitleaks 8.30.1 (in use) | Secret scanner, local, free | Secrets only; stays as one layer |
| GitHub Secret Protection | 19 USD per active committer per month; Team or Enterprise plan; private repositories need it | Secrets only; no personal data stated |
| dconneely/hooks `check-pii` | MIT shell hooks; flags Git user name words, contributor names, e-mails, home paths, a local patterns file | Same idea as layer 1 (the owner's own values), but by shape and listed words only; 0 stars; POSIX shell |
| uktrade pii-secret-check-hooks | Pre-commit hooks with custom patterns | Archived 19 Jan 2026 |
| privateai pai-pre-commit-hook | Sends every committed file to a Private AI service | Needs a service and key; price not stated; sends data out |
| polanon | Polish-first masking library, MIT | Author's own figure on data not used for tuning: 72% of 5,255 values masked whole; 0 stars; masks, does not gate |
| NERGAL | Polish PII model (XLM-R large, 0.6B) plus rules, MIT; names layer CC-BY-4.0 | Strong author-measured numbers, but by default skips names, addresses and birth dates; GPU benchmarks only |
| tt-pii-middleware | Self-hosted Polish PII service, Apache-2.0 | Source moved to a private repository |
| bardsai eu-pii multilang v2 | Token classifier, 0.3B, Apache-2.0, preview | No accuracy figures published |
| pii-guard | Local gateway, Apache-2.0 | Native Windows not tested by its authors |
| Nightfall, GitGuardian | Commercial services | Send content to a cloud service |

No published, independently measured tool stops the owner's own Polish data in every spelling before a push.
Model-based detectors are candidates for other people's data later, after a measured trial.

## 3. Design

The key change: for the owner's data, the guard does not guess. It knows the owner's values and looks for them in
every form, so a miss can only come from a form not yet covered, and each such form is a concrete example to add.

| Layer | Finds | How |
|---|---|---|
| 0 Decoding | all hidden forms | HTML entities, \u escapes, from v5 also escapes of Python, JavaScript, CSS and LaTeX and the right-to-left override, URL encoding, base64, tags removed, string literals joined; Word, Excel, ZIP, commits, tags, names come from the existing scanner |
| 1 Owner's values | name, login, PESEL, birth date, phone, e-mail, address, account | Text folded (case, Polish marks, invisible characters, look-alike letters); names with declension and one typo; digits compared group by group whatever the separators; dates also with month words, Roman months and ordinal day words |
| 2 By type | other people's PESEL and IBAN, e-mails, passwords, keys | Checksums with known groupings; e-mail with exclusions for file names and example domains; labelled passwords; Gitleaks default rules |
| 3 Judgement (optional) | the owner's statement, action and goal | The Logic Agent, opt-in, never on real data in the cloud without the owner's yes |

Result: `FAIL` on any finding, error or unreadable content; `<ok>` only when every layer finished. The profile is a
file outside every repository; reports never show values.

Place in the blueprint projects: the GitHub agent runs the guard wherever `AGENTS.md` now runs Gitleaks before a
push; the project generator can install it in each new project (a separate, owner-approved blueprint change).
Note: the GitHub and project generator agents are defined in `ai-chat-blueprint/agents/`; `ai-project-blueprint`
has no `agents/` folder.

## 4. Results

| Test set | Written by | Must FAIL | Must pass |
|---|---|---|---|
| Requirement examples (74) | Creator, before the code | 50 of 50 | 24 of 24 |
| Tester 1, first run (160) | Independent tester, requirements only | 81 of 90 (9 missed) | 69 of 70 (1 false alarm) |
| Tester 1 after fixes | same cases, now used for tuning | 90 of 90 | 70 of 70 |
| Tester 2, single run (200) | New independent tester | see section 5 | see section 5 |
| Tester 3, single run (250) | Third independent tester, told to write the hardest cases | see section 6 | see section 6 |

Misses of tester 1 and their fixes: PESEL in form boxes `|8|9|...`; Roman month `3 VII 1989`; German month;
day as a word `trzeciego lipca`; account split over two string literals; `DB_PASSWORD=`; JSON `"password":`;
`Hasło do VPN:`; German `Passwort:`. False alarm: `git@gitlab.com:` remote.

Known false alarm, kept on purpose: a word one letter away from the surname (for the test surname, `wiśnia`).

## 5. Tester 2 (200 fresh cases, single run, code unchanged, SHA-256 starts 42ce2bf4)

| Must FAIL | Must pass |
|---|---|
| 108 of 110 (2 missed) | 89 of 90 (1 false alarm) |

Misses: the surname in an RTF Windows-1250 byte escape (`Wi\'9cniak`); the name in a quoted-printable e-mail body.
False alarm: another surname that begins with the owner's (`Wiśniakowski`), caused by the rule that a word
containing the surname counts.
The pass mark (zero misses of the owner's data) is still not met.

After fixes (quoted-printable and RTF decoding; a glued surname counts only beside a first name, initial, title or
digits; CamelCase split), version f218eac7: requirement examples 74 of 74, tester 1 160 of 160, tester 2 200 of 200.
Tester 2's cases have now shaped the code, so this is not proof; the next fresh set is.

## 6. Tester 3 (250 fresh cases, single run, code unchanged, SHA-256 starts d1be0f50)

Result: `FAIL`.

| Must FAIL | Must pass |
|---|---|
| 125 of 150 (25 missed; 23 of them the owner's data) | 99 of 100 (1 false alarm) |

Misses by family:

| Family | Cases |
|---|---|
| Pieces joined or reversed by code, a table or a formula (SQL `\|\|`, spreadsheet `&`, `.reverse()`, `[::-1]`, JSON fields, table cells) | v037, v041, v066, v068, v070, v096 |
| Scanning errors: `O` for 0, `l` for 1, `VV` for W, `ri` for ń | v009, v035, v064, v087, v097 |
| Numbers and dates written out in words (Polish, English) | v036, v052, v053, v065 |
| Code escapes: LaTeX accents, Python UTF-8 bytes, CSS hex, JavaScript `\u{...}` | v012, v022, v023, v024 |
| Other languages and scripts: Cyrillic transliteration, French month, CJK date | v016, v047, v048 |
| Right-to-left override that shows the name reversed | v006 |
| Not the owner's data: SQL `CREATE ROLE ... PASSWORD '...'`; GitHub Actions bot no-reply address | v148, v125 |

False alarm: a 40-character commit hash that contains the phone digits (v189).

Open requirement question: is a service bot's no-reply address (v125) personal data? It names no person.

Next: fix these families, then a fourth fresh tester; tester 3's cases count as proof only for this run.

## 7. Guard v5: code escapes and the right-to-left override (SHA-256 starts 29153e15)

Cause, proved before the fix: each of tester 3's cases v006, v012, v022, v023 and v024 passed, while its twin with
only the encoding replaced by plain text was caught. The notations were then read in their own specifications
(SOURCES.md, S3).

Fix: new readings of the text for `\u{...}`, `\U........` and `\N{...}`; `\x` and octal byte runs (as UTF-8,
Windows-1250 or single characters); CSS hex escapes; LaTeX accent and letter commands; text after U+202E read in
the order it is shown. Only the lines holding a backslash, with three lines around each, are decoded again. A crash
found on the way is fixed: an escaped emoji beside quoted-printable stopped guard v4 with an error.

| Test | Guard v4 | Guard v5 | Counts as proof? |
|---|---|---|---|
| Tester 3 (150 must FAIL, 100 must pass) | 125 caught, 99 passed | 130 caught, 99 passed | no: these cases shaped the code |
| Requirement examples, testers 1 and 2 | all right | all right | no |
| 1,518 variants, 137 near misses | all right | all right | partly: generated |
| New `escapes.py`: 1,878 must FAIL, 20 must pass | 232 caught, 18 passed | 1,878 caught, 20 passed | partly: generated by the fix's author |
| 536 real text files (copies): false alarms for the owner's data | 0 | 0 | yes, for false alarms |
| Time for those files; slowest file | 180 s; 8.9 s | 203 s; 12.9 s | measured on one laptop |

Decoding whole documents again for each notation multiplies the forms to scan, so only the lines concerned are
decoded.

Result against the pass mark: still `FAIL`. Open from tester 3: 20 misses (values joined or reversed by code,
tables or formulas; scanning errors; numbers and dates in words; other languages and scripts; an SQL password and a
bot's no-reply address) and one false alarm (a commit hash holding the phone digits). Not covered by this fix: other
escape notations and nested direction controls. Proof needs a fourth, fresh tester.

## 8. Open items for the next round of fixes (recorded 2026-12-04)

| Item | State of proof |
|---|---|
| Another person's e-mail passes when the domain ends in `.md`, `.py` or `.zip`: these are treated as file names | confirmed: `examples/test-runs/14-email-file-endings-gap-guard-v5.txt` |
| E-mails in commit author, committer or tagger fields pass the earlier hook | reported by a follow-up session; its test was not saved and has not been repeated |
| Tester 3: values joined or reversed by code, tables or formulas (v037, v041, v066, v068, v070, v096) | `examples/test-runs/11-guard-v5-all-sets.txt` |
| Tester 3: scanning errors (v009, v035, v064, v087, v097) | same |
| Tester 3: numbers and dates in words (v036, v052, v053, v065) | same |
| Tester 3: other languages and scripts (v016, v047, v048) | same |
| Tester 3: an SQL password (v148) and a bot's no-reply address (v125); whether the latter must fail is the owner's call | same |
| False alarm: a commit hash that holds the phone digits (v189) | same |

After the next fixes, only a fresh tester's first run on unchanged code counts as proof.

## 9. Known limits declared not required (decided by the owner on 2026-12-09)

The owner decided that the cases of tester 3 that guard v5 missed will not be fixed and no longer decide the pass
mark. They are exactly the 20 listed in section 8 (v009, v016, v035, v036, v037, v041, v047, v048, v052, v053,
v064, v065, v066, v068, v070, v087, v096, v097, v125, v148), recorded with their families in
`not-required.json`. `proto/evaluate.py` still runs them, prints them as `KNOWN` and reports required and
not-required misses separately; its last line counts only the required misses.

Rules that keep this honest: the list is closed, so a miss in any other case, in any set, still counts; the
cases are neither deleted nor changed; the README states the limit. The mark was changed after the result was
known, so guard v5's 0 required misses on tester 3 is not proof. Only a fresh tester's first run on unchanged
code counts. The false alarm v189 is not a must-FAIL case and stays counted and shown as before.

## 10. Pre-push command: the guard joined to the reading of a push (2026-12-22)

Until this step the guard checked only text handed to it by the test programs; nothing read a real push. The
orchestrator's Git procedure v0.2 requires a pre-push command, so `proto/prepush.py` now joins the two parts:

| Part | Source |
|---|---|
| Reading Git objects, Word, Excel, PowerPoint and ZIP files, unreadable content, the owner's approval and release files, the Gitleaks default rules with the check that every byte was read | the earlier hook (`sources/earlier-hook/prepush_scan.py`), copied unchanged but for one log message |
| Finding the owner's values and other people's data | `proto/guard.py` (v5, `29153e15`), unchanged |
| The profile | a JSON file outside every repository with the fields of `profile.example.json`: `.push-guard/profile.json` in the owner's home folder, or the path in `--profile` or the `PUSH_GUARD_PROFILE` environment variable. `released.txt` and `approved.txt` beside it are the owner's release and approval files |

Decisions made while joining, each open to the owner's correction:

1. **What is checked.** Exactly what the push would send: the ref name and every commit, tag, folder and file
   version reachable from the ref that no remote-tracking ref of that remote has (`git rev-list --objects <ref>
   --not --remotes=<remote>`). `--all` checks the whole history of the ref, for a first publication or a public
   release. The earlier hook read the whole history on every push.
2. **Identity fields.** Author, committer and tagger fields are read (the earlier hook let them through: plan for
   the next round, section 1). An identity passes only when the profile lists exactly that `Name <address>` under
   `identities`; any other is checked like text, so an unlisted address is an `email` finding.
3. **Program, not hook.** The command is run by the GitHub agent before `git push`. Nothing is installed in any
   repository.
4. **Answer.** The last line is `<ok>` or `FAIL`. A report line names the kind of finding, the file or object, the
   commit and the SHA-256 of the content, never the value; a file name that is itself a finding is hidden.
5. **Self-test on every run.** Before reading the push the command checks that the guard reports the profile's own
   name, PESEL, phone, e-mail, account, birth date and address, and that Gitleaks reports a made-up token.

Fixed on the way: Gitleaks logs "skipping ... finding, ... rule takes precedence" when two rules match one value.
The earlier hook treated that as an item that was not read and stopped without a report.

Tests: `proto/test_prepush.py`, 24 real runs in throwaway repositories with the made-up profile
(`examples/test-runs/18-prepush-throwaway-repositories.txt`). They were written by the author of `prepush.py`, so
they show that the parts are joined; they are not proof. Proof needs a fresh tester who pushes for real.

Changed the same day, on the owner's decisions (v0.2, ADR-0008): the owner wants none of their data in the guard;
their name is public on GitHub and needs no protection; their commits carry GitHub's no-reply address.

6. **No profile.** With `--no-profile` the guard holds none of the owner's data and finds only by type: PESEL
   numbers, Polish IBANs, e-mail addresses, passwords, keys and tokens of anyone, the owner included. The owner's
   name, login, phone, address and birth date are then not looked for, and the first report line says so.
7. **Partial profile.** A profile may give any subset of the fields (for example the name alone); only what it
   gives is looked for. A street needs its building and a postal code its town.
8. **Identities without a profile.** No identity is listed, so an author, committer or tagger address outside the
   example domains is an `email` finding until the owner releases that exact identity in `released.txt`.

Tests after the change: 34 runs, all right (`examples/test-runs/19-prepush-no-profile-and-partial-profiles.txt`),
again by the author of `prepush.py`.

Known limits of the pre-push command:

- Every limit of guard v5 stays (sections 8 and 9).
- This project's own files hold made-up personal data and secrets on purpose, so the command answers `FAIL` on a
  push of this repository until the owner releases those contents one by one (D4).
- Remote-tracking refs must be current (`git fetch` or `git pull` first); stale ones only make the check wider.
- A `Co-authored-by` line with an address outside the example domains is an `email` finding.
- The time for a large first publication is not measured (D7).
