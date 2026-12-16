# Traps

Every entry here was a confident, well-evidenced conclusion that turned out to be wrong, or
a counter-intuitive fact that a reasonable person re-derives incorrectly. They are ordered
roughly by how much time they cost. Read this before committing to a fix.

## Contents

| # | Trap | Why it matters |
|---|---|---|
| 1 | [Optimising the GPU when the game is CPU-bound](#1-optimising-the-gpu-when-the-game-is-cpu-bound) | Wrong half of the machine |
| 2 | [Process priority cannot take CPU from kernel work](#2-process-priority-cannot-take-cpu-away-from-kernel-work) | The obvious fix does nothing |
| 3 | [A page-fault storm that costs nothing](#3-a-page-fault-storm-that-costs-nothing) | High numbers ≠ high cost |
| 4 | [Run queue ≈ 0 does NOT mean idle](#4-run-queue-0-does-not-mean-the-machine-is-idle) | Inverts the idle/busy test |
| 5 | [Guest CPU costs the host more than its share](#5-guest-cpu-costs-the-host-more-than-the-guests-share) | Invisible in guest accounting |
| 6 | [Elevation does not survive a reboot](#6-elevation-does-not-survive-a-reboot) | "N/A" reads as "empty" |
| 7 | [`HwSchMode` is 2 = enabled](#7-hwschmode-is-2-enabled-and-sources-disagree) | Sources contradict each other |
| 8 | [git-bash mangles Windows `/flags`](#8-git-bash-msys-mangles-windows-flags-into-paths) | Silent no-ops |
| 9 | [`autoMemoryReclaim` fails silently](#9-automemoryreclaim-fails-silently-if-its-in-the-wrong-section) | Looks like it worked |
| 10 | [Changing before measuring](#10-changing-before-measuring) | The meta-lesson |
| 11 | [Counters that lie](#11-counters-that-lie) | Impossible readings |
| 12 | [GPU flags that mean nothing](#12-gpu-flags-that-mean-nothing) | Chasing ghosts |
| 13 | [Two displays are not free](#13-two-displays-are-not-free) | Commit + per-frame cost |
| 14 | [A stale PresentMon session](#14-a-stale-presentmon-session-breaks-every-future-capture) | Breaks all future captures |
| 15 | [`$ErrorActionPreference='Stop'` + native tools](#15-erroractionpreference-stop-kills-scripts-that-call-native-tools) | Silent script death |
| 16 | [Soft faults vs hard faults](#16-soft-faults-vs-hard-faults) | Right counter, wrong question |

---

## 1. Optimising the GPU when the game is CPU-bound

**The trap.** The user says "bad FPS". The machine has a discrete GPU with a power limit
below its maximum, 30+ hours of accumulated thermal-slowdown counters, and a clocks-event
flag reading `Reliability: Active`. It looks like a thermal/power story. You spend hours on
TGP headroom, fan curves, OEM power profiles and power ceilings.

**Why it's wrong.** None of it matters if the game is CPU-bound. Measured on the machine
this skill came from, with the game running comfortably:

```
MsCPUBusy  95.3% of frame time     <- the game is CPU-bound
MsGPUBusy  46.7%
MsGPUWait  53.3%                   <- the GPU idles over half of every frame
dGPU:      41.5 W of a 90 W ceiling, 76 C, 2542 MHz
```

The GPU was **half asleep**. Raising its power ceiling from 81.86 W to 90 W across a reboot
changed the frame rate by zero.

**Do instead.** Compute `MsCPUBusy` vs `MsGPUBusy` from a PresentMon capture *first*. If the
CPU side dominates, stop looking at the GPU entirely — for this problem, on this machine,
it is not a variable.

---

## 2. Process priority cannot take CPU away from kernel work

**The trap.** The game is CPU-bound and background apps are using CPU, so deprioritise them.
Build a helper that sets 25 background processes to Below-Normal and trims their working
sets, then re-measure.

**Result on a real machine:**

| Metric | Before | After |
|---|---|---|
| Avg FPS | 239.510 | 239.384 |
| 1% low | 131.3 | 129.4 |
| `MsCPUBusy` | 3.980 ms | 3.982 ms |

No effect. Differences were noise.

**Why.** The competitor was *kernel* work — memory management and scheduler time charged to
`System`, not to any user process. Priorities order user-mode scheduling; they do nothing
about kernel-side work. The helper also had to be run manually every session, which is a
real cost for zero benefit.

**Do instead.** Run `cpu-accounting.ps1` and look at **% Privileged Time**. If it dominates,
priorities are the wrong tool — go after memory pressure or the workload's placement.

---

## 3. A page-fault storm that costs nothing

**The trap.** One process is generating **23,775–23,830 page faults/sec** — 83–95% of every
page fault on the system, sustained, with an 18 MB working set and 27 MB private bytes. For
scale, the game itself faults 171/s. That looks like an obvious smoking gun and it was
reported as the leading suspect.

**Why it's wrong — and the test that proves it.** The fault storm was *still running at
23,775 faults/s* at the moment `% Privileged Time` collapsed from 61% to 14% because an
unrelated workload stopped.

> **The decisive test: if the anomaly persists while the symptom disappears, it was never
> the cause.**

These are **soft faults** served from the standby list. A soft fault is a page-table fixup
measured in single-digit microseconds; a hard fault goes to disk and is orders of magnitude
worse. Fault *count* alone tells you nothing — you need fault *cost*.

**Do instead.** Never chase a fault rate without correlating it against the symptom. Toggle
the suspected cause off and see whether the symptom follows. In this case the suspect could
not be toggled, so the correct move was to state it as unproven rather than as leading.

---

## 4. Run queue ≈ 0 does NOT mean the machine is idle

**The trap.** You measure 86% total CPU but a processor queue length of **0.17–0.20**, so you
conclude the machine is busy but not contended, and that nothing is starved. Later, another
agent runs six `while True: pass` spin loops and argues they cannot have overlapped your
captures because "if my 6 burners were active, the queue would be ~6+".

**Why it's wrong.** The run queue counts threads **waiting** for a core. N identical burners
spread across N cores — each on its own vCPU — **never wait**. You get ~100% utilisation with
a run queue near zero. A low run queue is not evidence of spare capacity.

The real signature of this situation:

| | 6 burners active | idle |
|---|---|---|
| % Privileged | **57–61%** | **14.0%** |
| % Processor Time | 77–86% | 50.3% |
| Run Queue | 0.17–0.20 | **0.00** |

**Do instead.** Use **per-process CPU summed over the interval** versus the reported total,
plus the privileged/user split. Those separate "busy" from "contended". Run queue tells you
about queuing, which is a different question.

---

## 5. Guest CPU costs the host *more* than the guest's share

**The trap.** A VM (WSL2, Hyper-V, any hypervisor) is configured with 6 vCPUs on a 12-thread
host, so you budget 50% of the host CPU. The guest's own accounting agrees and shows nothing
unusual.

**Reality.** Six busy vCPUs cost the host **~5.6 cores of privileged time** — 47 percentage
points of a 12-core CPU, measured as the delta between burning and idle — on top of whatever
the guest work itself costs. Guest threads do not execute on host cores; the hypervisor's
root partition pays the scheduling cost, and it is charged to `System`, **not** to the
`vmmemWSL`-style process. That is why it never shows up in the guest's own numbers.

**Do instead.** When a hypervisor is in play, measure host-side **% Privileged Time** with the
guest busy and with it idle. Do not infer the cost from the guest's vCPU allocation. This is
the strongest argument for keeping CPU-heavy agent/VM work on a separate machine from the one
being used interactively.

---

## 6. Elevation does not survive a reboot

**The trap.** After a reboot you want to confirm Defender exclusions survived. You run:

```powershell
(Get-MpPreference).ExclusionPath | Where-Object { $_ -match 'MyGame' }
```

It returns nothing. You report that the exclusions were wiped and something reverted them.

**Why it's wrong.** `Get-MpPreference` without elevation returns the literal string
`"N/A: Must be an administrator to view exclusions"` as the value of `ExclusionPath`. A
keyword filter finds zero matches in that string — indistinguishable from a genuinely empty
list. The exclusions were intact the whole time.

**Do instead.** Before concluding anything about protected settings (Defender, DeviceGuard),
assert elevation explicitly:

```powershell
([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
```

Treat any `N/A`/"must be an administrator" string as **unknown**, never as empty.

---

## 7. `HwSchMode` is 2 = enabled, and sources disagree

**The trap.** Community posts contradict each other on whether `HwSchMode = 1` or `= 2` means
hardware-accelerated GPU scheduling is on, so you guess or skip it.

**The values:** under `HKLM\SYSTEM\CurrentControlSet\Control\GraphicsDrivers`,
**`2` = enabled, `1` = disabled**. Verified against Microsoft Q&A threads and by reading the
value's effect. A machine found at `1` had HAGS off despite a modern RTX GPU.

**Do instead.** Read the value, remember 2 = on, and note that it needs a reboot. If the
setting is ambiguous in the UI too, the UI toggle is authoritative.

---

## 8. git-bash / MSYS mangles Windows `/flags` into paths

**The trap.** You call a Windows CLI from a bash shell:

```bash
shutdown.exe /r /t 180
```

It prints the usage text and does nothing. You try a different argument order. It still
fails. You conclude the command is being blocked.

**Why.** MSYS path conversion rewrites `/r` into a Windows-style path before the binary ever
sees it. The CLI receives garbage arguments and shows help. Worse, one earlier attempt with
a `/c "comment"` *did* partially succeed, so a later attempt returned exit code **1190 —
"A system shutdown has already been scheduled"** while your own verification said no reboot
was pending, because you were checking the wrong thing.

**Do instead.** Run Windows CLIs through PowerShell, not bash:

```bash
powershell.exe -NoProfile -Command "& shutdown.exe /r /t 180"
```

And **check exit codes**, not just output. `1190` was the signal that something had worked
when the output made it look like nothing had. Prefer `MSYS_NO_PATHCONV=1` or `//flag` forms
only if you must stay in bash.

---

## 9. `autoMemoryReclaim` fails silently if it's in the wrong section

**The trap.** You set WSL memory caps in `.wslconfig`, then tidy the file and remove what
looks like a duplicate.

**Why it breaks.** `autoMemoryReclaim` belongs under **`[experimental]`**, not `[wsl2]`. WSL
2.7.11 rejects `wsl2.autoMemoryReclaim` with `Unknown key` and simply ignores it — the other
caps (`memory`, `processors`, `swap`) still apply, so everything *looks* like it worked. The
feature is silently off.

```ini
[wsl2]
memory=8GB
processors=6
swap=2GB

[experimental]
autoMemoryReclaim=gradual
```

**Do instead.** After editing `.wslconfig`, run any `wsl` command and read stderr. A clean run
prints nothing. Then verify from inside with `nproc` and `free -m` that the caps took.

---

## 10. Changing before measuring

**The trap, and the meta-lesson.** The machine is slow, you find four real misconfigurations,
you fix them, and the user says "the game is zooming now". You want to say which fix did it.

**You cannot.** No frame-time capture was taken before the changes. All six fixes and an
unrelated workload change landed together. The honest answer is "something in this set, and I
cannot tell you which."

There is a second-order version too: the operator reported the improvement was happening *with*
a heavy background workload still running, while the analysis had credited the improvement to
that workload stopping — i.e. backwards causality, from an untested assumption about the
timeline.

**Do instead.** Capture first, always. It costs 25 seconds and one tool install. And when you
attribute an improvement, check the timeline against actual timestamps instead of assuming
which condition was in force.

---

## 11. Counters that lie

`\Memory\Available MBytes` has been observed returning a flat **`0.00`** on a machine with
3.8 GB genuinely available (`Win32_OperatingSystem.FreePhysicalMemory` agreed with Task
Manager; the counter did not).

Some counters on some machines are simply broken. When a reading is impossible on its face —
zero available memory while processes are running fine — say the counter is unreliable and
cross-check with another source. Do not report the impossible number, and do not build a
diagnosis on it.

Corollary: `\Process(Idle)\% Processor Time` can exceed 100% because it sums idle time across
cores without normalising. Divide by core count before comparing to a total.

---

## 12. GPU flags that mean nothing

On the laptop GPU used to develop this skill, all of the following were **permanently
present and completely harmless**:

- `Reliability : Active` under Clocks Event Reasons, at idle and under load
- `SW Power Capping` and `SW Thermal Slowdown` counters whose accumulated microseconds was
  *exactly equal to system uptime*, meaning they had been "active" continuously since boot
- A current power limit below the maximum, which is normal dynamic-boost behaviour

None correlated with frame rate. Treat persistent GPU telemetry flags as noise until a
capture proves otherwise, and do not restart display services to "fix" them — a
`NVDisplay.ContainerLocalSystem` restart carries TDR risk (black screen, possible game crash)
for no benefit.

---

## 13. Two displays are not free

An active second monitor costs DWM commit (observed: **1,246 MB** with two displays) plus
per-frame compositor work on the GPU. When a machine is commit-constrained, disconnecting an
unused display is a real, free win. It is also a workspace change with a usability cost, so
present it rather than doing it.

---

## 14. A stale PresentMon session breaks every future capture

**The trap.** Your capture script reports "No CSV produced" and you start debugging the
target — wrong process name, no swapchain, elevation, path. You burn several runs on the
wrong hypothesis, because the script's output filter only surfaced two specific patterns and
swallowed the actual error:

```
error: a trace session named "PresentMon" is already running. Use --stop_existing_session
       to stop the existing session, or use --session_name with a different name to start a
       new session.
```

**Why it happens.** If a capture dies partway — Ctrl-C, a script that errors mid-run, a
timeout — its ETW session stays registered. Every subsequent capture fails until it's
cleared, and the failure looks like a target problem rather than a session problem.

**The bonus problem:** the stale session keeps *running*. `logman query -ets` showed it as
`Status: Running` while a game was being diagnosed — a measurement tool quietly consuming
resources on the machine it was measuring.

**Do instead.** Always pass `--stop_existing_session`. Check for leftovers with:

```powershell
logman query -ets | Select-String PresentMon
```

And when a tool produces no output, **surface its stderr unfiltered** before theorising.
An over-narrow filter here cost more time than the bug did.

---

## 15. `$ErrorActionPreference = 'Stop'` kills scripts that call native tools

**The trap.** Your PowerShell wrapper sets `$ErrorActionPreference = 'Stop'`, calls a native
exe, and redirects output with `2>&1`. The native tool writes a harmless warning to stderr —
and PowerShell treats that as a **terminating error**, aborting before the tool finishes.

PresentMon does this unconditionally:

```
warning: PresentMon requires elevated privilege in order to query processes that are
         short-running or started on another account.
```

So the wrapper dies silently, produces no CSV, and looks like a bad-target problem.

**Do instead.** Relax the preference around the native call only, and handle the PowerShell
7.3+ equivalent too:

```powershell
$prevEAP = $ErrorActionPreference
$prevNative = $PSNativeCommandUseErrorActionPreference
$ErrorActionPreference = 'Continue'
$PSNativeCommandUseErrorActionPreference = $false
try   { & $tool @toolArgs 2>&1 | ForEach-Object { ... } }
finally { $ErrorActionPreference = $prevEAP; $PSNativeCommandUseErrorActionPreference = $prevNative }
```

Also: **do not name a local variable `$args`.** It is a PowerShell automatic variable and
shadowing it produces confusing behaviour when splatting.

---

## 16. Soft faults vs hard faults

Do not treat "page faults" as a single quantity.

- **Soft fault** — page is already in RAM, on the standby or modified list. Cheap.
- **Hard fault** — page comes back from disk. Expensive, and the one that causes frame-time
  spikes.

`Pages Input/sec` and `Page Reads/sec` are the hard-fault indicators. `Page Faults/sec` and
`Demand Zero Faults/sec` count everything and can be enormous while costing almost nothing.
Transition faults (standby-list remaps) are cheap too.

A machine can show 28,000 faults/sec and be perfectly healthy, or 200 faults/sec of which
most are disk reads and be miserable. Read the right counter.
