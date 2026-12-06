# AI Assistance & Development Transparency Record

> **Purpose:** Documents exact AI tools used during construction and strictly separates AI-assisted generation from human/external design oversight, automated execution, and independent reference verification.

---

## 1. Tools & Model Identifiers Used

| Tool / Platform | Model Identification & Environment Scope | Honest Disclosure of Version Visibility |
|---|---|---|
| **Google Antigravity IDE Multi-Agent Environment** | Google Gemini LLM coordinator & coding/research subagents | Exact internal checkpoint minor build hash is not exposed in the runtime environment API; recorded faithfully at platform/family level (`Google Gemini LLMs via Antigravity IDE`). |
| **External Challenge Evaluation / Audit LLM** | OpenAI ChatGPT / Codex external review prompts | Utilized solely as external adversarial review prompts pasted by the candidate to challenge defects and rubric readiness. |
| **Static Analysis & External Non-AI Oracles** | `QuantLib 1.44` (BSD-3-Clause C++ via SWIG), `ruff`, `mypy --strict`, `pytest`, `Hypothesis`, `Vitest`, `Playwright`, `pip-audit`, `pnpm audit` | Fully deterministic non-AI software tools pinned via `uv.lock` and `web/pnpm-lock.yaml`. |

---

## 2. Explicit Responsibility & Verification Separation Matrix

| Activity Category | Actual Actor & Basis | What Is Claimed vs. Explicitly Not Claimed |
|---|---|---|
| **Domain Scoping & Governance Decisions** | Candidate (`Nithin`) locked challenge scope, 5:00 PM IST freeze, and architectural decisions (`ADR-001`–`ADR-005`). | AI did not define grading rules or waive challenge mandates. |
| **Code & Documentation Drafting** | Generated/refactored iteratively by Antigravity Gemini coding agents under workspace rules and candidate prompts. | AI authorship of source code is **never** presented as proof of correctness. |
| **Independent Code & Math Audits (Real Catches)** | Candidate + external audits identified concrete bugs caught after initial AI drafts: (1) `ACT_ACT_ICMA` discounting formula error (`n_i + w_i` vs anchored `m * alpha_ICMA` across irregular stubs); (2) `MappingProxyType` spawn pickling failure; (3) unnormalized `dv01_per_100` for custom bumps; (4) frontend float conversion bug; (5) masked batch-benchmark payload mismatch (`50/50`); (6) NDJSON `seen_ids=None` streaming uniqueness bypass; (7) unary `-term` ambient Decimal context leak caught by `Context(prec=5, traps=[Inexact])` in Student-$t$ inversion. | Every bug above reflects genuine observed diagnoses and fixes, with zero fabricated entries. |
| **Automated Execution Evidence** | Executed directly in OS shells, Docker non-root containers (`uid=999`), Chromium Playwright, and GitHub Actions Linux runners. | Passed/failed counts reflect exact terminal & CI logs. |
| **Independent Oracle Validation** | `QuantLib 1.44` (`520` bonds + `180` day-count vectors), published Microsoft Excel / ISDA / ICMA vectors, and separately written 120-digit/500-digit/rational references. | Proves parity against non-AI external financial authorities rather than self-authored assertions alone. |

---

## 3. Explicit Integrity Rule

No AI agent claim is treated as self-validating proof. Only directly executed tests, clean container builds, signed/audited lockfiles, external financial reference parity (`QuantLib 1.44` and published standards), and live GitHub Actions workflow statuses constitute valid submission evidence.
