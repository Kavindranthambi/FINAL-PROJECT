# Push THIRD EYE to your Git remote.
# Usage (run from D:\THIRD EYE\FINAL-PROJECT-main):
#   powershell -ExecutionPolicy Bypass -File git_push.ps1            # existing remote
#   powershell -ExecutionPolicy Bypass -File git_push.ps1 <repoUrl>  # new remote, e.g. https://github.com/you/third-eye.git
param(
    [string]$RemoteUrl = ""
)

$ErrorActionPreference = "Stop"
$repo = "D:\THIRD EYE\FINAL-PROJECT-main"
Set-Location $repo

if (-not (Test-Path "$repo\.git")) {
    Write-Host "==> Initializing repository"
    git init
}

if ($RemoteUrl -ne "") {
    git remote remove origin 2>$null
    git remote add origin $RemoteUrl
    Write-Host "==> Remote set: $RemoteUrl"
}

# Make sure an identity is configured (never writes global config)
$name = git config user.name
$email = git config user.email
if (-not $name -or -not $email) {
    Write-Host "ERROR: Set your identity first:"
    Write-Host "  git config user.name  ""Your Name"""
    Write-Host "  git config user.email ""you@example.com"""
    exit 1
}

git add -A
Write-Host "==> Files staged:"
git status --short

git commit -m "THIRD EYE: CCTV analytics engine (sprint 4) - chunked upload, dedup, async processing, progress sync, stale-job recovery, tests"
if ($LASTEXITCODE -ne 0) {
    Write-Host "WARNING: commit failed (possibly nothing to commit)"
}

$branch = git rev-parse --abbrev-ref HEAD
if ($RemoteUrl -ne "" -or (git remote) -match "origin") {
    Write-Host "==> Pushing $branch to origin..."
    git push -u origin $branch
    if ($LASTEXITCODE -eq 0) {
        Write-Host "PUSHED OK"
    }
} else {
    Write-Host "No remote configured. When ready:"
    Write-Host "  git remote add origin <your-repo-url>"
    Write-Host "  git push -u origin $branch"
}
