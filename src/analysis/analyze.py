import json
import math

def percentile(values, p):
    if not values:
        return None
    n = len(values)
    sorted_values = sorted(values)
    rank = math.ceil(n * p / 100)
    return sorted_values[rank-1]

def per_class_percentile(values, p, sla_class):
    if not values:
        return None
    

def load_run(path, run_id = None):
    results = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            results.append(r)
    if run_id is None:
        run_id = results[-1]["run_id"]
    return [r for r in results if r["run_id"] == run_id]

if __name__ == "__main__":
    records = load_run("results/scratch.jsonl")
    ttfts = [r["ttft_ms"] for r in records if r["ttft_ms"] is not None]
    print(len(records), "requests")
    print("TTFT p50/p95/p99:", percentile(ttfts, 50), percentile(ttfts, 95), percentile(ttfts, 99))

