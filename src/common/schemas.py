from dataclasses import dataclass


@dataclass(frozen=True)
class Request:
    id: str
    prompt: str
    sla_class: str          # "interactive" | "standard" | "batch"
    max_tokens: int = 256


@dataclass(frozen=True)
class Replica:
    tier: str               # "small" | "large"
    url: str                # e.g. "http://localhost:8000"


@dataclass
class ReplicaState:
    replica: Replica
    outstanding: int = 0              # tracked by the gateway itself
    running: float | None = None      # scraped from vLLM /metrics later
    waiting: float | None = None
    kv_cache: float | None = None
    scraped_at: float | None = None
