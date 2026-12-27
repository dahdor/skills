param([int]$Seconds = 8)

function Format-KernelBurnMetric {
    param(
        [Parameter(Mandatory)][string]$Key,
        [double]$Average,
        [double]$Maximum
    )
    $avg = $Average
    $max = $Maximum
    if ($Key -match 'MBytes') {
        $u = 'MB'
    } elseif ($Key -match 'Bytes') {
        $avg = $avg / 1GB
        $max = $max / 1GB
        $u = 'GB'
    } elseif ($Key -match 'Faults') {
        $u = '/s'
    } else {
        $u = '%'
    }
    return ("  {0,-44} avg {1,10:N2} {2}   max {3,10:N2} {4}" -f $Key, $avg, $u, $max, $u)
}

if ($MyInvocation.InvocationName -eq '.') { return }
$ErrorActionPreference = 'Continue'

Write-Host ""
Write-Host "=== who owns the privileged time? ===" -ForegroundColor Cyan
$c = Get-Counter -Counter @(
    '\Process(System)\% Processor Time',
    '\Process(Idle)\% Processor Time',
    '\Process(Memory Compression)\% Processor Time',
    '\Memory\Page Faults/sec',
    '\Memory\Transition Faults/sec',
    '\Memory\Demand Zero Faults/sec',
    '\Memory\Available MBytes',
    '\Memory\Free & Zero Page List Bytes',
    '\Memory\Modified Page List Bytes',
    '\Memory\Standby Cache Core Bytes'
) -SampleInterval 1 -MaxSamples $Seconds -ErrorAction SilentlyContinue

$agg = @{}
foreach ($s in $c) {
    foreach ($cs in $s.CounterSamples) {
        $parts = $cs.Path -split '\\'
        $k = $parts[$parts.Count - 1]
        if ($k -eq '_Total' -or $k -eq '') { continue }
        $inst = if ($parts.Count -ge 2) { $parts[$parts.Count - 2] } else { '' }
        $key = if ($inst) { "$inst\$k" } else { $k }
        if (-not $agg.ContainsKey($key)) { $agg[$key] = New-Object System.Collections.ArrayList }
        [void]$agg[$key].Add($cs.CookedValue)
    }
}
foreach ($k in ($agg.Keys | Sort-Object)) {
    $m = $agg[$k] | Measure-Object -Average -Maximum
    Write-Host (Format-KernelBurnMetric -Key $k -Average $m.Average -Maximum $m.Maximum)
}

Write-Host ""
Write-Host "=== is it memory-management thrash? ===" -ForegroundColor Cyan
$os = Get-CimInstance Win32_OperatingSystem
$availMB = $os.FreePhysicalMemory/1KB
$commitUsed = ($os.TotalVirtualMemorySize - $os.FreeVirtualMemory)/1MB
$commitLimit = $os.TotalVirtualMemorySize/1MB
Write-Host ("  physical unallocated (Win32) : {0,8:N0} MB" -f $availMB)
Write-Host ("  commit                       : {0,8:N2} / {1:N2} GB  ({2:N1}%)" -f $commitUsed, $commitLimit, ($commitUsed/$commitLimit*100))
Write-Host ""
Write-Host "  Interpretation:" -ForegroundColor DarkGray
Write-Host "   - High 'Transition Faults'  = pages being re-mapped from the standby list (cheap-ish)" -ForegroundColor DarkGray
Write-Host "   - High 'Page Reads/sec'     = pulling pages back OFF DISK (expensive, causes stutter)" -ForegroundColor DarkGray
Write-Host "   - High 'Modified Page List' = dirty pages waiting to be written out" -ForegroundColor DarkGray

Write-Host ""
Write-Host "=== biggest RAM holders right now ===" -ForegroundColor Cyan
Get-Process | Sort-Object PagedMemorySize64 -Descending | Select-Object -First 14 | ForEach-Object {
    Write-Host ("  {0,8:N0} MB commit  {1,8:N0} MB resident  {2}" -f ($_.PagedMemorySize64/1MB), ($_.WorkingSet64/1MB), $_.ProcessName)
}
