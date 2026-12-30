import json
import math
import yaml
from common.goodput import SLATarget, RequestResult, meets_sla, goodput

def to_result(r):
    return RequestResult(sla_class=r["sla_class"],
                  completed=r["completed"],
                  ttft_ms=r["ttft_ms"],
                  mean_itl_ms=r["mean_itl_ms"],
                  e2e_ms=r["e2e_ms"],)

def load_jsonl(path):
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            records.append(json.loads(line))
    return records

def percentile(values, p):
    if not values:
        return None
    n = len(values)
    sorted_values = sorted(values)
    rank = math.ceil(n * p / 100)
    return sorted_values[rank-1]

def per_class_percentile(load):
    if not load:
        return None
    class_info = {
        "interactive": {
            "total": 0,
            "completed": 0,
            "ttft_ms": [],
            "mean_itl_ms": [],
            "e2e_ms": []
        },
        "standard": {
            "total": 0,
            "completed": 0,
            "ttft_ms": [],
            "mean_itl_ms": [],
            "e2e_ms": []
        },
        "batch": {
            "total": 0,
            "completed": 0,
            "ttft_ms": [],
            "mean_itl_ms": [],
            "e2e_ms": []
        }
    }
    for l in load:
        sla_class = l["sla_class"]
        class_info[sla_class]["total"] += 1
        if l['completed']:
            class_info[sla_class]["completed"] += 1
            class_info[sla_class]['e2e_ms'].append(l['e2e_ms'])
        if l['ttft_ms'] is not None:
            class_info[sla_class]['ttft_ms'].append(l['ttft_ms'])
        if l['mean_itl_ms'] is not None:
            class_info[sla_class]['mean_itl_ms'].append(l['mean_itl_ms'])
    result = {}
    for sla_class, info in class_info.items():
        result[sla_class] = {
            "total": info["total"],
            "completed": info["completed"],
        }
        for metric in ("ttft_ms", "mean_itl_ms", "e2e_ms"):
            result[sla_class][metric] = {
                "p50": percentile(info[metric], 50),
                "p95": percentile(info[metric], 95),
                "p99": percentile(info[metric], 99),
            }
    return result

def sla_attainment(records, targets):
    total = {name: 0 for name in targets}
    met = {name: 0 for name in targets}
    for r in records:
        sla_class = r["sla_class"]
        record = to_result(r)
        total[sla_class] += 1
        if meets_sla(record, targets[sla_class]):
            met[sla_class] += 1
    result = {}
    for name in targets:
        if total[name] == 0:
            result[name] = None
        else:
            result[name] = met[name] / total[name]
    return result

def settled_check(client_records, gateway_records, duration_s):
    outstanding_by_id = {}
    for g in gateway_records:
        outstanding_by_id[g['id']] = g['queue_state']['outstanding']
    middle_start = duration_s/3
    last_start = 2*duration_s/3
    middle_values = []
    last_values = []
    missing = 0
    for r in client_records:
        if r['id'] in outstanding_by_id:
            if r['scheduled_offset_s']<middle_start:
                pass
            elif r['scheduled_offset_s'] < last_start:
                middle_values.append(outstanding_by_id[r['id']])
            else:
                last_values.append(outstanding_by_id[r['id']])
        else:
            missing+=1
    if not middle_values  or not last_values :
        return None, None, None, missing
    change_pct = None
    middle_avg = sum(middle_values) / len(middle_values)
    last_avg = sum(last_values) / len(last_values)
    if middle_avg!=0:
        change_pct = (last_avg - middle_avg)/middle_avg*100
    return middle_avg, last_avg, change_pct, missing

def load_targets(path = "configs/sla.yaml"):
    with open(path, encoding="utf-8") as f:
        targets = yaml.safe_load(f)
        cfg = targets["classes"]
    targets = {}
    for name, t in cfg.items():
        targets[name] = SLATarget(ttft_ms = t.get('ttft_ms'),
                                itl_ms = t.get('itl_ms'),
                                e2e_ms = t.get('e2e_ms'),)
    return targets

def load_run(path, run_id = None):
    results = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            results.append(r)
    if run_id is None:
        run_id = results[-1]["run_id"]
    return [r for r in results if r["run_id"] == run_id]

def fmt(value):
    return "-" if value is None else f"{value:.1f}"

if __name__ == "__main__":
    records = load_run("results/scratch.jsonl")
    summary = per_class_percentile(records)
    print(len(records), "requests")
    for sla_class, info in summary.items():
        print(f"\n{sla_class}: {info['completed']}/{info['total']} completed")
        for metric in ("ttft_ms", "mean_itl_ms", "e2e_ms"):
            m = info[metric]
            print(f"  {metric:<12} p50 {fmt(m['p50']):>8}  p95 {fmt(m['p95']):>8}  p99 {fmt(m['p99']):>8}")
    targets = load_targets()
    attainment = sla_attainment(records, targets)
    print("\nSLA attainment")
    for name, share in attainment.items():
        print(f"  {name:<12} {'-' if share is None else f'{share:.1%}'}")

    duration_s = max(r["scheduled_offset_s"] for r in records)
    good = goodput([to_result(r) for r in records], targets, duration_s)
    print(f"\ngoodput: {good:.2f} req/s (arrival rate {len(records) / duration_s:.2f} req/s)")