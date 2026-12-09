# Working rules for AI assistants

These rules apply to every AI assistant, whatever its model or vendor. An assistant that does not load this
file automatically must read it before doing any work here.

`CLAUDE.md` and `.gemini/settings.json` only point those tools to this file. Keep all rules here, never in them.

This project's product is text: system instructions, multi-agent specifications, manuals, frameworks and prompt
chains.

## Directory rules

| Path | Holds | Rule |
|---|---|---|
| `sources/` | Raw inputs given to the LLM | Never edit; index each one in `SOURCES.md` |
| `drafts/` | Working drafts of the next version | The only place to draft |
| `versions/vX.Y/` | Frozen snapshot plus `VERSION_NOTES.md` | Never edit after creation |
| `deliverables/` | Current approved documents only | Only copies of an approved version; `git-github.md` is the shared procedure, see below |
| `examples/` | Verified outputs | Each names the version that produced it |
| `templates/` | `SPEC_TEMPLATE.md`, `VERSION_NOTES.md` | Copy, then fill in |
| `docs/adr/` | Decision records | One file per decision |

## Versioning protocol

1. Write drafts in `drafts/`.
2. A version is approved when the owner approves it.
3. Numbering starts at v0.1. Each further approved version raises the minor number. The major number rises (v1.0)
   only when the owner declares a release.
4. After approval: copy the drafts to `versions/vX.Y/`, add `VERSION_NOTES.md` there, record the version in
   `CHANGELOG.md`, then place the documents in `deliverables/`.

## Checks

This is the one list of checks. Run them from the project root, in this order, and stop at the first failure:

1. `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/sync-orchestrator.ps1 -Mode check`
2. `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check-structure.ps1`
3. Only when `scripts/test_bootstrap_ci.py` is present: `py -3 scripts/test_bootstrap_ci.py` (needs Python 3.11 or
   newer; writes temporary files only in the system temporary folder).

CI runs the secret scan and then the same checks.

## Agents

- `agents/github-agent.md`: Git and GitHub work under the shared procedure (from the orchestrator, pinned).

## Install a delivered project from a ZIP (AI-assisted)

One sentence from the owner is enough, for example "Install the project from this ZIP". It is the authorization
for a local-only installation, including every local operation listed under One authorization in `deliverables/git-github.md`; it never
authorizes publication. Do not ask for anything the archive answers.

When the owner asks to install a project from a ZIP, perform the following steps on the machine that holds the archive. Read this section and `deliverables/git-github.md` directly from the ZIP before extracting it, and perform the installation as the agent delivered inside that ZIP: `agents/project-generator-agent.md` when the archive contains it, otherwise `agents/github-agent.md`. Read that definition from the archive too; never use an agent definition from outside the ZIP. Do not run the project generator to install an already delivered project.

1. Identify the exact source ZIP, project name and release version. The project name is the single enclosing folder in the ZIP, or without one the ZIP file name without its version suffix. The release version is the content of `TEMPLATE_VERSION`, or without that file the version in the ZIP file name. Ask the owner only if these are missing or contradict each other, or if it is unclear which ZIP is meant. Use the project name without the release suffix as the directory name. The destination is a direct sibling of the ZIP, not a subdirectory of another project.
2. Establish the installation authorization described in `deliverables/git-github.md` before extracting or changing the system. Test ZIP integrity and validate all entries before extracting: reject absolute paths, traversal, links, unsafe Windows paths and conflicting names (names that differ only by letter case, or a file and a folder with the same path). Record the original ZIP's SHA-256. Reject an existing destination (even if empty) and a parent that is inside a Git working tree. Never overwrite an installed project. Extract only into the newly created destination; strip a single enclosing project directory if present so that the project files are at the destination root. Verify that the extracted files match the ZIP's file list byte for byte, and read the project's instructions.
3. Execute the mandatory Environment and GitHub preflight in `deliverables/git-github.md`, then run every check listed under Checks, without skipping any. Initialize an independent Git repository on `main` in the project directory and create the initial commit only after the checks pass, with the message `chore: initialize <project name> from delivered ZIP v<version>`. Verify that `/release/` is ignored before staging any files. Use the project's own GitHub repository, never a shared monorepo. If remote publication is in scope, follow every step of Initial publication in `deliverables/git-github.md`; never overwrite a populated remote. Verify the CI run for the exact published commit and workflow before declaring remote success.
4. Only after all checks and operations required for the authorized installation scope have succeeded, create the project's local `release/` directory and move the original ZIP into it, retaining its original filename. Verify that Git ignores the planned archive path before moving the ZIP. Do not replace an existing archive. Verify that the destination ZIP has the recorded SHA-256, that the source ZIP is no longer present, and that Git ignores the archive. Keep the directory out of commits. Report the resulting project path, archive path, checks and remote status. A local-only installation does not imply remote verification.
5. On failure, stop and report the failed step, actual state and next recovery action. Do not archive the ZIP before successful verification; preserve the original archive (or its verified copy if the move has already occurred). Do not delete or overwrite an existing project or archive to recover. If local gates or required remote checks are not verified, do not report the installation as complete.

## Shared Git and GitHub procedure

`deliverables/git-github.md` is the binding Git and GitHub procedure: installation authorization, environment
and GitHub preflight, initial publication, public release, branches, pull requests, merges and the
`Zapisz kopię na GitHub` request. `agents/github-agent.md` is the agent that carries it out. Both files come
from the AI Delivery Orchestrator Blueprint and are pinned in `orchestrator.lock`. Never edit them here.

At the start of every work session run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/sync-orchestrator.ps1`.
It pulls newer versions of the two files from the orchestrator's `main` branch by itself and keeps the pinned
version when the remote cannot be reached. When it updated the files, tell the owner in one line and commit
them first as `chore: update orchestrator files`. Review `git diff` of those files like any other change.

## Local environment

- Runtimes: Git, PowerShell and, for the generator or when `scripts/test_bootstrap_ci.py` is present,
  Python 3.11 or newer (`py -3 --version` or `python --version`).
- Missing tools on Windows: `winget install --id=Python.Python.3.11 -e`.
- Required workflow: `.github/workflows/ci.yml`. Pull request template: `.github/PULL_REQUEST_TEMPLATE.md`.


## Project creation and development

- Everything written into the repository is in English even when the owner speaks another language: README and other docs, code comments, commit messages, pull request titles and text, and the GitHub repository description.
