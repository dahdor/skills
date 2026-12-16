param([int]$Seconds = 6)
$ErrorActionPreference = 'Continue'

Write-Host ""
Write-Host "=== CPU ACCOUNTING: where is the CPU actually going? ===" -ForegroundColor Cyan
$counters = @(
    '\Processor Information(_Total)\% Processor Time',
    '\Processor Information(_Total)\% User Time',
    '\Processor Information(_Total)\% Privileged Time',
    '\Processor Information(_Total)\% Interrupt Time',
    '\Processor Information(_Total)\% DPC Time',
    '\System\Context Switches/sec',
    '\System\Processor Queue Length'
)
$c = Get-Counter -Counter $counters -SampleInterval 1 -MaxSamples $Seconds -ErrorAction SilentlyContinue
$agg = @{}
foreach ($s in $c) {
    foreach ($cs in $s.CounterSamples) {
        $parts = $cs.Path -split '\\'
        $k = $parts[$parts.Count - 1]
        if (-not $agg.ContainsKey($k)) { $agg[$k] = New-Object System.Collections.ArrayList }
        [void]$agg[$k].Add($cs.CookedValue)
    }
}
foreach ($k in $agg.Keys) {
    $m = $agg[$k] | Measure-Object -Average -Maximum
    Write-Host ("  {0,-32} avg {1,12:N2}   max {2,12:N2}" -f $k, $m.Average, $m.Maximum)
}
$user = ($agg['% User Time'] | Measure-Object -Average).Average
$priv = ($agg['% Privileged Time'] | Measure-Object -Average).Average
$intr = ($agg['% Interrupt Time'] | Measure-Object -Average).Average
$dpc  = ($agg['% DPC Time'] | Measure-Object -Average).Average
if ($user -and $priv) {
    Write-Host ""
    Write-Host ("  user {0:N1}%  +  privileged {1:N1}%   (of which interrupt {2:N2}%, DPC {3:N2}%)" -f $user, $priv, $intr, $dpc)
    if ($priv -gt 25) { Write-Host "  >> HIGH KERNEL TIME - driver/DPC overhead, not app work." -ForegroundColor Yellow }
}

Write-Host ""
Write-Host "=== kernel/system pseudo-processes ===" -ForegroundColor Cyan
foreach ($n in 'System','Registry','Memory Compression') {
    $p = Get-Process $n -ErrorAction SilentlyContinue
    if ($p) { Write-Host ("  {0,-20} cpu {1,10:N1}s  threads {2,4}  ws {3:N0} MB" -f $p.ProcessName, $p.CPU, $p.Threads.Count, ($p.WorkingSet64/1MB)) }
}

Write-Host ""
Write-Host "=== per-logical-core ===" -ForegroundColor Cyan
$pc = Get-Counter '\Processor Information(*)\% Processor Time' -SampleInterval 1 -MaxSamples 1 -ErrorAction SilentlyContinue
$pc.CounterSamples | Where-Object { $_.InstanceName -notmatch '_Total' } | Sort-Object { [int](($_.InstanceName -split ',')[-1]) } | ForEach-Object {
    $n = ($_.InstanceName -split ',')[-1]
    Write-Host ("    cpu {0,-3} {1,6:N1}%  {2}" -f $n, $_.CookedValue, ('#' * [int]($_.CookedValue / 5)))
}

Write-Host ""
Write-Host "=== TOP 10 CPU by process (10s delta, includes idle-ish) ===" -ForegroundColor Cyan
$a = Get-Process | Select-Object Id, ProcessName, CPU
Start-Sleep -Seconds 10
$b = Get-Process | Select-Object Id, ProcessName, CPU
$h = @{}; foreach ($p in $b) { $h[$p.Id] = $p.CPU }
$rows = foreach ($p in $a) {
    if ($h.ContainsKey($p.Id)) {
        [pscustomobject]@{ Name = $p.ProcessName; Id = $p.Id; Delta = [math]::Round(($h[$p.Id] - $p.CPU), 2) }
    }
}
$sum = ($rows | Measure-Object Delta -Sum).Sum
$rows | Sort-Object Delta -Descending | Select-Object -First 10 | ForEach-Object {
    Write-Host ("  {0,7:N2}s  {1,-36} pid {2}" -f $_.Delta, $_.Name, $_.Id)
}
$cores = 12
Write-Host ""
Write-Host ("  sum of ALL process CPU over 10s : {0:N2} core-seconds" -f $sum)
Write-Host ("  = {0:N2} cores busy  = {1:N1}% of {2} logical CPUs" -f ($sum/10), (($sum/10)/$cores*100), $cores)
Write-Host "  (compare to the % Processor Time figure above)"
