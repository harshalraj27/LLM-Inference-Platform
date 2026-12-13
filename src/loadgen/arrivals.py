from dataclasses import dataclass
import random
import math

@dataclass(frozen=True)
class Arrival:
    request_id: str
    offset_s: float
    sla_class: str

def poisson_arrivals(rate: float, duration_s: float, class_mix: dict[str, float],
                     rng: random.Random) -> list[Arrival]:

    if rate<=0 or not math.isfinite(rate):
        raise ValueError("rate must be positive and valid")
    if duration_s<=0 or not math.isfinite(duration_s):
        raise ValueError("duration must be positive")
    if not class_mix:
        raise ValueError("class_mix cannot be empty")
    if any(not math.isfinite(value) or value < 0
           for value in class_mix.values()):
        raise ValueError("Probabilities must be finite and non-negative")
    if not math.isclose(sum(class_mix.values()), 1.0, rel_tol=1e-09, abs_tol=1e-09):
        raise ValueError("probability of all classes should be 1")
    current_time = 0
    request_count = 1
    arrivals = []
    while True:
        gap = rng.expovariate(rate)
        current_time += gap
        if current_time > duration_s:
            break
        selected_class = rng.choices(
            population=list(class_mix.keys()),
            weights=list(class_mix.values()),
            k=1
        )[0]
        arrivals.append(Arrival(request_id = f"req_{request_count:04d}",
                                offset_s = current_time,
                                sla_class=selected_class))
        request_count += 1
    return arrivals


def bursty_arrivals(duration_s: float, class_mix: dict[str, float], rng: random.Random) -> list[Arrival]:

    if duration_s <= 0 or not math.isfinite(duration_s):
        raise ValueError("duration must be positive")
    if not class_mix:
        raise ValueError("class_mix cannot be empty")
    if any(not math.isfinite(value) or value < 0
           for value in class_mix.values()):
        raise ValueError("Probabilities must be finite and non-negative")
    if not math.isclose(sum(class_mix.values()), 1.0, rel_tol=1e-09, abs_tol=1e-09):
        raise ValueError("probability of all classes should be 1")

    N = max(10, math.ceil(duration_s/5))

    modes_prob = {
        "normal": 0.7,
        "burst": 0.3
    }

    arrivals = []
    request_count = 1

    for i in range(N):
        mode = rng.choices(
            population = list(modes_prob.keys()),
            weights = list(modes_prob.values()),
            k=1
        )[0]
        if(mode=='normal'):
            rate = rng.randint(2, 10)
        else:
            rate = rng.randint(20, 50)
        distribution = poisson_arrivals(rate=rate, duration_s= duration_s/N, class_mix = class_mix, rng = rng)

        for d in distribution:
            arrivals.append(Arrival(request_id = f"req_{request_count:04d}", offset_s = d.offset_s+i*duration_s/N, sla_class = d.sla_class))
            request_count += 1
    return arrivals
