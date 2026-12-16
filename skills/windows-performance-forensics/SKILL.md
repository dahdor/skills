---
name: windows-performance-forensics
description: Diagnose and fix stutter, bad frame pacing, or low FPS on a Windows machine, especially when games run alongside heavy background load (agents, VMs, browsers, recording, streaming). Use whenever the user says a game stutters, lags, feels choppy, micro-freezes, has bad 1% lows, "bad avg fps", or wants to know why a Windows box is slow while something else is running. Covers frame-time capture with PresentMon, CPU-bound vs GPU-bound determination, kernel/privileged-time analysis, commit-charge and paging pressure, and the specific dead ends that burn hours (GPU power limits when the game is already CPU-bound, process deprioritisation against kernel work, page-fault storms that cost nothing). Windows-only tooling; the reasoning half transfers to Linux.
---

# Windows performance forensics

Diagnosing why a Windows machine stutters is mostly a discipline problem, not a tooling
problem. The tools exist and are cheap. What fails is jumping to a hypothesis and spending
hours on it, which is exactly what happened the first time this was done on the machine
this skill came from: several hours went into GPU power limits and thermals on a game that
turned out to be **CPU-bound with the GPU 53% idle**.

So the single most important instruction in this skill: **capture a frame-time baseline
before you change anything.** Without a "before" number you cannot attribute the fix, and
you will end up unable to tell which of your six changes mattered. That is not a theoretical
concern — it is the recorded failure mode.

---

## Step 1: measure before touching anything

Do not read configs, do not check driver settings, do not "just try" a tweak. Capture first.

```powershell
# 25s capture of live gameplay. Passive (ETW); it does not affect the game.
scripts/capture-frame-times.ps1 -Process Game.exe -Seconds 25 -Out C:\tmp\perf\before.csv
```

PresentMon is required. If missing: `winget install Intel.PresentMon.Console`. The wrapper
script finds the winget install path automatically.

Then:

```bash
python scripts/analyze-capture.py C:\\tmp\\perf\\before.csv
```

**Have the user playing during the capture.** A menu, a pause screen or an idle desktop
produces numbers that mean nothing. Also confirm the game window is actually foreground —
`scripts/foreground-check.ps1` tells you, and it is also the gate you must pass
before touching anything display-related.

### Read these numbers, in this order

| Field | What it tells you |
|---|---|
| `MsCPUBusy` vs `MsGPUBusy` | **Which side is the bottleneck.** This is the decision that everything else hangs on. |
| `MsGPUWait` | GPU idle time. Large means frames are waiting on the CPU, not the GPU. |
| p50 / p95 / p99 / p99.9 | The average is a vanity metric. p99 and p99.9 are what the user calls "stutter". |
| stddev | Frame-pacing consistency, independent of average. |
| spike count (>2x median) | Discrete stalls. Report as a percentage of frames. |
| `Dropped` | If non-zero you have a presentation problem, not a rendering problem. |
| `PresentMode` | `Hardware: Independent Flip` + `SyncInterval=0` + tearing allowed = the low-latency path. |

### Then compute the headroom

This is the number that explains everything downstream and it is easy to skip:

```
frame budget = 1000 / target_FPS          (ms)
slack        = frame budget - MsCPUBusy   (ms)
```

If the user runs uncapped at 240 FPS, the budget is 4.167 ms. If `MsCPUBusy` is 3.98 ms,
there is **4.5% of slack**. At that margin, a single page fault or scheduler slice tips a
frame over budget, and the game will feel fragile no matter how good the average looks.

Widening the budget (capping FPS to the panel's refresh) is usually the single biggest
available win. **But it is a feel change and the user's call, not yours** — players often run
above panel refresh deliberately, because the frame that eventually reaches the display is
fresher, which reduces input-to-photon latency. Present the tradeoff, do not apply it.

---

## Step 2: if CPU-bound, find where the CPU goes

A CPU-bound game means the fix is always "free CPU for the game". The question is whose.

```powershell
scripts/cpu-accounting.ps1 -Seconds 6
```

It splits total CPU into **user vs privileged vs DPC vs interrupt** and sums per-process CPU
for comparison against the total.

**The gap between the total and the per-process sum is the finding.** If the machine reports
80% CPU but all processes together only account for 27%, roughly half the CPU is kernel work
nobody's process is charged for. Chasing individual processes will never explain that.

| Signature | Meaning | Next step |
|---|---|---|
| High privileged, low DPC/interrupt | Kernel memory management or scheduler work, **not** a driver | `who-faults.ps1`, check commit/paging |
| High DPC or interrupt | Driver-level problem (network, storage, GPU) | Look at drivers, not processes |
| Per-process sum ≈ total | Genuine application CPU | Deprioritise / move the heavy processes |
| Run queue ≈ 0 with high CPU | **Not idle.** Homogeneous burners on dedicated cores | See traps below |

Then check memory pressure, which is the most common cause of kernel-side burn:

```powershell
scripts/who-faults.ps1 -Seconds 6
scripts/load-report.ps1 -Process Game -Seconds 6     # full picture incl. commit + paging
```

What matters: **commit charge as a percentage of the limit**, the **Free & Zero Page List**
size (near-zero means every new allocation evicts something), `Pages Input/sec` (real disk
reads, expensive) and `Page Reads/sec`. Standby-list hits are cheap and mostly noise.

---

## Step 3: validate any hypothesis before acting on it

An anomaly is not a cause. The traps file exists because several confident, well-evidenced
hypotheses turned out to explain nothing.

**The decisive test: if the anomaly persists while the symptom disappears, it was never the
cause.** That exact test retired a page-fault storm that looked overwhelming on paper.

Read `references/traps.md` before committing to a fix. It is the highest-value file here —
every entry cost real time to learn, and several are counter-intuitive enough that a
reasonable person re-derives the wrong conclusion.

---

## Step 4: the standard Windows fixes, in order of payoff

Only after measuring and identifying the bound. Each of these is safe, reversible, and
does not touch game config or input feel.

1. **Commit charge / paging.** Find the top committers and reduce them. A game's *committed*
   bytes can far exceed its resident bytes — that surplus lives in the pagefile and faults
   back in mid-frame.
2. **HAGS** (`HwSchMode`: `1` = disabled, `2` = enabled — many sources get this backwards).
3. **HVCI / Memory Integrity.** 5–15% CPU. Disabling HVCI keeps VBS and therefore WSL2
   working; you only lose the kernel-integrity layer. This is a security trade — say so
   explicitly, and note that Windows Security will raise a notification.
4. **Defender exclusions** for game and launcher paths. Real-time scanning of asset reads
   causes hitches.
5. **Per-game CPU priority** via IFEO `PerfOptions` (`CpuPriorityClass`, `IoPriority`).
   Documented Windows mechanism, no injection, no anti-cheat surface, no game files touched.
6. **Disk headroom.** A near-full NVMe slows down and constrains pagefile growth.
7. **Background workload placement.** The largest single lever when the load is real work
   rather than idle apps — see the VM note in `references/traps.md`.

---

## Reporting

The user wants to know what is actually happening, not a list of tweaks. Lead with:

- the measured frame rate and the **1% low**, not the average
- **which side is bound**, with the numbers that prove it
- the **headroom calculation** and what it implies
- what you changed, and honestly what you could **not** attribute

If you change things before capturing a baseline, say so plainly. Claiming credit for an
unmeasured improvement is worse than admitting the gap.

---

## Scripts

All PowerShell, Windows-only, no admin required except where noted. `-Seconds` is the sample
window; longer is more reliable.

| Script | Purpose |
|---|---|
| `capture-frame-times.ps1` | Wraps PresentMon into a CSV. Needs the game running. |
| `foreground-check.ps1` | Is the game foreground? **Gate before touching display services.** |
| `analyze-capture.py` | PresentMon CSV → FPS, percentiles, spike count, bound. |
| `compare-captures.py` | A/B two captures side by side, with deltas. |
| `load-report.ps1` | Under-load snapshot: memory, paging, CPU, target process, GPU, overlays. |
| `cpu-accounting.ps1` | User vs privileged vs DPC vs interrupt; per-core; per-process sum. |
| `who-faults.ps1` | Top page-faulters + live commit trend. |
| `kernel-burn.ps1` | Memory-management counter breakdown. |
| `nvdisplay-probe.ps1` | Sustained fault-rate probe for a single suspect process. |
| `epic-overlay.ps1` | `-Status` / `-Disable` / `-Restore` for the Epic Online Services overlay. |

`analyze-capture.py` and `compare-captures.py` need Python 3. Everything else is stock
PowerShell and reads performance counters — no installation.

**Sanity-check the counters.** `\Memory\Available MBytes` has been observed returning a
flat `0.00` on a machine with 3.8 GB actually available. When a counter disagrees with
`Win32_OperatingSystem` or with the task manager, trust the other source and say the counter
is unreliable rather than reporting the impossible number.
