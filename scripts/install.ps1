<#
.SYNOPSIS
    Installs the colab-runner Antigravity plugin on Windows.
.DESCRIPTION
    Copies the plugin bundle into %USERPROFILE%\.gemini\config\plugins\colab-runner,
    creates a convenient global `colab-runner.cmd` shim in %USERPROFILE%\.local\bin,
    and ensures %USERPROFILE%\.local\bin is on User PATH (idempotent).
    Pass -InstallCli to install native Windows google-colab-cli (via uv + isolated Python 3.12).
    Pass -UseWsl with -InstallCli if you explicitly prefer installing inside WSL2.
#>
[CmdletBinding()]
param(
    [switch]$InstallCli,
    [switch]$UseWsl
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Path $PSScriptRoot -Parent
$destDir = Join-Path $env:USERPROFILE ".gemini\config\plugins\colab-runner"
$localBin = Join-Path $env:USERPROFILE ".local\bin"

Write-Host "Installing colab-runner plugin to: $destDir"
if (-not (Test-Path -LiteralPath $destDir)) {
    New-Item -ItemType Directory -Path $destDir -Force | Out-Null
}

Get-ChildItem -LiteralPath $repoRoot -Force | Where-Object { $_.Name -notin @(".git", ".github", "tests", "__pycache__") } | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $destDir -Recurse -Force
}

# Remove any stale dev/cache folders in the installed plugin copy
Get-ChildItem -LiteralPath $destDir -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
$installedTests = Join-Path $destDir "tests"
if (Test-Path -LiteralPath $installedTests) {
    Remove-Item -LiteralPath $installedTests -Recurse -Force
}

if (-not (Test-Path -LiteralPath $localBin)) {
    New-Item -ItemType Directory -Path $localBin -Force | Out-Null
}

# Create global `colab-runner.cmd` shim for ergonomic bare CLI usage
$shimPath = Join-Path $localBin "colab-runner.cmd"
$bridgePath = Join-Path $destDir "scripts\colab-bridge.ps1"
$shimContent = "@echo off`r`npowershell -NoProfile -ExecutionPolicy Bypass -File `"$bridgePath`" %*`r`n"
Set-Content -LiteralPath $shimPath -Value $shimContent -Encoding ASCII

# Copy friendly double-clickable setup wizard (stays open with `pause`)
$setupSrc = Join-Path $destDir "scripts\Colab Runner Setup.cmd"
$setupDest = Join-Path $localBin "Colab Runner Setup.cmd"
if (Test-Path -LiteralPath $setupSrc) {
    Copy-Item -LiteralPath $setupSrc -Destination $setupDest -Force
}

# Add %USERPROFILE%\.local\bin to User PATH idempotently
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$entries = @()
if (-not [string]::IsNullOrWhiteSpace($userPath)) {
    $entries = @($userPath -split ";" | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
}
$alreadyInPath = $entries | Where-Object { $_.TrimEnd("\") -ieq $localBin.TrimEnd("\") }
if (-not $alreadyInPath) {
    $entries += $localBin
    [Environment]::SetEnvironmentVariable("Path", ($entries -join ";"), "User")
    Write-Host "Added $localBin to User PATH."
}

if ($InstallCli) {
    if ($UseWsl) {
        if (-not (Get-Command wsl -ErrorAction SilentlyContinue)) {
            throw "WSL is not available. Remove -UseWsl to install native Windows colab.exe instead."
        }
        Write-Host "Installing google-colab-cli inside WSL2..."
        & wsl -- bash -lc 'if command -v uv >/dev/null 2>&1; then uv tool install --python 3.12 google-colab-cli; elif [ -x "$HOME/.local/bin/uv" ]; then "$HOME/.local/bin/uv" tool install --python 3.12 google-colab-cli; else pip3 install --user google-colab-cli; fi'
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to install google-colab-cli inside WSL2 (exit code $LASTEXITCODE)."
        }
    } else {
        $uvBin = Get-Command uv -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
        if (-not $uvBin) {
            $cand = Join-Path $localBin "uv.exe"
            if (Test-Path -LiteralPath $cand) { $uvBin = $cand }
        }
        if (-not $uvBin) {
            Write-Host "Installing uv (native Windows)..."
            powershell -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
            $uvBin = Join-Path $localBin "uv.exe"
            if (-not (Test-Path -LiteralPath $uvBin)) {
                throw "uv installation completed but uv.exe was not found at $uvBin"
            }
        }
        Write-Host "Installing native Windows google-colab-cli (isolated Python 3.12 via uv)..."
        & $uvBin tool install --python 3.12 google-colab-cli
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to install native google-colab-cli (exit code $LASTEXITCODE)."
        }
    }
}

Write-Host "Installed colab-runner plugin successfully."
Write-Host "  CLI shim : $shimPath"
Write-Host "Next steps:"
Write-Host "  1. Enable 'Colab Runner' in Antigravity Customizations / Plugins."
Write-Host "  2. Run: colab-runner doctor   (in a new terminal)"
Write-Host "  3. Sign in once: colab-runner login"
