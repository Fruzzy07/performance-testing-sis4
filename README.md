# SIS 4 — Simple performance test

Software Testing and Debugging · KBTU 2026 · Week 12 (Performance testing)

A small, fully local load test: a deliberately limited Python HTTP server (`target.py`)
is loaded with [Locust](https://locust.io) at five load levels, and the results are
compared with a prediction made from Little's Law before the test was run.

> **Safety rule.** Everything here runs on `127.0.0.1`. Never point this test at a system
> you do not own or have written permission to test. `locustfile.py` refuses to run
> against any host other than `127.0.0.1` / `localhost`, and `target.py` only listens on
> `127.0.0.1`.

## Contents

```
performance-testing-sis4/
├── target.py                  the system under test (local HTTP server)
├── locustfile.py              the workload model (Locust user class)
├── run_tests.ps1              runs the whole experiment headless (5 load levels)
├── summarize.py               prints the results table from the CSV files
├── calibrate.py               measures time.sleep accuracy and single-request latency
├── requirements.txt           pinned Locust version
├── report/
│   ├── prediction.md          prediction, written BEFORE the test
│   └── performance_test_report.md   the final report
├── results/                   raw Locust CSV output + environment record
└── ai_appendix/
    └── ai_usage.md            AI usage disclosure
```

Where to look first: the **report** is `report/performance_test_report.md`; the
**raw evidence** is `results/users_XXX_stats.csv`.

## What was changed in `target.py`

Compared with the Week 12 practice `target.py`:

| Change | Why |
|---|---|
| Two real endpoints: `GET /items` (list of 100 items, ~6.5 KB JSON) and `GET /items/<id>` (one item) | Required by the brief; makes the workload mix matter |
| `GET /items/<id>` is slower: **80 ms** of work vs **50 ms** for `/items` | "An endpoint that is deliberately slower than the others" — the capacity now depends on the mix |
| `--workers`, `--list-seconds`, `--detail-seconds`, `--port` flags (or env vars `WORKERS`, `LIST_SECONDS`, `DETAIL_SECONDS`, `PORT`) | Worker limit and work times configurable without editing code |
| JSON error responses: 400 (non-numeric id), 404 (unknown item or path), 405 (non-GET), 500 (unexpected exception) | Basic error handling; the server answers instead of crashing |
| Error responses do not take a worker slot | Cheap requests should not wait behind expensive ones |
| Startup message prints the capacity for each endpoint and for the 70/30 mix | Quick sanity check |
| Bind address fixed to `127.0.0.1` | Cannot be exposed by accident |

The core mechanism is unchanged: a `threading.Semaphore(WORKERS)` lets only `WORKERS`
requests do their "work" at once. Default `WORKERS = 5`.

## Requirements

* Windows 10 or 11 (the commands below are for **Windows PowerShell**; the Python files
  also work on Linux/macOS)
* **Python 3.10 or newer** — check with `python --version`
* pip

## Installation

Open PowerShell in the project folder:

```powershell
python -m pip install -r requirements.txt
```

Check it worked:

```powershell
python -m locust --version
```

Optional, to keep Locust out of your global Python, use a virtual environment first:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

> We use `python -m locust` everywhere instead of `locust`, because on Windows the
> `locust.exe` script folder is often not on `PATH`.

## 1. Start the target server

**PowerShell window 1:**

```powershell
python target.py
```

Expected output:

```
listening on http://127.0.0.1:8000
workers=5  list=0.05s  detail=0.08s
capacity: /items alone 100.0 req/s, /items/<id> alone 62.5 req/s, 70/30 mix 84.7 req/s
```

Check it in a browser or from a second PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/items/42
```

Other settings, for experiments:

```powershell
python target.py --workers 10 --list-seconds 0.05 --detail-seconds 0.2
```

Stop it with **Ctrl+C**.

## 2. Run Locust with the web UI (GUI mode)

**PowerShell window 2** (target still running in window 1):

```powershell
python -m locust -f locustfile.py --host http://127.0.0.1:8000
```

Open <http://localhost:8089>, enter the number of users and spawn rate, press **Start**.
Use the **Statistics** tab for numbers and the **Charts** tab to watch the knee
(the point where requests/s stop rising while response time keeps rising).
Press **Stop** when finished, then Ctrl+C in the window.

## 3. Run one headless test with CSV output

```powershell
python -m locust -f locustfile.py --host http://127.0.0.1:8000 --headless --users 200 --spawn-rate 50 --run-time 60s --reset-stats --csv results\manual
```

This writes `results\manual_stats.csv`, `results\manual_stats_history.csv`,
`results\manual_failures.csv` and `results\manual_exceptions.csv`.

* `--reset-stats` throws away the numbers collected while users were still being
  spawned, so the CSV describes the steady state.
* Everything is still on 127.0.0.1.

## 4. Reproduce the whole experiment (recommended)

One command starts the target, runs all five load levels (20, 50, 100, 150, 200 users,
60 s each, 10 s cooldown), stops the target and prints the table. It takes about
6 minutes. **Close other heavy programs first** — the target and Locust share the
machine.

```powershell
powershell -ExecutionPolicy Bypass -File .\run_tests.ps1
```

It also writes `results\environment.txt` (machine, OS, Python and Locust versions,
load profile) and `results\prediction_sha256.txt` (hash of the prediction file at the
moment the test started). The console output of the original run is in
`results\run_log.txt`.

Print the table again at any time:

```powershell
python summarize.py
```

Measure the timer accuracy that explains part of the prediction gap (run it with
nothing else loading the machine):

```powershell
python calibrate.py
```

## 5. How to read the results

`results\users_XXX_stats.csv` has one row per request name plus an **Aggregated** row.
The useful columns:

| Column | Meaning |
|---|---|
| `Request Count`, `Failure Count` | totals for the run; error rate = failures ÷ requests |
| `Requests/s` | **achieved throughput** — what the server actually completed |
| `50%`, `95%`, `99%` | response-time percentiles in ms (p50 = median) |
| `Average Response Time` | the mean — report it only *beside* the percentiles |

Things to keep in mind:

* **Offered load vs throughput.** The users decide how much load they *try* to send
  (≈ 0.94 req/s each here). The server decides how much it *completes*. Below the knee
  the two are equal; above it, throughput stays flat and the difference turns into
  waiting time.
* **Never average percentiles across runs.** The p95 of two runs together is not the
  mean of their p95s. Compare each run on its own.
* Locust buckets response times before computing percentiles: below 100 ms to the
  nearest 1 ms, 100–999 ms to the nearest 10 ms, 1 000–9 999 ms to the nearest 100 ms
  (e.g. 147 → 150, 1 234 → 1 200). Percentiles above 100 ms are therefore coarse.
* `results\users_XXX_stats_history.csv` has one line per second — use it to plot
  throughput and latency over time.

## Troubleshooting

| Problem | Fix |
|---|---|
| `python` is not recognised | Install Python 3.10+ from python.org and tick "Add python.exe to PATH", or use `py` instead of `python` |
| `No module named locust` | `python -m pip install -r requirements.txt` |
| `locust` is not recognised | Use `python -m locust ...` |
| `OSError: [WinError 10048]` / address already in use | Something already uses port 8000 (maybe an old `target.py`). Close it, or find it with `Get-NetTCPConnection -LocalPort 8000` and stop the owning process; or use `python target.py --port 8001` and `--host http://127.0.0.1:8001` |
| `run_tests.ps1 cannot be loaded because running scripts is disabled` | Run it with `powershell -ExecutionPolicy Bypass -File .\run_tests.ps1` (this changes nothing permanently) |
| Every request fails with `ConnectionRefusedError` | `target.py` is not running, or is on another port |
| Locust prints `REFUSED: ... is not local` | Intended: the locustfile only allows 127.0.0.1 / localhost |
| Locust warns that CPU usage is above 90 % | The load generator itself is the bottleneck; close other programs and treat the run as unreliable |
| Windows Firewall pop-up | Not needed: everything uses 127.0.0.1. You can click Cancel |
| `NativeCommandError` lines in `results\run_log.txt` | Harmless: Windows PowerShell 5.1 labels stderr output of native programs (Locust prints its summary to stderr) as an error when it is redirected to a file. Check the CSV files instead |
| `venv` creation fails with an `ensurepip` error | Use a project path without very long folder names, or install into the user Python as shown above |

## Reproducibility checklist

The original run recorded (see `results\environment.txt`):

* **Machine:** the laptop's CPU, RAM and OS version
* **Software:** Python and Locust versions (Locust pinned in `requirements.txt`)
* **Data:** 100 in-memory items, `/items` body ≈ 6.5 KB, `/items/<id>` body ≈ 85 B
* **Load profile:** 70 % `/items`, 30 % `/items/<id>` with random id 1–100, think time
  uniform 0.5–1.5 s, users 20 / 50 / 100 / 150 / 200, spawn rates 5 / 10 / 20 / 25 / 50
* **Duration:** 60 s per level, statistics reset after ramp-up, 10 s cooldown
* **Topology:** target and load generator on the same machine, over loopback

Results on another machine will differ in absolute numbers; the knee should still be
near 85 req/s for the default settings because it is set by `WORKERS` and the work times.
