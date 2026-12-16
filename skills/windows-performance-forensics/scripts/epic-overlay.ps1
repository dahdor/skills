# epic-overlay.ps1 - inspect and (optionally) prevent the Epic Online Services
# in-game overlay.
#
#   -Status    show footprint and WHO spawned the overlay
#   -Disable   rename the overlay renderer exes so they can't launch
#   -Restore   put them back
#
# WHY FILE-LEVEL: Epic does not expose a setting. Their own support doc states
# the EOS Overlay "is built into the game that you are playing and can't be
# removed or disabled." There is no toggle in the Launcher, which is why you
# can't find one. Renaming is the only lever.
#
# CAVEAT: Epic's updater re-verifies these files against
# .egstore\overlay.manifest. It re-downloads them on its update cycle, so the
# change is not permanent. Re-run -Disable after Epic updates.
#
# NOTE: the EOS_OVERLAY_DISABLE_VULKAN_WIN64 env var only disables the Vulkan
# layer, so it does nothing for DX11/DX12 games.

param(
    [ValidateSet('Status','Disable','Restore')]
    [string]$Mode = 'Status',
    [string]$Process = ''
)

$ErrorActionPreference = 'Continue'

# overlay renderer filenames (the process that actually appears in Task Manager)
$renderers = @(
    'EOSOverlayRenderer-Win64-Shipping.exe',
    'EOSOverlayRenderer-Win32-Shipping.exe'
)

function Get-OverlayDirs {
    $dirs = @()
    # new location (EOS service managed artifacts) - hash folder can change
    $managed = 'C:\Program Files (x86)\Epic Games\Epic Online Services\managedArtifacts'
    if (Test-Path $managed) {
        $dirs += Get-ChildItem $managed -Directory -ErrorAction SilentlyContinue |
                 Where-Object { Test-Path (Join-Path $_.FullName 'EOSOverlayRenderer-Win64-Shipping.exe') } |
                 ForEach-Object { $_.FullName }
    }
    # legacy launcher location
    $legacy = 'C:\Program Files\Epic Games\Launcher\Portal\Extras\Overlay'
    if (Test-Path $legacy) { $dirs += $legacy }
    return $dirs
}

function Get-Footprint {
    $e = Get-Process -ErrorAction SilentlyContinue |
         Where-Object { $_.ProcessName -match 'Epic|EOSOverlayRenderer' }
    if (-not $e) { return @{ Count = 0; MB = 0; OverlayMB = 0; LauncherRunning = $false } }
    $overlayMB = ($e | Where-Object { $_.ProcessName -eq 'EOSOverlayRenderer-Win64-Shipping' } |
                  Measure-Object WorkingSet64 -Sum).Sum
    @{
        Count           = $e.Count
        MB              = [int](($e | Measure-Object WorkingSet64 -Sum).Sum / 1MB)
        OverlayMB       = [int]($overlayMB / 1MB)
        LauncherRunning = [bool](Get-Process EpicGamesLauncher -ErrorAction SilentlyContinue)
        Procs           = $e
    }
}

switch ($Mode) {

    'Status' {
        Write-Host ""
        Write-Host "=== Epic footprint ===" -ForegroundColor Cyan
        $fp = Get-Footprint
        if ($fp.Count -eq 0) {
            Write-Host "  nothing Epic running" -ForegroundColor Green
        } else {
            $fp.Procs | Sort-Object ProcessName | ForEach-Object {
                Write-Host ("    {0,-42} pid {1,-7} {2,5} MB" -f $_.ProcessName, $_.Id, [int]($_.WorkingSet64/1MB))
            }
            Write-Host ""
            Write-Host ("  TOTAL           : {0,5} MB" -f $fp.MB) -ForegroundColor Yellow
            Write-Host ("  of which overlay: {0,5} MB" -f $fp.OverlayMB) -ForegroundColor Yellow
            Write-Host ("  Epic Launcher running: {0}" -f $fp.LauncherRunning)
            Write-Host ""
            if ($fp.OverlayMB -gt 0 -and -not $fp.LauncherRunning) {
                Write-Host "  >> Overlay is running WITHOUT the Launcher." -ForegroundColor Magenta
                Write-Host "     That means a GAME spawned it, not the Launcher." -ForegroundColor Magenta
                Write-Host "     Closing the Launcher will NOT stop it; use -Disable." -ForegroundColor Magenta
            } elseif ($fp.OverlayMB -gt 0) {
                Write-Host "  >> Overlay is a child of the Launcher. Quitting Epic" -ForegroundColor Green
                Write-Host "     Games Launcher frees all of it. No hack needed." -ForegroundColor Green
            }
        }
        Write-Host ""
        Write-Host "=== overlay files on disk ===" -ForegroundColor Cyan
        foreach ($d in Get-OverlayDirs) {
            Write-Host "  $d"
            foreach ($r in $renderers) {
                $p = Join-Path $d $r
                if (Test-Path $p)            { Write-Host "      [active]  $r" }
                elseif (Test-Path "$p.disabled") { Write-Host "      [DISABLED] $r" -ForegroundColor Yellow }
            }
        }
        if ($Process) {
            $procName = $Process -replace '\.exe$', ''
            Write-Host ""
            Write-Host "=== is $procName running? ===" -ForegroundColor Cyan
            if (Get-Process -Name $procName -ErrorAction SilentlyContinue) { Write-Host "  yes" } else { Write-Host "  no" }
        }
        Write-Host ""
    }

    'Disable' {
        if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
            Write-Host "Needs admin (Program Files). Re-run elevated." -ForegroundColor Red; exit 1
        }
        Write-Host ""
        Write-Host "Quitting the Epic Launcher first so handles are released..." -ForegroundColor DarkGray
        Get-Process EpicGamesLauncher -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Get-Process EOSOverlayRenderer-Win64-Shipping -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 3

        $n = 0
        foreach ($d in Get-OverlayDirs) {
            foreach ($r in $renderers) {
                $p = Join-Path $d $r
                if (Test-Path $p) {
                    try {
                        Rename-Item $p "$p.disabled" -Force -ErrorAction Stop
                        Write-Host "  disabled: $p" -ForegroundColor Green
                        $n++
                    } catch {
                        Write-Host "  FAILED  : $p  ($($_.Exception.Message))" -ForegroundColor Red
                    }
                }
            }
        }
        Write-Host ""
        Write-Host "  $n file(s) renamed. Restore with -Restore." -ForegroundColor Cyan
        Write-Host "  Epic's updater may re-download these; re-run -Disable if the overlay returns." -ForegroundColor DarkYellow
        Write-Host ""
    }

    'Restore' {
        if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
            Write-Host "Needs admin (Program Files). Re-run elevated." -ForegroundColor Red; exit 1
        }
        Write-Host ""
        $n = 0
        foreach ($d in Get-OverlayDirs) {
            foreach ($r in $renderers) {
                $p = Join-Path $d "$r.disabled"
                if (Test-Path $p) {
                    try {
                        Rename-Item $p (Join-Path $d $r) -Force -ErrorAction Stop
                        Write-Host "  restored: $r" -ForegroundColor Green
                        $n++
                    } catch {
                        Write-Host "  FAILED  : $r  ($($_.Exception.Message))" -ForegroundColor Red
                    }
                }
            }
        }
        Write-Host ""
        Write-Host "  $n file(s) restored." -ForegroundColor Cyan
        Write-Host ""
    }
}
