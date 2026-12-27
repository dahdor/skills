$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'who-faults.ps1')
. (Join-Path $PSScriptRoot 'kernel-burn.ps1')

$failures = 0
function Assert-Equal($Actual, $Expected, $Label) {
    if ($Actual -ne $Expected) {
        Write-Host "FAIL [$Label]: expected '$Expected', got '$Actual'" -ForegroundColor Red
        $script:failures++
    } else {
        Write-Host "PASS [$Label]"
    }
}

# who-faults: instance extraction from CounterSample
Assert-Equal (Get-CounterInstanceName ([pscustomobject]@{ InstanceName = '_total'; Path = '\\HOST\process(_total)\page faults/sec' })) '_total' 'uses InstanceName when present'
Assert-Equal (Get-CounterInstanceName ([pscustomobject]@{ InstanceName = ''; Path = '\\HOST\process(chrome#2)\page faults/sec' })) 'chrome#2' 'parses process(name) fallback'
Assert-Equal (Get-CounterInstanceName ([pscustomobject]@{ InstanceName = ''; Path = '\\HOST\process(_total)\page faults/sec' })) '_total' 'parses _total fallback'

# who-faults: KB -> GB commit formatting
$commit = Format-CommitLine -TotalVirtualKB (25 * 1MB) -FreeVirtualKB (9 * 1MB) -FreePhysicalKB (6000 * 1KB) -PageFileUsedMB 512
Assert-Equal ($commit -match 'commit\s+16\.0\s*/\s*25\.0 GB\s*\(\s*64\.0%\)') $true 'commit converts KB to GB accurately'
Assert-Equal ($commit -match 'phys-avail\s+6,000 MB') $true 'phys-avail converts KB to MB accurately'

# kernel-burn: MBytes must NOT match Bytes and divide by 1GB
$mbLine = Format-KernelBurnMetric -Key 'memory\available mbytes' -Average 8432.5 -Maximum 8500.0
Assert-Equal ($mbLine -match '8,432\.50 MB') $true 'MBytes stays in MB (does not divide by 1GB)'

$bytesLine = Format-KernelBurnMetric -Key 'memory\standby cache core bytes' -Average (2.5 * 1GB) -Maximum (3.0 * 1GB)
Assert-Equal ($bytesLine -match '2\.50 GB') $true 'Bytes divides by 1GB'

$faultLine = Format-KernelBurnMetric -Key 'memory\page faults/sec' -Average 1200 -Maximum 2400
Assert-Equal ($faultLine -match '1,200\.00 /s') $true 'Faults uses /s unit'

if ($failures -gt 0) { exit 1 }
Write-Host "All formatter smoke tests passed."
