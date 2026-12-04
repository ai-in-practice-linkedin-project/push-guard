# ADR-0001: Standard tooling and offline CI

- **Status:** Accepted

## Context
The product of a project made from this blueprint is text.

## Decision
CI runs a pinned Gitleaks history scan and a structure check. It makes no LLM or paid API calls.

## Consequences
The checks confirm structure and secrets, not the quality of the documents.
