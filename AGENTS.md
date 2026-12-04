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
| `deliverables/` | Current approved documents only | Only copies of an approved version |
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

1. `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check-structure.ps1`
2. Only when `scripts/test_bootstrap_ci.py` is present: `py -3 scripts/test_bootstrap_ci.py` (needs Python 3.11 or
   newer; writes temporary files only in the system temporary folder).

CI runs the secret scan and then the same checks.

## Agents

- `agents/github-agent.md`: Git and GitHub work under the rules below.

## Install a delivered project from a ZIP (AI-assisted)

One sentence from the owner is enough, for example "Install the project from this ZIP". It is the authorization
for a local-only installation, including every local operation listed under One authorization below; it never
authorizes publication. Do not ask for anything the archive answers.

When the owner asks to install a project from a ZIP, perform the following steps on the machine that holds the archive. Read this section directly from the ZIP before extracting it, and perform the installation as the agent delivered inside that ZIP: `agents/project-generator-agent.md` when the archive contains it, otherwise `agents/github-agent.md`. Read that definition from the archive too; never use an agent definition from outside the ZIP. Do not run the project generator to install an already delivered project.

1. Identify the exact source ZIP, project name and release version. The project name is the single enclosing folder in the ZIP, or without one the ZIP file name without its version suffix. The release version is the content of `TEMPLATE_VERSION`, or without that file the version in the ZIP file name. Ask the owner only if these are missing or contradict each other, or if it is unclear which ZIP is meant. Use the project name without the release suffix as the directory name. The destination is a direct sibling of the ZIP, not a subdirectory of another project.
2. Establish the installation authorization described below before extracting or changing the system. Test ZIP integrity and validate all entries before extracting: reject absolute paths, traversal, links, unsafe Windows paths and conflicting names (names that differ only by letter case, or a file and a folder with the same path). Record the original ZIP's SHA-256. Reject an existing destination (even if empty) and a parent that is inside a Git working tree. Never overwrite an installed project. Extract only into the newly created destination; strip a single enclosing project directory if present so that the project files are at the destination root. Verify that the extracted files match the ZIP's file list byte for byte, and read the project's instructions.
3. Execute the mandatory Environment and GitHub preflight below, then run every check listed under Checks, without skipping any. Initialize an independent Git repository on `main` in the project directory and create the initial commit only after the checks pass, with the message `chore: initialize <project name> from delivered ZIP v<version>`. Verify that `/release/` is ignored before staging any files. Use the project's own GitHub repository, never a shared monorepo. If remote publication is in scope, follow every step of Initial publication below; never overwrite a populated remote. Verify the CI run for the exact published commit and workflow before declaring remote success.
4. Only after all checks and operations required for the authorized installation scope have succeeded, create the project's local `release/` directory and move the original ZIP into it, retaining its original filename. Verify that Git ignores the planned archive path before moving the ZIP. Do not replace an existing archive. Verify that the destination ZIP has the recorded SHA-256, that the source ZIP is no longer present, and that Git ignores the archive. Keep the directory out of commits. Report the resulting project path, archive path, checks and remote status. A local-only installation does not imply remote verification.
5. On failure, stop and report the failed step, actual state and next recovery action. Do not archive the ZIP before successful verification; preserve the original archive (or its verified copy if the move has already occurred). Do not delete or overwrite an existing project or archive to recover. If local gates or required remote checks are not verified, do not report the installation as complete.

## One authorization for the installation scope (mandatory)

Apply this rule to ZIP installation, new project generation and initial publication of an existing local project. At the start, establish the exact scope (local-only or publication, destination, and, for publication, exact GitHub `owner/repository` and visibility). Read-only discovery may precede authorization. Obtain one explicit owner authorization in the current conversation covering all as-needed operations in that scope:

- Local extraction or generation, installation of missing Git, and of Python 3.11 when the generator is used or `scripts/test_bootstrap_ci.py` is present, with the supported package manager, local Git identity configuration using owner-provided details, quality gates, initial local Git commit and, for a delivered ZIP, its verified move to `release/`.
- If publication is explicitly included: installation of missing GitHub CLI and Gitleaks CLI 8.30.1, initiation of GitHub authentication and Git credential setup if needed, creation or use of the exact authorized empty repository with the stated visibility, configuration of required repository Actions secrets using authorized secret values, first push of `main` and verification of its CI run.

A single explicit authorization covering these operations is sufficient, including tools discovered missing later. Reuse authorization already given in the current conversation; ask only for missing scope or permission, in one consolidated request where possible. Do not request approval again merely because execution reaches another covered step. Do not infer publication authorization from a local installation request or infer an unspecified repository. Do not treat permission to configure a secret as possession of its value. Initiate interactive authentication or secure secret entry yourself; involve the owner only for information, identity confirmation, unavailable secrets, or mandatory platform approval prompts. Never bypass such prompts. Obtain separate explicit authorization for any out-of-scope operation; this installation authorization does not cover merging, deployment, force-push, deletion, overwriting an existing project or repository, or other unrelated changes. All existing quality and security gates still apply.

## Environment and GitHub preflight (mandatory, AI-executed)

The assistant owns execution, not just advice. Apply this preflight to ZIP installation, new project generation and initial publication of an existing local project. Reuse working tools and credentials; do not reinstall tools unnecessarily. Do not request GitHub access for a local-only installation. The parent projects directory is only a grouping directory, never a Git repository. Apply the one-authorization rule above before making changes; do not request GitHub authorization for a local-only scope.

1. Check executable availability and actual versions: `git --version`, the PowerShell version (`$PSVersionTable.PSVersion`) and, for the generator or when `scripts/test_bootstrap_ci.py` is present, `py -3 --version` (or `python --version`, 3.11 or newer); check `gh --version` and `gitleaks version` (must report 8.30.1) only when publication is authorized. Check Git identity with `git var GIT_COMMITTER_IDENT`; obtain missing name/email from the owner and configure locally where possible (or use process-scoped Git author/committer identity variables for the generator), never invent an identity.
2. On Windows, if a required tool is absent, use the existing installation authorization, then execute the applicable `winget install --id=Python.Python.3.11 -e`, `winget install --id=Git.Git -e`, `winget install --id=GitHub.cli -e`, or `winget install --id=Gitleaks.Gitleaks -e --version 8.30.1`. If Gitleaks is present but its version differs, obtain the pinned version under the same authorization using the supported package manager; never silently replace an unrelated tool. Check `winget --version` first. Use the supported package manager on other platforms within the same authorization. Refresh the terminal environment or open a new terminal as needed; recheck every installed tool and its version before continuing. Never silently change system settings, bypass an approval prompt, or report a tool installed solely on exit code. If installation is refused or fails, stop and report the exact blocker.
3. For publication, verify the exact authorized `owner/repository` and visibility; never infer the owner from the local grouping folder. Ensure `GH_HOST` is unset or `github.com`. Run `gh auth status --hostname github.com`. If not authenticated, initiate `gh auth login --hostname github.com` in an interactive terminal and let the owner complete the browser/device authorization. Recheck authentication. Under the existing publication authorization, configure Git credentials using `gh auth setup-git --hostname github.com` if needed. If permissions are insufficient for repository creation, Actions secrets (when a project explicitly needs them) or workflow publication, ask for the required permission, not a token in chat. Never print tokens, enable secret logging, or store credentials in project files.

### Initial publication (only with explicit authorization)

1. Complete all local quality gates and create the initial local commit. Verify the exact GitHub repository, visibility and existing authorization to create/use it and push `main`; do not ask for approval again if already covered. For a new remote, execute `gh repo create <owner>/<repo> --private --description "<description>"` (public only if explicitly requested). Do not use `--push`, `--source`, or initialize remote files. For an existing remote, verify it is the authorized repository. Never create a second repository to recover a failure.
2. Read `gh api --hostname github.com repos/<owner>/<repo>` and verify `full_name`, `owner.type` (`User` or `Organization`) and the authorized visibility. Stop if these cannot be verified. The mandatory Gitleaks CLI scan works for either owner type and requires no license key or repository secret. Before any push, verify `gitleaks version` reports 8.30.1 and run `gitleaks git --redact=100 --exit-code=1 "--log-opts=--all --full-history -m HEAD" .` from the repository. Stop on any nonzero exit; never bypass the scan or disclose detected secrets. A successful scan is not proof that no secret exists.
3. Verify `git ls-remote <authorized-url>` exits successfully and returns no refs; verify the URL identifies the authorized repository. If `origin` is absent, add it; if it differs, stop rather than replacing it without authorization. Confirm the branch is `main` and record `git rev-parse HEAD`. Only then execute `git push -u origin main`. Never force-push. Check `gh run list --repo <owner>/<repo> --workflow ci.yml --branch main --event push --commit <sha> --limit 1`; allow for delayed appearance, then watch the exact run with `gh run watch <id> --repo <owner>/<repo> --exit-status`. Confirm the run completed successfully. If no matching successful run can be verified, report remote verification as incomplete and do not archive the ZIP.
4. If interrupted after repository creation or a local commit, preserve both. Resume from the first unverified step after inspecting actual state, without rerunning the generator, recreating the remote, overwriting local files or blindly repeating a push. If refs already exist because a previous push succeeded, verify they match the authorized initial commit and verify its CI instead of republishing. If they differ, stop.

### Public portfolio release (separate explicit authorization)

Keep repositories private by default. Before changing a private repository to public, obtain explicit authorization for that exact repository and visibility change. Create a fresh mirror clone of the authorized remote in a temporary directory outside the project, verify that it contains the advertised refs, and run the pinned Gitleaks history scan above there (including all refs and HEAD). Stop if cloning, scanning or verification fails, or if the remote refs change after the scan. Verify the required CI on the intended published commit and review the material for non-secret private data, third-party rights and sensitive content before changing visibility. Do not assume a clean scan makes the content safe to publish. Never automatically make an existing repository public as part of installation.

## Project creation and development

- Do only what the owner asked. If a request is unclear or can be read two ways, ask before acting.
- Never push to `main` and never force-push. Work on a branch and open a pull request. (The one-time initial publication of a new project to its own empty repository, after explicit owner authorization, is the only exception.)
- Before every commit run the checks listed under Checks. Do not commit if anything fails.
- Everything written into the repository is in English even when the owner speaks another language: README and other docs, code comments, commit messages, pull request titles and text, and the GitHub repository description. Commits and pull requests use Conventional Commits (`feat:`, `fix:`, `chore:`) and carry no tool or vendor attribution lines.
- Never commit secrets. `.env` stays local; only `.env.example` is tracked.
- Merging, deleting files, branches or repositories, and anything else irreversible need the owner's explicit "yes" in the current conversation. A request to save a copy to GitHub, or any request that already says to merge, is that yes for squash-merging its own pull request after CI is green and deleting its working branch; do not ask again. If the owner asks to review first, wait.
- If any command fails: stop, say in plain words what failed and in what state the work was left, and what to do next. Never continue silently and never report success.
- Start work from `main`: first run `git remote -v`. If there is a remote, run `git switch main`, then `git pull --ff-only`. If it prints nothing, the project is local only: work on a branch from local `main`, run the checks and commit, and skip every pull, push and pull request step. Do not invent a remote. Publish only with the owner's explicit authorization for the exact `<owner>/<name>`, following the Environment and GitHub preflight and Initial publication procedure above.
- Create a branch with `git switch -c <type>/<short-name>`. When the work is done: commit. With a remote, then verify Gitleaks CLI 8.30.1 and run the history scan from Initial publication (install the scanner under explicit authorization if needed); only if it passes, run `git push -u origin <branch>`, run `gh pr create --title "<type>: <short summary>" --body-file <file>`, where `<file>` is a copy of `.github/PULL_REQUEST_TEMPLATE.md` outside the repository (for example in `$env:TEMP`) with the Summary filled in and only the boxes ticked that you verified, then run `gh pr checks --watch` and report the result. If `gh pr checks --watch` says "no checks reported", wait 15 seconds (`Start-Sleep -Seconds 15`) and run it once more; stop only if it fails again. Merge only when CI is green and the owner's yes covers it (otherwise ask for it then): run `gh pr merge --squash --delete-branch`, then `git switch main` and `git pull --ff-only`.
- When the owner asks to **save a copy to GitHub** (in Polish: "Zapisz kopię na GitHub"), follow the two rules above through to `main`: update `main`; if there are no changes to save, report that and create no empty branch or pull request; otherwise branch, check, commit, scan, push, open a pull request, wait for CI and, when it is green, squash-merge, delete the working branch, update local `main` and verify CI on `main`. This assigns no version numbers, tags or releases. The project needs a GitHub remote.
