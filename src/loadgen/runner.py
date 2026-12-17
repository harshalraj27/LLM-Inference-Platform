import argparse
import random
from loadgen.arrivals import poisson_arrivals, bursty_arrivals
from collections import Counter

def burst_time_percent(modes, duration_s, segment_length):
    if duration_s==0:
        return 0
    burst_time = 0
    i = 0
    while True:
        start = i*segment_length
        if start>=duration_s:
            break
        duration = min(segment_length, duration_s-start)
        if modes[i]=="burst":
            burst_time+=duration
        i+=1
    return (burst_time/duration_s)*100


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

def print_summary(arrivals, duration_s, pattern, rate, modes, segment_length):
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
    burst_time_percentage = burst_time_percent(modes, duration_s, segment_length)
    if t_freq:
        busiest_second = t_freq.most_common(1)[0]
    print("Duration:" + str(duration_s))
    print("Pattern:" + str(pattern))
    if duration_s!=0:
        print("Observed Rate:" + str(total_arrivals/duration_s))
    print("Class distribution:" + str(freq))
    print("Expected arrivals:" + str(expected_arrivals))
    print("Busiest second:"+str(busiest_second))
    print("First arrival offset:" +str(start))
    print("Last arrival offset:"+str(end))
    print("Total segments:" + str(total_segments))
    print("Burst segments:" + str(burst_segments))
    print("Burst time percentage:"+str(burst_time_percentage))
    print("Normal segments:" + str(normal_segments))
    if burst_segments is not None:
        print("Burst Percentage:"+str((burst_segments/total_segments)*100))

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
    return parser

def main():
    parser = build_parser()
    args = parser.parse_args()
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
    print_summary(arrivals, duration_s, pattern, rate, modes, segment_length)
    if dry_run:
        return
    else:
        pass
if __name__ == "__main__":
    main()