# Indenture Synthetic Sample Fixtures

All JSON files under `fixtures/` are strictly deterministic, self-contained synthetic examples (`SYNTHETIC_EXPERIMENT` / `SYNTHETIC_EVAL_FEED`) used to exercise every CLI workflow offline with zero hidden defaults:

- [`bonds/regular_usd_5y.json`](bonds/regular_usd_5y.json) — 5Y USD `30_360_US_NASD` semi-annual fixed-rate bullet term sheet (`indenture validate` / `price` / `demand orderbook`).
- [`market/regular_usd_yield.json`](market/regular_usd_yield.json) — Explicit yield observation bound to `EVAL_EXPLICIT_POLICY`.
- [`policy/explicit_market_policy.json`](policy/explicit_market_policy.json) — Explicit zero-hidden-default `MarketQualityPolicy` configuration.
- [`batch/sample_batch.json`](batch/sample_batch.json) — Multi-instrument manifest mixing regular USD, short-stub INR, and leap-EOM USD items (`indenture batch`).
- [`demand/observed_sample.json`](demand/observed_sample.json) — Labelled synthetic `OBSERVED_PRICE_QUANTITY` isoelastic points (`indenture demand observed`).
- [`demand/orderbook_sample.json`](demand/orderbook_sample.json) — Labelled synthetic `ORDERBOOK_IMPLIED` competitive/non-competitive bids and `UNIFORM_PRICE` auction config (`indenture demand orderbook`).
