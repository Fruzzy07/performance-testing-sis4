# Prediction (written before any load test was run)

This file was written **before** the first Locust load test. It is deliberately left
unchanged after the measurements; the comparison with the measured numbers is in
`performance_test_report.md`, section 10. Its SHA-256 hash was recorded in
`results/prediction_sha256.txt` by `run_tests.ps1` before the first run started, so any
later change to this file can be detected.

## Inputs (from `target.py` and `locustfile.py`)

| Parameter | Value |
|---|---|
| Workers (semaphore size) | 5 |
| Work time, `GET /items` | 0.050 s |
| Work time, `GET /items/[id]` | 0.080 s |
| Task mix | 70 % list, 30 % detail |
| Think time | uniform 0.5–1.5 s, mean Z = 1.0 s |

## 1. Theoretical server capacity

Mean work (service) time per request for the 70/30 mix:

```
S = 0.7 × 0.050 + 0.3 × 0.080 = 0.035 + 0.024 = 0.059 s
```

Little's Law applied to the worker pool (L = number of busy workers, at most 5):

```
λ_max = L / W = 5 / 0.059 s ≈ 84.7 req/s
```

For comparison: `/items` alone would allow 5 / 0.05 = 100 req/s, `/items/[id]` alone
5 / 0.08 = 62.5 req/s. The mix sits between them.

**Predicted capacity: ≈ 85 req/s.**

## 2. Requests per second per virtual user

Each virtual user is a closed loop: send a request, wait for the response, think, repeat.
At low load there is no queueing, so the response time is about the work time plus a few
milliseconds of HTTP and local-network overhead. I assume about 2 ms overhead:

```
expected response time at low load:  R ≈ 0.059 + 0.002 ≈ 0.061 s
   (≈ 52 ms for /items, ≈ 82 ms for /items/[id])
cycle time per user:                 Z + R ≈ 1.0 + 0.061 = 1.061 s
throughput per user:                 1 / 1.061 ≈ 0.94 req/s
```

**Predicted per-user rate: ≈ 0.94 req/s.**

## 3. Users at the knee

```
N_knee = λ_max / per-user rate = 84.7 / 0.94 ≈ 90 users
```

(Equivalently, Little's Law for the whole closed system: N = X × (Z + R).)

**Predicted knee: ≈ 90 users** — between the 50-user and 100-user levels, very close to
100.

## 4. Predicted shape at each load level

Below the knee, throughput ≈ N × 0.94. Above the knee, throughput stays at ≈ 85 req/s
and the extra users only wait in the queue. Using N = X × (Z + R) with X fixed at 84.7:

```
R = N / X − Z
```

| Users | Offered load (N × 0.94) | Predicted throughput | Predicted mean response time |
|---|---|---|---|
| 20  | 18.8 req/s | ≈ 19 req/s | ≈ 61 ms (no queue) |
| 50  | 47.1 req/s | ≈ 47 req/s | ≈ 61–70 ms (little queueing) |
| 100 | 94.2 req/s | ≈ 85 req/s (saturated) | 100/84.7 − 1.0 ≈ 180 ms |
| 150 | 141 req/s  | ≈ 85 req/s | 150/84.7 − 1.0 ≈ 770 ms |
| 200 | 188 req/s  | ≈ 85 req/s | 200/84.7 − 1.0 ≈ 1360 ms |

Predicted percentiles:

* **20 and 50 users:** p50 ≈ 50–55 ms (most requests are `/items`), p95 ≈ 85 ms (the
  slower detail requests sit in the top 30 %), p99 slightly above that. No errors.
* **100 users:** just past the knee; p50 and p95 rise clearly, the queue becomes
  visible.
* **150 and 200 users:** p50 near the mean values above (hundreds of ms to over a
  second); p95 and p99 separate from p50 because the semaphore does not serve waiting
  threads in strict arrival order, so some requests wait much longer than others.
* **Errors:** I expect **0 %** at every level. The server queues requests instead of
  rejecting them, and Locust's default timeout is far above the expected waits.

## 5. Why I expect the measured capacity to be slightly lower

Written before the measurement, as hypotheses to check:

1. **HTTP overhead** — parsing the request, building and sending JSON (the `/items` body
   is about 6 KB) happens while a worker slot is held, so the real service time is a bit
   longer than the `sleep`.
2. **Timer resolution on Windows** — `time.sleep(0.05)` on Windows with Python 3.10 may
   sleep longer than asked, because the default system timer tick is about 15.6 ms.
3. **Thread scheduling and the GIL** — every connection has its own thread, and they all
   compete for one interpreter lock; waking a waiting thread takes time.
4. **Load generator on the same machine** — Locust uses CPU on the same laptop as the
   target, and its own timing includes the time it takes to be scheduled.

Expected net effect: measured saturation throughput a few percent to perhaps 15 % below
84.7 req/s, i.e. roughly **72–84 req/s**.
