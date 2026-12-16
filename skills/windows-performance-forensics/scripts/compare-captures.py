#!/usr/bin/env python3
"""Compare two PresentMon captures side by side."""
import csv, sys, statistics as st

def load(path):
    with open(path, newline='', encoding='utf-8-sig') as f:
        r = csv.DictReader(f)
        raw = list(r)
    rows = [{k.strip().lower(): v for k, v in row.items()} for row in raw]
    # biggest swapchain = the game
    apps = {}
    for row in rows:
        apps.setdefault(row.get('application',''), []).append(row)
    if not apps:
        return None
    return max(apps.values(), key=len)

def series(rs, name):
    out = []
    for row in rs:
        v = row.get(name, '')
        if v in ('', 'NA', None):
            continue
        try:
            out.append(float(v))
        except ValueError:
            pass
    return out

def pct(s, p):
    s = sorted(s)
    n = len(s)
    if n == 0:
        return float('nan')
    i = min(n-1, max(0, int(round(p/100*n)) - 1))
    return s[i]

def summary(path, label):
    rs = load(path)
    if rs is None:
        print(f"{label}: no data")
        return None
    ft = series(rs, 'msbetweenpresents')
    if not ft:
        print(f"{label}: no frame times")
        return None
    d = {
        'label': label,
        'frames': len(ft),
        'avg': st.mean(ft),
        'p50': pct(ft, 50),
        'p95': pct(ft, 95),
        'p99': pct(ft, 99),
        'p999': pct(ft, 99.9),
        'max': max(ft),
        'sd': st.pstdev(ft),
        'spikes': sum(1 for x in ft if x > 2*pct(ft, 50)),
        'cpubusy': st.mean(series(rs, 'mscpubusy')) if series(rs, 'mscpubusy') else float('nan'),
        'gpubusy': st.mean(series(rs, 'msgpubusy')) if series(rs, 'msgpubusy') else float('nan'),
        'gpuwait': st.mean(series(rs, 'msgpuwait')) if series(rs, 'msgpuwait') else float('nan'),
    }
    # assume ~constant duration; derive fps
    d['fps'] = 1000.0/d['avg']
    d['fps_p99'] = 1000.0/d['p99']
    d['fps_p999'] = 1000.0/d['p999']
    return d

rows = [summary(p, l) for p, l in
        [(sys.argv[1], 'BEFORE'), (sys.argv[2], 'AFTER')]]
rows = [r for r in rows if r]

print()
print("=" * 74)
print(f"{'metric':<28} {'BEFORE':>20} {'AFTER':>20}")
print("=" * 74)
def line(name, key, fmt='{:>20.3f}', fps=False):
    a = rows[0][key]; b = rows[1][key] if len(rows) > 1 else float('nan')
    sa = fmt.format(a); sb = fmt.format(b)
    delta = ''
    if len(rows) > 1 and isinstance(a, float) and a == a and a != 0:
        pctd = (b - a)/a*100
        arrow = '+' if pctd > 0 else ''
        delta = f"   {arrow}{pctd:.1f}%"
    print(f"{name:<28} {sa:>20} {sb:>20}{delta}")

line('frames captured', 'frames', '{:>20d}')
line('avg frame time (ms)', 'avg')
line('median (ms)', 'p50')
line('p95 (ms)', 'p95')
line('p99 (ms)', 'p99')
line('p99.9 (ms)', 'p999')
line('worst frame (ms)', 'max')
line('stddev (ms)', 'sd')
line('spikes >2x median', 'spikes', '{:>20d}')
print("-" * 74)
line('AVG FPS', 'fps')
line('1% low FPS', 'fps_p99')
line('0.1% low FPS', 'fps_p999')
print("-" * 74)
line('msCPUBusy', 'cpubusy')
line('msGPUBusy', 'gpubusy')
line('msGPUWait', 'gpuwait')
print("=" * 74)
if rows:
    r = rows[-1]
    if r['cpubusy'] == r['cpubusy']:
        print(f"\nAFTER verdict: CPU busy = {r['cpubusy']/r['avg']*100:.1f}% of frame time, "
              f"GPU busy = {r['gpubusy']/r['avg']*100:.1f}%")
        print("  -> CPU bound" if r['cpubusy'] > r['gpubusy'] else "  -> GPU bound")
