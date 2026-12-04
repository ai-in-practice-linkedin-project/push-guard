# ADR-0005: Secret-scan exception for the made-up test cases

- **Status:** Accepted by the owner on 2026-12-04

## Context
The test cases in `drafts/guard/cases-*.jsonl` must contain fake keys, passwords and personal data, because they
test whether the guard stops them. The mandatory Gitleaks history scan would block every push of them.

## Decision
`.gitleaks.toml` keeps all Gitleaks default rules and exempts only the paths `drafts/guard/cases-*.jsonl`, with the
reason written in the file. In other files, made-up secret values are replaced instead of exempted: in
`examples/test-runs/01-earlier-hook-random-100.txt`, the values on lines 40, 56 and 64.

## Consequences
The scan still covers every other file and the whole history. A real secret placed in a case file would not be
found by the scan, so case files hold made-up values only, and new test files need the same review.
