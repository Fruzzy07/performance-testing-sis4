"""
calibrate.py - measure two things that explain the gap between theory and measurement.

    python calibrate.py

1. How long time.sleep(0.05) and time.sleep(0.08) really take on this machine
   (Windows timers can overshoot).
2. Single-request latency of each endpoint with NO concurrency (starts its own
   target.py on 127.0.0.1:8001 and stops it again).

Run it with nothing else loading the machine. Writes results/calibration.txt.
"""
import os
import statistics
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8001
N = 200


def pct(values, p):
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))]


def describe(label, ms):
    return (f"{label:<28} n={len(ms):<4} mean={statistics.mean(ms):6.2f}  "
            f"p50={pct(ms, 50):6.2f}  p95={pct(ms, 95):6.2f}  p99={pct(ms, 99):6.2f}  "
            f"max={max(ms):6.2f} ms")


def time_sleep(seconds):
    out = []
    for _ in range(N):
        t0 = time.perf_counter()
        time.sleep(seconds)
        out.append((time.perf_counter() - t0) * 1000)
    return out


def time_get(path):
    out = []
    for _ in range(N):
        t0 = time.perf_counter()
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}") as r:
            r.read()
        out.append((time.perf_counter() - t0) * 1000)
    return out


def main():
    lines = [f"python {sys.version.split()[0]} on {sys.platform}", ""]
    lines.append(describe("time.sleep(0.050)", time_sleep(0.05)))
    lines.append(describe("time.sleep(0.080)", time_sleep(0.08)))
    lines.append("")

    proc = subprocess.Popen([sys.executable, os.path.join(HERE, "target.py"), "--port", str(PORT)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.5)
        lines.append(describe("GET /items (1 client)", time_get("/items")))
        lines.append(describe("GET /items/42 (1 client)", time_get("/items/42")))
    finally:
        proc.terminate()
        proc.wait()

    text = "\n".join(lines)
    print(text)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "calibration.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")


if __name__ == "__main__":
    main()
