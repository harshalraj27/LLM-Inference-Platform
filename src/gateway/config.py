import yaml

from common.schemas import Replica, ReplicaState


def load_tiers(path: str = "configs/tiers.yaml"):
    """Returns (states_by_tier, model_by_tier)."""
    with open(path) as f:
        cfg = yaml.safe_load(f)["tiers"]
    states, models = {}, {}
    for tier, t in cfg.items():
        models[tier] = t["model"]
        # one replica per tier locally; extend with a `ports:` list later
        states[tier] = [ReplicaState(Replica(tier, f"http://localhost:{t['port']}"))]
    return states, models
