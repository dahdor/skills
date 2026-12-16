# capture-frame-times.ps1 - wrap PresentMon into a CSV frame-time capture.
#
#   -Process Game.exe -Seconds 25 -Out C:\tmp\perf\before.csv
#
# PresentMon is passive (ETW) and does not affect the game. But it only produces
# meaningful numbers if the game is actually being played during the capture - a menu
# or a pause screen will look fine and tell you nothing. Verify the game is
# foreground first (see foreground-check.ps1) and confirm with the user that they
# are mid-session.
#
# Install if missing:  winget install Intel.PresentMon.Console

param(
    [Parameter(Mandatory = $true)]
    [string]$Process,
    [int]$Seconds = 25,
    [Parameter(Mandatory = $true)]
    [string]$Out,
    [switch]$Elevated
)

$ErrorActionPreference = 'Stop'

function Find-PresentMon {
    # 1. PATH
    $cmd = Get-Command presentmon.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    # 2. winget package location (versioned, so glob it)
    $roots = @(
        "$env:LOCALAPPDATA\Microsoft\WinGet\Packages",
        "$env:ProgramFiles\WindowsApps"
    )
    foreach ($r in $roots) {
        if (-not (Test-Path $r)) { continue }
        $hit = Get-ChildItem $r -Recurse -Filter 'presentmon.exe' -ErrorAction SilentlyContinue |
               Select-Object -First 1
        if ($hit) { return $hit.FullName }
    }

    # 3. AMD Software ships a build of it
    $amd = 'C:\Program Files\AMD\CNext\CNext\PresentMon-x64.exe'
    if (Test-Path $amd) { return $amd }

    return $null
}

$pm = Find-PresentMon
if (-not $pm) {
    Write-Host "PresentMon not found." -ForegroundColor Red
    Write-Host "Install it with:  winget install Intel.PresentMon.Console" -ForegroundColor Yellow
    Write-Host "Then re-run this script (a new shell may be needed for PATH)." -ForegroundColor Yellow
    exit 1
}
Write-Host "PresentMon: $pm" -ForegroundColor DarkGray

# is the target actually running?
$proc = Get-Process -Name ($Process -replace '\.exe$','') -ErrorAction SilentlyContinue
if (-not $proc) {
    Write-Host "Process '$Process' is not running. Start the game first." -ForegroundColor Red
    exit 1
}
Write-Host ("Target: {0} (pid {1})" -f $proc.ProcessName, $proc.Id) -ForegroundColor Cyan

# Warn if the target is not the foreground window - a minimised or background game
# renders differently and the capture will be unrepresentative.
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class FgWin {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    public static uint Pid() { uint p; GetWindowThreadProcessId(GetForegroundWindow(), out p); return p; }
}
"@ -ErrorAction SilentlyContinue
$fgPid = [FgWin]::Pid()
if ($fgPid -eq $proc.Id) {
    Write-Host "Target IS foreground - good." -ForegroundColor Green
} else {
    Write-Host "Target is NOT foreground (foreground pid $fgPid). If it is minimised the capture" -ForegroundColor Yellow
    Write-Host "will reflect an idle renderer, not gameplay. Alt-tab into the game first." -ForegroundColor Yellow
}

$outDir = Split-Path $Out -Parent
if ($outDir -and -not (Test-Path $outDir)) { $null = New-Item -ItemType Directory -Force -Path $outDir }

Write-Host ("Capturing {0}s of '{1}' -> {2}" -f $Seconds, $Process, $Out) -ForegroundColor Cyan
Write-Host "Make sure the user is actually playing right now." -ForegroundColor Yellow

# NB: do not name this $args - that is a PowerShell automatic variable.
# --stop_existing_session matters: if a previous capture died without cleaning up, its ETW
# session stays registered as "PresentMon" and every later capture fails with a confusing
# "trace session named PresentMon is already running" error. A stale session also sits there
# consuming resources in the background.
$pmArgs = @(
    '--stop_existing_session',
    '--process_name', $Process,
    '--output_file', $Out,
    '--timed', $Seconds,
    '--terminate_after_timed',
    '--no_console_stats'
)

# PresentMon always writes its elevation warning to stderr. With
# $ErrorActionPreference='Stop' PowerShell treats native stderr output as a terminating
# error and aborts before the capture completes - silently producing no CSV. Relax the
# preference around the native call only. ($PSNativeCommandUseErrorActionPreference is the
# PowerShell 7.3+ equivalent and must be handled too.)
$prevEAP = $ErrorActionPreference
$prevNative = $PSNativeCommandUseErrorActionPreference
$ErrorActionPreference = 'Continue'
$PSNativeCommandUseErrorActionPreference = $false
try {
    & $pm @pmArgs 2>&1 | ForEach-Object {
        $line = $_.ToString()
        # Surface errors and warnings. An over-narrow filter here once hid a
        # "session already running" error and made the failure look like a bad target.
        if     ($line -match '^\s*error:')   { Write-Host $line -ForegroundColor Red }
        elseif ($line -match '^\s*warning:') { Write-Host $line -ForegroundColor DarkYellow }
        elseif ($line -match 'Started|Stopped') { Write-Host $line -ForegroundColor DarkGray }
    }
} finally {
    $ErrorActionPreference = $prevEAP
    $PSNativeCommandUseErrorActionPreference = $prevNative
}

if (-not (Test-Path $Out)) {
    Write-Host "No CSV produced." -ForegroundColor Red
    Write-Host ""
    Write-Host "Most likely causes, in order:" -ForegroundColor Yellow
    Write-Host "  1. The target has no D3D swapchain (e.g. explorer.exe). Pick the game itself." -ForegroundColor Yellow
    Write-Host "  2. The target is owned by another account. Unelevated PresentMon cannot target" -ForegroundColor Yellow
    Write-Host "     SYSTEM processes such as dwm.exe, and reports them as '<unknown>'." -ForegroundColor Yellow
    Write-Host "     Re-run this script from an elevated PowerShell if you need one of those." -ForegroundColor Yellow
    Write-Host "  3. The process exited during the capture window." -ForegroundColor Yellow
    exit 1
}

$lines = (Get-Content $Out | Measure-Object -Line).Lines
Write-Host ""
Write-Host ("Wrote {0} lines ({1} frames) to {2}" -f $lines, ($lines - 1), $Out) -ForegroundColor Green
Write-Host ""
Write-Host "Analyse it with:" -ForegroundColor Cyan
Write-Host ("  python (Join-Path `$PSScriptRoot 'analyze-capture.py') `"$Out`"")
