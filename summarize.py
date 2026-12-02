"""
summarize.py - print the results table straight from Locust's CSV files.

    python summarize.py

Reads results/users_XXX_stats.csv (one file per run) and prints one Markdown
table per request group. Every number is copied from the CSV as Locust wrote
it; nothing is averaged across runs.
"""
import csv
import glob
import os
import re

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def load_runs():
    runs = []
    for path in glob.glob(os.path.join(RESULTS, "users_*_stats.csv")):
        m = re.search(r"users_(\d+)_stats\.csv$", path)
        if not m:
            continue
        with open(path, newline="", encoding="utf-8") as f:
            rows = {row["Name"]: row for row in csv.DictReader(f)}
        runs.append((int(m.group(1)), rows))
    return sorted(runs)


def fmt_row(users, r):
    n = int(r["Request Count"])
    fails = int(r["Failure Count"])
    err = 100.0 * fails / n if n else 0.0
    return (f"| {users} | {n} | {float(r['Requests/s']):.1f} | {r['50%']} | {r['95%']} | "
            f"{r['99%']} | {float(r['Average Response Time']):.0f} | {float(r['Max Response Time']):.0f} | "
            f"{fails} | {err:.2f} |")


def main():
    runs = load_runs()
    if not runs:
        print("No results/users_*_stats.csv files found. Run run_tests.ps1 first.")
        return
    header = ("| Users | Requests | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 (ms) | "
              "Mean (ms) | Max (ms) | Errors | Error rate (%) |\n"
              "|---|---|---|---|---|---|---|---|---|---|")
    for name in ("Aggregated", "GET /items", "GET /items/[id]"):
        print(f"\n### {name}\n")
        print(header)
        for users, rows in runs:
            if name in rows:
                print(fmt_row(users, rows[name]))


if __name__ == "__main__":
    main()
