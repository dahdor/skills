param([int]$Seconds = 6)

function Get-CounterInstanceName {
    param([Parameter(Mandatory)][object]$Sample)
    if ($Sample.InstanceName) { return [string]$Sample.InstanceName }
    $parts = $Sample.Path -split '\\'
    $seg = if ($parts.Count -ge 2) { $parts[$parts.Count - 2] } else { '' }
    if ($seg -match '^[^()]+\((.+)\)$') { return $Matches[1] }
    return $seg
}

function Format-CommitLine {
    param(
        [double]$TotalVirtualKB,
        [double]$FreeVirtualKB,
        [double]$FreePhysicalKB,
        [double]$PageFileUsedMB
    )
    $usedGB = ($TotalVirtualKB - $FreeVirtualKB) / 1MB
    $limGB = $TotalVirtualKB / 1MB
    $pct = if ($limGB -gt 0) { $usedGB / $limGB * 100 } else { 0 }
    $freeMB = $FreePhysicalKB / 1KB
    return ("  commit {0,5:N1} / {1,5:N1} GB ({2,5:N1}%)   phys-avail {3,6:N0} MB   pagefile {4,6:N0} MB" -f `
        $usedGB, $limGB, $pct, $freeMB, $PageFileUsedMB)
}

if ($MyInvocation.InvocationName -eq '.') { return }
$ErrorActionPreference = 'Continue'

Write-Host ""
Write-Host "=== WHO IS FAULTING? (top page faulters) ===" -ForegroundColor Cyan

$c = Get-Counter -Counter '\Process(*)\Page Faults/sec' -SampleInterval 1 -MaxSamples $Seconds -ErrorAction SilentlyContinue
$agg = @{}
foreach ($s in $c) {
    foreach ($cs in $s.CounterSamples) {
        $inst = Get-CounterInstanceName -Sample $cs
        if (-not $inst -or $inst -in @('_total','idle','_Total','Idle')) { continue }
        if (-not $agg.ContainsKey($inst)) { $agg[$inst] = New-Object System.Collections.ArrayList }
        [void]$agg[$inst].Add($cs.CookedValue)
    }
}
$rows = foreach ($k in $agg.Keys) {
    $m = $agg[$k] | Measure-Object -Average -Maximum
    [pscustomobject]@{ Proc = $k; Avg = [int]$m.Average; Max = [int]$m.Maximum }
}
$total = ($rows | Measure-Object Avg -Sum).Sum
$rows | Sort-Object Avg -Descending | Select-Object -First 12 | ForEach-Object {
    $baseName = $_.Proc -replace '#\d+$', ''
    $p = Get-Process -Name $baseName -ErrorAction SilentlyContinue | Sort-Object WorkingSet64 -Descending | Select-Object -First 1
    $kb = [int]($_.Avg * 4)
    Write-Host ("  {0,10:N0} faults/s  ({1,7:N0} KB/s)  {2,-34} ws {3,6:N0} MB" -f `
        $_.Avg, $kb, $_.Proc, $(if ($p) { $p.WorkingSet64/1MB } else { 0 }))
}
Write-Host ("  {0,10:N0} faults/s  TOTAL across all processes" -f $total) -ForegroundColor Yellow

Write-Host ""
Write-Host "=== WSL / hypervisor context ===" -ForegroundColor Cyan
$v = Get-Process vmmemWSL -ErrorAction SilentlyContinue
if ($v) {
    Write-Host ("  vmmemWSL   ws {0,8:N0} MB   commit {1,8:N0} MB" -f ($v.WorkingSet64/1MB), ($v.PagedMemorySize64/1MB))
} else { Write-Host "  vmmemWSL not running" }

Write-Host ""
Write-Host "=== live commit trend (5 samples, 2s apart) ===" -ForegroundColor Cyan
for ($i = 0; $i -lt 5; $i++) {
    $os = Get-CimInstance Win32_OperatingSystem
    $pf = Get-CimInstance Win32_PageFileUsage -ErrorAction SilentlyContinue
    $pfUsed = if ($pf) { ($pf | Measure-Object CurrentUsage -Sum).Sum } else { 0 }
    Write-Host (Format-CommitLine -TotalVirtualKB $os.TotalVirtualMemorySize -FreeVirtualKB $os.FreeVirtualMemory -FreePhysicalKB $os.FreePhysicalMemory -PageFileUsedMB $pfUsed)
    if ($i -lt 4) { Start-Sleep -Seconds 2 }
}

Write-Host ""
Write-Host "=== Memory Compression state ===" -ForegroundColor Cyan
$mc = Get-Process -Name 'Memory Compression' -ErrorAction SilentlyContinue
$mm = Get-MMAgent -ErrorAction SilentlyContinue
if ($mm) {
    Write-Host ("  MMAgent MemoryCompression: {0}  PageCombining: {1}" -f $mm.MemoryCompression, $mm.PageCombining)
}
if ($mc) {
    Write-Host ("  Memory Compression process: ws {0:N0} MB" -f ($mc.WorkingSet64/1MB))
} elseif (-not $mm) {
    Write-Host "  Memory Compression process not visible (either disabled via MMAgent or folded into System; run Get-MMAgent elevated to verify)"
}
$sys = Get-Process -Name System -ErrorAction SilentlyContinue
if ($sys) {
    Write-Host ("  System process threads: {0}" -f $sys.Threads.Count)
}
