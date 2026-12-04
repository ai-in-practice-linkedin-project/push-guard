# ADR-0002: Independence from models and vendors

- **Status:** Accepted, amended by ADR-0003 (tool pointer files)

## Context
The owner requires projects made from this blueprint to work with any AI model.

## Decision
Rules live in `AGENTS.md` and agent definitions in `agents/`. No file requires a particular model,
vendor, vendor folder or vendor tool name. No vendor-specific pointer files are shipped.

## Consequences
An assistant that does not load these files automatically must be asked to read them. Behavior can
differ between models; record the models actually tested in each `VERSION_NOTES.md`.
