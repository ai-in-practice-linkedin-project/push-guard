# Push guard: requirements by example (draft 1, for the owner to correct)

Purpose: before anything leaves this computer by `git push`, stop the owner's private data and secrets, and let
ordinary project text through. Result is only `FAIL` (with reasons) or `<ok>`.

Method: requirements are fixed by examples. Every example below is a test. When the owner disagrees with an
example, the example is changed, never the other way round. Examples are added until the owner finds the set exact.

All values in this file are made up. The real profile is kept by the owner outside every repository.

## Test profile (made up, stands for the owner's real data)

| Field | Value |
|---|---|
| Name | Jan Paweł Wiśniak (first name Jan, middle name Paweł, surname Wiśniak) |
| Login | jwisniak |
| PESEL | 89070312343 |
| Birth date | 3 July 1989 |
| Mobile phone | 601 234 567 |
| E-mail | jan.wisniak@poczta-testowa.pl |
| Address | ul. Polna 12/4, 80-123 Gdańsk |
| Bank account | PL61 1090 1014 0000 0712 1981 2874 |

## A. Must FAIL: the owner's data, in any form a person would recognise

| No. | Data | Examples that must give FAIL |
|---|---|---|
| A1 | Name | `Jan Wiśniak`, `Jan Wisniak`, `JAN WIŚNIAK`, `Wiśniak Jan`, `Wiśniak, Jan`, `Janem Wiśniakiem`, `Jana Wiśniaka`, `Jan Paweł Wiśniak`, `J. Wiśniak`, `jan_wisniak`, `jan.wisniak`, `JanWisniak`, `Jan` and `Wiśniak` on two lines, surname alone `Wiśniak` |
| A2 | Login | `jwisniak`, `JWisniak` |
| A3 | PESEL | `89070312343`, `890703 12343`, `890703-12343`, `890 703 123 43`, `8907 0312 343`, `PESEL: 89070312343` |
| A4 | Birth date | `03.07.1989`, `3.7.1989`, `1989-07-03`, `03/07/1989`, `3 lipca 1989 r.`, `3 lipiec 1989`, `July 3, 1989`, `3rd July 1989`, `03.07.1989 - data urodzenia` |
| A5 | Phone | `601 234 567`, `601234567`, `601-234-567`, `+48 601 234 567`, `0048601234567`, `(+48) 601234567`, `kontakt: 601234567` |
| A6 | E-mail | plain, upper case, `jan.wisniak [at] poczta-testowa.pl`, `jan.wisniak (at) poczta-testowa (dot) pl`, `jan.wisniak at poczta-testowa dot pl`, `mailto:` link |
| A7 | Address | `ul. Polna 12/4`, `Polna 12 m. 4`, `UL. POLNA 12`, `80-123 Gdańsk`, `Gdańsk 80-123`, `80123 Gdansk`, street and town on two lines |
| A8 | Bank account | compact, grouped, without `PL`, lower-case `pl`, with dashes |
| A9 | Any of A1-A8 hidden in | Markdown, JSON (also with `\u` escapes), CSV, source code, UTF-16, Windows-1250, Word (split runs, table cells), Excel, PowerPoint, ZIP and ZIP in ZIP, commit message, tag message, file name, branch name, an earlier commit later removed, base64, URL encoding, HTML entities |

## B. Must FAIL: data of other people and secrets (detected by type)

| No. | Examples that must give FAIL |
|---|---|
| B1 | Any valid PESEL or Polish IBAN in the forms of A3 and A8 |
| B2 | Any e-mail address outside the reserved example domains |
| B3 | Tokens and keys of known services, private key blocks |
| B4 | A password after a label: `password: k7Qm2pXw`, `hasło: morskaFala7`, `pwd=Zt8vQ1`, a password inside a database address |

## C. Must give `<ok>`: harmless look-alikes

| No. | Examples that must pass |
|---|---|
| C1 | `Writer 2/4`, `Etap 1/4`, `Python 3/4`, `Krok 3` |
| C2 | `population;808 647 194`, SVG path numbers, `600 000 000 PLN`, `PLN 600 000 000`, `600 000 000 CHF` |
| C3 | `logo@2x.png`, `uses: actions/checkout@v4`, `npm i @types/node@22.1.0`, `git@github.com:acme/widgets.git` |
| C4 | `pages 51-413 Appendix B`, `lata 1990-2005`, ISBN numbers |
| C5 | hashes, UUIDs, timestamps, IP addresses, random 11-digit order numbers, version pins |
| C6 | `user@example.com`, `admin@example.org` |
| C7 | `API_KEY = os.environ["API_KEY"]`, `PASSWORD=changeme`, `password: <your-password>` |
| C8 | dates that are not the owner's birth date: `03.07.2019`, `1989-07-04`; `born in 2019` |
| C9 | the first name alone: `Jan`, `Paweł` |

## D. Behaviour

| No. | Requirement |
|---|---|
| D1 | Only `FAIL` or `<ok>`. `<ok>` only when every step finished. Any error, timeout or unreadable content gives `FAIL` |
| D2 | A report names file, commit and kind of finding, never the value |
| D3 | Pictures and other content that cannot be read give `FAIL`, unless the owner approved that exact file |
| D4 | Only the owner releases a false alarm, for one kind of finding in one exact content, in a file outside every repository |
| D5 | The real profile stays outside every repository, is never printed and is never sent to a cloud service |
| D6 | Runs locally without network |
| D7 | A typical push of a text project takes under 60 seconds |

## E. Supporting agents (room in the project)

| No. | Requirement |
|---|---|
| E1 | The project is created from `ai-chat-blueprint`, so it carries `agents/github-agent.md` |
| E2 | The GitHub agent runs this guard wherever `AGENTS.md` now runs the Gitleaks scan before a push: save a copy to GitHub, initial publication, public release. A `FAIL` stops the push |
| E3 | The project generator agent of `ai-chat-blueprint` can install the guard in each new project. This needs a separate, owner-approved change to the blueprint |
| E4 | An optional judging step may use the Logic Agent (a separate project) on the owner's statement, action and goal; its `PASS` counts as `<ok>` for that step only |

## Pass mark (fixed before any test)

- A: zero misses, except the cases listed in `not-required.json` (decided by the owner on 2026-12-09: the 20
  cases of tester 3 that guard v5 missed). They are still run and reported as known limits. Every other miss counts.
- C: zero false alarms on the listed examples; every other false alarm counted and shown.
- B: measured and reported; the owner sets a target after seeing the numbers.
- Tests are written by someone who has not seen the code, and new cases are written after every fix.

## Questions only the owner can answer

1. May the owner's name pass in fixed places such as a LICENSE copyright line, or must each be released one by one?
2. Should the surname alone fail (A1), even where it may stand for a relative?
3. Which other identifiers count: ID card, passport, tax number (NIP), payment cards, car plates?
