"""Loopback only. Start the release binary with TARNKAPPE_API_KEY set first."""
import argparse
import http.client
import json
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

local = threading.local()



def measure(sample):
    if not hasattr(local, "conn"):
        local.conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    payload = json.dumps({"text": sample}).encode()
    start = time.perf_counter()
    local.conn.request("POST", "/v1/pii/redact", payload,
                       {"Content-Type": "application/json", "Authorization": "Bearer " + key})
    reply = local.conn.getresponse()
    data = reply.read()
    elapsed = (time.perf_counter() - start) * 1000
    if reply.status == 503:
        return None
    if reply.status != 200:
        raise RuntimeError(f"HTTP {reply.status}")
    text = json.loads(data)["text"]
    if "demo@example.org" in text or text.count("[EMAIL]") != sample.count("demo@example.org"):
        raise RuntimeError("Unexpected redaction")
    return elapsed


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gateway", action="store_true", help="use loopback admission fixture")
    port = 18182 if parser.parse_args().gateway else 18086
    key = os.environ["TARNKAPPE_API_KEY"]
    print("bytes workers successes busy_503 p50_ms p95_ms p99_ms requests_per_sec", flush=True)
    for repeats in (1, 16):
        sample = ("Please send the invoice to demo@example.org today. " * repeats).strip()
        for workers in (1, 4):
            with ThreadPoolExecutor(workers) as pool:
                list(pool.map(measure, [sample] * 12))
                start = time.perf_counter()
                results = list(pool.map(measure, [sample] * 200))
                seconds = time.perf_counter() - start
            times = sorted(x for x in results if x is not None)
            if not times:
                raise RuntimeError("All calls rejected")
            values = [times[math.ceil(len(times) * q) - 1] for q in (.5, .95, .99)]
            print(len(sample.encode()), workers, len(times), results.count(None),
                  *(round(x, 2) for x in values), round(len(times) / seconds, 1), flush=True)
