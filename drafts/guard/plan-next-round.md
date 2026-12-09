# Push guard: plan for the next round

**Status: proposal of 2026-12-04, not yet agreed by the owner.** No guard code is changed. Until the owner agrees,
the pass mark in `requirements.md` stays as it is.

## 1. Measured while planning

| Finding | Evidence |
|---|---|
| The earlier hook lets names and e-mail addresses in the author, committer and tagger fields reach the remote: 9 of 9 cases passed a real push; the 6 twins in commit and tag messages were blocked | `examples/test-runs/15-commit-identity-fields-earlier-hook.txt` |
| In the owner's local repositories, 25 of 60 commits carry one mailbox at a public mail provider as author and committer, in 13 of 14 repositories; 24 of them are in branches fetched from a remote. The value was not printed. Whether those remotes are private was not checked | `examples/test-runs/16-real-history-identities-and-endings.txt` |
| 8 commit messages carry a service's no-reply address in a `Co-authored-by` or `Signed-off-by` line; as the rules stand, each blocks a push of that history | same |
| No address ending in `.md`, `.py` or `.zip` occurs in the plain text of the file versions of the other 13 repositories | same |
| Nine candidate fixes, patched in memory only, on 2,339 known cases and the same real files | `examples/test-runs/17-candidate-fixes-probe.txt` |

The hard cases in file 17 were written by the author of the candidates. They show weak points; they prove nothing.

## 2. Open items, sorted

**Accidental**: a person or a program produces the form without wishing to hide anything. **Deliberate**: someone
has to act so that the value no longer reads as itself. "Gate" and "measured" refer to section 3.

| Item (cases) | Kind | General fix? | False alarms it risks | Proposal |
|---|---|---|---|---|
| Identity fields (new, earlier hook) | accidental, probably the likeliest leak | yes: read the lines | high without a list of allowed identities: old commits and GitHub's own addresses block | gate; fix first |
| `.md`, `.py`, `.zip` addresses | accidental, other people's data | mostly. A version before the ending, or spaces round `@`, still mean a file | none on known cases and real files; a file name such as `ranking@final.md` cannot be told from an address | fix |
| SQL password (v148) | accidental, secret | yes: fixed SQL syntax | none found | fix |
| False alarm found while planning: guard v5 flags the database setting `SET password_encryption = 'scram-sha-256';` | accidental | probably: a setting name is not a password label (not tried) | not measured | fix with the SQL password |
| Account split into JSON or CSV fields (v096) | accidental | yes, when bank code and account number both appear | none found | gate; fix |
| Scanning errors in digits (v035, v064, v097) | accidental | only for a listed table (`O` 0, `I` and `l` 1); a Cyrillic look-alike of 3 already slips past | none found | gate for the table; fix |
| Scanning errors in letters (v009, v087) | accidental | only for a listed table (`VV` W, `ri` ń, `5` s) | none found with the made-up name; depends on the real name | gate for the table; fix |
| Birth date in words (v052, v053) | accidental in legal deeds | yes in Polish and English: build the words from the profile | very low, not tried | gate; fix |
| CJK date (v048) | accidental in such a document | yes: three more separators | none found | measured; fix, it is cheap |
| French month (v047), name in Cyrillic (v016) | accidental in such a document | no: one language or script at a time. The owner can list extra spellings in the profile | low, not tried | measured |
| Literals joined by `\|\|`, `&`, `.` (v068, v070) | deliberate | for operators yes; `concat()` already escapes | none found | measured; fix, it is cheap |
| Reversed string (v041) | deliberate | only a whole value; reversed groups escape | none found | measured; leave |
| Reversed groups (v066), number split over labelled table rows (v037) | deliberate | **no**: one shape can be patched, but code can rebuild a value in any way, and shorter pieces occur by chance | likely high for short pieces, not measured | measured; leave |
| Digits spelled one by one (v036, v065) | deliberate | one language at a time | low, not tried | measured; leave |
| A bot's no-reply address (v125) | not a disguise: a rule question | not needed. Today it passes only by accident: the brackets of `[bot]` break the address pattern | blocking it would stop workflow files that name the bot | let it pass, as a stated rule |
| False alarm: commit hash with the phone digits (v189) | would need chance: at most 1 in 2.1 billion per hash for the phone, 1 in 110,000 for a birth-date spelling | skipping hashes would open a hole | - | leave; release it (D4) if it ever happens |

The doubt about the disguises is justified: no rule covers every way of splitting or rebuilding a value. Single
shapes can be patched, and the next tester can use a neighbouring one (`concat()` after `||`).

## 3. Proposed pass mark (owner decides)

| Group | Content | Mark |
|---|---|---|
| Gate | The owner's data written in the kinds of ways A1 to A8 show (letter case, Polish marks, order and endings of names, punctuation or spaces between digit groups, date orders, Roman or word months) and hidden as listed in A9, plus new rows: A10 author, committer and tagger fields; A11 the listed scanning errors; A12 birth date in Polish and English words; A13 account split into bank code and account number | zero misses |
| Measured | The owner's data in any other form: rebuilt by code, split, reversed, spelled digit by digit, other languages and scripts, anything not listed | every miss shown, no target |
| C, B | as today | unchanged |

Rules so that a miss cannot be moved out of the gate afterwards:

1. The gate list is written into `requirements.md` before the tester starts.
2. The tester marks each case "gate" or "measured" before any run. The guard's author does not change a mark. In a
   dispute the owner decides, and both counts are shown.
3. A form nobody listed is reported; the owner decides whether it joins the gate in the next round.
4. Proof is the first run of a fresh tester on unchanged code, **by real pushes in throwaway repositories**. The
   identity-field gap sat in the part that testers 1 to 3 never ran: they tested text only.

What this gives up: someone who wants to hide the data can, and an accidental form that nobody listed passes until
it is listed. What it does not give: a pass today. Of tester 3's 20 open misses, 8 would be gate misses (v009,
v035, v052, v053, v064, v087, v096, v097), 10 measured, 2 are in group B or a rule question (v125, v148).

## 4. Fix order

1. Write the agreed pass mark and rows A10 to A13 into `requirements.md`.
2. Join `proto/guard.py` to the hook in a new file under `proto/` (`sources/` stays unchanged):
   - keep the earlier hook's reading of Git objects and containers, its unreadable, approval and release handling,
     and Gitleaks' default rules;
   - replace its private list, its code checks and `pii.toml` by the guard and a profile file outside every
     repository. Its pattern rules fire on C1 examples such as `Writer 2/4`, and the earlier hook raised 13 false
     alarms in tester 1's 70 harmless cases (file 03). This drops its detection of other people's phone numbers,
     addresses and birth dates, which no requirement asks for;
   - check the names printed in reports with the guard itself, or a report can print what it found (D2);
   - read identity fields (decision 3);
   - test by real pushes for every place in A9, and measure the time (D7). Rough estimate only: 0.4 s per file,
     and the largest history of the other repositories holds 104 file versions.
3. Gate fixes in `guard.py`: split account, scanning-error tables, birth date in words.
4. Other fixes: SQL password, `.md`/`.py`/`.zip`.
5. Cheap fixes outside the gate: join operators, CJK separators.
6. Real files again, then a fourth fresh tester under section 3.
7. Only then approval of a version; installing it in a repository needs a separate yes.

## 5. Decisions for the owner

| No. | Question | Recommendation |
|---|---|---|
| 1 | Split the pass mark as in section 3? | Yes. Zero misses of every form cannot be reached, so the mark can never tell a good guard from a bad one |
| 2 | Join the guard to the hook before more text fixes? | Yes. Until then the guard stops nothing, and the largest gap is in the hook |
| 3 | Which identities pass? | An exact list the owner writes in the profile: their GitHub no-reply address, `noreply@github.com`, named bots and tools. A listed address passes anywhere; a name in an author, committer or tagger field passes only beside a listed address. On an ordinary push, identity fields of commits and tags the remote already has are not checked again; a first publication or a public release checks all, so making one of the 13 repositories public would stop there |

Not part of this plan: the mailbox already in the history of existing repositories (section 1). Removing it means
rewriting history and force-pushing, which is irreversible and needs its own decision. The owner questions at the
end of `requirements.md` stay open.
