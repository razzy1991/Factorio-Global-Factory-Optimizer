#requires -Version 5.1
<#
.SYNOPSIS
Starts the GFOE planner: the Python backend, the web page and your browser.

.DESCRIPTION
Leave this window open while you plan. Press Ctrl+C here to stop both services.
Only processes started by this script are ever stopped.

If Windows blocks the script, run:
  powershell -ExecutionPolicy Bypass -File .\Start-GFOE.ps1

.PARAMETER NoBrowser
Start both services without opening the browser.

.PARAMETER Check
Start both services, confirm that they answer, stop them and exit.

.PARAMETER GameData
Plan with game data exported from your Factorio, instead of the built-in tables. Give the exported file.
See GAME_INTELLIGENCE.md. Without this option GFOE uses its built-in tables.

.PARAMETER Python
Python to use. By default the script tries python, then the py launcher.

.PARAMETER BackendPort
For automated tests. The page always looks for the backend on 8765.

.PARAMETER FrontendPort
For automated tests.
#>
[CmdletBinding()]
param(
    [switch]$NoBrowser,
    [switch]$Check,
    [string]$GameData,
    [string]$Python,
    [int]$BackendPort = 8765,
    [int]$FrontendPort = 8766
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$started = New-Object System.Collections.ArrayList
$pageUrl = "http://127.0.0.1:$FrontendPort"
$healthUrl = "http://127.0.0.1:$BackendPort/api/health"

function Write-Step([string]$text) { Write-Host "[GFOE] $text" }

# Runs Python and returns its exit code and combined output, without PowerShell wrapping stderr as errors.
function Invoke-Python([string]$exe, [string]$arguments) {
    $info = New-Object System.Diagnostics.ProcessStartInfo $exe, $arguments
    $info.WorkingDirectory = $root
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $process = [System.Diagnostics.Process]::Start($info)
    $errors = $process.StandardError.ReadToEndAsync()
    $text = $process.StandardOutput.ReadToEnd()
    $process.WaitForExit()
    [pscustomobject]@{ Code = $process.ExitCode; Out = $text.Trim(); Err = $errors.Result.Trim() }
}

function Find-Python {
    $candidates = @(
        if ($Python) { @{ Name = $Python; Prefix = '' } }
        else { @{ Name = 'python'; Prefix = '' }; @{ Name = 'py'; Prefix = '-3 ' } }
    )
    $found = @()
    foreach ($candidate in $candidates) {
        $command = Get-Command $candidate.Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $command) { continue }
        try {
            $probe = Invoke-Python $command.Path ($candidate.Prefix + '-c "import sys; print(sys.version.split()[0]); print(sys.executable)"')
        } catch { continue }
        # The Microsoft Store placeholder also answers to "python", but fails here.
        if ($probe.Code -ne 0) { continue }
        $version, $path = $probe.Out -split "\r?\n"
        if ([version]($version -replace '[^0-9.].*$') -ge [version]'3.11') {
            return [pscustomobject]@{ Path = $path; Version = $version }
        }
        $found += "$version at $path"
    }
    $detail = if ($found) { " Found only $($found -join ', ')." } else { '' }
    throw "Python 3.11 or newer was not found.$detail Install it from https://www.python.org/downloads/ with 'Add python.exe to PATH' ticked, or pass -Python with its full path."
}

function Test-Health {
    try { return (Invoke-RestMethod $healthUrl -UseBasicParsing -TimeoutSec 2).status -eq 'ok' } catch { return $false }
}

function Test-Page {
    try { return (Invoke-WebRequest $pageUrl -UseBasicParsing -TimeoutSec 2).Content -match 'GFOE' } catch { return $false }
}

# Python's web server can share a port that is already taken on Windows, so look before starting.
function Assert-PortFree([string]$name, [int]$port) {
    $owner = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $owner) {
        $probe = New-Object System.Net.Sockets.TcpListener ([System.Net.IPAddress]::Loopback), $port
        $probe.ExclusiveAddressUse = $true
        try { $probe.Start(); return } catch { } finally { $probe.Stop() }
        throw "$name port $port is already in use or reserved by Windows. Close the program using it, then try again."
    }
    $process = Get-Process -Id $owner.OwningProcess -ErrorAction SilentlyContinue
    $who = "$(if ($process) { $process.ProcessName } else { 'an unknown program' }), PID $($owner.OwningProcess)"
    $hint = if ($name -eq 'Backend' -and (Test-Health)) {
        "A GFOE backend is already running there. Use it at $pageUrl, or stop it with Ctrl+C in its own window."
    } elseif ($name -eq 'Frontend' -and (Test-Page)) {
        "The GFOE page is already being served there. Stop it with Ctrl+C in its own window."
    } else { 'Close that program, then try again.' }
    throw "$name port $port is already in use by $who. $hint This script did not stop it."
}

# Shares this window, so output stays visible and closing the window ends both services.
function Start-Service([string]$name, [string]$exe, [string]$arguments) {
    $info = New-Object System.Diagnostics.ProcessStartInfo $exe, $arguments
    $info.WorkingDirectory = $root
    $info.UseShellExecute = $false
    $process = [System.Diagnostics.Process]::Start($info)
    [void]$started.Add([pscustomobject]@{ Name = $name; Process = $process })
    Write-Step "Starting $($name.ToLower()) (PID $($process.Id))"
    $process
}

function Wait-Ready([string]$name, $process, [scriptblock]$ready, [string]$url) {
    $clock = [System.Diagnostics.Stopwatch]::StartNew()
    while ($clock.Elapsed.TotalSeconds -lt 30) {
        if ($process.HasExited) { throw "$name stopped during startup with exit code $($process.ExitCode). See its output above." }
        if (& $ready) { Write-Step "$name ready at $url"; return }
        Start-Sleep -Milliseconds 200
    }
    throw "$name did not answer at $url within 30 seconds. See its output above."
}

function Stop-Started {
    foreach ($item in $started) {
        $process = $item.Process
        try {
            # After Ctrl+C the services are already closing. Anything still open is ours to end.
            if (-not $process.WaitForExit($(if ($script:interrupted) { 3000 } else { 0 }))) {
                $process.Kill()
                [void]$process.WaitForExit(5000)
            }
        } catch [System.InvalidOperationException] { }
        Write-Step "Stopped $($item.Name.ToLower()) (PID $($process.Id))"
    }
}

$code = 1
$script:interrupted = $true
try {
    Write-Step "Folder $root"
    foreach ($needed in 'experimental/gfoe/api.py', 'experimental/gui/index.html') {
        if (-not (Test-Path -LiteralPath (Join-Path $root $needed))) {
            throw "This copy of GFOE is incomplete: $needed is missing. Keep Start-GFOE.ps1 in the repository root."
        }
    }
    $selected = ''
    if ($GameData) {
        # The backend starts in this script's folder, so settle a relative path here.
        $file = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($GameData)
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "The game data file $file was not found." }
        $selected = " --game-data `"$file`""
    }
    $found = Find-Python
    Write-Step "Python $($found.Version) at $($found.Path)"
    # GFOE needs only the standard library, so a failed import means a damaged Python or checkout.
    $import = Invoke-Python $found.Path '-B -c "import http.server, experimental.gfoe.api"'
    if ($import.Code -ne 0) {
        throw "The backend could not be loaded: $(($import.Err -split "\r?\n")[-1]). Update or re-download the repository, or reinstall Python."
    }
    Assert-PortFree 'Backend' $BackendPort
    Assert-PortFree 'Frontend' $FrontendPort

    $backend = Start-Service 'Backend' $found.Path "-B -m experimental.gfoe.api --port $BackendPort$selected"
    Wait-Ready 'Backend' $backend { Test-Health } $healthUrl
    $frontend = Start-Service 'Frontend' $found.Path "-m http.server $FrontendPort --bind 127.0.0.1 --directory experimental/gui"
    Wait-Ready 'Frontend' $frontend { Test-Page } $pageUrl

    if ($Check) {
        Write-Step 'Check passed'
        $code = 0
    } else {
        if (-not $NoBrowser) {
            try { Start-Process $pageUrl } catch { Write-Step "The browser did not open. Go to $pageUrl yourself." }
        }
        Write-Step "Running at $pageUrl. Keep this window open. Press Ctrl+C to stop."
        while (-not ($started | Where-Object { $_.Process.HasExited })) { Start-Sleep -Milliseconds 500 }
        $ended = $started | Where-Object { $_.Process.HasExited } | Select-Object -First 1
        throw "$($ended.Name) stopped unexpectedly with exit code $($ended.Process.ExitCode). See its output above."
    }
    $script:interrupted = $false
} catch {
    $script:interrupted = $false
    Write-Host "[GFOE] ERROR: $($_.Exception.Message)" -ForegroundColor Red
} finally {
    # Runs after Ctrl+C too.
    Stop-Started
}
exit $code
