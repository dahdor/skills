# Under-load snapshot: what is actually fighting the target process right now.
param(
    [int]$Seconds = 8,
    [string]$Process = ''
)

$ErrorActionPreference = 'Continue'

function Sect($t) { Write-Host ""; Write-Host "=== $t ===" -ForegroundColor Cyan }

Sect "MEMORY / PAGING"
$os = Get-CimInstance Win32_OperatingSystem
$c = Get-Counter -Counter @(
    '\Memory\Available MBytes',
    '\Memory\Committed Bytes',
    '\Memory\Commit Limit',
    '\Memory\Pages Input/sec',
    '\Memory\Page Reads/sec',
    '\Memory\Page Writes/sec',
    '\Paging File(_Total)\% Usage',
    '\Memory\Standby Cache Normal Priority Bytes'
) -SampleInterval 1 -MaxSamples $Seconds -ErrorAction SilentlyContinue
$agg = @{}
foreach ($s in $c) { foreach ($cs in $s.CounterSamples) {
    $k = ($cs.Path -split '\\\\')[-1]
    if (-not $agg[$k]) { $agg[$k] = @() }
    $agg[$k] += $cs.CookedValue
} }
foreach ($k in ($agg.Keys | Sort-Object)) {
    $m = $agg[$k] | Measure-Object -Average -Maximum
    $unit = if ($k -match 'MBytes') { 'MB' } elseif ($k -match 'Bytes') { 'GB' } elseif ($k -match 'sec') { '/s' } else { '%' }
    $avg = $m.Average; $max = $m.Maximum
    if ($k -match 'Bytes$') { $avg = $avg/1GB; $max = $max/1GB }
    Write-Host ("  {0,-46} avg {1,10:N2} {2}   max {3,10:N2} {4}" -f $k, $avg, $unit, $max, $unit)
}
$pf = Get-CimInstance Win32_PageFileUsage
Write-Host ("  Pagefile allocated {0} MB / in use {1} MB / peak {2} MB" -f $pf.AllocatedBaseSize, $pf.CurrentUsage, $pf.PeakUsage)

Sect "CPU CONTENTION"
$cpu = Get-Counter @('\Processor Information(_Total)\% Processor Time','\System\Processor Queue Length') -SampleInterval 1 -MaxSamples $Seconds -ErrorAction SilentlyContinue
foreach ($s in $cpu) { foreach ($cs in $s.CounterSamples) {
    $n = ($cs.Path -split '\\\\')[-1]
    if ($n -match 'Processor Time') { $script:pt = @($script:pt) + $cs.CookedValue }
    if ($n -match 'Queue Length')    { $script:ql = @($script:ql) + $cs.CookedValue }
} }
if ($pt) { Write-Host ("  total CPU   avg {0,6:N1}%  max {1,6:N1}%" -f ($pt|Measure-Object -Average).Average, ($pt|Measure-Object -Maximum).Maximum) }
if ($ql) { Write-Host ("  run queue   avg {0,6:N2}   max {1,6:N2}   (>~2 per core = contention)" -f ($ql|Measure-Object -Average).Average, ($ql|Measure-Object -Maximum).Maximum) }

if ($Process) {
    $procName = $Process -replace '\.exe$', ''
    Sect "TARGET PROCESS ($procName)"
    $target = Get-Process -Name $procName -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($target) {
        Write-Host ("  pid {0}   working set {1:N0} MB   commit {2:N0} MB" -f $target.Id, ($target.WorkingSet64/1MB), ($target.PagedMemorySize64/1MB))
        Write-Host ("  priority {0}   affinity 0x{1:X}   threads {2}" -f $target.PriorityClass, $target.ProcessorAffinity, $target.Threads.Count)
        $w = Get-CimInstance Win32_Process -Filter "ProcessId=$($target.Id)"
        Write-Host ("  path: {0}" -f $w.ExecutablePath)
    } else { Write-Host "  $procName NOT running" -ForegroundColor Yellow }
}

Sect "TOP 15 BY MEMORY"
Get-Process | Sort-Object PagedMemorySize64 -Descending | Select-Object -First 15 | ForEach-Object {
    Write-Host ("  {0,8:N0} MB  {1,-32} pid {2}" -f ($_.PagedMemorySize64/1MB), $_.ProcessName, $_.Id)
}

Sect "TOP 12 BY CPU (delta over $Seconds s)"
$a = Get-Process | Select-Object Id, ProcessName, CPU
Start-Sleep -Seconds $Seconds
$b = Get-Process | Select-Object Id, ProcessName, CPU
$h = @{}; $b | ForEach-Object { $h[$_.Id] = $_.CPU }
$a | ForEach-Object {
    if ($h.ContainsKey($_.Id)) {
        [pscustomobject]@{ Name = $_.ProcessName; Id = $_.Id; Delta = [math]::Round(($h[$_.Id] - $_.CPU), 2) }
    }
} | Sort-Object Delta -Descending | Select-Object -First 12 | ForEach-Object {
    Write-Host ("  {0,7:N2}s  {1,-32} pid {2}" -f $_.Delta, $_.Name, $_.Id)
}

Sect "GPU"
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    Write-Host (nvidia-smi --query-gpu=name,power.draw,power.limit,temperature.gpu,clocks.gr,clocks.mem,utilization.gpu,utilization.memory,memory.used,memory.total --format=csv,noheader | Out-String)
    Write-Host "  --- throttle reasons ---"
    nvidia-smi -q -d PERFORMANCE 2>&1 | Select-String 'SW Power Cap|HW Thermal|SW Thermal|Board Limit|Reliability|HW Slowdown' | ForEach-Object { "    $($_.ToString().Trim())" }
}
Write-Host "  --- who else is on the GPU (dedicated MB) ---"
$gm = Get-Counter '\GPU Process Memory(*)\Dedicated Usage' -ErrorAction SilentlyContinue
$gm.CounterSamples | Where-Object { $_.CookedValue -gt 30MB } | Sort-Object CookedValue -Descending | Select-Object -First 8 | ForEach-Object {
    if ($_.InstanceName -match 'pid_(\d+)') {
        $p = (Get-Process -Id $Matches[1] -ErrorAction SilentlyContinue).ProcessName
        Write-Host ("    {0,7:N0} MB  {1}" -f ($_.CookedValue/1MB), $p)
    }
}

Sect "EPIC OVERLAY (the open question)"
$ep = Get-Process | Where-Object { $_.ProcessName -match 'Epic|EOSOverlay' }
if ($ep) {
    $ov = $ep | Where-Object { $_.ProcessName -match 'EOSOverlayRenderer' }
    Write-Host ("  Epic total: {0:N0} MB   overlay: {1:N0} MB" -f (($ep|Measure-Object WorkingSet64 -Sum).Sum/1MB), (($ov|Measure-Object WorkingSet64 -Sum).Sum/1MB))
    $lr = [bool](Get-Process EpicGamesLauncher -ErrorAction SilentlyContinue)
    Write-Host ("  EpicGamesLauncher running: {0}" -f $lr)
    if ($ov -and -not $lr) { Write-Host "  >> GAME SPAWNED IT (no Launcher present) - use epic-overlay.ps1 -Mode Disable" -ForegroundColor Magenta }
    elseif ($ov) { Write-Host "  >> still Launcher-driven" -ForegroundColor Green }
} else { Write-Host "  nothing Epic running - overlay did NOT spawn" -ForegroundColor Green }

Sect "DISPLAY"
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    Write-Host (nvidia-smi --query-gpu=display_active,display_mode --format=csv,noheader 2>&1 | Out-String)
}
Get-CimInstance Win32_VideoController | ForEach-Object { Write-Host ("  {0,-40} {1} Hz" -f $_.Name, $_.CurrentRefreshRate) }
