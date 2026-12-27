"""Watch for CPU pauses and GPU clock drops.  python scripts/stall_probe.py [seconds]"""
import subprocess
import sys
import threading
import time

SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 70
start = time.monotonic()
gpu = []        # (t, clock MHz, watts, util %)


def watch_gpu(proc):
    for line in proc.stdout:
        try:
            clock, watts, util = (float(x) for x in line.split(","))
        except ValueError:
            continue
        gpu.append((time.monotonic() - start, clock, watts, util))


proc = None
try:
    proc = subprocess.Popen(
        ["nvidia-smi", "--query-gpu=clocks.sm,power.draw,utilization.gpu",
         "--format=csv,noheader,nounits", "-lms", "100"], stdout=subprocess.PIPE, text=True)
    threading.Thread(target=watch_gpu, args=(proc,), daemon=True).start()
except FileNotFoundError:
    print("nvidia-smi not found, watching the CPU only")

# This loop should wake every 5 ms. A long gap means the whole process was paused.
pauses, last = [], time.monotonic()
while last - start < SECONDS:
    time.sleep(0.005)
    now = time.monotonic()
    if now - last > 0.030:
        pauses.append((last - start, (now - last) * 1000))
    last = now
if proc:
    proc.terminate()

print(f"\nCPU pauses over 30 ms: {len(pauses)}")
for t, ms in pauses:
    print(f"   at {t:5.1f}s  {ms:.0f} ms")

if gpu:
    busy = sorted(g[1] for g in gpu if g[3] > 20)
    print(f"\nGPU: {len(gpu)} readings, {len(busy)} while busy")
    if busy:
        normal = busy[len(busy) // 2]
        print(f"   normal clock when busy: {normal:.0f} MHz")
        shown = -9.0
        for t, clock, watts, util in gpu:
            if clock < 0.8 * normal and t - shown > 1:
                print(f"   at {t:5.1f}s  clock {clock:.0f} MHz, {watts:.0f} W, util {util:.0f}%")
                shown = t
    gaps = [(a[0], (b[0] - a[0]) * 1000) for a, b in zip(gpu, gpu[1:]) if b[0] - a[0] > 0.4]
    print(f"   nvidia-smi gaps over 400 ms: {len(gaps)}")
    for t, ms in gaps:
        print(f"   at {t:5.1f}s  {ms:.0f} ms")