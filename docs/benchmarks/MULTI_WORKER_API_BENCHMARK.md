# Multi-Worker HTTP API Concurrency & Stress Benchmark Report

> **Status:** Executed & Measured (`src/indenture/benchmark/api_matrix.py`, `UVICORN_LOOPBACK_TCP`, `macOS-27.2.0-arm64`, `10` logical CPUs, Python `3.12.13`, `multiprocessing.get_context("spawn")`)  
> **Methodology Note:** Preserves the single-worker `api_load.py` keep-alive `ThreadPoolExecutor` HTTP workload & strict JSON body assertions while extending execution to isolated multi-process `uvicorn(..., workers=k)` servers and sampling OS process-tree CPU & RSS via `/bin/ps`. Client load threads and server workers share the same 10-core host, which bounds 8-worker efficiency cleanly without synthetic separation.

---

## 1. Worker / Concurrency Scaling Matrix (Normal Valuation, `receipt=ON`)

$$\text{Scaling Efficiency}(k) = \frac{\text{Throughput}(k)}{k \times \text{Throughput}(1)}$$

*(At `c=64`, where no `(1, 64)` cell is defined in the matrix, efficiency compares against `Throughput(1, 32) = 464.9 req/s`, the saturated 1-worker ceiling.)*

| Workers ($k$) | Conc ($c$) | Startup (ms) | Reqs (OK/Total) | Error Rate | P50 (ms) | P95 (ms) | P99 (ms) | Throughput (req/s) | Scaling Efficiency | Total Server RSS (KiB) | CPU Util (% of $k$ cores) |
|---:|---:|---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `1` | `1` | `286.5` | `160/160` | `0.00%` | `2.210` | `2.431` | `2.647` | `425.0` | `1.000` | `60,000` | `90.3%` |
| `1` | `8` | `286.5` | `160/160` | `0.00%` | `16.872` | `20.315` | `23.414` | `467.5` | `1.000` | `61,728` | `114.0%` |
| `1` | `32` | `286.5` | `512/512` | `0.00%` | `67.844` | `82.407` | `95.575` | `464.9` | `1.000` | `67,552` | `107.2%` |
| `2` | `1` | `398.5` | `160/160` | `0.00%` | `2.210` | `2.423` | `2.578` | `427.1` | `0.502` | `156,176` | `48.0%` |
| `2` | `8` | `398.5` | `160/160` | `0.00%` | `8.895` | `15.628` | `17.609` | `863.4` | `0.923` | `159,456` | `107.9%` |
| `2` | `32` | `398.5` | `512/512` | `0.00%` | `27.727` | `61.239` | `69.858` | `876.4` | `0.943` | `165,280` | `107.8%` |
| `4` | `1` | `387.7` | `160/160` | `0.00%` | `2.213` | `2.394` | `2.500` | `425.9` | `0.251` | `267,808` | `23.3%` |
| `4` | `8` | `387.7` | `160/160` | `0.00%` | `4.863` | `10.571` | `12.518` | `1,445.1` | `0.773` | `274,304` | `106.1%` |
| `4` | `32` | `387.7` | `512/512` | `0.00%` | `17.999` | `34.206` | `38.816` | `1,528.1` | `0.822` | `280,400` | `107.4%` |
| `4` | `64` | `387.7` | `1,024/1,024` | `0.00%` | `28.575` | `101.173` | `123.524` | `1,486.3` | `0.799` | `288,240` | `101.2%` |
| `8` | `8` | `512.5` | `160/160` | `0.00%` | `3.435` | `9.036` | `10.398` | `1,570.3` | `0.420` | `500,368` | `68.7%` |
| `8` | `32` | `512.5` | `512/512` | `0.00%` | `8.407` | `48.787` | `58.614` | `1,963.5` | `0.528` | `510,704` | `95.9%` |
| `8` | `64` | `512.5` | `1,024/1,024` | `0.00%` | `31.839` | `50.499` | `58.776` | `2,051.0` | `0.551` | `519,536` | `100.1%` |

---

## 2. Eight-Workload Breakdown (`workers = 4`)

| Workload | Conc ($c$) | OK / Total | Error Rate | P50 (ms) | P95 (ms) | P99 (ms) | Req/s | Eff Val/s | RSS (KiB) | CPU Util |
|---|---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Normal Bond Valuation (`receipt=ON`) | `32` | `320/320` | `0.00%` | `12.823` | `53.792` | `56.667` | `1,470.2` | `1,470.2` | `289,552` | `105.7%` |
| Valuation + Risk Metrics | `32` | `320/320` | `0.00%` | `19.482` | `54.860` | `59.828` | `1,240.7` | `1,240.7` | `291,776` | `107.6%` |
| Valuation + ARSC | `32` | `320/320` | `0.00%` | `14.497` | `77.543` | `94.049` | `1,093.0` | `1,093.0` | `291,840` | `106.7%` |
| Valuation + Risk + ARSC | `32` | `320/320` | `0.00%` | `22.615` | `76.894` | `87.350` | `929.2` | `929.2` | `291,872` | `100.2%` |
| Mixed 50-Item Batch (`receipt=ON`) | `8` | `40/40` | `0.00%` | `104.330` | `557.205` | `582.726` | `30.5` | `1,523.8` | `331,424` | `109.3%` |
| Invalid Schema Reject (`HTTP 422`) | `32` | `320/320` | `0.00%` | `2.008` | `4.288` | `5.066` | `12,121.9` | `12,121.9` | `331,504` | `75.8%` |
| Stale Market Data Reject (`HTTP 422`) | `32` | `320/320` | `0.00%` | `4.988` | `8.218` | `10.530` | `5,506.8` | `5,506.8` | `331,600` | `107.6%` |
| Concurrent Identical (`c=64`, `128` reqs) | `64` | `128/128` | `0.00%` | — | — | — | — | — | — | `100% byte-identical JSON` |

---

## 3. Sustained Load & Bottleneck Analysis

### 3.1 Sustained Multi-Worker Wave (`workers=4`, `concurrency=32`, `1,600` requests)
- **Result:** `1,600 / 1,600` succeeded (`0.00%` error rate), total wall time `1,120.4 ms`, **`1,428.0 req/s`**, `102.2%` aggregate worker CPU utilization.
- **Latency Stability (No Degradation):** Window 1 (`0..800`) `P50 = 23.197 ms / P99 = 33.067 ms` vs. Window 2 (`800..1600`) `P50 = 23.777 ms / P99 = 36.613 ms`.
- **Memory Stability (Zero Leak):** Server tree RSS moved from `332,224 KiB` to `332,256 KiB` (`+32 KiB` total across 4 workers and 1,600 full-receipt valuations).

### 3.2 Bottlenecks & Scaling Limits
1. **Sequential Concurrency (`c=1`):** Adding workers (`k=2, 4`) cannot beat single-request serial latency (`~2.21 ms`, `425–427 req/s`), yielding expected Amdahl efficiency `0.502` (`k=2`) and `0.251` (`k=4`).
2. **Optimal Multi-Worker Sweet Spot (`k=4`):** Achieves `77.3%–82.2%` efficiency (`1,445–1,528 req/s`) at `~280 MiB` total server RSS, slashing `c=32` P99 latency from `95.58 ms` (`k=1`) to `38.82 ms`.
3. **8-Worker Saturation & Contention (`k=8`):** Peak throughput reaches `2,051.0 req/s` (`c=64`), with efficiency dropping to `42.0%–55.1%` due to (a) heterogeneous macOS core scheduling + shared-host contention against 64 client generator threads, (b) `520 MiB` cumulative spawned worker RSS, and (c) `canonical_json_encode` + FastAPI middleware per-request serialization cost (`~512.5 ms` startup).
4. **Throughput Cost of Diagnostics vs. Early Validation Rejects:** Adding full ARSC + Risk reduces 4-worker single-item throughput by `36.8%` (`1,470 -> 929 req/s`), whereas ASGI/Pydantic rejects sustain `12,122 req/s` and trust-gate stale rejects sustain `5,507 req/s` pre-pricing.
