# Verifies the blueprint structure. Exit 0: all conditions met. Exit 1: names what is missing.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$problems = New-Object System.Collections.Generic.List[string]

$folders = 'deliverables','versions','sources','examples','drafts'
$dirs = $folders + @('agents','.gemini','docs/adr','templates','scripts','.github/workflows')
$agents = @('agents/github-agent.md')
$files = @('AGENTS.md','CLAUDE.md','.gemini/settings.json','README.md','CHANGELOG.md','SOURCES.md','TEMPLATE_VERSION','.gitignore','LICENSE',
    '.env.example','docs/adr/0001-standard-tooling-and-offline-ci.md','templates/SPEC_TEMPLATE.md',
    'templates/VERSION_NOTES.md','scripts/check-structure.ps1','.github/workflows/ci.yml',
    '.github/PULL_REQUEST_TEMPLATE.md','orchestrator.lock','scripts/sync-orchestrator.ps1','deliverables/git-github.md')
# The template itself also carries the generator.
if (Test-Path -LiteralPath (Join-Path $root 'bootstrap.ps1')) {
    $agents += 'agents/project-generator-agent.md'
    $files += 'ARCHITECTURE.md','scripts/bootstrap_project.py','scripts/test_bootstrap_ci.py'
}
$files += $agents
$files += $folders | ForEach-Object { "$_/README.md" }

foreach ($d in $dirs) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $d) -PathType Container)) { $problems.Add("missing directory: $d") }
}
foreach ($f in $files) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $f) -PathType Leaf)) { $problems.Add("missing file: $f") }
}

function Test-Lines([string]$File, [string[]]$Patterns) {
    $path = Join-Path $root $File
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return }
    $text = [string](Get-Content -LiteralPath $path -Raw -Encoding UTF8)
    foreach ($p in $Patterns) {
        if ($text -cnotmatch $p) { $problems.Add("$File lacks: $p") }
    }
}
function Get-Headings([string]$Level, [string[]]$Titles) {
    foreach ($t in $Titles) { "(?m)^$Level $([regex]::Escape($t))\s*$" }
}

Test-Lines 'README.md' (Get-Headings '##' 'Project overview','Target LLM compatibility','Usage guide','Directory map')
Test-Lines 'CHANGELOG.md' (Get-Headings '###' 'Version delta','Architectural rationale','Resolved issues')
Test-Lines 'SOURCES.md' @((Get-Headings '##' 'Source index'), '(?m)^\| ID \| source \| location \| used in \|\s*$')
Test-Lines 'templates/SPEC_TEMPLATE.md' (Get-Headings '##' 'Roles','Constraints','I/O contracts','Failure handling')
Test-Lines 'CLAUDE.md' @('\A@AGENTS\.md\s*\z')
Test-Lines '.gemini/settings.json' @('"AGENTS\.md"')
foreach ($f in $agents) { Test-Lines $f (Get-Headings '##' 'Duties','Prohibitions','Tools') }

if ($problems.Count -gt 0) {
    $problems | ForEach-Object { Write-Output "[FAIL] $_" }
    Write-Output "RESULT: failed - $($problems.Count) problem(s)."
    exit 1
}
Write-Output "RESULT: structure check passed."
exit 0
