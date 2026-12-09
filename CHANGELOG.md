# Changelog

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
- Proposed plan for the next round (`drafts/guard/plan-next-round.md`, not yet agreed), with
  `identity_fields.py`, `measure_open_items.py`, `probe_candidates.py` and their raw output (test runs 15 to 17).
  Guard code unchanged.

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
- Open, now confirmed by real pushes: names and e-mail addresses in commit author, committer and tagger fields pass
  the earlier hook.
