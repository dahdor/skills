# Traps

Counter-intuitive findings and measurement pitfalls that routinely waste hours on Windows performance investigations. Read before committing to a fix.

## Contents

| # | Trap | Why it matters |
|---|---|---|
| 1 | [Optimising the GPU when the game is CPU-bound](#1-optimising-the-gpu-when-the-game-is-cpu-bound) | Wrong half of the machine |
| 2 | [Process priority cannot take CPU from kernel work](#2-process-priority-cannot-take-cpu-away-from-kernel-work) | The obvious fix does nothing |
| 3 | [Soft page-fault storms that cost nothing](#3-soft-page-fault-storms-that-cost-nothing) | High fault count ≠ disk paging |
| 4 | [Run queue ≈ 0 does NOT mean idle](#4-run-queue--0-does-not-mean-idle) | Inverts the idle/busy test |
| 5 | [Guest CPU costs the host more than its share](#5-guest-cpu-costs-the-host-more-than-its-share) | Invisible in guest accounting |
| 6 | [VBS active with HVCI already off](#6-vbs-active-with-hvci-already-off) | Full hypervisor tax, zero HVCI protection |
| 7 | [Un-elevated `Get-Process` hides SYSTEM CPU & `DriverStore` hides OEM services](#7-un-elevated-get-process-hides-system-cpu--driverstore-hides-oem-services) | Misses runaway SYSTEM/OEM burners |
| 8 | [Protected queries fail silently without elevation](#8-protected-queries-fail-silently-without-elevation) | `N/A` or empty reads as "disabled" |
| 9 | [`HwSchMode` is 2 = enabled](#9-hwschmode-is-2--enabled) | Community sources contradict each other |
| 10 | [Changing before measuring](#10-changing-before-measuring) | Makes attribution impossible |
| 11 | [Benchmark contamination (NVMe SLC cache & DNS cache)](#11-benchmark-contamination-nvme-slc-cache--dns-cache) | Produces inverted or fake speedups |
| 12 | [Counter scaling bugs & multi-core counters](#12-counter-scaling-bugs--multi-core-counters) | Impossible readings |
| 13 | [Harmless persistent GPU flags](#13-harmless-persistent-gpu-flags) | Chasing ghosts / TDR risk |
| 14 | [Two displays are not free](#14-two-displays-are-not-free) | Hidden DWM commit + per-frame cost |
| 15 | [A stale PresentMon session breaks every future capture](#15-a-stale-presentmon-session-breaks-every-future-capture) | Looks like a target failure |
| 16 | [`git core.fsmonitor=true` regresses in ephemeral shells](#16-git-corefsmonitortrue-regresses-in-ephemeral-shells) | Cold daemon spawn on every command |
| 17 | [NTFS directory junctions hang recursive disk audits](#17-ntfs-directory-junctions-hang-recursive-disk-audits) | Infinite loops under `%USERPROFILE%` |
| 18 | [Managed AV/EDR on-access scanning sets a hard latency floor](#18-managed-avedr-on-access-scanning-sets-a-hard-latency-floor) | Unmovable per-process and unlink tax |

---

## 1. Optimising the GPU when the game is CPU-bound

**Trap.** Low FPS plus a sub-max GPU power limit or `Reliability: Active` looks like a thermal/power bottleneck, burning hours on TGP ceilings and fan curves while the GPU sits half idle (`MsCPUBusy 95%`, `MsGPUWait 53%`).

**Action.** Compare `MsCPUBusy` vs `MsGPUBusy` in PresentMon first. When CPU dominates, treat GPU power/thermals as out of scope.

---

## 2. Process priority cannot take CPU away from kernel work

**Trap.** Setting background user processes to Below-Normal and trimming their working sets produces zero FPS or 1% low gain when the actual competitor is kernel work charged to `System` (`% Privileged Time`).

**Action.** Check `% Privileged Time` in `cpu-accounting.ps1`. If kernel work dominates, reduce memory/paging pressure, hypervisor overhead, or background workload placement instead of tuning user process priorities.

---

## 3. Soft page-fault storms that cost nothing

**Trap.** A single process generating 20,000+ `Page Faults/sec` looks like a smoking gun, yet `% Privileged Time` collapses from 61% to 14% when an unrelated workload stops while the fault storm keeps running unchanged.

**Why.** `Page Faults/sec` and `Demand Zero Faults/sec` include **soft faults** (standby/modified list remaps, single-digit microseconds). Only **hard faults** (`Pages Input/sec`, `Page Reads/sec`) hit disk and stall frames.

**Action.** Check `Pages Input/sec` and `Page Reads/sec`, and apply the decisive test: if the anomaly persists while the symptom disappears, it was never the cause.

---

## 4. Run queue ≈ 0 does NOT mean idle

**Trap.** 80%+ total CPU with a processor queue length near `0.0–0.2` gets misread as "uncontended". N busy threads pinned across N cores never wait in the queue while leaving zero spare capacity.

**Action.** Compare summed per-process CPU against total CPU and check the user/privileged split; use run queue only to diagnose oversubscription beyond core count.

---

## 5. Guest CPU costs the host more than its share

**Trap.** Budgeting a 6-vCPU VM/WSL2 guest as "50% of a 12-thread host" misses root-partition hypervisor scheduling overhead, which is charged to host `System` (`% Privileged Time`), not to `vmmemWSL` or the guest's own stats.

**Action.** Measure host-side `% Privileged Time` with the guest busy vs idle. Offload sustained heavy VM/agent workloads to another machine when interactive latency matters.

---

## 6. VBS active with HVCI already off

**Trap.** Checking only `HVCI = 0` makes it look like virtualization overhead is gone, while `Win32_DeviceGuard` still reports `VirtualizationBasedSecurityStatus = 2` with `SecurityServicesRunning = {0}` — paying full root-partition/SLAT memory and CPU tax with none of HVCI's kernel-integrity benefit.

**Action.** Inspect both `VirtualizationBasedSecurityStatus` and `SecurityServicesRunning` in `Win32_DeviceGuard`, plus `HypervisorPresent` in `Win32_ComputerSystem`. If HVCI is already off and the user does not need WSL2, Hyper-V, or Windows Sandbox, offer disabling the hypervisor (`bcdedit /set hypervisorlaunchtype off` + `EnableVirtualizationBasedSecurity = 0`) with explicit security/VM trade-offs.

---

## 7. Un-elevated `Get-Process` hides SYSTEM CPU & `DriverStore` hides OEM services

**Trap.** Un-elevated `Get-Process` reports `CPU = 0` for SYSTEM services (`MsMpEng`, `InventorySvc`, `XboxService`, OEM agents), hiding runaway background burners. Separately, filtering out `C:\Windows\System32` when listing third-party services accidentally drops vendor services under `C:\Windows\System32\DriverStore\FileRepository\...` (Realtek, Killer, Acer, AMD).

**Action.** Query `Get-CimInstance Win32_Process` cumulative I/O (`ReadOperationCount`, `ReadTransferCount`, `WriteOperationCount`) — readable without elevation — to spot hundred-GB readers (`InventorySvc`, duplicate `XboxService` GameInput, `SearchIndexer`), and explicitly exclude `DriverStore` from Microsoft-only service path filters.

---

## 8. Protected queries fail silently without elevation

**Trap.** Running `Get-MpPreference`, `Get-MMAgent`, `Get-WindowsOptionalFeature -Online`, `fsutil 8dot3name query`, or `Diagnostics-Performance` Event Log un-elevated (especially under `$ErrorActionPreference = 'SilentlyContinue'`) returns empty output or `"N/A: Must be an administrator..."`, which downstream filters misread as "empty" or "disabled".

**Action.** Assert elevation explicitly and bundle admin-only probes into a single elevated audit script. Treat `N/A` / empty un-elevated responses as **unknown**, never as off or empty.

---

## 9. `HwSchMode` is 2 = enabled

**Trap.** Community posts disagree on `1` vs `2` under `HKLM\SYSTEM\CurrentControlSet\Control\GraphicsDrivers`.

**Action.** **`2` = enabled, `1` = disabled** (requires reboot). Confirm against the Windows Graphics Settings toggle if uncertain.

---

## 10. Changing before measuring

**Trap.** Applying several fixes before capturing a baseline produces "it feels faster" with zero ability to attribute which fix mattered — or backwards causality when an unrelated background workload stopped at the same time.

**Action.** Capture before touching anything, and verify timeline timestamps before crediting any single change.

---

## 11. Benchmark contamination (NVMe SLC cache & DNS cache)

**Trap.** Copying >500 MB sequentially to benchmark Defender exclusions saturates a DRAM-less NVMe's SLC write cache mid-test, making the second (excluded) copy look 10× slower than the first (scanned) copy. Similarly, looping `Resolve-DnsName` against the same hostname caches it at the upstream resolver after query #1.

**Action.** For storage/Defender A/B tests, keep total bytes well below SLC cache size (~100–300 MB) and run in reverse order to confirm symmetry. For cold DNS benchmarks, query distinct uncached hostnames per resolver.

---

## 12. Counter scaling bugs & multi-core counters

**Trap.** Two common ways counter scripts produce impossible readings: (1) matching `'MBytes'` against `'Bytes'` divides megabytes by `1GB` and prints `0.00 GB` for `\Memory\Available MBytes`, and (2) `\Process(Idle)\% Processor Time` sums across logical cores without normalising (>100%).

**Action.** Match `MBytes` before `Bytes`, cross-check suspicious memory readings against `Win32_OperatingSystem.FreePhysicalMemory`, and divide unnormalised per-process `% Processor Time` by logical core count.

---

## 13. Harmless persistent GPU flags

**Trap.** `Reliability : Active` under Clocks Event Reasons, `SW Power Capping` / `SW Thermal Slowdown` timers equal to uptime, and sub-max dynamic power limits appear continuously at idle on many laptop GPUs with zero FPS impact.

**Action.** Ignore persistent GPU telemetry flags until a PresentMon capture proves GPU-bound throttling, and avoid restarting `NVDisplay.ContainerLocalSystem` (carries TDR black-screen risk).

---

## 14. Two displays are not free

**Trap.** An active second monitor adds substantial DWM commit (often >1 GB) plus per-frame compositor work.

**Action.** On commit-constrained machines, quantify DWM commit and offer disconnecting unused displays as an explicit user choice.

---

## 15. A stale PresentMon session breaks every future capture

**Trap.** A killed capture leaves an orphaned ETW session named `PresentMon` running (`Status: Running`), causing every subsequent capture to produce no CSV while also consuming background resources. Over-narrow stderr filters hide the real error (`a trace session named "PresentMon" is already running`).

**Action.** Always pass `--stop_existing_session`, check leftovers with `logman query -ets | Select-String PresentMon`, and surface tool stderr unfiltered whenever a capture produces no output.

---

## 16. `git core.fsmonitor=true` regresses in ephemeral shells

**Trap.** Enabling `git config --global core.fsmonitor true` speeds up repeated `git status` calls inside a single long-lived terminal, but makes `git status` 2–5× slower across fresh subshells, IDE tasks, or agent runners whose Windows job objects terminate detached `git fsmonitor--daemon` processes on shell exit — paying a cold daemon spawn on every invocation.

**Action.** Benchmark `git status` across fresh subshells rather than warm loops in one shell. Where daemons cannot survive shell exit, unset `core.fsmonitor` and rely on daemonless NTFS gains (`core.fscache`, `core.preloadIndex`, `core.untrackedCache`, `feature.manyFiles`, commit-graph).

---

## 17. NTFS directory junctions hang recursive disk audits

**Trap.** Legacy Windows compatibility junctions under `%USERPROFILE%` (notably `AppData\Local\Application Data` pointing back to `AppData\Local`) create directory cycles. Naive `Get-ChildItem -Recurse` or Python `os.walk` / `is_symlink()` audits follow junctions, stall indefinitely, or exhaust path limits.

**Action.** Skip any entry whose `lstat` attributes include `FILE_ATTRIBUTE_REPARSE_POINT` (`0x400`) — or `FileAttributes.ReparsePoint` in .NET/PowerShell — before descending in every recursive Windows scan.

---

## 18. Managed AV/EDR on-access scanning sets a hard latency floor

**Trap.** On locked-down corporate boxes without elevation, third-party AV/EDR real-time scanners can accumulate terabytes of `Win32_Process` `ReadTransferCount`, imposing a ~150 ms+ process-launch floor and multi-second stalls on bulk small-file deletes (`node_modules`, build trees) that user-space tweaks cannot remove.

**Action.** Inspect `Win32_Process` cumulative I/O early. When an unmodifiable AV/EDR dominates I/O, report its latency floor explicitly and cut file-event churn (reuse shared package caches, disable background watchers, batch shell calls) where user-space wins remain available.
