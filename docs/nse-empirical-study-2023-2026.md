# ASOF Empirical NSE Factor Study

> **Status: EXPLORATORY (Methods Frozen at v0.8.2).** Strategy and blend choices below were informed by earlier full-sample exploration that included the 2025-2026 window, so the out-of-sample split is a *pseudo* out-of-sample check, not a confirmatory test. Confirmatory evaluation is reserved for the hash-pinned pre-registered holdout in `docs/preregistration/`.

> **Research question:** Across a multi-year Nairobi Securities Exchange common-equity universe, do point-in-time price and fundamental factors provide statistically and economically measurable excess value after realistic Kenyan transaction costs, liquidity constraints, corporate-action adjustments, and statutory after-tax KES risk-free benchmarks?

## 1. Provenance & Study Design

- **Universe snapshot:** `local-data/universe` (`74` total listings; `67` common equities analyzed, `7` non-common instruments excluded `['ALP', 'GLD', 'HFCK-R', 'KPLC-P4', 'KPLC-P7', 'LAPR', 'SMWF']` when `common_equity_only=True`; `62,970` daily bars, SHA-256 `646ea41e4e263610…`)
- **Full sample:** `2023-01-03` → `2026-11-24` (`966` sessions)
- **In-sample / Discovery:** `2023-01-03` → `2024-12-31` (`492` sessions)
- **Pseudo Out-of-Sample (exploratory):** `2025-01-02` → `2026-11-24` (`474` sessions, cutoff `2025-01-01`)
- **Primary liquidity & corporate-action conventions:** 20D KES ADV ≥ `500,000` KES; monthly rebalance; `40%` max sector cap; `5%` daily volume participation cap; NSE Books Closure convention (`record_date_convention=nse_books_closure`, `record_date` = last cum-dividend `cd` session, next trading session = `xd`)
- **Kenyan statutory tax profiles (*Income Tax Act*, Cap. 470):** Primary default `resident_individual` (`15%` final WHT on CBK 91-day T-Bill interest under s. 35(5); `5%` WHT on listed dividends; `0%` CGT under 8th Sched.), reported alongside `resident_corporate` (`30%` corporate income tax on T-Bill interest under s. 35(5) & s. 39) and `rf = 0%`.
- **Benchmark attribution:** `Active vs EW` measures excess return over a strategy-invariant monthly Equal-Weight Liquid Common-Equity NSE Index (`0` index fee); `Active vs Subset` measures excess return over an equal-weight portfolio of the factor's own scored universe on its rebalance dates (isolating within-subset selection from catalog coverage breadth).
- **Dividend catalog:** `112` notices, `48` approved/paid events (`48` verified ex/record dates, `0` missing ex/record dates; SHA-256 `3998c3fcc1b20eda…`)
- **Financials catalog:** `32` records (`31` comparable 12m EPS records; SHA-256 `bcedac71a7f5279c…`)
- **Split / bonus-issue catalog:** `2` verified corporate actions (`['CIC', 'KNRE']`)

## 2. Data Hygiene & Survivorship Disclosure

- **Zero-volume sessions:** `14,938` / `62,970` (`23.72%`) — confirming why strict ADV liquidity filters and multi-day exit caps are essential on the NSE.
- **Stale / delisted / inactive listings:** `17` listings ceased trading prior to `2026-11-24`.
- **Unexplained price discontinuities (≥ `35.0%` without recorded split):** `14` across all 74 listings (`7` on common equities after reconciling verified bonus issues and excluding rights/ETFs).

| Symbol | Asset Class | Session | Prev Close | Close | 1D Move | Recorded Split |
|---|---|---|---:|---:|---:|---|
| `OCH` | `common_equity` | 2026-10-28 | 7.22 | 21.55 | +198.48% | No |
| `HFCK-R` | `rights` | 2024-11-25 | 0.01 | 0.02 | +100.00% | No |
| `HFCK-R` | `rights` | 2024-11-14 | 3.15 | 0.16 | -94.92% | No |
| `HFCK-R` | `rights` | 2024-11-20 | 0.05 | 0.01 | -80.00% | No |
| `GLD` | `etf` | 2026-01-20 | 3260 | 5685 | +74.39% | No |
| `HFCK-R` | `rights` | 2024-11-15 | 0.16 | 0.05 | -68.75% | No |

## 3. Cross-Sectional Rank-IC with Newey-West HAC & Benjamini-Hochberg FDR

Forward returns are evaluated on a point-in-time split-and-dividend total-return basis across `(entry, exit]`. Overlapping `h`-day forward returns exhibit lag `h - 1` autocorrelation; all t-statistics use Bartlett-kernel Newey-West HAC standard errors (`lags = h - 1`), and `q-value` applies Benjamini-Hochberg FDR correction across all tested `(factor, horizon)` hypotheses within each window.

### Full Sample

| Factor | Horizon | Sessions | Avg N | Mean IC | HAC t-stat | p-value | BH FDR q | Hit Rate | Quantile Spread |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d` | 1d | 938 | 24.2 | -0.0220 | -2.74 | 0.0061 |  **0.0103** | +46.70% | -0.18% |
| `momentum_20d` | 5d | 941 | 24.1 | -0.0707 | -5.13 | 0.0000 |  **0.0000** | +40.49% | -0.61% |
| `momentum_20d` | 20d | 926 | 24.0 | -0.0840 | -3.71 | 0.0002 |  **0.0009** | +39.85% | -1.16% |
| `momentum_60d` | 1d | 900 | 24.5 | -0.0246 | -3.17 | 0.0015 |  **0.0040** | +46.11% | -0.15% |
| `momentum_60d` | 5d | 901 | 24.4 | -0.0730 | -5.17 | 0.0000 |  **0.0000** | +39.51% | -0.55% |
| `momentum_60d` | 20d | 886 | 24.3 | -0.0789 | -3.04 | 0.0024 |  **0.0053** | +38.04% | -0.97% |
| `liquidity_adv20` | 1d | 957 | 24.1 | -0.0029 | -0.38 | 0.7016 | 0.7429 | +49.74% | -0.07% |
| `liquidity_adv20` | 5d | 961 | 24.0 | 0.0030 | 0.21 | 0.8362 | 0.8362 | +49.95% | -0.31% |
| `liquidity_adv20` | 20d | 946 | 23.9 | 0.0102 | 0.43 | 0.6683 | 0.7429 | +49.79% | -0.69% |
| `dividend_yield` | 1d | 683 | 11.0 | 0.0227 | 1.57 | 0.1154 | 0.1384 | +51.98% | +0.08% |
| `dividend_yield` | 5d | 680 | 11.0 | 0.0595 | 2.44 | 0.0145 |  **0.0201** | +55.74% | +0.42% |
| `dividend_yield` | 20d | 665 | 11.1 | 0.1112 | 2.61 | 0.0091 |  **0.0137** | +63.16% | +1.88% |
| `earnings_yield` | 1d | 956 | 7.4 | 0.0429 | 2.98 | 0.0029 |  **0.0057** | +53.45% | +0.12% |
| `earnings_yield` | 5d | 960 | 7.4 | 0.0669 | 2.73 | 0.0063 |  **0.0103** | +54.58% | +0.61% |
| `earnings_yield` | 20d | 945 | 7.3 | 0.1447 | 3.29 | 0.0010 |  **0.0030** | +62.43% | +2.49% |
| `composite` | 1d | 682 | 11.0 | 0.0257 | 1.77 | 0.0774 | 0.0995 | +53.08% | +0.11% |
| `composite` | 5d | 679 | 11.0 | 0.1026 | 4.64 | 0.0000 |  **0.0000** | +58.17% | +0.63% |
| `composite` | 20d | 664 | 11.1 | 0.1437 | 3.56 | 0.0004 |  **0.0014** | +68.07% | +2.03% |

### In-Sample

| Factor | Horizon | Sessions | Avg N | Mean IC | HAC t-stat | p-value | BH FDR q | Hit Rate | Quantile Spread |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d` | 1d | 465 | 18.8 | -0.0214 | -1.77 | 0.0764 | 0.1528 | +47.31% | -0.23% |
| `momentum_20d` | 5d | 472 | 18.8 | -0.0714 | -3.55 | 0.0004 |  **0.0023** | +40.04% | -0.76% |
| `momentum_20d` | 20d | 472 | 18.8 | -0.1099 | -3.35 | 0.0008 |  **0.0037** | +37.71% | -1.65% |
| `momentum_60d` | 1d | 427 | 19.1 | -0.0450 | -3.92 | 0.0001 |  **0.0008** | +42.15% | -0.27% |
| `momentum_60d` | 5d | 432 | 19.0 | -0.0875 | -4.01 | 0.0001 |  **0.0008** | +38.89% | -0.92% |
| `momentum_60d` | 20d | 432 | 19.0 | -0.0940 | -2.44 | 0.0148 | 0.0534 | +33.80% | -1.75% |
| `liquidity_adv20` | 1d | 484 | 18.6 | -0.0138 | -1.16 | 0.2453 | 0.3154 | +46.90% | -0.09% |
| `liquidity_adv20` | 5d | 492 | 18.6 | -0.0232 | -1.03 | 0.3042 | 0.3650 | +45.73% | -0.38% |
| `liquidity_adv20` | 20d | 492 | 18.6 | -0.0217 | -0.58 | 0.5641 | 0.5973 | +42.07% | -1.04% |
| `dividend_yield` | 1d | 210 | 8.8 | 0.0263 | 0.79 | 0.4270 | 0.4804 | +51.43% | +0.04% |
| `dividend_yield` | 5d | 211 | 8.8 | 0.0690 | 1.31 | 0.1886 | 0.2612 | +55.45% | +0.21% |
| `dividend_yield` | 20d | 211 | 8.8 | 0.1337 | 1.39 | 0.1655 | 0.2483 | +65.88% | +1.53% |
| `earnings_yield` | 1d | 483 | 6.1 | 0.0439 | 1.93 | 0.0535 | 0.1258 | +51.97% | +0.08% |
| `earnings_yield` | 5d | 491 | 6.1 | 0.0703 | 1.91 | 0.0559 | 0.1258 | +54.58% | +0.48% |
| `earnings_yield` | 20d | 491 | 6.1 | 0.1251 | 1.98 | 0.0480 | 0.1258 | +60.90% | +2.38% |
| `composite` | 1d | 209 | 8.8 | 0.0040 | 0.12 | 0.9030 | 0.9030 | +49.76% | +0.06% |
| `composite` | 5d | 210 | 8.8 | 0.0692 | 1.51 | 0.1316 | 0.2200 | +49.52% | +0.19% |
| `composite` | 20d | 210 | 8.8 | 0.1317 | 1.50 | 0.1345 | 0.2200 | +63.81% | +1.88% |

### Pseudo Out-of-Sample

| Factor | Horizon | Sessions | Avg N | Mean IC | HAC t-stat | p-value | BH FDR q | Hit Rate | Quantile Spread |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d` | 1d | 473 | 29.5 | -0.0225 | -2.13 | 0.0329 | 0.0630 | +46.09% | -0.12% |
| `momentum_20d` | 5d | 469 | 29.5 | -0.0699 | -3.71 | 0.0002 |  **0.0019** | +40.94% | -0.46% |
| `momentum_20d` | 20d | 454 | 29.5 | -0.0571 | -1.90 | 0.0570 | 0.0855 | +42.07% | -0.65% |
| `momentum_60d` | 1d | 473 | 29.3 | -0.0062 | -0.59 | 0.5548 | 0.5548 | +49.68% | -0.04% |
| `momentum_60d` | 5d | 469 | 29.3 | -0.0596 | -3.28 | 0.0010 |  **0.0046** | +40.09% | -0.21% |
| `momentum_60d` | 20d | 454 | 29.2 | -0.0645 | -1.86 | 0.0623 | 0.0863 | +42.07% | -0.23% |
| `liquidity_adv20` | 1d | 473 | 29.6 | 0.0082 | 0.87 | 0.3839 | 0.4065 | +52.64% | -0.05% |
| `liquidity_adv20` | 5d | 469 | 29.6 | 0.0304 | 1.82 | 0.0690 | 0.0888 | +54.37% | -0.24% |
| `liquidity_adv20` | 20d | 454 | 29.6 | 0.0448 | 1.69 | 0.0912 | 0.1094 | +58.15% | -0.31% |
| `dividend_yield` | 1d | 473 | 12.0 | 0.0211 | 1.43 | 0.1523 | 0.1713 | +52.22% | +0.10% |
| `dividend_yield` | 5d | 469 | 12.0 | 0.0553 | 2.11 | 0.0350 | 0.0630 | +55.86% | +0.52% |
| `dividend_yield` | 20d | 454 | 12.1 | 0.1007 | 2.42 | 0.0156 |  **0.0431** | +61.89% | +2.04% |
| `earnings_yield` | 1d | 473 | 8.7 | 0.0418 | 2.39 | 0.0168 |  **0.0431** | +54.97% | +0.16% |
| `earnings_yield` | 5d | 469 | 8.7 | 0.0633 | 1.98 | 0.0479 | 0.0784 | +54.58% | +0.76% |
| `earnings_yield` | 20d | 454 | 8.7 | 0.1660 | 2.77 | 0.0057 |  **0.0204** | +64.10% | +2.62% |
| `composite` | 1d | 473 | 12.0 | 0.0353 | 2.31 | 0.0210 |  **0.0472** | +54.55% | +0.14% |
| `composite` | 5d | 469 | 12.0 | 0.1176 | 4.83 | 0.0000 |  **0.0000** | +62.05% | +0.82% |
| `composite` | 20d | 454 | 12.1 | 0.1493 | 3.52 | 0.0004 |  **0.0026** | +70.04% | +2.09% |

## 3b. Microstructure Robustness (Stale Prices & Bid-Ask Bounce)

About a quarter of NSE bars have zero volume, so many closes are stale marks that mechanically manufacture short-term reversal. Variants: `baseline` (as above); `traded_both_days` (signal, entry and exit sessions must all have volume > 0); `traded_skip1` (additionally enter one session after the signal close); `traded_skip1_adv2m` (same, with 20D ADV >= 2M KES).

| Variant | Factor | Horizon | Window | Sessions | Avg N | Mean IC | HAC t-stat | BH FDR q |
|---|---|---:|---|---:|---:|---:|---:|---:|
| `baseline` | `momentum_20d` | 5d | full | 941 | 24.1 | -0.0707 | -5.13 | 0.0000 |
| `baseline` | `momentum_20d` | 20d | full | 926 | 24.0 | -0.0840 | -3.71 | 0.0003 |
| `baseline` | `momentum_60d` | 5d | full | 901 | 24.4 | -0.0730 | -5.17 | 0.0000 |
| `baseline` | `momentum_60d` | 20d | full | 886 | 24.3 | -0.0789 | -3.04 | 0.0024 |
| `baseline` | `composite` | 5d | full | 679 | 11.0 | 0.1026 | 4.64 | 0.0000 |
| `baseline` | `composite` | 20d | full | 664 | 11.1 | 0.1437 | 3.56 | 0.0005 |
| `baseline` | `momentum_20d` | 5d | in_sample | 472 | 18.8 | -0.0714 | -3.55 | 0.0011 |
| `baseline` | `momentum_20d` | 20d | in_sample | 472 | 18.8 | -0.1099 | -3.35 | 0.0016 |
| `baseline` | `momentum_60d` | 5d | in_sample | 432 | 19.0 | -0.0875 | -4.01 | 0.0004 |
| `baseline` | `momentum_60d` | 20d | in_sample | 432 | 19.0 | -0.0940 | -2.44 | 0.0222 |
| `baseline` | `composite` | 5d | in_sample | 210 | 8.8 | 0.0692 | 1.51 | 0.1345 |
| `baseline` | `composite` | 20d | in_sample | 210 | 8.8 | 0.1317 | 1.50 | 0.1345 |
| `baseline` | `momentum_20d` | 5d | out_of_sample | 469 | 29.5 | -0.0699 | -3.71 | 0.0006 |
| `baseline` | `momentum_20d` | 20d | out_of_sample | 454 | 29.5 | -0.0571 | -1.90 | 0.0623 |
| `baseline` | `momentum_60d` | 5d | out_of_sample | 469 | 29.3 | -0.0596 | -3.28 | 0.0015 |
| `baseline` | `momentum_60d` | 20d | out_of_sample | 454 | 29.2 | -0.0645 | -1.86 | 0.0623 |
| `baseline` | `composite` | 5d | out_of_sample | 469 | 12.0 | 0.1176 | 4.83 | 0.0000 |
| `baseline` | `composite` | 20d | out_of_sample | 454 | 12.1 | 0.1493 | 3.52 | 0.0009 |
| `traded_both_days` | `momentum_20d` | 5d | full | 941 | 23.6 | -0.0701 | -5.04 | 0.0000 |
| `traded_both_days` | `momentum_20d` | 20d | full | 926 | 23.4 | -0.0884 | -3.84 | 0.0002 |
| `traded_both_days` | `momentum_60d` | 5d | full | 901 | 23.8 | -0.0723 | -5.07 | 0.0000 |
| `traded_both_days` | `momentum_60d` | 20d | full | 886 | 23.7 | -0.0832 | -3.25 | 0.0012 |
| `traded_both_days` | `composite` | 5d | full | 679 | 11.0 | 0.1027 | 4.64 | 0.0000 |
| `traded_both_days` | `composite` | 20d | full | 664 | 11.1 | 0.1440 | 3.56 | 0.0005 |
| `traded_both_days` | `momentum_20d` | 5d | in_sample | 472 | 17.8 | -0.0696 | -3.42 | 0.0012 |
| `traded_both_days` | `momentum_20d` | 20d | in_sample | 472 | 17.8 | -0.1171 | -3.54 | 0.0012 |
| `traded_both_days` | `momentum_60d` | 5d | in_sample | 432 | 18.0 | -0.0859 | -3.90 | 0.0006 |
| `traded_both_days` | `momentum_60d` | 20d | in_sample | 432 | 18.0 | -0.1007 | -2.71 | 0.0100 |
| `traded_both_days` | `composite` | 5d | in_sample | 210 | 8.8 | 0.0699 | 1.52 | 0.1291 |
| `traded_both_days` | `composite` | 20d | in_sample | 210 | 8.8 | 0.1340 | 1.52 | 0.1291 |
| `traded_both_days` | `momentum_20d` | 5d | out_of_sample | 469 | 29.3 | -0.0706 | -3.72 | 0.0006 |
| `traded_both_days` | `momentum_20d` | 20d | out_of_sample | 454 | 29.2 | -0.0586 | -1.92 | 0.0568 |
| `traded_both_days` | `momentum_60d` | 5d | out_of_sample | 469 | 29.1 | -0.0599 | -3.27 | 0.0016 |
| `traded_both_days` | `momentum_60d` | 20d | out_of_sample | 454 | 29.0 | -0.0666 | -1.90 | 0.0568 |
| `traded_both_days` | `composite` | 5d | out_of_sample | 469 | 12.0 | 0.1174 | 4.82 | 0.0000 |
| `traded_both_days` | `composite` | 20d | out_of_sample | 454 | 12.1 | 0.1486 | 3.50 | 0.0009 |
| `traded_skip1` | `momentum_20d` | 5d | full | 940 | 23.4 | -0.0525 | -3.89 | 0.0002 |
| `traded_skip1` | `momentum_20d` | 20d | full | 925 | 23.2 | -0.0744 | -3.26 | 0.0013 |
| `traded_skip1` | `momentum_60d` | 5d | full | 900 | 23.6 | -0.0581 | -4.01 | 0.0002 |
| `traded_skip1` | `momentum_60d` | 20d | full | 885 | 23.5 | -0.0666 | -2.61 | 0.0091 |
| `traded_skip1` | `composite` | 5d | full | 678 | 11.0 | 0.0977 | 4.40 | 0.0001 |
| `traded_skip1` | `composite` | 20d | full | 663 | 11.0 | 0.1398 | 3.41 | 0.0010 |
| `traded_skip1` | `momentum_20d` | 5d | in_sample | 472 | 17.6 | -0.0497 | -2.52 | 0.0238 |
| `traded_skip1` | `momentum_20d` | 20d | in_sample | 472 | 17.6 | -0.0995 | -2.98 | 0.0121 |
| `traded_skip1` | `momentum_60d` | 5d | in_sample | 432 | 17.8 | -0.0646 | -2.88 | 0.0121 |
| `traded_skip1` | `momentum_60d` | 20d | in_sample | 432 | 17.8 | -0.0767 | -2.07 | 0.0573 |
| `traded_skip1` | `composite` | 5d | in_sample | 210 | 8.8 | 0.0496 | 1.06 | 0.2891 |
| `traded_skip1` | `composite` | 20d | in_sample | 210 | 8.8 | 0.1376 | 1.53 | 0.1513 |
| `traded_skip1` | `momentum_20d` | 5d | out_of_sample | 468 | 29.3 | -0.0552 | -3.01 | 0.0052 |
| `traded_skip1` | `momentum_20d` | 20d | out_of_sample | 453 | 29.2 | -0.0483 | -1.62 | 0.1045 |
| `traded_skip1` | `momentum_60d` | 5d | out_of_sample | 468 | 29.0 | -0.0522 | -2.80 | 0.0076 |
| `traded_skip1` | `momentum_60d` | 20d | out_of_sample | 453 | 28.9 | -0.0570 | -1.63 | 0.1045 |
| `traded_skip1` | `composite` | 5d | out_of_sample | 468 | 12.0 | 0.1192 | 4.98 | 0.0000 |
| `traded_skip1` | `composite` | 20d | out_of_sample | 453 | 12.1 | 0.1408 | 3.31 | 0.0028 |
| `traded_skip1_adv2m` | `momentum_20d` | 5d | full | 940 | 16.1 | -0.0744 | -4.42 | 0.0000 |
| `traded_skip1_adv2m` | `momentum_20d` | 20d | full | 925 | 16.0 | -0.1044 | -3.73 | 0.0004 |
| `traded_skip1_adv2m` | `momentum_60d` | 5d | full | 900 | 16.2 | -0.0568 | -3.18 | 0.0018 |
| `traded_skip1_adv2m` | `momentum_60d` | 20d | full | 885 | 16.1 | -0.0602 | -1.82 | 0.0686 |
| `traded_skip1_adv2m` | `composite` | 5d | full | 654 | 11.0 | 0.0998 | 4.59 | 0.0000 |
| `traded_skip1_adv2m` | `composite` | 20d | full | 639 | 11.0 | 0.1286 | 3.21 | 0.0018 |
| `traded_skip1_adv2m` | `momentum_20d` | 5d | in_sample | 472 | 11.3 | -0.0734 | -2.79 | 0.0159 |
| `traded_skip1_adv2m` | `momentum_20d` | 20d | in_sample | 472 | 11.4 | -0.1351 | -3.15 | 0.0098 |
| `traded_skip1_adv2m` | `momentum_60d` | 5d | in_sample | 432 | 11.4 | -0.0549 | -1.88 | 0.1214 |
| `traded_skip1_adv2m` | `momentum_60d` | 20d | in_sample | 432 | 11.5 | -0.0798 | -1.47 | 0.2114 |
| `traded_skip1_adv2m` | `composite` | 5d | in_sample | 186 | 8.4 | 0.0489 | 1.08 | 0.2790 |
| `traded_skip1_adv2m` | `composite` | 20d | in_sample | 186 | 8.4 | 0.1004 | 1.12 | 0.2790 |
| `traded_skip1_adv2m` | `momentum_20d` | 5d | out_of_sample | 468 | 20.8 | -0.0755 | -3.62 | 0.0009 |
| `traded_skip1_adv2m` | `momentum_20d` | 20d | out_of_sample | 453 | 20.7 | -0.0724 | -2.11 | 0.0422 |
| `traded_skip1_adv2m` | `momentum_60d` | 5d | out_of_sample | 468 | 20.7 | -0.0585 | -2.76 | 0.0086 |
| `traded_skip1_adv2m` | `momentum_60d` | 20d | out_of_sample | 453 | 20.5 | -0.0415 | -1.08 | 0.2790 |
| `traded_skip1_adv2m` | `composite` | 5d | out_of_sample | 468 | 12.0 | 0.1200 | 5.00 | 0.0000 |
| `traded_skip1_adv2m` | `composite` | 20d | out_of_sample | 453 | 12.1 | 0.1402 | 3.30 | 0.0019 |

## 4. Walk-Forward Portfolio Performance at Realistic NSE Retail Costs (180/15 bps)

Compares **strict** verified-entitlement dividends (default) against **scenario** notice-date fallback dividends, reporting `Sharpe (0%)`, **Excess Sharpe (RF)** (`resident_individual` 15% T-Bill WHT), **Excess Sharpe (Corp 30%)** (`resident_corporate` 30% T-Bill CIT), `Active vs EW` (full liquid common-equity index), and `Active vs Subset` (within-catalog selection).

| Strategy | Div Mode | Window | Net Return | CAGR | Max DD | Sharpe (0%) | Excess Sharpe (RF) | Excess Sharpe (Corp 30%) | Active vs EW | Active vs Subset | Net Divs (KES) | Trades |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d_top` | strict | full | -46.13% | -14.70% | 50.99% | -0.59 | -0.98 | -0.91 | -267.47% | -262.23% | 143,781 | 1898 |
| `momentum_20d_top` | strict | in_sample | -22.61% | -12.07% | 41.68% | -0.51 | -1.02 | -0.94 | -64.07% | -63.70% | 55,212 | 1033 |
| `momentum_20d_top` | strict | out_of_sample | -34.86% | -20.27% | 44.91% | -0.80 | -1.08 | -1.03 | -154.94% | -152.76% | 41,446 | 983 |
| `momentum_20d_top` | scenario | full | -46.13% | -14.70% | 50.99% | -0.59 | -0.98 | -0.91 | -267.43% | -262.17% | 143,781 | 1898 |
| `momentum_20d_top` | scenario | in_sample | -22.61% | -12.07% | 41.68% | -0.51 | -1.02 | -0.94 | -64.07% | -63.70% | 55,212 | 1033 |
| `momentum_20d_top` | scenario | out_of_sample | -34.86% | -20.27% | 44.91% | -0.80 | -1.08 | -1.03 | -154.95% | -152.78% | 41,446 | 983 |
| `reversal_20d_bottom` | strict | full | -21.23% | -5.95% | 33.55% | -0.25 | -0.74 | -0.66 | -242.56% | -237.33% | 36,990 | 2087 |
| `reversal_20d_bottom` | strict | in_sample | -19.80% | -10.48% | 33.55% | -0.53 | -1.13 | -1.03 | -61.26% | -60.89% | 21,125 | 1019 |
| `reversal_20d_bottom` | strict | out_of_sample | -0.10% | -0.05% | 21.91% | 0.09 | -0.29 | -0.23 | -120.18% | -118.00% | 19,841 | 1202 |
| `reversal_20d_bottom` | scenario | full | -21.23% | -5.95% | 33.55% | -0.25 | -0.74 | -0.66 | -242.52% | -237.27% | 36,990 | 2087 |
| `reversal_20d_bottom` | scenario | in_sample | -19.80% | -10.48% | 33.55% | -0.53 | -1.13 | -1.03 | -61.26% | -60.89% | 21,125 | 1019 |
| `reversal_20d_bottom` | scenario | out_of_sample | -0.10% | -0.05% | 21.91% | 0.09 | -0.29 | -0.23 | -120.19% | -118.02% | 19,841 | 1202 |
| `reversal_20d_quarterly_buffer` | strict | full | +57.68% | +12.42% | 28.88% | 0.77 | 0.25 | 0.34 | -163.66% | -152.81% | 81,373 | 629 |
| `reversal_20d_quarterly_buffer` | strict | in_sample | +12.76% | +6.21% | 28.88% | 0.44 | -0.20 | -0.09 | -28.71% | -29.37% | 71,103 | 310 |
| `reversal_20d_quarterly_buffer` | strict | out_of_sample | +35.04% | +17.21% | 21.26% | 0.98 | 0.60 | 0.67 | -85.04% | -76.97% | 36,492 | 428 |
| `reversal_20d_quarterly_buffer` | scenario | full | +57.68% | +12.42% | 28.88% | 0.77 | 0.25 | 0.34 | -163.62% | -152.85% | 81,373 | 629 |
| `reversal_20d_quarterly_buffer` | scenario | in_sample | +12.76% | +6.21% | 28.88% | 0.44 | -0.20 | -0.09 | -28.71% | -29.37% | 71,103 | 310 |
| `reversal_20d_quarterly_buffer` | scenario | out_of_sample | +35.04% | +17.21% | 21.26% | 0.98 | 0.60 | 0.67 | -85.05% | -76.99% | 36,492 | 428 |
| `reversal_60d_quarterly_buffer` | strict | full | +54.26% | +11.79% | 27.28% | 0.80 | 0.23 | 0.33 | -167.07% | -158.41% | 108,351 | 576 |
| `reversal_60d_quarterly_buffer` | strict | in_sample | +1.94% | +0.97% | 27.28% | 0.14 | -0.65 | -0.51 | -39.52% | -41.19% | 53,460 | 245 |
| `reversal_60d_quarterly_buffer` | strict | out_of_sample | +50.00% | +23.90% | 14.65% | 1.28 | 0.91 | 0.97 | -70.08% | -62.00% | 24,233 | 274 |
| `reversal_60d_quarterly_buffer` | scenario | full | +54.26% | +11.79% | 27.28% | 0.80 | 0.23 | 0.33 | -167.03% | -158.44% | 108,351 | 576 |
| `reversal_60d_quarterly_buffer` | scenario | in_sample | +1.94% | +0.97% | 27.28% | 0.14 | -0.65 | -0.51 | -39.52% | -41.19% | 53,460 | 245 |
| `reversal_60d_quarterly_buffer` | scenario | out_of_sample | +50.00% | +23.90% | 14.65% | 1.28 | 0.91 | 0.97 | -70.09% | -62.03% | 24,233 | 274 |
| `dividend_yield_top` | strict | full | +206.82% | +33.40% | 13.17% | 1.77 | 1.25 | 1.34 | -14.51% | -27.42% | 294,840 | 231 |
| `dividend_yield_top` | strict | in_sample | +46.03% | +20.92% | 11.97% | 1.27 | 0.59 | 0.71 | +4.57% | +6.95% | 37,577 | 105 |
| `dividend_yield_top` | strict | out_of_sample | +91.20% | +40.86% | 13.38% | 2.00 | 1.62 | 1.68 | -28.89% | -40.11% | 117,977 | 111 |
| `dividend_yield_top` | scenario | full | +206.82% | +33.40% | 13.17% | 1.77 | 1.25 | 1.34 | -14.47% | -27.45% | 294,840 | 231 |
| `dividend_yield_top` | scenario | in_sample | +46.03% | +20.92% | 11.97% | 1.27 | 0.59 | 0.71 | +4.57% | +6.95% | 37,577 | 105 |
| `dividend_yield_top` | scenario | out_of_sample | +91.20% | +40.86% | 13.38% | 2.00 | 1.62 | 1.68 | -28.90% | -40.14% | 117,977 | 111 |
| `composite_yield_reversal` | strict | full | +134.57% | +24.50% | 14.62% | 1.57 | 0.97 | 1.07 | -86.76% | -99.67% | 228,174 | 393 |
| `composite_yield_reversal` | strict | in_sample | +32.44% | +15.14% | 11.63% | 1.16 | 0.32 | 0.46 | -9.02% | -6.64% | 26,510 | 145 |
| `composite_yield_reversal` | strict | out_of_sample | +67.66% | +31.41% | 14.58% | 1.76 | 1.34 | 1.41 | -52.42% | -63.64% | 115,164 | 224 |
| `composite_yield_reversal` | scenario | full | +134.60% | +24.51% | 14.62% | 1.57 | 0.97 | 1.07 | -86.69% | -99.67% | 228,154 | 394 |
| `composite_yield_reversal` | scenario | in_sample | +32.44% | +15.14% | 11.63% | 1.16 | 0.32 | 0.46 | -9.02% | -6.64% | 26,510 | 145 |
| `composite_yield_reversal` | scenario | out_of_sample | +67.68% | +31.42% | 14.58% | 1.77 | 1.35 | 1.42 | -52.41% | -63.65% | 115,147 | 223 |

## 5. Transaction-Cost × Liquidity Sensitivity Matrix (Full Sample, Strict Dividends)

| Strategy | Fee / Slip (bps) | Min 20D ADV (KES) | Net Return | CAGR | Max DD | Excess Sharpe (RF) | Excess Sharpe (Corp 30%) | Active vs EW | Active vs Subset | Turnover |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d_top` | 10/5 | 0 | +21.90% | +5.22% | 39.78% | -0.07 | -0.00 | -176.01% | -176.58% | 50.16x |
| `momentum_20d_top` | 10/5 | 500,000 | +77.07% | +15.82% | 29.89% | 0.38 | 0.45 | -144.26% | -139.03% | 84.91x |
| `momentum_20d_top` | 10/5 | 2,000,000 | +173.34% | +29.49% | 22.31% | 0.94 | 1.01 | -67.14% | -58.32% | 94.44x |
| `momentum_20d_top` | 100/10 | 0 | -21.72% | -6.10% | 45.05% | -0.58 | -0.51 | -219.64% | -220.21% | 41.51x |
| `momentum_20d_top` | 100/10 | 500,000 | -3.06% | -0.80% | 32.92% | -0.33 | -0.26 | -224.40% | -219.16% | 61.58x |
| `momentum_20d_top` | 100/10 | 2,000,000 | +51.69% | +11.30% | 30.83% | 0.19 | 0.27 | -188.79% | -179.97% | 68.13x |
| `momentum_20d_top` | 180/15 | 0 | -54.48% | -18.31% | 62.28% | -1.16 | -1.10 | -252.39% | -252.96% | 34.38x |
| `momentum_20d_top` | 180/15 | 500,000 | -46.13% | -14.70% | 50.99% | -0.98 | -0.91 | -267.47% | -262.23% | 46.69x |
| `momentum_20d_top` | 180/15 | 2,000,000 | -11.20% | -3.01% | 38.18% | -0.44 | -0.38 | -251.68% | -242.86% | 51.14x |
| `reversal_20d_bottom` | 10/5 | 0 | +192.80% | +31.80% | 17.94% | 1.52 | 1.64 | -5.11% | -5.68% | 83.74x |
| `reversal_20d_bottom` | 10/5 | 500,000 | +168.10% | +28.85% | 21.02% | 1.05 | 1.14 | -53.24% | -48.00% | 112.70x |
| `reversal_20d_bottom` | 10/5 | 2,000,000 | +225.13% | +35.40% | 26.84% | 1.39 | 1.48 | -15.36% | -6.53% | 123.98x |
| `reversal_20d_bottom` | 100/10 | 0 | +106.82% | +20.54% | 24.76% | 0.81 | 0.92 | -91.10% | -91.66% | 71.97x |
| `reversal_20d_bottom` | 100/10 | 500,000 | +44.43% | +9.91% | 25.41% | 0.12 | 0.21 | -176.91% | -171.67% | 79.16x |
| `reversal_20d_bottom` | 100/10 | 2,000,000 | +78.56% | +16.07% | 33.42% | 0.45 | 0.53 | -161.92% | -153.10% | 87.29x |
| `reversal_20d_bottom` | 180/15 | 0 | +53.97% | +11.73% | 30.71% | 0.23 | 0.34 | -143.95% | -144.52% | 63.56x |
| `reversal_20d_bottom` | 180/15 | 500,000 | -21.23% | -5.95% | 33.55% | -0.74 | -0.66 | -242.56% | -237.33% | 57.72x |
| `reversal_20d_bottom` | 180/15 | 2,000,000 | +3.59% | +0.91% | 38.78% | -0.36 | -0.28 | -236.89% | -228.07% | 64.07x |
| `reversal_20d_quarterly_buffer` | 10/5 | 0 | +190.45% | +31.53% | 33.34% | 0.97 | 1.03 | -7.46% | -6.92% | 32.65x |
| `reversal_20d_quarterly_buffer` | 10/5 | 500,000 | +110.88% | +21.14% | 24.44% | 0.70 | 0.78 | -110.46% | -99.61% | 23.62x |
| `reversal_20d_quarterly_buffer` | 10/5 | 2,000,000 | +155.00% | +27.20% | 31.34% | 0.99 | 1.08 | -85.48% | -71.54% | 20.82x |
| `reversal_20d_quarterly_buffer` | 100/10 | 0 | +154.93% | +27.19% | 34.47% | 0.80 | 0.87 | -42.99% | -42.45% | 30.52x |
| `reversal_20d_quarterly_buffer` | 100/10 | 500,000 | +80.70% | +16.43% | 26.80% | 0.46 | 0.55 | -140.64% | -129.79% | 21.35x |
| `reversal_20d_quarterly_buffer` | 100/10 | 2,000,000 | +125.82% | +23.29% | 32.06% | 0.81 | 0.89 | -114.66% | -100.72% | 19.16x |
| `reversal_20d_quarterly_buffer` | 180/15 | 0 | +126.48% | +23.38% | 35.59% | 0.65 | 0.72 | -71.43% | -70.89% | 28.76x |
| `reversal_20d_quarterly_buffer` | 180/15 | 500,000 | +57.68% | +12.42% | 28.88% | 0.25 | 0.34 | -163.66% | -152.81% | 19.61x |
| `reversal_20d_quarterly_buffer` | 180/15 | 2,000,000 | +102.97% | +19.96% | 32.69% | 0.64 | 0.73 | -137.51% | -123.57% | 17.83x |
| `reversal_60d_quarterly_buffer` | 10/5 | 0 | +102.65% | +19.91% | 27.54% | 0.61 | 0.70 | -95.27% | -97.60% | 21.79x |
| `reversal_60d_quarterly_buffer` | 10/5 | 500,000 | +110.69% | +21.11% | 25.46% | 0.76 | 0.86 | -110.65% | -101.98% | 23.54x |
| `reversal_60d_quarterly_buffer` | 10/5 | 2,000,000 | +128.38% | +23.65% | 29.85% | 0.86 | 0.96 | -112.10% | -94.14% | 18.09x |
| `reversal_60d_quarterly_buffer` | 100/10 | 0 | +81.57% | +16.57% | 28.66% | 0.45 | 0.53 | -116.35% | -118.68% | 20.85x |
| `reversal_60d_quarterly_buffer` | 100/10 | 500,000 | +78.38% | +16.04% | 26.01% | 0.47 | 0.57 | -142.96% | -134.29% | 21.24x |
| `reversal_60d_quarterly_buffer` | 100/10 | 2,000,000 | +104.67% | +20.21% | 30.45% | 0.68 | 0.78 | -135.81% | -117.85% | 16.97x |
| `reversal_60d_quarterly_buffer` | 180/15 | 0 | +64.26% | +13.61% | 29.66% | 0.30 | 0.39 | -133.65% | -135.98% | 20.01x |
| `reversal_60d_quarterly_buffer` | 180/15 | 500,000 | +54.26% | +11.79% | 27.28% | 0.23 | 0.33 | -167.07% | -158.41% | 19.44x |
| `reversal_60d_quarterly_buffer` | 180/15 | 2,000,000 | +85.86% | +17.27% | 30.98% | 0.52 | 0.62 | -154.62% | -136.66% | 16.05x |
| `dividend_yield_top` | 10/5 | 0 | +284.82% | +41.39% | 11.94% | 1.59 | 1.68 | +86.91% | +50.58% | 27.70x |
| `dividend_yield_top` | 10/5 | 500,000 | +284.82% | +41.39% | 11.94% | 1.59 | 1.68 | +63.49% | +50.58% | 27.70x |
| `dividend_yield_top` | 10/5 | 2,000,000 | +260.86% | +39.08% | 12.38% | 1.49 | 1.57 | +20.38% | +30.37% | 29.07x |
| `dividend_yield_top` | 100/10 | 0 | +241.34% | +37.10% | 12.60% | 1.41 | 1.50 | +43.43% | +7.10% | 25.64x |
| `dividend_yield_top` | 100/10 | 500,000 | +241.34% | +37.10% | 12.60% | 1.41 | 1.50 | +20.01% | +7.10% | 25.64x |
| `dividend_yield_top` | 100/10 | 2,000,000 | +214.24% | +34.22% | 14.33% | 1.28 | 1.37 | -26.24% | -16.25% | 26.65x |
| `dividend_yield_top` | 180/15 | 0 | +206.82% | +33.40% | 13.17% | 1.25 | 1.34 | +8.91% | -27.42% | 23.96x |
| `dividend_yield_top` | 180/15 | 500,000 | +206.82% | +33.40% | 13.17% | 1.25 | 1.34 | -14.51% | -27.42% | 23.96x |
| `dividend_yield_top` | 180/15 | 2,000,000 | +177.37% | +29.98% | 16.82% | 1.09 | 1.18 | -63.11% | -53.11% | 24.70x |
| `composite_yield_reversal` | 10/5 | 0 | +266.87% | +39.67% | 12.05% | 1.81 | 1.91 | +68.95% | +32.62% | 56.23x |
| `composite_yield_reversal` | 10/5 | 500,000 | +266.87% | +39.67% | 12.05% | 1.81 | 1.91 | +45.53% | +32.62% | 56.23x |
| `composite_yield_reversal` | 10/5 | 2,000,000 | +250.06% | +38.00% | 12.06% | 1.70 | 1.81 | +9.58% | +19.57% | 53.18x |
| `composite_yield_reversal` | 100/10 | 0 | +189.29% | +31.40% | 13.43% | 1.36 | 1.47 | -8.63% | -44.96% | 48.63x |
| `composite_yield_reversal` | 100/10 | 500,000 | +189.29% | +31.40% | 13.43% | 1.36 | 1.47 | -32.05% | -44.96% | 48.63x |
| `composite_yield_reversal` | 100/10 | 2,000,000 | +177.34% | +29.98% | 13.43% | 1.27 | 1.38 | -63.14% | -53.14% | 46.11x |
| `composite_yield_reversal` | 180/15 | 0 | +134.57% | +24.50% | 14.62% | 0.97 | 1.07 | -63.34% | -99.67% | 42.89x |
| `composite_yield_reversal` | 180/15 | 500,000 | +134.57% | +24.50% | 14.62% | 0.97 | 1.07 | -86.76% | -99.67% | 42.89x |
| `composite_yield_reversal` | 180/15 | 2,000,000 | +125.68% | +23.27% | 14.61% | 0.89 | 0.99 | -114.80% | -104.80% | 40.76x |

## 6. Key Limitations & Interpretation Rules

1. **Vendor tick anomalies on illiquid counters:** Verified NSE bonus issues (`KNRE` 1:1 on `2024-06-26` and `CIC` 1:10 on `2025-04-23`) are reconciled in `splits.json`, and non-common instruments (`GLD`, `SMWF`, `ALP`, `LAPR`, `KPLC-P4`, `KPLC-P7`, `HFCK-R`) are excluded. Remaining discontinuities in Section 2 occur on low-ADV counters below the primary `500,000` KES filter.
2. **Fundamental catalog breadth vs. subset selection:** `dividend_yield` and `earnings_yield` cover 14 liquid NSE blue chips with verified primary PDFs in `data/nse-catalog/`. Always inspect `Active vs Subset` alongside `Active vs EW` to distinguish genuine within-catalog ranking skill from 14-blue-chip subset performance.
3. **After-tax KES risk-free hurdle:** Under the Kenyan *Income Tax Act* (Cap. 470), 91-day CBK Treasury Bills carry `15%` final WHT for resident individuals (`s. 35(5)`) and `30%` corporate income tax for resident companies (`s. 35(5)` & `s. 39`). Positive nominal equity returns do not imply positive risk-adjusted alpha unless they clear the investor's statutory after-tax T-Bill hurdle.
