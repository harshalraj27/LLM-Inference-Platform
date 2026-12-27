"""Show when slow first tokens bunch together, for each run in the scratch log."""
import json
runs = {}
for line in open("results/scratch.jsonl", encoding="utf-8"):
    r = json.loads(line)
    if (r["ttft_ms"] or 0) > 100:
        runs.setdefault(r["run_id"], []).append((r["send_offset_s"], r["ttft_ms"]))
for run, slow in runs.items():
    bunches = []
    for t, ttft in sorted(slow):
        if not bunches or t - bunches[-1][-1][0] > 2:
            bunches.append([])
        bunches[-1].append((t, ttft))
    print(run)
    for b in bunches:
        print(f"   at {b[0][0]:5.1f}s  {len(b):2} requests  worst {max(x[1] for x in b):.0f} ms")
