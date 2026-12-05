# ASOF v0.8 Research Methods Freeze Declaration

> **Effective Release:** `v0.8.2` (`2026-12-05`)  
> **Active Confirmatory Holdout Spec:** [`docs/preregistration/asof-nse-holdout-2027-v3.json`](preregistration/asof-nse-holdout-2027-v3.json)  
> **Exploration Cutoff:** `2026-11-24` (`0` of `250` confirmatory holdout sessions accrued at freeze time)

## 1. Purpose

Between `v0.8.0` and `v0.8.2`, ASOF transitioned from repairing look-ahead and accounting defects into running structured, reproducible Nairobi Securities Exchange (NSE) empirical research. To prevent researcher degrees of freedom, data-snooping, or silent post-hoc tuning during the `2026-11-25` → late-`2027` prospective window, the `v0.8` research methodology is **formally frozen** as of `v0.8.2`.

## 2. Frozen Methodology Components

1. **Factor Definitions (`asof/factors.py`):**
   - `momentum_20d`, `momentum_60d`, `liquidity_adv20`, `dividend_yield`, `earnings_yield`, and the exploratory `0.5 * dividend_yield - 0.5 * momentum_20d` blend.
   - Strict point-in-time disclosure availability (`notice_date + 1 day` at `00:00 EAT`), comparable `annual_12m` EPS gating (`<= 450` days staleness), and point-in-time split/bonus-issue normalization.
2. **Universe & Corporate-Action Mechanics (`asof/factor_backtest.py`, `asof/study.py`):**
   - Common-equity filter (`common_equity_only=True`: 67 NSE common equities; ETFs, REITs, preference shares, and rights issues excluded).
   - NSE Books Closure convention (`record_date_convention="nse_books_closure"`: `record_date` is the last cum-dividend session `cd`; the immediately following NSE session is ex-dividend `xd`).
   - Chronological event-by-event dividend and split replay with `5%` daily volume participation cap, `40%` max sector cap, and realistic `180 bps` fee + `15 bps` slippage retail friction.
3. **Benchmark & Statutory Kenyan Tax Hurdles (`asof/risk.py`):**
   - Strategy-invariant monthly Equal-Weight Liquid Common-Equity NSE Index (`0` index fee) alongside `Active vs Subset` within-catalog attribution.
   - Statutory Kenyan *Income Tax Act* (Cap. 470) profiles: `resident_individual` (`15%` final WHT on CBK 91-day T-Bills, `5%` dividend WHT, `0%` listed equity CGT) and `resident_corporate` (`30%` corporate income tax on T-Bill interest under s. 35(5) & s. 39, `5%` dividend WHT).
4. **Statistical Inference (`asof/risk.py`, `asof/study.py`):**
   - Bartlett-kernel Newey-West HAC standard errors (`lags = h - 1`) and Benjamini-Hochberg FDR multiple-testing correction (`q <= 0.05`, `|t| >= 2.0`).

## 3. What Is Strictly Prohibited During Holdout Accrual

- **No new factors, blends, signal transforms, or strategy variants** may be added to `asof study` or to the confirmatory evaluation pipeline before all `250` post-`2026-11-24` NSE trading sessions have accrued and been scored once.
- **No threshold, horizon, cost, or turnover-buffer tuning** on any of `H1–H4` or `S1–S4`.
- **No retroactive edits** to `asof-nse-holdout-2027.json` (`v1`), `asof-nse-holdout-2027-v2.json` (`v2`), or `asof-nse-holdout-2027-v3.json` (`v3`).

## 4. What Remains Permitted (Data Maintenance Only)

- **Append-only EOD bar ingestion** via `asof nse-sync` (recording any vendor overlap discrepancies in `reconciliation.jsonl`).
- **Weekly CBK 91-day Treasury Bill auction rate appends** to `docs/cbk-91d-tbill-rates.csv`.
- **Primary-PDF corporate-action and financial-statement catalog ingestion** into `data/nse-catalog/` strictly from official NSE, CDSC, CMA, and issuer filings with `pdf_sha256` digests and verbatim page quotes (expanding issuer coverage or recording newly declared 2026–2027 dividends, splits, and annual EPS).
