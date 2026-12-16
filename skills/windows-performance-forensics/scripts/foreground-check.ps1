param([string]$Process = '')

$ErrorActionPreference = 'Continue'

Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class FG2 {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
    public static string Go() {
        IntPtr h = GetForegroundWindow();
        uint p; GetWindowThreadProcessId(h, out p);
        var sb = new StringBuilder(256); GetWindowText(h, sb, 256);
        RECT r; GetWindowRect(h, out r);
        return String.Format("{0}  [pid {1}]  {2}x{3} at ({4},{5})", sb.ToString(), p, r.R-r.L, r.B-r.T, r.L, r.T);
    }
}
"@

Write-Host ""
Write-Host "=== FOREGROUND WINDOW ===" -ForegroundColor Cyan
Write-Host ("  foreground : " + [FG2]::Go())
if ($Process) {
    $procName = $Process -replace '\.exe$', ''
    $target = Get-Process -Name $procName -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($target) {
        Write-Host ("  {0} pid {1}  responding={2}  priority={3}" -f $target.ProcessName, $target.Id, $target.Responding, $target.PriorityClass)
        Write-Host ("  window : 0x{0:X}" -f $target.MainWindowHandle.ToInt64())
        $fgpid = 0
        [void][FG2]::GetWindowThreadProcessId([FG2]::GetForegroundWindow(), [ref]$fgpid)
        if ($fgpid -eq $target.Id) { Write-Host "  >> TARGET IS FOREGROUND - a session is likely active. DO NOT touch display services." -ForegroundColor Yellow }
        else { Write-Host "  >> target is NOT foreground (alt-tabbed or background)." -ForegroundColor Green }
    } else { Write-Host "  $procName not running" }
}

Write-Host ""
Write-Host "=== GPU driver ===" -ForegroundColor Cyan
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    Write-Host (nvidia-smi --query-gpu=name,driver_version,vbios_version --format=csv,noheader | Out-String)
}
$drv = Get-CimInstance Win32_PnPSignedDriver -ErrorAction SilentlyContinue |
       Where-Object { $_.DeviceClass -eq 'DISPLAY' } |
       Select-Object DeviceName, DriverVersion, DriverDate
$drv | Format-List

if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    Write-Host ""
    Write-Host "=== GPU memory/engine pressure ===" -ForegroundColor Cyan
    Write-Host (nvidia-smi --query-gpu=utilization.gpu,utilization.memory,memory.used,memory.total,power.draw,temperature.gpu,clocks.gr --format=csv,noheader | Out-String)
}

Write-Host ""
Write-Host "=== HAGS ===" -ForegroundColor Cyan
Write-Host ("  HwSchMode = " + (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers').HwSchMode + "  (2=enabled, 1=disabled)")
Get-CimInstance Win32_VideoController | ForEach-Object {
    Write-Host ("  {0}: driver {1}" -f $_.Name, $_.DriverVersion)
}

Write-Host ""
Write-Host "=== top context-switch generators (2s) ===" -ForegroundColor Cyan
$cs = Get-Counter '\Thread(*)\Context Switches/sec' -SampleInterval 1 -MaxSamples 2 -ErrorAction SilentlyContinue
$agg = @{}
foreach ($s in $cs) {
    foreach ($c in $s.CounterSamples) {
        $n = $c.InstanceName
        if (-not $agg.ContainsKey($n)) { $agg[$n] = @() }
        $agg[$n] += $c.CookedValue
    }
}
$agg.GetEnumerator() | ForEach-Object {
    [pscustomobject]@{ Thread = $_.Key; Avg = ($_.Value | Measure-Object -Average).Average }
} | Sort-Object Avg -Descending | Select-Object -First 10 | ForEach-Object {
    Write-Host ("  {0,10:N0} sw/s   {1}" -f $_.Avg, $_.Thread)
}
