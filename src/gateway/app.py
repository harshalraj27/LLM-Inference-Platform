import json
import os
import time
from pathlib import Path

import httpx
from fastapi import FastAPI, Header, Request as HttpRequest
from fastapi.responses import StreamingResponse

from common.schemas import Request
from gateway.config import load_tiers
from gateway.policies import make_picker, make_tier_policy

TIER_POLICY = os.getenv("TIER_POLICY", "always-small")
PICKER = os.getenv("PICKER", "round-robin")
LOG_PATH = Path(os.getenv("LOG_PATH", "results/requests.jsonl"))

app = FastAPI()
states, models = load_tiers()
tier_policy = make_tier_policy(TIER_POLICY)
picker = make_picker(PICKER)
client = httpx.AsyncClient(
    timeout=httpx.Timeout(120.0, connect=5.0),
    limits=httpx.Limits(max_connections=1000, max_keepalive_connections=1000),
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

    tier = tier_policy.choose_tier(req)
    chosen = picker.pick(tier, states[tier])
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
            })

    return StreamingResponse(event_stream(), media_type="text/event-stream")
