#!/usr/bin/env python3
"""Analyse a PresentMon 2.x CSV capture."""
import csv, sys, statistics as st

if len(sys.argv) < 2:
    sys.exit("usage: analyze-capture.py <presentmon.csv>")
path = sys.argv[1]

with open(path, newline='', encoding='utf-8-sig') as f:
    r = csv.DictReader(f)
    raw = list(r)
    cols = r.fieldnames

# normalise column names to lowercase so lookups are case-insensitive
rows = [{k.strip().lower(): v for k, v in row.items()} for row in raw]

print(f"rows: {len(rows)}")
print(f"columns: {', '.join(cols)}")
print()

def col(name):
    out = []
    for row in rows:
        v = row.get(name, '')
        if v in ('', 'NA', None):
            continue
        try:
            out.append(float(v))
        except ValueError:
            pass
    return out

# group by swapchain
apps = {}
for row in rows:
    key = (row.get('application',''), row.get('swapchainaddress',''))
    apps.setdefault(key, []).append(row)

print("=== swap chains ===")
for (app, sc), rs in sorted(apps.items(), key=lambda kv: -len(kv[1])):
    print(f"  {app:30} swapchain {sc[:20]:22} frames {len(rs)}")
print()

# pick the biggest = the real game swapchain
(app, sc), rs = max(apps.items(), key=lambda kv: len(kv[1]))
print(f"=== analysing {app} ({len(rs)} frames) ===")

def fcol(name, rows_):
    out = []
    for row in rows_:
        v = row.get(name, '')
        if v in ('', 'NA', None): continue
        try: out.append(float(v))
        except ValueError: pass
    return out

ft = fcol('msbetweenpresents', rs)          # frame time
disp = fcol('msbetweendisplaychange', rs)
for label, series in (('MsBetweenPresents', ft), ('MsBetweenDisplayChange', disp)):
    if not series: continue
    s = sorted(series)
    n = len(s)
    def pct(p):
        i = min(n-1, max(0, int(round(p/100*n)) - 1))
        return s[i]
    avg = st.mean(s)
    print()
    print(f"--- {label} ---")
    print(f"  frames          {n}")
    print(f"  avg frame time  {avg:8.3f} ms   ->  {1000/avg:7.1f} FPS average")
    print(f"  min             {s[0]:8.3f} ms   ->  {1000/s[0]:7.1f} FPS best")
    print(f"  max             {s[-1]:8.3f} ms   ->  {1000/s[-1]:7.1f} FPS worst")
    print(f"  p50 (median)    {pct(50):8.3f} ms   ->  {1000/pct(50):7.1f} FPS")
    print(f"  p95             {pct(95):8.3f} ms")
    print(f"  p99             {pct(99):8.3f} ms   ->  {1000/pct(99):7.1f} FPS  (1% low)")
    print(f"  p99.9           {pct(99.9):8.3f} ms   ->  {1000/pct(99.9):7.1f} FPS  (0.1% low)")
    print(f"  stddev          {st.pstdev(s):8.3f} ms")
    # jitter: frames over 2x median
    med = pct(50)
    spikes = [x for x in s if x > 2*med]
    print(f"  spikes >2xmedian: {len(spikes)}  ({len(spikes)/n*100:.2f}%)  worst {max(s):.1f} ms")

print()
print("=== bottleneck: CPU vs GPU work per frame ===")
for name in ('msgpuactive','msgpubusy','msgpuwait','mscpubusy','mscpuwait','msinpresentapi','msrenderpresentlatency','msuntildisplayed','msgputime','msgpulatency','msflipdelay','msallinputtophotonlatency'):
    v = fcol(name, rs)
    if v:
        print(f"  {name:22} avg {st.mean(v):7.3f} ms   max {max(v):8.3f} ms   n={len(v)}")

print()
print("=== frame classification ===")
try:
    if ft:
        print(f"  average frame time         {st.mean(ft):7.3f} ms")
        for name in ('mscpubusy','msgpubusy','mscpuwait','msgpuwait'):
            v = fcol(name, rs)
            if v and ft:
                share = st.mean(v)/st.mean(ft)*100
                print(f"  {name:22} = {share:5.1f}% of frame time")
except Exception as e:
    print("  ", e)

print()
print("=== present mode / tearing (first 3 rows) ===")
for row in rs[:3]:
    print("  mode=%s sync=%s tearing=%s" % (
        row.get('presentmode'), row.get('syncinterval'),
        row.get('allowstearing')))
drops = sum(1 for row in rs if row.get('dropped') == '1')
print(f"  dropped frames (col 'Dropped'): {drops}")
