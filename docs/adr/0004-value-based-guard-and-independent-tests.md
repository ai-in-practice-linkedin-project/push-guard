# ADR-0004: A value-based guard measured by independent testers

- **Status:** Accepted for the prototype

## Context
An earlier hook passed all 103 tests its author wrote, was approved by a Creator, Logic Agent and Audit Agent,
and still let 23 of 70 random made-up leaks through. Nobody had written down what must be caught, and the tests came
from the builder.

## Decision
- The guard knows the owner's values (from a profile outside every repository) and searches for them in every
  form: decoded, folded, declined, regrouped. Secrets and other people's data are found by type, with checksums,
  and by the Gitleaks default rules.
- Requirements are written as examples before the code, with the pass mark fixed in advance: zero misses of the
  owner's data.
- Each tester sees only the requirements. Its first run on unchanged code is reported as it comes out. Cases that
  shaped the code no longer count as proof.

## Consequences
A miss can only come from a form not yet covered, so each miss is a concrete example to add. Proof needs a fresh
tester after every round of fixes. No guard can cover every possible disguise, so the guard is a safety net next to
the rule that the owner's personal data does not go into repositories at all.
