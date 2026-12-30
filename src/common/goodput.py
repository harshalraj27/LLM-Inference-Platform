from dataclasses import dataclass

@dataclass(frozen=True)
class SLATarget:
    ttft_ms: float | None = None
    itl_ms: float | None = None
    e2e_ms: float | None = None

@dataclass(frozen=True)
class RequestResult:
    sla_class: str
    completed: bool
    ttft_ms: float | None
    mean_itl_ms: float | None    # None if fewer than 2 tokens
    e2e_ms: float | None = None

def meets_sla(r: RequestResult, target: SLATarget) -> bool:
    if not r.completed or r.ttft_ms is None:
        return False
    if target.ttft_ms is not None and r.ttft_ms > target.ttft_ms:
        return False
    if target.itl_ms is not None and r.mean_itl_ms is not None and r.mean_itl_ms > target.itl_ms:
        return False
    if target.e2e_ms is not None and (r.e2e_ms is None or r.e2e_ms > target.e2e_ms):
        return False
    return True

def goodput(results: list[RequestResult],
            targets: dict[str, SLATarget],
            duration_s: float) -> float:
    """SLA-compliant requests per second."""
    if duration_s <= 0:
        raise ValueError("duration_s must be positive")
    ok = sum(meets_sla(r, targets[r.sla_class]) for r in results)
    return ok / duration_s
