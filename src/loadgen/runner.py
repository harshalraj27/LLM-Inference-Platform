import argparse
import random
import asyncio
import time
import json
import httpx
import statistics
from datetime import datetime, timezone
from collections import Counter
from pathlib import Path

from loadgen.arrivals import poisson_arrivals, bursty_arrivals, Arrival

def subset(d, keys):
    return {k: d[k] for k in keys if k in d}

def parse_lines(line):
    if not line.strip():
        return None
    if line.strip() == "data: [DONE]":
        return {"done": True}
    if line.startswith("data: "):
        data = line.removeprefix("data: ")
        try:
            chunk = json.loads(data)
            choice = chunk["choices"][0]
            return {
                "content": choice["delta"].get("content"),
                "finish_reason": choice.get("finish_reason"),
                "done": False,
            }
        except (
                json.JSONDecodeError,
                KeyError,
                IndexError
        ):
            return None
    return None
def make_run_id(seed):
    now = datetime.now(timezone.utc)
    timestamp = now.strftime("%Y%m%dT%H%M%SZ")
    return f"{timestamp}-seed{seed}"

async def warmup(client, base_url, run_id, rounds, per_round=8):
    WARMUP_PROMPT = {
        "prompt_id": "warmup",
        "difficulty": None,
        "prompt": "Explain how a hash table works, step by step",
        "max_tokens": 128,
    }
    t0 = time.perf_counter()
    for r in range(rounds):
        tasks = []
        for i in range(per_round):
            arrival = Arrival(
                request_id=f"warmup_r{r}_{i:02d}",
                offset_s=0.0,
                sla_class="standard",
            )
            tasks.append(asyncio.create_task(
                send_request(client, arrival, WARMUP_PROMPT, run_id, base_url, t0)
            ))
        records = await asyncio.gather(*tasks)
        failed = [rec for rec in records if not rec["completed"]]
        if failed:
            first = failed[0]
            reason = first["error"] or f"status {first['status_code']}"
            raise RuntimeError(
                f"warm-up round {r + 1} failed: {len(failed)}/{per_round} "
                f"requests did not complete (first: {reason})"
            )

async def run_workload(client, arrivals, picked_prompts, run_id, base_url):
    tasks = []
    start = time.perf_counter()
    for arrival,prompt in zip(arrivals, picked_prompts):
        target = start + arrival.offset_s
        delay = target - time.perf_counter()
        if delay>0:
            await asyncio.sleep(delay)
        tasks.append(asyncio.create_task(send_request(client ,arrival, prompt, run_id, base_url, start)))
    results = await asyncio.gather(*tasks)
    end = time.perf_counter()
    return results, (end-start)*1000

async def send_request(client, arrival, prompt, run_id, base_url, t0):
    url = f"{base_url}/v1/chat/completions"
    x_req_id = f"{run_id}-{arrival.request_id}"
    headers = {
        "x-sla-class": arrival.sla_class,
        "x-request-id": x_req_id
    }
    payload = {
        "messages": [
            {
                "role": "user",
                "content": prompt['prompt']
            }
        ],
        "max_tokens": prompt['max_tokens'],
        "temperature": 0
    }
    record = {
        "id": x_req_id,
        "sla_class": arrival.sla_class,
        "scheduled_offset_s": arrival.offset_s,
        "send_offset_s": None,
        "ts": time.time(),
        "status_code": None,
        "chunks": 0,
        "completed": False,
        "ttft_ms": None,
        "mean_itl_ms": None,
        "e2e_ms": None,
        "error": None,
        "lag_ms": None,
        "run_id": run_id,
        "finish_reason": None,
        "answer": None,
    }
    t_first, t_last = None, None
    t_send = time.perf_counter()
    send_offset = t_send - t0
    content_list = []
    try:
        async with client.stream("POST", url, headers=headers, json=payload) as response:
            record["status_code"] = response.status_code
            if response.status_code == 200:
                async for line in response.aiter_lines():
                    result = parse_lines(line)
                    if result is None:
                        continue
                    if result.get("done"):
                        record["completed"] = True
                        continue
                    if result.get("finish_reason"):
                        record["finish_reason"] = result["finish_reason"]
                    content = result.get("content")
                    if content:
                        now = time.perf_counter()
                        record['chunks'] += 1
                        content_list.append(content)
                        if t_first is None:
                            t_first = now
                        t_last = now
    except httpx.HTTPError as e:
        record["error"] = type(e).__name__
    t_end = time.perf_counter()
    if record['completed']:
        record['answer'] = "".join(content_list)
    if t_first is not None:
        record['ttft_ms'] = (t_first-t_send)*1000
        if record['chunks']>=2:
            record['mean_itl_ms'] = ((t_last-t_first)/(record['chunks']-1))*1000
    record['e2e_ms'] = (t_end-t_send)*1000
    record['send_offset_s'] = send_offset
    record['lag_ms'] = (send_offset-record['scheduled_offset_s'])*1000
    record['prompt_id'] = prompt['prompt_id']
    record['difficulty'] = prompt['difficulty']
    return record

async def async_main(arrivals, picked_prompts, base_url, run_id, warmup_rounds):
    timeout = httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=5.0)
    limits = httpx.Limits(max_connections=1000, max_keepalive_connections=1000, keepalive_expiry=2.0)
    async with httpx.AsyncClient(timeout=timeout, limits=limits) as client:
        if warmup_rounds > 0:
            await warmup(client, base_url, run_id, warmup_rounds)
            print(f"warm-up done: {warmup_rounds} round(s)")
        results, total = await run_workload(client, arrivals, picked_prompts, run_id, base_url)
    keys = ['id', 'ttft_ms', 'mean_itl_ms', 'e2e_ms', 'lag_ms']
    for r in results:
        print(subset(r, keys))
    lags = [r["lag_ms"] for r in results if r["lag_ms"] is not None]
    print(f"total: {total:.2f}ms")
    print(f"lag mean: {statistics.mean(lags):.2f}ms")
    print(f"max lag: {max(lags):.2f}ms")
    completed = sum(1 for r in results if r["completed"])
    print(f"completed: {completed}/{len(results)}")
    if max(lags) > 20:
        print(f"WARNING: max lag {max(lags):.2f}ms")
    return results

def burst_time_percent(modes, duration_s, segment_length):
    burst_time = 0
    for i, mode in enumerate(modes):
        start = i * segment_length
        if start >= duration_s:
            break
        duration = min(segment_length, duration_s - start)
        if mode == "burst":
            burst_time += duration
    return (burst_time/duration_s)*100

def bursty_expected(modes, duration_s, segment_length, base_rate_range, burst_rate_range):
    expected = 0
    for i, mode in enumerate(modes):
        start = i * segment_length
        if start >= duration_s:
            break
        duration = min(segment_length, duration_s - start)
        if mode == "burst":
            expected += duration * (burst_rate_range[0] + burst_rate_range[1]) / 2
        else:
            expected += duration * (base_rate_range[0] + base_rate_range[1]) / 2
    return expected

def str_to_dict(string):
    dictionary = {}
    for part in string.split(","):
        if part.count("=") != 1:
            raise argparse.ArgumentTypeError(
                f"Invalid class mix entry: {part}"
            )
        key, value = part.split("=")
        if not key.strip() or not value.strip():
            raise argparse.ArgumentTypeError(
                f"Invalid class mix entry: {part}"
            )
        key = key.strip()
        value = value.strip()
        try:
            value = float(value)
        except ValueError:
            raise argparse.ArgumentTypeError(
                f"Invalid class mix entry: {part}"
            )
        if key in dictionary:
            raise argparse.ArgumentTypeError(
                f"Duplicate class mix entry: {part}"
            )
        else:
            dictionary[key] = value
    return dictionary

def print_summary(arrivals, duration_s, pattern, rate, modes, segment_length, base_rate_range, burst_rate_range):
    total_arrivals = len(arrivals)
    total_segments, patterns, burst_segments, normal_segments = None, None, None, None
    if modes is not None:
        total_segments = len(modes)
        patterns = Counter(modes)
        normal_segments = patterns["normal"]
        burst_segments = patterns["burst"]
    expected_arrivals = None
    if(pattern=="poisson"):
        expected_arrivals = duration_s*rate
    elif pattern=="bursty":
        expected_arrivals = bursty_expected(modes, duration_s, segment_length, base_rate_range, burst_rate_range)
    freq = Counter(a.sla_class for a in arrivals)
    offsets = [a.offset_s for a in arrivals]
    start = None
    end = None
    if offsets:
        start = min(offsets)
        end = max(offsets)
    offsets = [int(x) for x in offsets]
    t_freq = Counter(offsets)
    busiest_second = None
    burst_time_percentage = None
    if pattern=="bursty":
        burst_time_percentage = burst_time_percent(modes, duration_s, segment_length)
    if t_freq:
        busiest_second = t_freq.most_common(1)[0]
    print("Duration:" + str(duration_s))
    print("Pattern:" + str(pattern))
    print("Observed Rate:" + str(total_arrivals/duration_s))
    print("Class distribution:" + str(freq))
    print("Expected arrivals:" + str(expected_arrivals))
    if busiest_second is not None:
        print("Busiest second:" + str(busiest_second[0]) + " (" + str(busiest_second[1]) + " arrivals)")
    print("First arrival offset:" +str(start))
    print("Last arrival offset:"+str(end))
    print("Total segments:" + str(total_segments))
    print("Burst segments:" + str(burst_segments))
    print("Burst time percentage:"+str(burst_time_percentage))
    print("Normal segments:" + str(normal_segments))
    if total_segments:
        print("Burst Segment Percentage:"+str((burst_segments/total_segments)*100))

def load_prompts(path):
    prompts = {
        "interactive": [],
        "standard": [],
        "batch": []
    }
    with open(path, encoding="utf-8") as f:
        for line in f:
            record = json.loads(line)
            sla_class = record["sla_class"]
            prompts[sla_class].append(record)
    return prompts

def pick_prompts(arrivals, prompts, rng):
    for key in prompts.keys():
        rng.shuffle(prompts[key])
    counter = {
        "interactive": 0,
        "standard": 0,
        "batch": 0
    }
    picked_prompts = []
    for arrival in arrivals:
        sla_class = arrival.sla_class
        prompt = prompts[sla_class][counter[sla_class]%len(prompts[sla_class])]
        picked_prompts.append(prompt)
        counter[sla_class] += 1
    return picked_prompts

def build_parser():
    parser = argparse.ArgumentParser()

    parser.add_argument("--url", type=str, default="http://localhost:8080", help="gateway URL")
    parser.add_argument("--duration", type=float, default=60, help="Duration in seconds")
    parser.add_argument(
        "--class-mix",
        type=str_to_dict,
        default=str_to_dict("interactive=0.3,standard=0.5,batch=0.2")
    )
    parser.add_argument("--pattern", type=str, choices=["poisson", "bursty"], default="poisson", help="Poisson or Burst mode")
    parser.add_argument("--seed", type=int, default=42, help="random seed")
    parser.add_argument("--rate", type=float, default=10, help="request rate")
    parser.add_argument("--alpha", type=float, default=0.1, help="alpha parameter")
    parser.add_argument("--beta", type=float, default=0.2, help="beta parameter")
    parser.add_argument("--segment-length", type=float, default=5, help="burst length")
    parser.add_argument("--base-rate-range", type=float, nargs=2, default= [2, 10], help="base rate range")
    parser.add_argument("--burst-rate-range", type=float, nargs=2, default=[20, 50], help="burst rate range")
    parser.add_argument("-o", "--output", type=str, default="results/client.jsonl", help="output json file")
    parser.add_argument("--dry-run", action="store_true", help="dry run")
    parser.add_argument("--warmup-rounds", type=int, default=2,
                        help="rounds of 8 concurrent warm-up requests (0 = off)")
    return parser

def main():
    parser = build_parser()
    args = parser.parse_args()
    url = args.url
    duration_s = args.duration
    class_mix = args.class_mix
    rng = random.Random(args.seed)
    pattern = args.pattern
    rate = args.rate
    alpha = args.alpha
    beta = args.beta
    segment_length = args.segment_length
    base_rate_range = args.base_rate_range
    burst_rate_range = args.burst_rate_range
    dry_run = args.dry_run
    arrivals=[]
    modes = None
    try:
        if pattern=="poisson":
            arrivals = poisson_arrivals(rate, duration_s, class_mix, rng)
        elif pattern=="bursty":
            arrivals, modes = bursty_arrivals(duration_s, class_mix, alpha, beta, base_rate_range, burst_rate_range, segment_length, rng)
    except ValueError as e:
        parser.error(str(e))
    print_summary(arrivals, duration_s, pattern, rate, modes, segment_length, base_rate_range, burst_rate_range)
    picked = pick_prompts(arrivals, load_prompts("prompts/prompts.jsonl"), random.Random(args.seed))
    if dry_run:
        return
    else:
        if not arrivals:
            print("no arrivals in schedule, nothing to send")
            return
        run_id = make_run_id(seed=args.seed)
        try:
            results = asyncio.run(async_main(arrivals, picked, url, run_id, args.warmup_rounds))
        except RuntimeError as e:
            print(f"aborting: {e}")
            return
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "a") as f:
            for record in results:
                f.write(json.dumps(record) + "\n")
        print(f"wrote {len(results)} records to {out_path}")
if __name__ == "__main__":
    main()