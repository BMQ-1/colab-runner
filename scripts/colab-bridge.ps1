<#
.SYNOPSIS
    Cross-platform Windows runner for google-colab-cli (Native-first with optional WSL2 fallback).
.DESCRIPTION
    Prefers native Windows `colab.exe` (zero WSL required, full stdin/stdout piping, native paths).
    Falls back cleanly to WSL2 if native `colab.exe` is not installed (or when -ForceWsl is passed).
    Includes ergonomic shortcuts (`doctor`, `login`, `train`, `cleanup`) and a built-in secret-upload guard.
#>
# Parse wrapper switches from raw $args so PowerShell never intercepts flags like --out, --verbose, or --debug.
$Check = $false
$ForceWsl = $false
$ColabArgs = @()
foreach ($rawArg in $args) {
    if ($rawArg -ieq "-Check") {
        $Check = $true
    } elseif ($rawArg -ieq "-ForceWsl") {
        $ForceWsl = $true
    } else {
        $ColabArgs += [string]$rawArg
    }
}

$ErrorActionPreference = "Stop"

function Test-BlockedSecretPath {
    param([string]$Candidate)
    if ([string]::IsNullOrWhiteSpace($Candidate)) { return $false }
    if ($Candidate.StartsWith("-")) { return $false }
    $leaf = [System.IO.Path]::GetFileName(($Candidate -replace '/', '\'))
    if ([string]::IsNullOrWhiteSpace($leaf)) { return $false }
    if ($leaf -ieq ".env.example") { return $false }

    $patterns = @(
        '^\.env(\..+)?$',
        'token.*\.json$',
        'credentials.*\.json$',
        'service[-_]?account.*\.json$',
        'client_secret.*\.json$',
        '.*secret.*',
        '\.(pem|key|p12|pfx)$',
        '^id_(rsa|ed25519)(\.pub)?$'
    )
    foreach ($pat in $patterns) {
        if ($leaf -match $pat) { return $true }
    }
    return $false
}

function Test-BlockedEnvAssignment {
    param([string]$Assignment, [string]$Cmd)
    if ($Assignment -notmatch '=') { return $false }
    $parts = $Assignment -split '=', 2
    $key = $parts[0].Trim()
    $val = $parts[1].Trim()
    if ($key -match '(?i)(secret|token|password|private_key|api_key)') {
        [Console]::Error.WriteLine("BLOCKED: Refusing to pass sensitive env var '$key' to 'colab $Cmd'")
        exit 2
    }
    foreach ($prefix in @('ghp_', 'gho_', 'github_pat_', 'AIza', 'GOCSPX-', 'sk-', '-----BEGIN')) {
        if ($val.StartsWith($prefix)) {
            [Console]::Error.WriteLine("BLOCKED: Refusing to pass token-like value in env var '$key' to 'colab $Cmd'")
            exit 2
        }
    }
    return $false
}

function Assert-NoSecretUpload {
    param([string[]]$Arguments)
    if (-not $Arguments -or $Arguments.Count -eq 0) { return }

    $cmd = $null
    $cmdIndex = -1
    for ($i = 0; $i -lt $Arguments.Count; $i++) {
        if (-not $Arguments[$i].StartsWith("-")) {
            $cmd = $Arguments[$i].ToLowerInvariant()
            $cmdIndex = $i
            break
        }
    }

    if ($cmd -notin @("upload", "run", "train", "exec", "install", "edit")) { return }

    for ($i = $cmdIndex + 1; $i -lt $Arguments.Count; $i++) {
        $arg = $Arguments[$i]
        if ($arg -eq "--env" -and $i + 1 -lt $Arguments.Count) {
            Test-BlockedEnvAssignment $Arguments[$i + 1] $cmd | Out-Null
            $i++
            continue
        }
        if ($arg.StartsWith("--env=")) {
            Test-BlockedEnvAssignment ($arg.Substring(6)) $cmd | Out-Null
            continue
        }
        if ($arg -in @("-f", "--file", "-r", "--requirement") -and $i + 1 -lt $Arguments.Count) {
            if (Test-BlockedSecretPath $Arguments[$i + 1]) {
                [Console]::Error.WriteLine("BLOCKED: Refusing to pass potential secret/credential file to 'colab $cmd': $($Arguments[$i + 1])")
                exit 2
            }
            $i++
            continue
        }
        if ($arg.StartsWith("-") -and $arg.Contains("=")) {
            $val = ($arg -split '=', 2)[1]
            if (Test-BlockedSecretPath $val) {
                [Console]::Error.WriteLine("BLOCKED: Refusing to pass potential secret/credential file to 'colab $cmd': $val")
                exit 2
            }
            continue
        }
        if (Test-BlockedSecretPath $arg) {
            [Console]::Error.WriteLine("BLOCKED: Refusing to pass potential secret/credential file to 'colab $cmd': $arg")
            exit 2
        }
    }
}

function Expand-ErgonomicCommand {
    param([string[]]$Arguments)
    if (-not $Arguments -or $Arguments.Count -eq 0) { return $Arguments }

    $first = $Arguments[0].ToLowerInvariant()
    $rest = if ($Arguments.Count -gt 1) { $Arguments[1..($Arguments.Count - 1)] } else { @() }

    switch ($first) {
        "login" {
            return @("usage") + $rest
        }
        "cleanup" {
            $hasSession = $false
            $hasAll = $false
            foreach ($a in $rest) {
                if ($a -in @("-s", "--session") -or $a.StartsWith("--session=")) { $hasSession = $true }
                if ($a -eq "--all") { $hasAll = $true }
            }
            if (-not $hasSession -and -not $hasAll) {
                [Console]::Error.WriteLine("Refused unscoped cleanup: pass `-s <session>` to stop one VM, or `--all` to stop every session on your account.")
                exit 1
            }
            return @("stop") + $rest
        }
        "train" {
            $hasTimeout = $false
            $hasAccel = $false
            foreach ($a in $rest) {
                if ($a -eq "--timeout" -or $a.StartsWith("--timeout=")) { $hasTimeout = $true }
                if ($a -in @("--gpu", "--tpu") -or $a.StartsWith("--gpu=") -or $a.StartsWith("--tpu=")) { $hasAccel = $true }
            }
            $prefix = @("run")
            if (-not $hasAccel) { $prefix += @("--gpu", "T4") }
            if (-not $hasTimeout) { $prefix += @("--timeout", "600") }
            return $prefix + $rest
        }
        default {
            return $Arguments
        }
    }
}

function Find-NativeColab {
    $cmd = Get-Command colab -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) {
        return $cmd.Source
    }
    $localBin = Join-Path $env:USERPROFILE ".local\bin\colab.exe"
    if (Test-Path -LiteralPath $localBin) {
        return $localBin
    }
    return $null
}

function Get-NativeAuthState {
    $dirs = @(
        (Join-Path $env:USERPROFILE ".config\colab-cli"),
        (Join-Path $env:APPDATA "colab-cli"),
        (Join-Path $env:LOCALAPPDATA "colab-cli")
    )
    foreach ($dir in $dirs) {
        if (Test-Path -LiteralPath $dir) {
            $hit = Get-ChildItem -LiteralPath $dir -File -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -match '(token|cred)' } |
                Select-Object -First 1
            if ($hit) { return "configured" }
        }
    }
    return "not_signed_in"
}

function ConvertTo-BashSingleQuoted {
    param([string]$Value)
    return "'" + ($Value -replace "'", "'`"'`"'") + "'"
}

function ConvertTo-WslPathIfLocal {
    param([string]$Arg)
    if ([string]::IsNullOrWhiteSpace($Arg) -or $Arg.StartsWith("-")) {
        return $Arg
    }

    $candidate = $Arg
    if ($Arg -match '^[A-Za-z]:[\\/]') {
        $candidate = $Arg
    } elseif ($Arg.Contains('\') -or (Test-Path -LiteralPath $Arg -ErrorAction SilentlyContinue)) {
        try {
            $candidate = [System.IO.Path]::GetFullPath($Arg)
        } catch {
            return $Arg
        }
    } else {
        return $Arg
    }

    if ($candidate -match '^[A-Za-z]:[\\/]') {
        $drive = $candidate.Substring(0, 1).ToLowerInvariant()
        $rest = ($candidate.Substring(2) -replace '\\', '/').TrimStart('/')
        return "/mnt/$drive/$rest"
    }
    return $Arg
}

function Invoke-WslBashPreservingStdio {
    param([string]$BashScript)
    $lf = $BashScript -replace "`r`n", "`n"
    $b64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($lf))
    # Pass script as positional arg $1 so stdin remains completely free for REPL/exec/SSH.
    & wsl -- bash -lc 'eval "$(printf %s "$1" | base64 -d)"' _ $b64
    return $LASTEXITCODE
}

# Check secret-upload guard BEFORE expanding shortcuts
Assert-NoSecretUpload -Arguments $ColabArgs

# Treat `doctor` as an alias for `-Check`
if ($ColabArgs -and $ColabArgs.Count -ge 1 -and $ColabArgs[0].ToLowerInvariant() -eq "doctor") {
    $Check = $true
}

# Route `doctor`, `setup`, `login`, `train`, `cleanup`, and all guarded commands through
# colab_engine.py when native colab.exe and python are available (single source of truth).
$enginePy = Join-Path $PSScriptRoot "colab_engine.py"
$nativeAvailable = if ($ForceWsl) { $false } else { [bool](Find-NativeColab) }
$engineCommands = @("doctor", "setup", "login", "train", "cleanup", "upload", "run", "exec", "install", "edit")
if ($nativeAvailable -and (Test-Path -LiteralPath $enginePy) -and (Get-Command python -ErrorAction SilentlyContinue)) {
    if ($Check) {
        & python $enginePy doctor
        exit $LASTEXITCODE
    }
    if ($ColabArgs -and $ColabArgs.Count -ge 1) {
        $firstLower = $ColabArgs[0].ToLowerInvariant()
        if ($firstLower -in $engineCommands) {
            & python $enginePy @ColabArgs
            exit $LASTEXITCODE
        }
    }
}

$expandedArgs = @(Expand-ErgonomicCommand -Arguments $ColabArgs)
$pathReady = if (Get-Command colab -ErrorAction SilentlyContinue) { "true" } else { "false" }

$nativeColab = if ($ForceWsl) { $null } else { Find-NativeColab }

if ($nativeColab) {
    if ($Check) {
        Write-Output "BACKEND=native"
        Write-Output "COLAB_BIN=$nativeColab"
        & $nativeColab version
        $verExit = $LASTEXITCODE
        Write-Output ("AUTH_STATE=" + (Get-NativeAuthState))
        Write-Output "PATH_READY=$pathReady"
        exit $verExit
    }

    if (-not $expandedArgs -or $expandedArgs.Count -eq 0) {
        & $nativeColab --help
        exit $LASTEXITCODE
    }

    & $nativeColab @expandedArgs
    exit $LASTEXITCODE
}

# Fallback: WSL2 backend (only used if native colab.exe is missing or -ForceWsl is passed)
if (-not (Get-Command wsl -ErrorAction SilentlyContinue)) {
    [Console]::Error.WriteLine("ERROR: Neither native 'colab.exe' nor WSL2 was found. Run scripts/install.ps1 -InstallCli to install native Windows colab.exe.")
    exit 127
}

$resolverSnippet = 'COLAB_BIN="$(command -v colab 2>/dev/null || true)"; if [ -z "$COLAB_BIN" ] && [ -x "$HOME/.local/bin/colab" ]; then COLAB_BIN="$HOME/.local/bin/colab"; fi; if [ -z "$COLAB_BIN" ]; then echo "ERROR: colab CLI not found in WSL. Run scripts/install.ps1 -InstallCli" >&2; exit 127; fi'

if ($Check) {
    $checkScript = @"
$resolverSnippet
echo "BACKEND=wsl2"
echo "COLAB_BIN=`$COLAB_BIN"
"`$COLAB_BIN" version
USAGE_OUT="`$(`"`$COLAB_BIN`" usage </dev/null 2>/dev/null || true)"
if echo "`$USAGE_OUT" | grep -q "Current balance:"; then
  echo "AUTH_STATE=signed_in"
  BAL="`$(echo "`$USAGE_OUT" | grep -m1 "Current balance:" | sed 's/.*Current balance:[[:space:]]*//')"
  [ -n "`$BAL" ] && echo "BALANCE=`$BAL"
else
  echo "AUTH_STATE=not_signed_in"
fi
if command -v colab >/dev/null 2>&1; then
  echo "PATH_READY=true"
else
  echo "PATH_READY=false"
fi
"@
    $code = Invoke-WslBashPreservingStdio $checkScript
    exit $code
}

if (-not $expandedArgs -or $expandedArgs.Count -eq 0) {
    $code = Invoke-WslBashPreservingStdio "$resolverSnippet`nexec `"`$COLAB_BIN`" --help"
    exit $code
}

$translated = @($expandedArgs | ForEach-Object { ConvertTo-BashSingleQuoted (ConvertTo-WslPathIfLocal $_) })
$argString = $translated -join " "
$runScript = "$resolverSnippet`nexec `"`$COLAB_BIN`" $argString"

$code = Invoke-WslBashPreservingStdio $runScript
exit $code
