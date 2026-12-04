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
| 0 Decoding | all hidden forms | HTML entities, \u escapes, URL encoding, base64, tags removed, string literals joined; Word, Excel, ZIP, commits, tags, names come from the existing scanner |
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
