# Independent Study Reproduction Guide

This directory pins the exact market-data and corporate-action provenance required for any external reviewer to reproduce [`docs/nse-empirical-study-2023-2026.md`](../nse-empirical-study-2023-2026.md) from a clean Git clone.

## What Is Committed vs. Synced Locally

| Artifact | Repository Location | License / Redistribution Basis |
|---|---|---|
| Factual dividend, EPS, split & instrument catalog | [`data/nse-catalog/`](../../data/nse-catalog/) | Publicly committed (extracted factual figures, official URLs, `pdf_sha256` digests, and short fair-dealing verification quotes; zero full-text PDFs) |
| CBK 91-day Treasury Bill auction schedule | [`docs/cbk-91d-tbill-rates.csv`](../cbk-91d-tbill-rates.csv) | Publicly committed official Central Bank of Kenya auction series |
| Deterministic 74-listing universe lockfile | [`docs/reproducibility/nse-universe-2023-2026.lock.json`](./nse-universe-2023-2026.lock.json) | Publicly committed per-ticker bar counts, session bounds, and SHA-256 digests (`62,970` bars, `2023-01-03` → `2026-11-24`) |
| Raw daily OHLCV vendor CSVs | Synced locally into `./repro-universe` (`.gitignore`d) | Fetched directly by the reviewer via `asof reproduce-study` |

## Clean-Clone Reproduction (2 Commands)

```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"

.venv/bin/asof reproduce-study \
  --workspace ./repro-universe \
  --out-md ./repro-study.md \
  --out-json ./repro-study.json
```

### What `asof reproduce-study` Does

1. **Seeds canonical NSE listing metadata** (`issuer`, `instrument`, `sector`, `asset_class`) for all 74 listings from `nse-universe-2023-2026.lock.json`.
2. **Syncs raw unadjusted OHLCV bars** (`2023-01-03` → `2026-11-24`) via `asof nse-sync` (`stockanalysis` by default, or `--provider eodhd --api-key ...`). Any post-`2026-11-24` sessions are automatically clipped prior to study execution so future holdout bars never leak into the historical study.
3. **Verifies every symbol and catalog file against SHA-256 digests** (`verification.canonical_bars_match`, `verification.catalog_match`), explicitly listing any `drifted_tickers` or `missing_tickers` if an upstream EOD vendor retroactively revised a historical tick.
4. **Executes the full econometric study** (`run_empirical_study`) using `data/nse-catalog/` and `docs/cbk-91d-tbill-rates.csv` under statutory Kenyan tax conventions (`resident_individual` 15% T-Bill WHT default + `resident_corporate` 30% T-Bill CIT side-by-side).

## Offline Lockfile Verification

If you already have a local universe snapshot (for example `./local-data/universe` or `./repro-universe`), verify its exact cryptographic match without network access:

```sh
.venv/bin/asof reproduce-study --workspace ./local-data/universe --verify-only
```
