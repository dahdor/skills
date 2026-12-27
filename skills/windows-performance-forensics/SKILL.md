---
name: windows-performance-forensics
description: Diagnose stutter, bad frame pacing, low 1% lows, or sluggishness on Windows — both in games alongside background load and on general desktop/dev machines. Covers PresentMon capture, CPU vs GPU bound, kernel/paging pressure, silent SYSTEM I/O burners, and VBS/HVCI trade-offs.
---

# Windows performance forensics

Capture a baseline before changing anything. Without a "before" measurement you cannot prove which change helped or separate real causes from harmless anomalies.

Read [`references/traps.md`](references/traps.md) before committing to a fix — it holds the counter-intuitive findings that routinely send investigations down dead ends.

---

## Step 1: measure before touching anything

### Game stutter / bad FPS

Capture 25 seconds of live gameplay first (passive ETW; zero impact on the game). Confirm the game window is foreground with `scripts/foreground-check.ps1` before touching any display setting.

```powershell
scripts/capture-frame-times.ps1 -Process Game.exe -Seconds 25 -Out C:\tmp\perf\before.csv
python scripts/analyze-capture.py C:\tmp\perf\before.csv
```

PresentMon is required (`winget install Intel.PresentMon.Console`; the wrapper locates winget installs automatically).

Read the output in this order:

| Field | What it tells you |
|---|---|
| `MsCPUBusy` vs `MsGPUBusy` | **Which side is bound.** Everything downstream hangs on this. |
| `MsGPUWait` | GPU idle time; large means frames are waiting on the CPU. |
| p50 / p95 / p99 / p99.9 | p99 and p99.9 are what the user calls "stutter"; average is a vanity metric. |
| stddev | Frame-pacing consistency, independent of average. |
| spike count (>2x median) | Discrete stalls, reported as a percentage of frames. |
| `Dropped` | Non-zero points to presentation, not rendering. |
| `PresentMode` | `Hardware: Independent Flip` + `SyncInterval=0` + tearing = low-latency path. |

Compute frame headroom next:

```text
frame budget = 1000 / target_FPS          (ms)
slack        = frame budget - MsCPUBusy   (ms)
```

At <5% slack, any single page fault or scheduler slice blows the frame budget. Capping FPS to panel refresh widens slack dramatically, but it changes input-to-photon feel — present the trade-off instead of applying it silently.

### General slow desktop / background-load audit

When the user says the whole Windows box feels sluggish (no specific game running), collect an un-elevated snapshot first and bundle all admin-only probes into a single elevated audit script:

- **Un-elevated snapshot:** `Win32_OperatingSystem` (free RAM, commit, pagefile), `Win32_DeviceGuard` (VBS status + `SecurityServicesRunning`), `Win32_Process` cumulative I/O (`ReadOperationCount`, `ReadTransferCount`, `WriteOperationCount` — catches SYSTEM/OEM burners whose CPU reads `0` under un-elevated `Get-Process`), `Get-DnsClientServerAddress` + cold DNS lookup timing across distinct hostnames, and non-MS services (do **not** filter out `C:\Windows\System32\DriverStore\FileRepository\` — OEM services live there).
- **Single elevated audit pass:** group `Get-MMAgent` (Memory Compression / PageCombining), `Get-MpPreference` (Defender exclusions & CPU cap), `fsutil behavior query` (`disablelastaccess`, `disable8dot3`), `Get-WindowsOptionalFeature -Online`, and `Microsoft-Windows-Diagnostics-Performance/Operational` Event ID 100 (boot time) into one UAC run instead of probing them un-elevated under `SilentlyContinue`. When elevation is unavailable, skip the elevated pass and record those checks as unknown.

---

## Step 2: find where CPU, memory, or I/O goes

When CPU-bound or sluggish, split total CPU into user, privileged, DPC, and interrupt time and compare against the per-process sum:

```powershell
scripts/cpu-accounting.ps1 -Seconds 6
```

**The gap between total CPU and the per-process sum is the finding.** Large unaccounted time is kernel work nobody's user process is charged for.

| Signature | Meaning | Next step |
|---|---|---|
| High privileged, low DPC/interrupt | Kernel memory management, hypervisor, or scheduler work | Run `who-faults.ps1` + `kernel-burn.ps1`, check commit/paging and VBS |
| High DPC or interrupt | Driver-level stall (network, storage, audio, GPU) | Inspect drivers and NIC/audio APO settings |
| Per-process sum ≈ total | Application CPU | Identify top processes or move heavy workloads |
| Run queue ≈ 0 with high CPU | Cores saturated by 1-per-core burners (not idle) | Compare per-process sum and privileged split |

Check memory pressure and paging next:

```powershell
scripts/who-faults.ps1 -Seconds 6
scripts/kernel-burn.ps1 -Seconds 6
scripts/load-report.ps1 -Process Game -Seconds 6
```

Focus on **commit charge %**, **Free & Zero Page List**, **`Pages Input/sec`** and **`Page Reads/sec`** (hard disk faults). Soft/standby fault counts alone are noise.

---

## Step 3: validate hypotheses before acting

An anomaly is not a cause. **If the anomaly persists while the symptom disappears, it was never the cause.** Check [`references/traps.md`](references/traps.md) before changing settings, and test benchmarks cleanly (warm vs cold DNS, DRAM-less NVMe SLC cache saturation) before attributing gains.

---

## Step 4: high-payoff Windows fixes

Apply only after measuring and identifying the bound. Always separate reversible zero-trade-off fixes from security/UX trade-offs (ask before changing VBS/HVCI, audio effects, or disabling user-facing tools), and keep a rollback script.

1. **Commit charge & Memory Compression.** Cut background Electron/browser committers and verify `Get-MMAgent` (`MemoryCompression = True` when `SysMain` is disabled).
2. **Silent I/O & background burners.** Check `Win32_Process` cumulative I/O for runaway telemetry/OEM/duplicate services (`InventorySvc`, duplicate `XboxService` GameInput, `SearchIndexer` crawling dev/package trees, OEM updater/telemetry services).
3. **VBS / HVCI.** Check `Win32_DeviceGuard`. Disabling HVCI alone saves 5–15% CPU while keeping WSL2/VBS. If `VirtualizationBasedSecurityStatus = 2` with `SecurityServicesRunning = {0}` (HVCI already off) and the user does not use WSL2, Hyper-V, or Windows Sandbox, disabling the hypervisor (`bcdedit /set hypervisorlaunchtype off`) removes the remaining root-partition/SLAT tax — state the security/VM trade-off explicitly.
4. **Defender exclusions & scan CPU cap.** Exclude trusted dev/game/package-cache paths (never `Downloads` or `%TEMP%`) and lower `ScanAvgCPULoadFactor` (e.g. `50 → 25`) while keeping Real-Time Protection enabled.
5. **HAGS & per-game priority.** `HwSchMode`: `2` = enabled, `1` = disabled. Set per-game priority cleanly via IFEO `PerfOptions` (`CpuPriorityClass`, `IoPriority`) without injecting into game files.
6. **Storage, NTFS & DNS hygiene.** Maintain NVMe free space and run `Optimize-Volume -ReTrim`, disable NTFS `lastaccess` / `8dot3` creation on dev volumes, and test cold DNS resolvers if DHCP points to a slow primary resolver.
7. **Background workload placement.** Offload sustained heavy workloads (builds, VMs, local LLMs) off the interactive box when CPU-bound — see the hypervisor cost trap in [`references/traps.md`](references/traps.md).
8. **Non-admin workstations.** When elevation is unavailable, apply user-space levers: switch to the high-performance power scheme via `powercfg /setactive` (where available and permitted), disable DWM transparency and animations via `SystemParametersInfoW`/HKCU (largest UI win over RDP or legacy GPUs), set Explorer `FolderType=NotSpecified` to stop media-sniffing stalls, disable unused UWP background apps, demote user-owned background daemons via `PriorityClass`, and apply daemonless Git NTFS settings (see [`references/traps.md`](references/traps.md)).

---

## Reporting

Lead with measured numbers rather than a list of tweaks: frame rate + **1% low** (or commit/free RAM/DPC/DNS/boot metrics), which side is bound with proof, headroom calculation, what changed, and honestly what could not be attributed.

---

## Scripts

All PowerShell scripts are Windows-only and use stock counters (no admin required unless noted). `-Seconds` controls the sample window.

| Script | Purpose |
|---|---|
| `capture-frame-times.ps1` | Wraps PresentMon into a CSV (game must be actively played). |
| `foreground-check.ps1` | Confirms the game window is foreground; gate before touching display services. |
| `analyze-capture.py` | PresentMon CSV → FPS, percentiles, spike count, CPU vs GPU bound. |
| `compare-captures.py` | Side-by-side A/B comparison of two captures with deltas. |
| `load-report.ps1` | Under-load snapshot: memory, paging, CPU, target process, GPU, overlays. |
| `cpu-accounting.ps1` | User vs privileged vs DPC vs interrupt; per-core; per-process sum. |
| `who-faults.ps1` | Top page-faulters (excluding `_total`/`idle`), live commit trend, MMAgent/compression check. |
| `kernel-burn.ps1` | Memory-management counters + top RAM committers. |
| `nvdisplay-probe.ps1` | Sustained fault-rate probe for a single suspect process (use when isolating a display-service spike). |
| `epic-overlay.ps1` | `-Status` / `-Disable` / `-Restore` for the Epic Online Services overlay (use when overlay hitches appear in PresentMon). |
| `test-formatters.ps1` | Smoke tests for `who-faults.ps1` and `kernel-burn.ps1` counter parsing and unit scaling. |

`analyze-capture.py` and `compare-captures.py` require Python 3; all `.ps1` scripts run on stock PowerShell.
