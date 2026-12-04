# Sources

Every source fed to the LLM, whether it is a file in `sources/` or an external reference.

## Source index

| ID | source | location | used in |
|---|---|---|---|
| S1 | Earlier pre-push hook (Gitleaks twice plus code checks), its trial and its random-test scripts | `sources/earlier-hook/` | `drafts/guard/requirements.md`, `drafts/guard/solution.md` |
| S2 | Pages of existing tools (Gitleaks, GitHub Secret Protection, dconneely/hooks, polanon, NERGAL and others), read on 2026-12-04 | listed in `drafts/guard/solution.md`, section 2 | `drafts/guard/solution.md` |
| S3 | Specifications of the escape notations, read on 2026-12-04: CSS Syntax Module Level 3; MDN, JavaScript lexical grammar and deprecated features; Python lexical analysis; Wikibooks, LaTeX special characters; Unicode UAX #9 | https://www.w3.org/TR/css-syntax-3/ , https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Lexical_grammar , https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Deprecated_and_obsolete_features , https://docs.python.org/3/reference/lexical_analysis.html , https://en.wikibooks.org/wiki/LaTeX/Special_Characters , https://www.unicode.org/reports/tr9/ | `drafts/guard/proto/guard.py`, `drafts/guard/proto/escapes.py` |
