param([int]$Seconds = 12)
$ErrorActionPreference = 'Continue'

Write-Host ""
Write-Host "=== NVDisplay.Container: sustained behaviour over $Seconds s ===" -ForegroundColor Cyan
$procs = Get-Process -Name 'NVDisplay.Container' -ErrorAction SilentlyContinue
if (-not $procs) { Write-Host "  not running"; exit }

foreach ($p in $procs) {
    Write-Host ("  pid {0}  start {1}  threads {2}" -f $p.Id, $p.StartTime, $p.Threads.Count)
    Write-Host ("    private bytes {0,8:N0} MB   working set {1,8:N0} MB" -f ($p.PrivateMemorySize64/1MB), ($p.WorkingSet64/1MB))
}

Write-Host ""
Write-Host "  time   cpu%    pagefaults/s   privMB    wsMB"
$first = $procs | Select-Object -First 1
$prevCpu = $first.CPU
$prevT = Get-Date

for ($i = 0; $i -lt $Seconds; $i++) {
    Start-Sleep -Seconds 1
    $now = Get-Date
    $p = Get-Process -Id $first.Id -ErrorAction SilentlyContinue
    if (-not $p) { break }
    $cpuDelta = $p.CPU - $prevCpu
    $secs = ($now - $prevT).TotalSeconds
    $cpuPct = if ($secs -gt 0) { $cpuDelta / $secs * 100 } else { 0 }

    $fc = Get-Counter '\Process(nvdisplay.container)\Page Faults/sec' -SampleInterval 1 -MaxSamples 1 -ErrorAction SilentlyContinue
    $pf = if ($fc) { [int]$fc.CounterSamples[0].CookedValue } else { -1 }

    Write-Host ("  {0,4}s  {1,5:N1}%  {2,12:N0}   {3,7:N0}  {4,7:N0}" -f `
        $i, $cpuPct, $pf, ($p.PrivateMemorySize64/1MB), ($p.WorkingSet64/1MB))

    $prevCpu = $p.CPU
    $prevT = $now
}

Write-Host ""
Write-Host "=== the service hosting it ===" -ForegroundColor Cyan
$svc = Get-CimInstance Win32_Service -Filter "Name='NVDisplay.ContainerLocalSystem'" -ErrorAction SilentlyContinue
if ($svc) {
    Write-Host ("  {0}  state={1}  start={2}" -f $svc.Name, $svc.State, $svc.StartMode)
    Write-Host ("  path: {0}" -f $svc.PathName)
}

Write-Host ""
Write-Host "=== for comparison, other display-related processes ===" -ForegroundColor Cyan
foreach ($n in 'NVDisplay.Container','RadeonSoftware','AMDRSSrcExt','dwm','audiodg') {
    $pp = Get-Process -Name $n -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($pp) {
        $c2 = Get-Counter "\Process($n)\Page Faults/sec" -SampleInterval 1 -MaxSamples 1 -ErrorAction SilentlyContinue
        $f2 = if ($c2) { [int]$c2.CounterSamples[0].CookedValue } else { -1 }
        Write-Host ("  {0,-20} faults/s {1,10:N0}   priv {2,7:N0} MB   cpu {3,9:N1}s" -f $n, $f2, ($pp.PrivateMemorySize64/1MB), $pp.CPU)
    }
}
