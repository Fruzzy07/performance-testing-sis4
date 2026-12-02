"""
target.py - a deliberately small server, for load testing practice (SIS 4).

Based on the Week 12 practice target. Changes from the original are listed in
README.md ("What was changed in target.py"). In short:

  * two real endpoints with different costs:
        GET /items        list of all catalogue items  (LIST_SECONDS of work)
        GET /items/<id>   one item                      (DETAIL_SECONDS of work, slower)
  * the worker limit and both work times are configurable (CLI flags or env vars)
  * JSON error responses: 400 bad id, 404 unknown path/item, 405 wrong method,
    500 unexpected error
  * the server ALWAYS binds to 127.0.0.1 - it is never reachable from outside

Run it (PowerShell):
    python target.py
    python target.py --workers 5 --list-seconds 0.05 --detail-seconds 0.08
It listens on http://127.0.0.1:8000
"""
import argparse
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "127.0.0.1"  # fixed on purpose: local only
CATALOGUE_SIZE = 100  # data volume: 100 items held in memory

ITEMS = [
    {"id": i, "name": f"Item {i}", "price": round(10 + i * 1.5, 2), "in_stock": i % 7 != 0}
    for i in range(1, CATALOGUE_SIZE + 1)
]
ITEMS_BY_ID = {item["id"]: item for item in ITEMS}


def parse_args():
    p = argparse.ArgumentParser(description="Local load-testing target")
    p.add_argument("--workers", type=int, default=int(os.environ.get("WORKERS", 5)),
                   help="requests processed at once (default 5)")
    p.add_argument("--list-seconds", type=float,
                   default=float(os.environ.get("LIST_SECONDS", 0.05)),
                   help="work time for GET /items (default 0.05)")
    p.add_argument("--detail-seconds", type=float,
                   default=float(os.environ.get("DETAIL_SECONDS", 0.08)),
                   help="work time for GET /items/<id> (default 0.08)")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    args = p.parse_args()
    if args.workers < 1:
        p.error("--workers must be at least 1")
    if args.list_seconds < 0 or args.detail_seconds < 0:
        p.error("work times must not be negative")
    return args


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    # set in main()
    gate = None
    list_seconds = 0.05
    detail_seconds = 0.08

    # ---------- helpers ----------
    def send_json(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def route(self):
        """Return (work_seconds, status, payload) for the current GET path."""
        path = self.path.split("?", 1)[0].rstrip("/")
        if path == "/items":
            return self.list_seconds, 200, {"ok": True, "count": len(ITEMS), "items": ITEMS}
        if path.startswith("/items/"):
            raw_id = path[len("/items/"):]
            if not raw_id.isdigit():
                return 0, 400, {"ok": False, "error": f"item id must be an integer, got {raw_id!r}"}
            item = ITEMS_BY_ID.get(int(raw_id))
            if item is None:
                return 0, 404, {"ok": False, "error": f"item {raw_id} not found"}
            return self.detail_seconds, 200, {"ok": True, "item": item}
        return 0, 404, {"ok": False, "error": f"no route for {self.path}"}

    # ---------- HTTP methods ----------
    def do_GET(self):
        try:
            work, status, payload = self.route()
            if work:
                with self.gate:            # only WORKERS requests get through at a time
                    time.sleep(work)       # the simulated "work"
                    self.send_json(status, payload)
            else:
                self.send_json(status, payload)  # cheap errors skip the pool
        except (BrokenPipeError, ConnectionResetError):
            pass                            # client went away; nothing to answer
        except Exception as exc:            # basic safety net: answer, do not crash
            try:
                self.send_json(500, {"ok": False, "error": f"internal error: {type(exc).__name__}"})
            except Exception:
                pass

    def do_POST(self):
        self.send_json(405, {"ok": False, "error": "method not allowed"})

    do_PUT = do_DELETE = do_PATCH = do_POST

    def log_message(self, *args):
        pass                                # quiet, so you can watch Locust instead


def main():
    args = parse_args()
    Handler.gate = threading.Semaphore(args.workers)
    Handler.list_seconds = args.list_seconds
    Handler.detail_seconds = args.detail_seconds

    # capacity for the 70/30 mix used in locustfile.py
    mean_work = 0.7 * args.list_seconds + 0.3 * args.detail_seconds
    print(f"listening on http://{HOST}:{args.port}")
    print(f"workers={args.workers}  list={args.list_seconds}s  detail={args.detail_seconds}s")
    print(f"capacity: /items alone {args.workers / args.list_seconds:.1f} req/s, "
          f"/items/<id> alone {args.workers / args.detail_seconds:.1f} req/s, "
          f"70/30 mix {args.workers / mean_work:.1f} req/s")
    server = ThreadingHTTPServer((HOST, args.port), Handler)
    server.daemon_threads = True
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
