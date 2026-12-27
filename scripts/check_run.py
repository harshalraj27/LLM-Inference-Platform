"""Quick look at the scratch logs. Run from the repo root: python scripts/check_run.py"""
import json
import statistics as s
from collections import defaultdict


def rows(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


client = [r for r in rows("results/scratch.jsonl") if r.get("prompt_id")]
last_run = client[-1]["run_id"]

groups = defaultdict(list)
for r in client:
    if r["run_id"] == last_run:
        groups[r["sla_class"], r["difficulty"]].append(r)

print("run", last_run)
for (sla, diff), rs in sorted(groups.items()):
    ok = [r for r in rs if r["completed"] and r["chunks"]]
    if ok:
        cut = sum(r.get("finish_reason") == "length" for r in ok)      # "stop" = finished by itself
        print(f"{sla:12}{diff:5}{len(ok)}/{len(rs)} done  TTFT {s.median(r['ttft_ms'] for r in ok):.0f} ms  "
              f"chunks {s.median(r['chunks'] for r in ok):.0f}  hit limit {100 * cut / len(ok):.0f}%")
        missing = sum(r.get("finish_reason") is None for r in ok)
        if missing:
            print(f"   {missing} completed without a finish_reason")
    for r in rs:
        if r not in ok:
            print("   not ok:", {k: r[k] for k in ("prompt_id", "status_code", "error", "chunks", "completed", "e2e_ms")})

# how many requests were in flight on the chosen replica when each request arrived
in_flight = defaultdict(list)
for r in rows("results/requests_scratch.jsonl"):
    if r.get("queue_state") and "warmup" not in r["id"]:
        in_flight[r["id"].rsplit("-", 1)[0]].append(r["queue_state"]["outstanding"])
print("\nin flight at arrival, per run")
for run, v in in_flight.items():
    print(f"{run}  requests {len(v)}  mean {s.mean(v):.1f}  max {max(v)}")