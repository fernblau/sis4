# SIS 4 — Simple Performance Test

Local load-testing report using **Locust 2.46.0** against a custom Python HTTP target (`target.py`) on `127.0.0.1:8001`.

---

## 1. Target Under Test (`target.py`)

Modified from the Week 12 baseline `target.py`:

| Parameter | Baseline (Week 12) | SIS 4 (`target.py`) | Why changed |
|---|---|---|---|
| Worker pool (`WORKERS`) | `5` | `8` | Simulate higher concurrency capacity (`threading.Semaphore(8)`) |
| Endpoint latency | Flat `0.05 s` | `0.04 s` (`/items`), `0.06 s` (`/items/<id>`), `0.16 s` (`/search`) | Model a mixed catalog API with one deliberately slower endpoint sharing the same worker pool |
| Port | `127.0.0.1:8000` | `127.0.0.1:8001` | Avoid colliding with the Week 12 practice server |

All three endpoints share the same 8-worker semaphore, so slow `/search` requests hold worker slots longer and contribute to queueing for faster endpoints under load.

### How to Reproduce

```bash
# 1. Install Locust (Python 3.10+)
pip install locust==2.46.0
mkdir -p results

# 2. Terminal 1: start the target server
python3 target.py

# 3. Terminal 2: run all five load levels (45s each, including ~4–5s ramp-up)
for pair in "50 10" "100 20" "130 26" "150 30" "220 45"; do
  set -- $pair
  locust -f locustfile.py --host http://127.0.0.1:8001 \
    --headless -u "$1" -r "$2" -t 45s --csv "results/u$1"
done
```

### Test Conditions
- **Machine & OS (`sw_vers`, `sysctl`):**
  ```text
  ProductName:		macOS
  ProductVersion:		26.6.2
  BuildVersion:		25G83
  Apple M5 (10 CPU cores, 16 GB RAM)
  ```
- **Runtime (`python --version`, `locust --version`):**
  ```text
  Python 3.10.22
  locust 2.46.0 (Python 3.10.22)
  ```
- **Network:** Loopback (`127.0.0.1:8001`), co-located load generator and target.
- **Data volume:** Synthetic in-memory JSON responses: `45 B` (`GET /items`), `48 B` (`GET /items/[id]`), `56 B` (`GET /search`), ~`47 B` weighted average.
- **Load profile & duration:** 5 load levels (`50, 100, 130, 150, 220` concurrent users), **1 run per level**, **45 seconds total** per run (including ~4–5 s spawn ramp-up at rates `10, 20, 26, 30, 45` users/s).

---

## 2. Workload Model (`locustfile.py`)

- **Think time:** `between(0.5, 1.5)` seconds (mean `1.0 s` between requests per virtual user)
- **Operation mix:**
  - `GET /items`: **60%** (`@task(6)`)
  - `GET /items/[id]`: **30%** (`@task(3)`)
  - `GET /search?q=widget`: **10%** (`@task(1)`)
- **Observed mix sanity check (100 users):** `2,406 / 1,164 / 395` requests = **60.7% / 29.4% / 10.0%**, matching the configured weights.
- **Source of mix:** Assumed read-heavy catalog browsing distribution, as this is a synthetic local service with no production traffic analytics.

---

## 3. Performance Requirement

> With **100 concurrent users** on **the mixed catalog workload (aggregate across 60% `GET /items`, 30% `GET /items/[id]`, 10% `GET /search`)**:
> **p95** under **200 ms**, **p99** under **250 ms**, **error rate** under **0.5%**, sustained for **45 seconds** (including ~5 s ramp-up), on **macOS 26.6.2 (Apple M5, 10 cores, 16 GB RAM, `127.0.0.1:8001`)** with **synthetic in-memory JSON payloads (45–56 bytes across 3 endpoints)**.

---

## 4. Prediction (Written Before Running)

Using Little's Law (`L = λ × W`):

1. **Weighted average service time at low load:**
   `W_service = 0.60(0.04) + 0.30(0.06) + 0.10(0.16) = 0.024 + 0.018 + 0.016 = 0.058 s` (58 ms)
2. **Theoretical server capacity (`WORKERS = 8`):**
   `λ_max = 8 / 0.058 s ≈ 137.9 req/s`
3. **Per-user throughput at low load:**
   `W_user = 1.0 s (think) + 0.058 s (service) = 1.058 s`
   `λ_user = 1 / 1.058 s ≈ 0.945 req/s`
4. **Predicted knee:**
   `N_knee = 137.9 / 0.945 ≈ 146 users`

At **100 users** (below the predicted knee of 146), aggregate latency should stay uncongested and pass the SLA. At **130–150 users**, the system should reach saturation, and at **220 users**, queueing delay should dominate.

---

## 5. Results

### Aggregated Results Across 5 Load Levels

Whole-run aggregates come directly from `results/u*_stats.csv`; steady-state throughput (`t >= 15 s`, 26 s window) comes from `results/u*_stats_history.csv`:

| Load level | Whole-run req/s | Steady-state req/s (`t>=15s`) | p50 | p95 | p99 | Mean | Error rate |
|---|---|---|---|---|---|---|---|
| 50 users | 45.50 | 47.10 | 48 ms | 170 ms | 170 ms | 65.7 ms | 0.00% (0/2,008) |
| 100 users | 89.94 | 92.87 | 59 ms | 170 ms | 200 ms | 71.3 ms | 0.00% (0/3,965) |
| 130 users | 114.02 | 118.58 | 78 ms | 210 ms | 270 ms | 96.3 ms | 0.00% (0/5,026) |
| 150 users | 120.80 | 125.11 | 190 ms | 320 ms | 380 ms | 194.5 ms | 0.00% (0/5,330) |
| 220 users | 122.86 | 125.95 | 740 ms | 890 ms | 980 ms | 719.0 ms | 0.00% (0/5,424) |

### Per-Endpoint Breakdown (50, 100, 130, 150, 220 Users)

| Users | Endpoint | Reqs | Whole-run req/s | p50 | p95 | p99 | Mean |
|---|---|---|---|---|---|---|---|
| 50 | `GET /items` | 1,195 | 27.08 | 47 ms | 49 ms | 72 ms | 46.89 ms |
| 50 | `GET /items/[id]` | 600 | 13.60 | 67 ms | 69 ms | 110 ms | 67.23 ms |
| 50 | `GET /search` | 213 | 4.83 | 170 ms | 170 ms | 170 ms | 166.59 ms |
| 100 | `GET /items` | 2,406 | 54.58 | 47 ms | 90 ms | 150 ms | 53.60 ms |
| 100 | `GET /items/[id]` | 1,164 | 26.40 | 67 ms | 110 ms | 170 ms | 73.44 ms |
| 100 | `GET /search` | 395 | 8.96 | 170 ms | **210 ms** | **260 ms** | 173.19 ms |
| 130 | `GET /items` | 3,044 | 69.06 | 65 ms | 150 ms | 220 ms | 77.91 ms |
| 130 | `GET /items/[id]` | 1,467 | 33.28 | 84 ms | 190 ms | 230 ms | 98.31 ms |
| 130 | `GET /search` | 515 | 11.68 | 190 ms | 280 ms | 330 ms | 199.19 ms |
| 150 | `GET /items` | 3,230 | 73.20 | 180 ms | 270 ms | 320 ms | 176.48 ms |
| 150 | `GET /items/[id]` | 1,598 | 36.22 | 200 ms | 300 ms | 330 ms | 198.75 ms |
| 150 | `GET /search` | 502 | 11.38 | 300 ms | 390 ms | 440 ms | 296.61 ms |
| 220 | `GET /items` | 3,226 | 73.07 | 730 ms | 860 ms | 940 ms | 703.90 ms |
| 220 | `GET /items/[id]` | 1,694 | 38.37 | 750 ms | 880 ms | 960 ms | 719.08 ms |
| 220 | `GET /search` | 504 | 11.42 | 850 ms | 970 ms | 1000 ms | 814.94 ms |

### SLA Check at 100 Concurrent Users
- **Aggregate p95:** `170 ms < 200 ms` — **PASS**
- **Aggregate p99:** `200 ms < 250 ms` — **PASS**
- **Error rate:** `0.00% < 0.5%` — **PASS**
- **Per-endpoint caveat:** While the **aggregate** SLA passes, `GET /search` individually records `p95 = 210 ms` (> 200 ms) and `p99 = 260 ms` (> 250 ms) at 100 users because its intrinsic ~167 ms base latency leaves little headroom once occasional queueing begins. At 50 users, aggregate p95/p99 are already `170 ms` for the same reason (the 10% `/search` slice).

---

## 6. Prediction vs. Reality & Gap Explanation

- **Predicted ceiling:** `137.9 req/s` at `~146 users`
- **Measured steady-state ceiling:** `125.11–125.95 req/s` (`120.80–122.86 req/s` whole-run), an **~8.7% gap** below theoretical capacity.
- **What accounts for the gap:**
  1. **Measured `time.sleep` overshoot + in-slot work:** At 50 users (uncongested), per-endpoint means are `46.89 ms`, `67.23 ms`, and `166.59 ms` vs. `40 / 60 / 160 ms` nominal — a constant **+6.6 to +7.2 ms** additive overhead per request. Direct micro-benchmarking of `time.sleep` on this Mac (50 samples each) measured `+3.44 ms` at `0.04 s` (`43.44 ms` mean), `+4.19 ms` at `0.06 s` (`64.19 ms` mean), and `+4.37 ms` at `0.16 s` (`164.37 ms` mean), with the remaining ~2–3 ms coming from JSON encoding, response writing inside `with gate:`, and thread scheduling. *(Note: `BaseHTTPRequestHandler` parses incoming HTTP headers before entering `with gate:`, so request parsing does not consume semaphore time.)*
  2. **Recomputed capacity:** Using the weighted sleep+write slot time (~`63.8 ms`), `8 / 0.0638 s ≈ 125.4 req/s`, matching the measured steady-state ceiling (`125.11–125.95 req/s`).
  3. **Co-located load generator (hypothesis):** Locust (`gevent`) and `target.py` (`ThreadingHTTPServer`) share the same CPU cores and loopback stack, which may add minor scheduling jitter under saturation.
- **Closed-loop cross-check (`R = N / X - Z`):** Using steady-state throughput `X` and `Z = 1.0 s` think time:
  - At 150 users: `150 / 125.11 - 1.0 = 0.199 s` (`199 ms`), matching measured mean `194.5 ms` and p50 `190 ms`.
  - At 220 users: `220 / 125.95 - 1.0 = 0.747 s` (`747 ms`), matching measured p50 `740 ms`.
  - Queue wait is uniform across all three endpoints (`p50` minus 50-user `p50` is `~133 ms` at 150 users and `~683 ms` at 220 users), confirming a single shared queue.

---

## 7. Conclusion

- **Where is the knee?** Between **130 and 140 concurrent users** (bracketed directly by the 130-user run at `118.58 req/s` steady-state, `p50 = 78 ms`, and the 150-user run where throughput plateaus at `125.11 req/s` while `p50` jumps to `190 ms`; at 220 users, median reaches `740 ms` and `p99` reaches `980 ms`).
- **What to investigate next in a real system:**
  1. **Isolate `/search` (bulkhead pattern):** Move `/search` to a separate worker/connection pool so slow search queries do not queue behind or starve fast `/items` reads.
  2. **Add request timeouts and bounded queueing:** Fail fast when queue depth exceeds SLA budgets rather than letting saturated clients accumulate `740 ms` median / `980 ms` p99 latency.
  3. **Cache or index `/search`:** Reducing `/search`'s 160 ms service time directly frees shared worker capacity and resolves its per-endpoint SLA breach at 100 users.

---

## AI Appendix

* Tool used: Gemini
* Purpose: Used for occasional assistance during the implementation and documentation of the Week 12 Performance Testing & SIS 4 tasks.
* Assistance: Helped clarify assignment requirements, review parts of the implementation, and organize the report.
* Verification: All throughput and percentile values in Section 5 were taken directly from the generated results/u*_stats.csv files, including the Aggregated and per-endpoint rows.