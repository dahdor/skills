param([int]$Seconds = 6)
$ErrorActionPreference = 'Continue'

Write-Host ""
Write-Host "=== WHO IS FAULTING? (top page faulters) ===" -ForegroundColor Cyan

$c = Get-Counter -Counter '\Process(*)\Page Faults/sec' -SampleInterval 1 -MaxSamples $Seconds -ErrorAction SilentlyContinue
$agg = @{}
foreach ($s in $c) {
    foreach ($cs in $s.CounterSamples) {
        $parts = $cs.Path -split '\\'
        $inst = $parts[$parts.Count - 2]
        if ($inst -in @('_total','idle','_Total','Idle')) { continue }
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
    $p = Get-Process -Name $_.Proc -ErrorAction SilentlyContinue | Select-Object -First 1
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
    $used = ($os.TotalVirtualMemorySize - $os.FreeVirtualMemory)/1MB
    $lim = $os.TotalVirtualMemorySize/1MB
    $free = $os.FreePhysicalMemory/1KB
    $pf = Get-CimInstance Win32_PageFileUsage
    Write-Host ("  commit {0,7:N0} / {1:N0} MB ({2,5:N1}%)   phys-avail {3,6:N0} MB   pagefile {4,6:N0} MB" -f `
        $used, $lim, ($used/$lim*100), $free, $pf.CurrentUsage)
    if ($i -lt 4) { Start-Sleep -Seconds 2 }
}

Write-Host ""
Write-Host "=== Memory Compression state ===" -ForegroundColor Cyan
$mc = Get-Process -Name 'Memory Compression' -ErrorAction SilentlyContinue
if ($mc) {
    Write-Host ("  Memory Compression process: ws {0:N0} MB" -f ($mc.WorkingSet64/1MB))
} else {
    Write-Host "  (no separate 'Memory Compression' process visible - folded into System on this build)"
}
$sys = Get-Process -Name System -ErrorAction SilentlyContinue
if ($sys) {
    Write-Host ("  System process threads: {0}" -f $sys.Threads.Count)
}
