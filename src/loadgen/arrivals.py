from dataclasses import dataclass
import random
import math

@dataclass(frozen=True)
class Arrival:
    request_id: str
    offset_s: float
    sla_class: str

def _generate_modes(
    num_segments: int,
    alpha: float,
    beta: float,
    rng: random.Random
) -> list[str]:

    burst_fraction = alpha / (alpha + beta)

    modes_prob = {
        "normal": 1 - burst_fraction,
        "burst": burst_fraction
    }

    modes = []
    last_mode = None

    for i in range(num_segments):
        if i == 0:
            mode = rng.choices(
                population=list(modes_prob.keys()),
                weights=list(modes_prob.values()),
                k=1
            )[0]

        else:
            if last_mode == "normal":
                burst_prob = alpha
            else:
                burst_prob = 1 - beta

            mode = rng.choices(
                population=["normal", "burst"],
                weights=[1 - burst_prob, burst_prob],
                k=1
            )[0]

        modes.append(mode)
        last_mode = mode

    return modes

def _validate_class_mix(class_mix: dict[str, float]) -> None:
    if not class_mix:
        raise ValueError("class_mix cannot be empty")

    if any(not math.isfinite(value) or value < 0
           for value in class_mix.values()):
        raise ValueError("Probabilities must be finite and non-negative")

    if not math.isclose(
        sum(class_mix.values()),
        1.0,
        rel_tol=1e-09,
        abs_tol=1e-09
    ):
        raise ValueError("Probability of all classes should be 1")

def _validate_rate_range(rate_range: tuple[float, float], name: str) -> None:
    if not isinstance(rate_range, (tuple, list)) or len(rate_range) != 2:
        raise ValueError(f"Invalid {name}")
    if (len(rate_range) != 2 or
            any(not math.isfinite(x) for x in rate_range) or
            rate_range[0] <= 0 or
            rate_range[1] < rate_range[0]):
        raise ValueError(f"Invalid {name}")

def poisson_arrivals(rate: float, duration_s: float, class_mix: dict[str, float],
                     rng: random.Random) -> list[Arrival]:

    if rate<=0 or not math.isfinite(rate):
        raise ValueError("rate must be positive and valid")
    if duration_s<=0 or not math.isfinite(duration_s):
        raise ValueError("duration must be positive")
    _validate_class_mix(class_mix)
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


def bursty_arrivals(duration_s: float,
                    class_mix: dict[str, float],
                    alpha: float,
                    beta: float,
                    base_rate_range: tuple[float, float],
                    burst_rate_range: tuple[float, float],
                    burst_length: float,
                    rng: random.Random) -> list[Arrival]:

    if duration_s <= 0 or not math.isfinite(duration_s):
        raise ValueError("duration must be positive")
    if burst_length <= 0 or not math.isfinite(burst_length):
        raise ValueError("burst_length must be positive and finite")
    if not math.isfinite(alpha) or not 0 < alpha <= 1:
        raise ValueError("alpha must be in (0, 1]")
    if not math.isfinite(beta) or not 0 < beta <= 1:
        raise ValueError("beta must be in (0, 1]")

    _validate_class_mix(class_mix)
    _validate_rate_range(base_rate_range, "base_rate_range")
    _validate_rate_range(burst_rate_range, "burst_rate_range")
    if burst_rate_range[0] <= base_rate_range[1]:
        raise ValueError("Burst rates should exceed normal rates")

    N = max(1, math.ceil(duration_s / burst_length - 1e-9))

    arrivals = []
    request_count = 1

    modes = _generate_modes(N, alpha, beta, rng)

    for i, mode in enumerate(modes):
        start_time = i * burst_length
        interval_duration = min(burst_length, duration_s - start_time)
        interval_duration = min(burst_length, duration_s - start_time)
        if interval_duration <= 1e-12:
            break
        if mode == "normal":
            rate = rng.uniform(*base_rate_range)
        else:
            rate = rng.uniform(*burst_rate_range)

        distribution = poisson_arrivals(
            rate=rate,
            duration_s=interval_duration,
            class_mix=class_mix,
            rng=rng
        )

        for d in distribution:
            arrivals.append(
                Arrival(
                    request_id=f"req_{request_count:04d}",
                    offset_s=d.offset_s + start_time,
                    sla_class=d.sla_class
                )
            )
            request_count += 1

    return arrivals
