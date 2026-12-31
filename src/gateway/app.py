import json
import os
import time
import asyncio
import httpx
from pathlib import Path
from contextlib import asynccontextmanager
from prometheus_client.parser import text_string_to_metric_families
from fastapi import FastAPI, Header, HTTPException, Request as HttpRequest
from fastapi.responses import StreamingResponse

from common.schemas import Request
from gateway.config import load_tiers
from gateway.policies import make_picker, make_tier_policy

TIER_POLICY = os.getenv("TIER_POLICY", "always-small")
PICKER = os.getenv("PICKER", "round-robin")
LOG_PATH = Path(os.getenv("LOG_PATH", "results/requests.jsonl"))
TIERS_PATH = Path(os.getenv("TIERS_PATH", "configs/tiers.yaml"))
POLL_INTERVAL_S = float(os.getenv("POLL_INTERVAL_S", "0.25"))
VLLM_TO_SHORT = {
        "vllm:num_requests_running": "running",
        "vllm:num_requests_waiting": "waiting",
        "vllm:kv_cache_usage_perc": "kv_cache",
    }

def parse_vllm_metrics(text):
    metrics = {"running":None,
               "waiting":None,
               "kv_cache": None}

    wanted = tuple(VLLM_TO_SHORT)
    lines = [line for line in text.splitlines() if line.startswith(wanted)]
    small_text = "\n".join(lines) + "\n"
    for family in text_string_to_metric_families(small_text):
        for sample in family.samples:
            if sample.name in VLLM_TO_SHORT:
                metrics[VLLM_TO_SHORT[sample.name]] = sample.value
    return metrics

async def poll_metrics(state, interval_s):
    while True:
        try:
            r = await client.get(url = f"{state.replica.url}/metrics",
                                    timeout=2*interval_s)
            r.raise_for_status()
            parsed = parse_vllm_metrics(r.text)
            state.running = parsed["running"]
            state.waiting = parsed["waiting"]
            state.kv_cache = parsed["kv_cache"]
            state.scraped_at = time.monotonic()
        except Exception as e:
            print(f"[{state.replica.tier}] {type(e).__name__}: {e}")
        await asyncio.sleep(interval_s)

@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks =[]
    for v in states.values():
        for state in v:
            tasks.append(asyncio.create_task(poll_metrics(state, POLL_INTERVAL_S)))
    yield
    for task in tasks:
        task.cancel()
    for task in tasks:
        try:
            await task
        except asyncio.CancelledError:
            pass
    await client.aclose()
    print("world")

app = FastAPI(lifespan=lifespan)
states, models = load_tiers(TIERS_PATH)
tier_policy = make_tier_policy(TIER_POLICY)
picker = make_picker(PICKER)
client = httpx.AsyncClient(
    timeout=httpx.Timeout(120.0, connect=5.0),
    limits=httpx.Limits(max_connections=1000, max_keepalive_connections=1000, keepalive_expiry=2.0),
)
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

def log_record(rec: dict) -> None:
    with open(LOG_PATH, "a") as f:
        f.write(json.dumps(rec) + "\n")

@app.get("/healthz")
async def healthz():
    return {"tier_policy": tier_policy.name, "picker": picker.name,
            "outstanding": {t: [s.outstanding for s in ss] for t, ss in states.items()}}

@app.post("/v1/chat/completions")
async def chat(http_req: HttpRequest, x_sla_class: str = Header("standard"),
               x_request_id: str = Header("")):
    t_arrive = time.perf_counter()
    body = await http_req.json()
    prompt = "\n".join(m.get("content", "") for m in body.get("messages", []))
    req = Request(id=x_request_id or str(time.time_ns()), prompt=prompt,
                  sla_class=x_sla_class, max_tokens=body.get("max_tokens", 256))

    tier = tier_policy.choose_tier(req, states)
    if tier is None:
        small = states["small"][0]
        log_record({
            "id": req.id, "ts": time.time(), "sla_class": req.sla_class,
            "tier_policy": tier_policy.name, "picker": picker.name,
            "tier": None, "replica": None,
            "prompt_chars": len(prompt), "completion_chunks": 0,
            "completed": False, "error": "rejected",
            "ttft_ms": None, "mean_itl_ms": None,
            "e2e_ms": (time.perf_counter() - t_arrive) * 1000,
            "queue_state": {
                "outstanding": small.outstanding,
                "running": small.running,
                "waiting": small.waiting,
                "kv_cache": small.kv_cache,
                "metrics_age_ms": ((time.monotonic() - small.scraped_at) * 1000
                                   if small.scraped_at is not None else None)
            }
        })
        raise HTTPException(status_code=503, detail="Server is busy, try again later")
    chosen = picker.pick(tier, states[tier])
    queue_state = {
        "outstanding": chosen.outstanding,
        "running": chosen.running,
        "waiting": chosen.waiting,
        "kv_cache": chosen.kv_cache,
        "metrics_age_ms": ((time.monotonic() - chosen.scraped_at) * 1000
                           if chosen.scraped_at is not None else None)
    }
    payload = {**body, "model": models[tier], "stream": True}
    async def event_stream():
        chosen.outstanding += 1
        token_times: list[float] = []
        completed = False
        error = None
        try:
            async with client.stream("POST", chosen.replica.url + "/v1/chat/completions",
                                     json=payload) as resp:
                async for line in resp.aiter_lines():
                    if line.startswith("data: "):
                        data = line[6:]
                        if data == "[DONE]":
                            completed = True
                        else:
                            try:
                                delta = json.loads(data)["choices"][0]["delta"]
                            except (json.JSONDecodeError, KeyError, IndexError):
                                delta = {}
                            if delta.get("content"):
                                token_times.append(time.perf_counter())
                    yield line + "\n"   # keeps the blank lines SSE needs
        except httpx.HTTPError as e:
            error = type(e).__name__
        finally:
            chosen.outstanding -= 1
            n = len(token_times)
            log_record({
                "id": req.id, "ts": time.time(), "sla_class": req.sla_class,
                "tier_policy": tier_policy.name, "picker": picker.name,
                "tier": tier, "replica": chosen.replica.url,
                "prompt_chars": len(prompt), "completion_chunks": n,
                "completed": completed and error is None, "error": error,
                "ttft_ms": (token_times[0] - t_arrive) * 1000 if n else None,
                "mean_itl_ms": ((token_times[-1] - token_times[0]) / (n - 1) * 1000
                                if n >= 2 else None),
                "e2e_ms": (time.perf_counter() - t_arrive) * 1000,
                "queue_state": queue_state
            })

    return StreamingResponse(event_stream(), media_type="text/event-stream")
