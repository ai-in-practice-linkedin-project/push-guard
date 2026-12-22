# ADR-0008: The guard runs without the owner's data

- **Status:** Accepted by the owner on 2026-12-22

## Context
Version v0.1 answered `FAIL` without a profile file holding the owner's real name, PESEL, phone, address, account
and birth date. On 2026-12-22 the owner decided: none of their data goes into the guard; their name is public on
GitHub and needs no protection; their commit e-mail is hidden, so commits carry GitHub's no-reply address.

## Decision
The approved pre-push command is run with `--no-profile`. The guard then holds no data of the owner and finds by
type only: PESEL numbers, Polish IBANs, e-mail addresses, passwords, keys and tokens of anyone, the owner
included. The owner's GitHub no-reply identity is released in the owner's `released.txt`. A profile stays
possible and may give only some fields.

## Consequences
The owner's PESEL, account and e-mail address are still stopped, as anyone's are. The owner's name, login, phone,
address and birth date are not looked for, and neither are those of other people. Requirement A of
`drafts/guard/requirements.md` (the owner's data in any form) is met only for what a profile gives; with
`--no-profile` its rows A1, A2, A4, A5 and A7 are not checked.
