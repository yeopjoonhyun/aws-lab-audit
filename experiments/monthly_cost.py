"""Sydney scan-only estimate in USD. See docs/cost.md for scope and rates."""

import argparse
import json
import re


def measure_logs(events, runs):
    """Accept only isolated Lambda streams whose execution IDs match stored rows."""
    streams = {}
    for event in events:
        streams.setdefault(event["logStreamName"], []).append(event)
    matched = []
    billed = []
    total = 0
    for stream in streams.values():
        ids = [json.loads(e["message"])["run"] for e in stream
               if e["message"].startswith('{"run"')]
        if not set(ids).intersection(runs):
            continue
        times = [int(m[1]) for e in stream
                 if (m := re.search(r"Billed Duration: (\d+) ms", e["message"]))]
        if len(times) != len(ids):
            raise ValueError("Incomplete billing records")
        matched.extend(ids)
        billed.extend(times)
        total += sum(len(e["message"].encode()) + 26 for e in stream)
    if not matched or sorted(matched) != sorted(runs):
        raise ValueError("Missing, repeated or unrelated scans in selected streams")
    return billed, total


def estimate(scans, billed_ms, item_bytes, log_bytes, *, alarm=True):
    """Project one representative sample window over 30 days."""
    count = len(billed_ms)
    if (not count or len(item_bytes) != count or min(billed_ms) <= 0
            or min(item_bytes) <= 0 or scans < 0 or log_bytes < 0):
        raise ValueError("Expected matched positive samples and non-negative traffic")
    scale = scans / count
    gib = 1024 ** 3
    # Round each DynamoDB write separately. Budget two consistent reads per item.
    writes = sum((size + 1023) // 1024 for size in item_bytes)
    reads = sum(2 * ((size + 4095) // 4096) for size in item_bytes)
    return {
        "lambda": scans * 0.0000002 + scale * sum(billed_ms) / 1000 * 0.25 * 0.0000166667,
        "requests": scale * (writes * 0.00000071 + reads * 0.0000001425),
        "storage": scale * (sum(item_bytes) + 100 * count) / gib * 0.285,
        "logs": scale * log_bytes / gib * (0.67 + 0.033 * 7 / 30),
        "alarm": 0.10 if alarm else 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ms", nargs="+", type=int, required=True)
    parser.add_argument("--bytes", nargs="+", type=int, required=True)
    parser.add_argument("--logs", type=int, required=True)
    args = parser.parse_args()
    for n in (30, 3000):
        costs = estimate(n, args.ms, args.bytes, args.logs)
        print(json.dumps({"scans": n, **costs, "total": sum(costs.values())}))
