"""
target.py (SIS 4) - Local catalog service with a shared worker pool
and endpoint-specific latency profiles.

Modified from Week 12 baseline target.py:
- WORKERS: 5 -> 8 (shared threading.Semaphore pool)
- Latency: flat 0.05 s -> endpoint-specific (0.04 s /items, 0.06 s /items/<id>, 0.16 s /search)

Run it:   python3 target.py
It listens on 127.0.0.1:8001
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WORKERS = 8

# Simulated service times (seconds) per endpoint
LATENCY_BY_PREFIX = {
    "/search": 0.16,  # Deliberately slower full-text search
    "/items/": 0.06,  # Item detail lookup
    "/items": 0.04,   # Fast catalog listing
}
DEFAULT_LATENCY = 0.04

gate = threading.Semaphore(WORKERS)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _work_seconds(self):
        for prefix, delay in LATENCY_BY_PREFIX.items():
            if self.path.startswith(prefix):
                return delay
        return DEFAULT_LATENCY

    def do_GET(self):
        delay = self._work_seconds()
        with gate:
            time.sleep(delay)
            body = json.dumps({
                "ok": True,
                "path": self.path,
                "work_ms": int(delay * 1000),
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    weighted_avg = 0.60 * 0.04 + 0.30 * 0.06 + 0.10 * 0.16
    print("listening on 127.0.0.1:8001")
    print(f"workers={WORKERS}, weighted_avg_work={weighted_avg:.3f}s, "
          f"theoretical_capacity={WORKERS / weighted_avg:.1f} req/s")
    ThreadingHTTPServer(("127.0.0.1", 8001), Handler).serve_forever()
