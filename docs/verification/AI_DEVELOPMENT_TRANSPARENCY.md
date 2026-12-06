# AI Assistance & Development Transparency Record

> **Purpose:** Documents exact AI tools used during construction and strictly separates AI-assisted generation from human/external design oversight, automated execution, and independent reference verification.

---

## 1. Tools & Model Identifiers Used

| Tool / Platform | Model Identification & Environment Scope | Honest Disclosure of Version Visibility |
|---|---|---|
| **Google Antigravity IDE Multi-Agent Environment** | Google Gemini LLM coordinator & coding/verification subagents | Core implementation, schema/pricing/batch/web refactoring, verification orchestration, and release hardening under candidate direction. |
| **Anthropic Claude** | Claude conversational coding & design review sessions | Shaped core financial design and hardening decisions early in construction: strict UTF-8 JSON numeric literal parsing (rejecting Python binary floats), inline custom `holidays` support, explicit `discount_date_basis`, `--lean` batch execution, and the Excel `PRICE(...) = 94.63436162` vector check. |
| **OpenAI ChatGPT** | External adversarial review prompts | Adversarial audit prompts pasted by the candidate to challenge statistical assumptions, streaming edge cases, documentation claims, and submission readiness. |
| **Static Analysis & External Non-AI Oracles** | `QuantLib 1.44` (BSD-3-Clause C++ via SWIG), `ruff`, `mypy --strict`, `pytest`, `Hypothesis`, `Vitest`, `Playwright`, `pip-audit`, `pnpm audit` | Fully deterministic non-AI software tools pinned via `uv.lock` and `web/pnpm-lock.yaml`. |

---

## 2. Explicit Responsibility & Verification Separation Matrix

| Activity Category | Actual Actor & Basis | What Is Claimed vs. Explicitly Not Claimed |
|---|---|---|
| **Domain Scoping & Governance Decisions** | Candidate (`Nithin`) locked challenge scope, 5:00 PM IST freeze, and architectural decisions (`ADR-001`–`ADR-005`). | AI did not define grading rules or waive challenge mandates. |
| **Code & Documentation Drafting** | Iteratively generated and reviewed with Antigravity Gemini, Claude, and ChatGPT under project workspace rules and candidate supervision. | AI authorship of source code is **never** presented as proof of correctness. |
| **Independent Code & Math Audits (Diagnosed Bugs & Fixes)** | Candidate + multi-model adversarial reviews identified concrete bugs caught after initial drafts:<br>1. **`ACT_ACT_ICMA` exponent bug (`pricing/kernel.py`):** Initial formula used sequential `n_i + w_i`, mis-indexing discounting across irregular stubs instead of unified anchored `m * alpha_ICMA(settle, target_i)`.<br>2. **`MappingProxyType` spawn pickling failure:** `ProcessPoolExecutor("spawn")` failed serializing immutable dict views; fixed via frozen tuple wrapper `_SerializedWorkItem`.<br>3. **Unnormalized custom `dv01_per_100` bump:** Custom finite-difference bump `h` lacked `0.0001 / h` normalization to 1 bp.<br>4. **Frontend raw JSON float coercion & delayed response races:** Standard JSON serializers coerced decimals into JS `number`; fixed via lossless `requestRawJson` and sequence cancellation tokens.<br>5. **Masked batch-benchmark key mismatch (`50/50`):** Benchmark payload key omission hid batch errors until body-level assertions caught it.<br>6. **NDJSON streaming `seen_ids=None` bypass:** Streaming parser skipped duplicate ID tracking across chunk boundaries to avoid $O(N)$ RAM; fixed via disk-backed SQLite `DiskBackedItemIdIndex` capped at a `1 MiB` page cache.<br>7. **Unary `-term` Decimal context leak:** Negating a high-precision `Decimal` via Python `-x` used ambient `localcontext()` instead of trapped `ctx.minus(x)` inside Student-$t$ inversion.<br>8. **Uvicorn `daemon=True` & 2-CPU Vitest races:** `uvicorn(..., workers=k)` failed inside a daemonized spawn process (`daemon=False` fix), while `pricing.test.tsx` (`document.body.innerHTML = ""` skipping RTL `cleanup()` at 5s) and `a11y.test.tsx` (synchronous focus check racing `requestAnimationFrame`) flaked on 2-CPU CI runners. | Every bug above reflects genuine observed diagnoses and fixes, with zero fabricated entries. |
| **Automated Execution Evidence** | Executed directly in OS shells, Docker non-root containers (`uid=999`), Chromium Playwright, and GitHub Actions Linux runners. | Passed/failed counts reflect exact terminal & CI logs. |
| **Independent Oracle Validation** | `QuantLib 1.44` (`520` bonds + `180` day-count vectors), published Microsoft Excel / ISDA / ICMA vectors, and separately written 120-digit/500-digit/600-digit references. | Proves parity against non-AI external financial authorities rather than self-authored assertions alone. |

---

## 3. Explicit Integrity Rule

No AI agent claim is treated as self-validating proof. Only directly executed tests, clean container builds, signed/audited lockfiles, external financial reference parity (`QuantLib 1.44` and published standards), and live GitHub Actions workflow statuses constitute valid submission evidence.
