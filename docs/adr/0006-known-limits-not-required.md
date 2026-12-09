# ADR-0006: Known limits declared not required for the pass mark

- **Status:** Accepted by the owner on 2026-12-09

## Context
Guard v5 misses 20 of the 150 must-FAIL cases of tester 3: values joined or reversed by code, scanning errors,
numbers and dates in words, other scripts, an SQL password label and a service bot's no-reply address. The owner
judged them too hard to ever be passed and does not want to keep the project failing on them.

## Decision
The pass mark in `drafts/guard/requirements.md` keeps "zero misses" for A, except the cases listed in
`drafts/guard/not-required.json`: exactly those 20. The cases stay in the test sets unchanged. `proto/evaluate.py`
runs and prints them as known limits and counts only the other misses against the mark.

## Consequences
The guard protects against accidental leaks of the owner's data in ordinary forms, not against deliberate
disguise or against every scanning error. The mark was changed after the result was known, so only a fresh
tester's first run on unchanged code is proof. The list is closed: a new miss is required until the owner adds it.
