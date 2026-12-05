# ASOF Empirical NSE Factor Study

> **Status: EXPLORATORY.** Strategy and blend choices below were informed by earlier full-sample exploration that included the 2025-2026 window, so the out-of-sample split is a *pseudo* out-of-sample check, not a confirmatory test. Confirmatory evaluation is reserved for the hash-pinned pre-registered holdout in `docs/preregistration/`.

> **Research question:** Across a multi-year Nairobi Securities Exchange equity universe, do point-in-time price and fundamental factors provide statistically and economically measurable excess value after realistic Kenyan transaction costs, liquidity constraints, and KES risk-free benchmarks?

## 1. Provenance & Study Design

- **Universe snapshot:** `local-data/universe` (`74` listings, `62,970` daily bars, SHA-256 `646ea41e4e263610…`)
- **Full sample:** `2023-01-03` → `2026-11-24` (`966` sessions)
- **In-sample / Discovery:** `2023-01-03` → `2024-12-31` (`492` sessions)
- **Pseudo Out-of-Sample (exploratory):** `2025-01-02` → `2026-11-24` (`474` sessions, cutoff `2025-01-01`)
- **Primary liquidity filter:** 20D KES ADV ≥ `500,000` KES; monthly rebalance; `40%` max sector cap; `5%` daily volume participation cap; `5%` resident dividend WHT
- **Risk-free benchmark:** `docs/cbk-91d-tbill-rates.csv` after `15%` withholding tax on T-Bill interest (Kenyan residents; final tax), reported alongside an `rf = 0%` reference. Equity side: `5%` resident dividend WHT; gains on NSE-listed shares are exempt from capital gains tax.
- **Dividend catalog:** `112` notices, `48` approved/paid events (`48` verified ex/record dates, `0` missing ex/record dates; SHA-256 `cba062278ab3df76…`)
- **Financials catalog:** `32` records (`31` comparable 12m EPS records; SHA-256 `2716d2cd80bf9670…`)

## 2. Data Hygiene & Survivorship Disclosure

- **Zero-volume sessions:** `14,938` / `62,970` (`23.72%`) — confirming why strict ADV liquidity filters and multi-day exit caps are essential on the NSE.
- **Stale / delisted / inactive listings:** `17` listings ceased trading prior to `2026-11-24`.
- **Unexplained price discontinuities (≥ `35.0%` without recorded split):** `15` events flagged for manual corporate-action / vendor-tick verification.

| Symbol | Session | Prev Close | Close | 1D Move | Recorded Split |
|---|---|---:|---:|---:|---|
| `OCH` | 2026-10-28 | 7.22 | 21.55 | +198.48% | No |
| `HFCK-R` | 2024-11-25 | 0.01 | 0.02 | +100.00% | No |
| `HFCK-R` | 2024-11-14 | 3.15 | 0.16 | -94.92% | No |
| `HFCK-R` | 2024-11-20 | 0.05 | 0.01 | -80.00% | No |
| `GLD` | 2026-01-20 | 3260 | 5685 | +74.39% | No |
| `HFCK-R` | 2024-11-15 | 0.16 | 0.05 | -68.75% | No |

## 3. Cross-Sectional Rank-IC with Newey-West HAC & Benjamini-Hochberg FDR

Overlapping `h`-day forward returns exhibit lag `h - 1` autocorrelation. All t-statistics use Bartlett-kernel Newey-West HAC standard errors (`lags = h - 1`), and `q-value` applies Benjamini-Hochberg FDR correction across all tested `(factor, horizon)` hypotheses within each window.

### Full Sample

| Factor | Horizon | Sessions | Avg N | Mean IC | HAC t-stat | p-value | BH FDR q | Hit Rate | Quantile Spread |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d` | 1d | 938 | 24.9 | -0.0213 | -2.67 | 0.0075 |  **0.0140** | +47.12% | -0.20% |
| `momentum_20d` | 5d | 941 | 24.8 | -0.0709 | -5.07 | 0.0000 |  **0.0000** | +40.81% | -0.67% |
| `momentum_20d` | 20d | 926 | 24.6 | -0.0850 | -3.60 | 0.0003 |  **0.0012** | +38.98% | -1.34% |
| `momentum_60d` | 1d | 900 | 25.1 | -0.0228 | -2.96 | 0.0030 |  **0.0078** | +46.22% | -0.15% |
| `momentum_60d` | 5d | 901 | 25.0 | -0.0686 | -4.65 | 0.0000 |  **0.0000** | +39.96% | -0.56% |
| `momentum_60d` | 20d | 886 | 24.9 | -0.0734 | -2.56 | 0.0104 |  **0.0156** | +37.92% | -1.00% |
| `liquidity_adv20` | 1d | 957 | 24.7 | -0.0018 | -0.24 | 0.8068 | 0.8068 | +50.47% | -0.08% |
| `liquidity_adv20` | 5d | 961 | 24.6 | 0.0037 | 0.27 | 0.7907 | 0.8068 | +50.36% | -0.30% |
| `liquidity_adv20` | 20d | 946 | 24.5 | 0.0071 | 0.30 | 0.7626 | 0.8068 | +49.05% | -0.70% |
| `dividend_yield` | 1d | 683 | 11.0 | 0.0238 | 1.65 | 0.0992 | 0.1190 | +52.12% | +0.08% |
| `dividend_yield` | 5d | 680 | 11.0 | 0.0594 | 2.43 | 0.0152 |  **0.0210** | +55.59% | +0.46% |
| `dividend_yield` | 20d | 665 | 11.1 | 0.1116 | 2.63 | 0.0086 |  **0.0140** | +62.86% | +1.96% |
| `earnings_yield` | 1d | 956 | 7.4 | 0.0420 | 2.92 | 0.0036 |  **0.0080** | +53.45% | +0.12% |
| `earnings_yield` | 5d | 960 | 7.4 | 0.0648 | 2.65 | 0.0081 |  **0.0140** | +54.27% | +0.61% |
| `earnings_yield` | 20d | 945 | 7.3 | 0.1406 | 3.20 | 0.0014 |  **0.0041** | +61.90% | +2.51% |
| `composite` | 1d | 682 | 11.0 | 0.0270 | 1.85 | 0.0640 | 0.0823 | +53.08% | +0.12% |
| `composite` | 5d | 679 | 11.0 | 0.1045 | 4.71 | 0.0000 |  **0.0000** | +58.32% | +0.67% |
| `composite` | 20d | 664 | 11.1 | 0.1481 | 3.73 | 0.0002 |  **0.0009** | +68.22% | +2.13% |

### In-Sample

| Factor | Horizon | Sessions | Avg N | Mean IC | HAC t-stat | p-value | BH FDR q | Hit Rate | Quantile Spread |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d` | 1d | 465 | 19.1 | -0.0205 | -1.71 | 0.0879 | 0.1711 | +48.39% | -0.24% |
| `momentum_20d` | 5d | 472 | 19.0 | -0.0730 | -3.53 | 0.0004 |  **0.0049** | +40.47% | -0.83% |
| `momentum_20d` | 20d | 472 | 19.0 | -0.1140 | -3.35 | 0.0008 |  **0.0049** | +35.81% | -1.97% |
| `momentum_60d` | 1d | 427 | 19.3 | -0.0388 | -3.40 | 0.0007 |  **0.0049** | +43.09% | -0.27% |
| `momentum_60d` | 5d | 432 | 19.3 | -0.0737 | -3.13 | 0.0018 |  **0.0080** | +41.20% | -0.88% |
| `momentum_60d` | 20d | 432 | 19.3 | -0.0750 | -1.62 | 0.1046 | 0.1711 | +36.11% | -1.64% |
| `liquidity_adv20` | 1d | 484 | 18.9 | -0.0135 | -1.16 | 0.2479 | 0.3187 | +46.90% | -0.10% |
| `liquidity_adv20` | 5d | 492 | 18.8 | -0.0221 | -1.00 | 0.3195 | 0.3834 | +46.95% | -0.40% |
| `liquidity_adv20` | 20d | 492 | 18.8 | -0.0242 | -0.65 | 0.5132 | 0.5433 | +41.26% | -1.08% |
| `dividend_yield` | 1d | 210 | 8.8 | 0.0300 | 0.91 | 0.3640 | 0.4095 | +51.90% | +0.06% |
| `dividend_yield` | 5d | 211 | 8.8 | 0.0685 | 1.29 | 0.1968 | 0.2725 | +55.45% | +0.31% |
| `dividend_yield` | 20d | 211 | 8.8 | 0.1346 | 1.41 | 0.1579 | 0.2368 | +64.93% | +1.85% |
| `earnings_yield` | 1d | 483 | 6.1 | 0.0445 | 1.95 | 0.0508 | 0.1461 | +52.17% | +0.08% |
| `earnings_yield` | 5d | 491 | 6.1 | 0.0698 | 1.90 | 0.0568 | 0.1461 | +54.58% | +0.50% |
| `earnings_yield` | 20d | 491 | 6.1 | 0.1260 | 2.03 | 0.0427 | 0.1461 | +60.69% | +2.48% |
| `composite` | 1d | 209 | 8.8 | 0.0094 | 0.29 | 0.7726 | 0.7726 | +50.24% | +0.09% |
| `composite` | 5d | 210 | 8.8 | 0.0747 | 1.63 | 0.1034 | 0.1711 | +50.48% | +0.32% |
| `composite` | 20d | 210 | 8.8 | 0.1453 | 1.72 | 0.0848 | 0.1711 | +64.29% | +2.19% |

### Pseudo Out-of-Sample

| Factor | Horizon | Sessions | Avg N | Mean IC | HAC t-stat | p-value | BH FDR q | Hit Rate | Quantile Spread |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d` | 1d | 473 | 30.5 | -0.0220 | -2.10 | 0.0356 | 0.0620 | +45.88% | -0.15% |
| `momentum_20d` | 5d | 469 | 30.5 | -0.0688 | -3.66 | 0.0003 |  **0.0020** | +41.15% | -0.51% |
| `momentum_20d` | 20d | 454 | 30.5 | -0.0549 | -1.74 | 0.0815 | 0.1047 | +42.29% | -0.69% |
| `momentum_60d` | 1d | 473 | 30.3 | -0.0084 | -0.81 | 0.4189 | 0.4189 | +49.05% | -0.04% |
| `momentum_60d` | 5d | 469 | 30.3 | -0.0640 | -3.51 | 0.0004 |  **0.0020** | +38.81% | -0.25% |
| `momentum_60d` | 20d | 454 | 30.2 | -0.0719 | -2.08 | 0.0379 | 0.0620 | +39.65% | -0.38% |
| `liquidity_adv20` | 1d | 473 | 30.7 | 0.0101 | 1.09 | 0.2742 | 0.2903 | +54.12% | -0.05% |
| `liquidity_adv20` | 5d | 469 | 30.7 | 0.0308 | 1.84 | 0.0656 | 0.0908 | +53.94% | -0.19% |
| `liquidity_adv20` | 20d | 454 | 30.6 | 0.0410 | 1.58 | 0.1142 | 0.1371 | +57.49% | -0.28% |
| `dividend_yield` | 1d | 473 | 12.0 | 0.0210 | 1.42 | 0.1548 | 0.1742 | +52.22% | +0.10% |
| `dividend_yield` | 5d | 469 | 12.0 | 0.0553 | 2.11 | 0.0348 | 0.0620 | +55.65% | +0.53% |
| `dividend_yield` | 20d | 454 | 12.1 | 0.1009 | 2.42 | 0.0157 |  **0.0472** | +61.89% | +2.01% |
| `earnings_yield` | 1d | 473 | 8.7 | 0.0396 | 2.25 | 0.0244 | 0.0549 | +54.76% | +0.16% |
| `earnings_yield` | 5d | 469 | 8.7 | 0.0596 | 1.85 | 0.0644 | 0.0908 | +53.94% | +0.73% |
| `earnings_yield` | 20d | 454 | 8.7 | 0.1565 | 2.56 | 0.0106 |  **0.0382** | +63.22% | +2.54% |
| `composite` | 1d | 473 | 12.0 | 0.0348 | 2.27 | 0.0233 | 0.0549 | +54.33% | +0.14% |
| `composite` | 5d | 469 | 12.0 | 0.1179 | 4.82 | 0.0000 |  **0.0000** | +61.83% | +0.83% |
| `composite` | 20d | 454 | 12.1 | 0.1493 | 3.51 | 0.0004 |  **0.0020** | +70.04% | +2.10% |

## 3b. Microstructure Robustness (Stale Prices & Bid-Ask Bounce)

About a quarter of NSE bars have zero volume, so many closes are stale marks that mechanically manufacture short-term reversal. Variants: `baseline` (as above); `traded_both_days` (signal, entry and exit sessions must all have volume > 0); `traded_skip1` (additionally enter one session after the signal close); `traded_skip1_adv2m` (same, with 20D ADV >= 2M KES).

| Variant | Factor | Horizon | Window | Sessions | Avg N | Mean IC | HAC t-stat | BH FDR q |
|---|---|---:|---|---:|---:|---:|---:|---:|
| `baseline` | `momentum_20d` | 5d | full | 941 | 24.8 | -0.0709 | -5.07 | 0.0000 |
| `baseline` | `momentum_20d` | 20d | full | 926 | 24.6 | -0.0850 | -3.60 | 0.0004 |
| `baseline` | `momentum_60d` | 5d | full | 901 | 25.0 | -0.0686 | -4.65 | 0.0000 |
| `baseline` | `momentum_60d` | 20d | full | 886 | 24.9 | -0.0734 | -2.56 | 0.0104 |
| `baseline` | `composite` | 5d | full | 679 | 11.0 | 0.1045 | 4.71 | 0.0000 |
| `baseline` | `composite` | 20d | full | 664 | 11.1 | 0.1481 | 3.73 | 0.0003 |
| `baseline` | `momentum_20d` | 5d | in_sample | 472 | 19.0 | -0.0730 | -3.53 | 0.0024 |
| `baseline` | `momentum_20d` | 20d | in_sample | 472 | 19.0 | -0.1140 | -3.35 | 0.0024 |
| `baseline` | `momentum_60d` | 5d | in_sample | 432 | 19.3 | -0.0737 | -3.13 | 0.0036 |
| `baseline` | `momentum_60d` | 20d | in_sample | 432 | 19.3 | -0.0750 | -1.62 | 0.1046 |
| `baseline` | `composite` | 5d | in_sample | 210 | 8.8 | 0.0747 | 1.63 | 0.1046 |
| `baseline` | `composite` | 20d | in_sample | 210 | 8.8 | 0.1453 | 1.72 | 0.1046 |
| `baseline` | `momentum_20d` | 5d | out_of_sample | 469 | 30.5 | -0.0688 | -3.66 | 0.0007 |
| `baseline` | `momentum_20d` | 20d | out_of_sample | 454 | 30.5 | -0.0549 | -1.74 | 0.0815 |
| `baseline` | `momentum_60d` | 5d | out_of_sample | 469 | 30.3 | -0.0640 | -3.51 | 0.0007 |
| `baseline` | `momentum_60d` | 20d | out_of_sample | 454 | 30.2 | -0.0719 | -2.08 | 0.0455 |
| `baseline` | `composite` | 5d | out_of_sample | 469 | 12.0 | 0.1179 | 4.82 | 0.0000 |
| `baseline` | `composite` | 20d | out_of_sample | 454 | 12.1 | 0.1493 | 3.51 | 0.0007 |
| `traded_both_days` | `momentum_20d` | 5d | full | 941 | 23.9 | -0.0705 | -5.06 | 0.0000 |
| `traded_both_days` | `momentum_20d` | 20d | full | 926 | 23.7 | -0.0908 | -3.82 | 0.0002 |
| `traded_both_days` | `momentum_60d` | 5d | full | 901 | 24.1 | -0.0677 | -4.61 | 0.0000 |
| `traded_both_days` | `momentum_60d` | 20d | full | 886 | 24.0 | -0.0765 | -2.72 | 0.0066 |
| `traded_both_days` | `composite` | 5d | full | 679 | 11.0 | 0.1046 | 4.72 | 0.0000 |
| `traded_both_days` | `composite` | 20d | full | 664 | 11.1 | 0.1483 | 3.73 | 0.0002 |
| `traded_both_days` | `momentum_20d` | 5d | in_sample | 472 | 17.8 | -0.0693 | -3.37 | 0.0022 |
| `traded_both_days` | `momentum_20d` | 20d | in_sample | 472 | 17.8 | -0.1229 | -3.57 | 0.0022 |
| `traded_both_days` | `momentum_60d` | 5d | in_sample | 432 | 18.0 | -0.0739 | -3.18 | 0.0029 |
| `traded_both_days` | `momentum_60d` | 20d | in_sample | 432 | 18.0 | -0.0862 | -1.91 | 0.0835 |
| `traded_both_days` | `composite` | 5d | in_sample | 210 | 8.8 | 0.0754 | 1.64 | 0.1004 |
| `traded_both_days` | `composite` | 20d | in_sample | 210 | 8.8 | 0.1476 | 1.74 | 0.0976 |
| `traded_both_days` | `momentum_20d` | 5d | out_of_sample | 469 | 30.0 | -0.0718 | -3.81 | 0.0004 |
| `traded_both_days` | `momentum_20d` | 20d | out_of_sample | 454 | 29.9 | -0.0575 | -1.85 | 0.0640 |
| `traded_both_days` | `momentum_60d` | 5d | out_of_sample | 469 | 29.7 | -0.0619 | -3.38 | 0.0011 |
| `traded_both_days` | `momentum_60d` | 20d | out_of_sample | 454 | 29.6 | -0.0673 | -1.97 | 0.0587 |
| `traded_both_days` | `composite` | 5d | out_of_sample | 469 | 12.0 | 0.1178 | 4.81 | 0.0000 |
| `traded_both_days` | `composite` | 20d | out_of_sample | 454 | 12.1 | 0.1486 | 3.50 | 0.0009 |
| `traded_skip1` | `momentum_20d` | 5d | full | 940 | 23.7 | -0.0527 | -3.90 | 0.0003 |
| `traded_skip1` | `momentum_20d` | 20d | full | 925 | 23.5 | -0.0762 | -3.22 | 0.0015 |
| `traded_skip1` | `momentum_60d` | 5d | full | 900 | 23.9 | -0.0534 | -3.56 | 0.0005 |
| `traded_skip1` | `momentum_60d` | 20d | full | 885 | 23.8 | -0.0593 | -2.12 | 0.0341 |
| `traded_skip1` | `composite` | 5d | full | 678 | 11.0 | 0.0998 | 4.50 | 0.0000 |
| `traded_skip1` | `composite` | 20d | full | 663 | 11.0 | 0.1451 | 3.61 | 0.0005 |
| `traded_skip1` | `momentum_20d` | 5d | in_sample | 472 | 17.6 | -0.0498 | -2.50 | 0.0377 |
| `traded_skip1` | `momentum_20d` | 20d | in_sample | 472 | 17.6 | -0.1047 | -3.00 | 0.0162 |
| `traded_skip1` | `momentum_60d` | 5d | in_sample | 432 | 17.8 | -0.0529 | -2.22 | 0.0532 |
| `traded_skip1` | `momentum_60d` | 20d | in_sample | 432 | 17.8 | -0.0622 | -1.39 | 0.1964 |
| `traded_skip1` | `composite` | 5d | in_sample | 210 | 8.8 | 0.0552 | 1.19 | 0.2355 |
| `traded_skip1` | `composite` | 20d | in_sample | 210 | 8.8 | 0.1526 | 1.77 | 0.1158 |
| `traded_skip1` | `momentum_20d` | 5d | out_of_sample | 468 | 29.9 | -0.0556 | -3.06 | 0.0045 |
| `traded_skip1` | `momentum_20d` | 20d | out_of_sample | 453 | 29.8 | -0.0464 | -1.54 | 0.1244 |
| `traded_skip1` | `momentum_60d` | 5d | out_of_sample | 468 | 29.7 | -0.0538 | -2.90 | 0.0056 |
| `traded_skip1` | `momentum_60d` | 20d | out_of_sample | 453 | 29.5 | -0.0565 | -1.66 | 0.1169 |
| `traded_skip1` | `composite` | 5d | out_of_sample | 468 | 12.0 | 0.1199 | 4.98 | 0.0000 |
| `traded_skip1` | `composite` | 20d | out_of_sample | 453 | 12.1 | 0.1416 | 3.32 | 0.0027 |
| `traded_skip1_adv2m` | `momentum_20d` | 5d | full | 940 | 16.3 | -0.0761 | -4.49 | 0.0000 |
| `traded_skip1_adv2m` | `momentum_20d` | 20d | full | 925 | 16.2 | -0.1099 | -3.80 | 0.0003 |
| `traded_skip1_adv2m` | `momentum_60d` | 5d | full | 900 | 16.4 | -0.0583 | -3.24 | 0.0014 |
| `traded_skip1_adv2m` | `momentum_60d` | 20d | full | 885 | 16.3 | -0.0619 | -1.87 | 0.0614 |
| `traded_skip1_adv2m` | `composite` | 5d | full | 654 | 11.0 | 0.1018 | 4.67 | 0.0000 |
| `traded_skip1_adv2m` | `composite` | 20d | full | 639 | 11.0 | 0.1342 | 3.40 | 0.0010 |
| `traded_skip1_adv2m` | `momentum_20d` | 5d | in_sample | 472 | 11.3 | -0.0732 | -2.76 | 0.0173 |
| `traded_skip1_adv2m` | `momentum_20d` | 20d | in_sample | 472 | 11.4 | -0.1423 | -3.17 | 0.0091 |
| `traded_skip1_adv2m` | `momentum_60d` | 5d | in_sample | 432 | 11.4 | -0.0511 | -1.73 | 0.1680 |
| `traded_skip1_adv2m` | `momentum_60d` | 20d | in_sample | 432 | 11.5 | -0.0796 | -1.45 | 0.2065 |
| `traded_skip1_adv2m` | `composite` | 5d | in_sample | 186 | 8.4 | 0.0543 | 1.20 | 0.2291 |
| `traded_skip1_adv2m` | `composite` | 20d | in_sample | 186 | 8.4 | 0.1178 | 1.37 | 0.2065 |
| `traded_skip1_adv2m` | `momentum_20d` | 5d | out_of_sample | 468 | 21.2 | -0.0791 | -3.77 | 0.0005 |
| `traded_skip1_adv2m` | `momentum_20d` | 20d | out_of_sample | 453 | 21.1 | -0.0762 | -2.20 | 0.0331 |
| `traded_skip1_adv2m` | `momentum_60d` | 5d | out_of_sample | 468 | 21.1 | -0.0649 | -3.05 | 0.0034 |
| `traded_skip1_adv2m` | `momentum_60d` | 20d | out_of_sample | 453 | 21.0 | -0.0451 | -1.20 | 0.2291 |
| `traded_skip1_adv2m` | `composite` | 5d | out_of_sample | 468 | 12.0 | 0.1206 | 4.99 | 0.0000 |
| `traded_skip1_adv2m` | `composite` | 20d | out_of_sample | 453 | 12.1 | 0.1410 | 3.31 | 0.0019 |

## 4. Walk-Forward Portfolio Performance at Realistic NSE Retail Costs (180/15 bps)

Compares **strict** verified-entitlement dividends (default) against **scenario** notice-date fallback dividends, reporting both `Sharpe (rf=0%)` and **Excess Sharpe over the KES risk-free benchmark**.

| Strategy | Div Mode | Window | Net Return | CAGR | Max DD | Sharpe (0%) | Excess Sharpe (RF) | Active vs EW | Net Divs (KES) | Trades |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d_top` | strict | full | -49.04% | -15.91% | 53.77% | -0.64 | -1.03 | -181.29% | 121,878 | 1838 |
| `momentum_20d_top` | strict | in_sample | -29.92% | -16.34% | 47.58% | -0.68 | -1.16 | -48.66% | 55,551 | 1028 |
| `momentum_20d_top` | strict | out_of_sample | -32.10% | -18.50% | 42.62% | -0.76 | -1.06 | -119.13% | 23,106 | 932 |
| `momentum_20d_top` | scenario | full | -49.04% | -15.91% | 53.77% | -0.64 | -1.03 | -181.29% | 121,878 | 1838 |
| `momentum_20d_top` | scenario | in_sample | -29.92% | -16.34% | 47.58% | -0.68 | -1.16 | -48.66% | 55,551 | 1028 |
| `momentum_20d_top` | scenario | out_of_sample | -32.10% | -18.50% | 42.62% | -0.76 | -1.06 | -119.12% | 23,106 | 932 |
| `reversal_20d_bottom` | strict | full | -20.30% | -5.66% | 33.55% | -0.24 | -0.74 | -152.54% | 34,439 | 2060 |
| `reversal_20d_bottom` | strict | in_sample | -21.74% | -11.57% | 33.55% | -0.61 | -1.23 | -40.47% | 20,994 | 983 |
| `reversal_20d_bottom` | strict | out_of_sample | +3.10% | +1.62% | 20.73% | 0.18 | -0.20 | -83.93% | 19,242 | 1198 |
| `reversal_20d_bottom` | scenario | full | -20.30% | -5.66% | 33.55% | -0.24 | -0.74 | -152.54% | 34,439 | 2060 |
| `reversal_20d_bottom` | scenario | in_sample | -21.74% | -11.57% | 33.55% | -0.61 | -1.23 | -40.47% | 20,994 | 983 |
| `reversal_20d_bottom` | scenario | out_of_sample | +3.10% | +1.62% | 20.73% | 0.18 | -0.20 | -83.93% | 19,242 | 1198 |
| `reversal_20d_quarterly_buffer` | strict | full | +42.92% | +9.61% | 28.88% | 0.61 | 0.11 | -122.15% | 72,300 | 746 |
| `reversal_20d_quarterly_buffer` | strict | in_sample | +4.22% | +2.09% | 28.88% | 0.21 | -0.43 | -28.98% | 62,858 | 308 |
| `reversal_20d_quarterly_buffer` | strict | out_of_sample | +32.90% | +16.22% | 21.26% | 0.93 | 0.55 | -57.94% | 36,492 | 419 |
| `reversal_20d_quarterly_buffer` | scenario | full | +42.92% | +9.61% | 28.88% | 0.61 | 0.11 | -122.12% | 72,300 | 746 |
| `reversal_20d_quarterly_buffer` | scenario | in_sample | +4.22% | +2.09% | 28.88% | 0.21 | -0.43 | -28.98% | 62,858 | 308 |
| `reversal_20d_quarterly_buffer` | scenario | out_of_sample | +32.90% | +16.22% | 21.26% | 0.93 | 0.55 | -57.89% | 36,492 | 419 |
| `reversal_60d_quarterly_buffer` | strict | full | +39.57% | +8.95% | 27.28% | 0.64 | 0.06 | -127.76% | 85,191 | 578 |
| `reversal_60d_quarterly_buffer` | strict | in_sample | +2.22% | +1.11% | 27.28% | 0.15 | -0.64 | -32.11% | 53,585 | 235 |
| `reversal_60d_quarterly_buffer` | strict | out_of_sample | +31.15% | +15.41% | 12.34% | 1.02 | 0.57 | -59.69% | 29,534 | 298 |
| `reversal_60d_quarterly_buffer` | scenario | full | +39.57% | +8.95% | 27.28% | 0.64 | 0.06 | -127.73% | 85,191 | 578 |
| `reversal_60d_quarterly_buffer` | scenario | in_sample | +2.22% | +1.11% | 27.28% | 0.15 | -0.64 | -32.11% | 53,585 | 235 |
| `reversal_60d_quarterly_buffer` | scenario | out_of_sample | +31.15% | +15.41% | 12.34% | 1.02 | 0.57 | -59.64% | 29,534 | 298 |
| `dividend_yield_top` | strict | full | +206.52% | +33.36% | 13.17% | 1.77 | 1.25 | +49.87% | 292,132 | 232 |
| `dividend_yield_top` | strict | in_sample | +46.03% | +20.92% | 11.97% | 1.27 | 0.59 | +14.68% | 37,577 | 105 |
| `dividend_yield_top` | strict | out_of_sample | +91.00% | +40.78% | 13.39% | 1.99 | 1.62 | +3.97% | 116,267 | 111 |
| `dividend_yield_top` | scenario | full | +206.52% | +33.36% | 13.17% | 1.77 | 1.25 | +49.88% | 292,132 | 232 |
| `dividend_yield_top` | scenario | in_sample | +46.03% | +20.92% | 11.97% | 1.27 | 0.59 | +14.68% | 37,577 | 105 |
| `dividend_yield_top` | scenario | out_of_sample | +91.00% | +40.78% | 13.39% | 1.99 | 1.62 | +3.98% | 116,267 | 111 |
| `composite_yield_reversal` | strict | full | +134.40% | +24.48% | 14.62% | 1.57 | 0.96 | -22.25% | 226,597 | 391 |
| `composite_yield_reversal` | strict | in_sample | +32.44% | +15.14% | 11.63% | 1.16 | 0.32 | +1.09% | 26,510 | 145 |
| `composite_yield_reversal` | strict | out_of_sample | +67.55% | +31.36% | 14.58% | 1.76 | 1.34 | -19.48% | 114,064 | 224 |
| `composite_yield_reversal` | scenario | full | +134.44% | +24.48% | 14.62% | 1.57 | 0.97 | -22.21% | 226,582 | 392 |
| `composite_yield_reversal` | scenario | in_sample | +32.44% | +15.14% | 11.63% | 1.16 | 0.32 | +1.09% | 26,510 | 145 |
| `composite_yield_reversal` | scenario | out_of_sample | +67.57% | +31.37% | 14.58% | 1.76 | 1.34 | -19.46% | 114,054 | 224 |

## 5. Transaction-Cost × Liquidity Sensitivity Matrix (Full Sample, Strict Dividends)

| Strategy | Fee / Slip (bps) | Min 20D ADV (KES) | Net Return | CAGR | Max DD | Excess Sharpe (RF) | Active vs EW | Turnover |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d_top` | 10/5 | 0 | +18.44% | +4.45% | 40.03% | -0.09 | -161.07% | 48.56x |
| `momentum_20d_top` | 10/5 | 500,000 | +57.72% | +12.42% | 23.85% | 0.24 | -141.12% | 75.15x |
| `momentum_20d_top` | 10/5 | 2,000,000 | +112.52% | +21.38% | 23.08% | 0.60 | -94.40% | 77.71x |
| `momentum_20d_top` | 100/10 | 0 | -22.90% | -6.47% | 45.13% | -0.57 | -192.05% | 40.50x |
| `momentum_20d_top` | 100/10 | 500,000 | -12.25% | -3.30% | 37.08% | -0.44 | -173.75% | 55.36x |
| `momentum_20d_top` | 100/10 | 2,000,000 | +19.33% | +4.65% | 35.12% | -0.08 | -134.85% | 57.04x |
| `momentum_20d_top` | 180/15 | 0 | -52.77% | -17.54% | 60.88% | -1.07 | -212.91% | 34.22x |
| `momentum_20d_top` | 180/15 | 500,000 | -49.04% | -15.91% | 53.77% | -1.03 | -181.29% | 43.41x |
| `momentum_20d_top` | 180/15 | 2,000,000 | -27.81% | -8.04% | 45.69% | -0.63 | -142.29% | 43.98x |
| `reversal_20d_bottom` | 10/5 | 0 | +194.93% | +32.05% | 15.87% | 1.53 | +15.43% | 84.71x |
| `reversal_20d_bottom` | 10/5 | 500,000 | +169.37% | +29.01% | 21.02% | 1.07 | -29.47% | 110.09x |
| `reversal_20d_bottom` | 10/5 | 2,000,000 | +217.95% | +34.62% | 26.84% | 1.38 | +11.02% | 121.99x |
| `reversal_20d_bottom` | 100/10 | 0 | +106.16% | +20.44% | 23.53% | 0.80 | -62.99% | 72.53x |
| `reversal_20d_bottom` | 100/10 | 500,000 | +43.82% | +9.79% | 25.41% | 0.12 | -117.69% | 77.14x |
| `reversal_20d_bottom` | 100/10 | 2,000,000 | +74.46% | +15.38% | 33.41% | 0.41 | -79.71% | 85.77x |
| `reversal_20d_bottom` | 180/15 | 0 | +52.33% | +11.43% | 30.17% | 0.21 | -107.80% | 63.84x |
| `reversal_20d_bottom` | 180/15 | 500,000 | -20.30% | -5.66% | 33.55% | -0.74 | -152.54% | 56.75x |
| `reversal_20d_bottom` | 180/15 | 2,000,000 | +1.37% | +0.35% | 38.78% | -0.40 | -113.11% | 63.15x |
| `reversal_20d_quarterly_buffer` | 10/5 | 0 | +181.66% | +30.50% | 33.62% | 0.92 | +3.57% | 34.80x |
| `reversal_20d_quarterly_buffer` | 10/5 | 500,000 | +92.26% | +18.30% | 24.44% | 0.55 | -103.26% | 22.40x |
| `reversal_20d_quarterly_buffer` | 10/5 | 2,000,000 | +126.31% | +23.36% | 31.34% | 0.82 | -92.97% | 19.79x |
| `reversal_20d_quarterly_buffer` | 100/10 | 0 | +144.85% | +25.88% | 34.40% | 0.75 | -26.51% | 32.48x |
| `reversal_20d_quarterly_buffer` | 100/10 | 500,000 | +64.24% | +13.60% | 26.80% | 0.31 | -114.50% | 20.32x |
| `reversal_20d_quarterly_buffer` | 100/10 | 2,000,000 | +99.80% | +19.47% | 32.06% | 0.62 | -95.45% | 18.21x |
| `reversal_20d_quarterly_buffer` | 180/15 | 0 | +115.02% | +21.75% | 34.55% | 0.60 | -50.47% | 30.53x |
| `reversal_20d_quarterly_buffer` | 180/15 | 500,000 | +42.92% | +9.61% | 28.88% | 0.11 | -122.15% | 18.63x |
| `reversal_20d_quarterly_buffer` | 180/15 | 2,000,000 | +78.72% | +16.10% | 32.69% | 0.45 | -96.82% | 16.91x |
| `reversal_60d_quarterly_buffer` | 10/5 | 0 | +95.87% | +18.86% | 27.91% | 0.56 | -84.32% | 21.74x |
| `reversal_60d_quarterly_buffer` | 10/5 | 500,000 | +88.99% | +17.78% | 25.46% | 0.58 | -108.18% | 23.24x |
| `reversal_60d_quarterly_buffer` | 10/5 | 2,000,000 | +104.93% | +20.25% | 29.85% | 0.69 | -110.89% | 18.22x |
| `reversal_60d_quarterly_buffer` | 100/10 | 0 | +74.91% | +15.45% | 29.12% | 0.39 | -98.76% | 20.72x |
| `reversal_60d_quarterly_buffer` | 100/10 | 500,000 | +60.28% | +12.89% | 26.01% | 0.29 | -120.32% | 21.05x |
| `reversal_60d_quarterly_buffer` | 100/10 | 2,000,000 | +81.81% | +16.61% | 30.45% | 0.50 | -110.93% | 17.01x |
| `reversal_60d_quarterly_buffer` | 180/15 | 0 | +58.18% | +12.51% | 30.10% | 0.25 | -109.66% | 19.82x |
| `reversal_60d_quarterly_buffer` | 180/15 | 500,000 | +39.57% | +8.95% | 27.28% | 0.06 | -127.76% | 19.33x |
| `reversal_60d_quarterly_buffer` | 180/15 | 2,000,000 | +63.29% | +13.43% | 30.98% | 0.32 | -110.00% | 16.04x |
| `dividend_yield_top` | 10/5 | 0 | +284.55% | +41.37% | 11.94% | 1.59 | +109.80% | 27.69x |
| `dividend_yield_top` | 10/5 | 500,000 | +284.55% | +41.37% | 11.94% | 1.59 | +66.24% | 27.69x |
| `dividend_yield_top` | 10/5 | 2,000,000 | +260.54% | +39.05% | 12.38% | 1.48 | +15.59% | 29.06x |
| `dividend_yield_top` | 100/10 | 0 | +241.07% | +37.08% | 12.60% | 1.41 | +75.44% | 25.62x |
| `dividend_yield_top` | 100/10 | 500,000 | +241.07% | +37.08% | 12.60% | 1.41 | +56.58% | 25.62x |
| `dividend_yield_top` | 100/10 | 2,000,000 | +213.92% | +34.18% | 14.33% | 1.28 | +18.84% | 26.64x |
| `dividend_yield_top` | 180/15 | 0 | +206.52% | +33.36% | 13.17% | 1.25 | +48.88% | 23.95x |
| `dividend_yield_top` | 180/15 | 500,000 | +206.52% | +33.36% | 13.17% | 1.25 | +49.87% | 23.95x |
| `dividend_yield_top` | 180/15 | 2,000,000 | +177.05% | +29.94% | 16.83% | 1.09 | +20.70% | 24.69x |
| `composite_yield_reversal` | 10/5 | 0 | +266.50% | +39.63% | 12.05% | 1.80 | +91.75% | 56.20x |
| `composite_yield_reversal` | 10/5 | 500,000 | +266.50% | +39.63% | 12.05% | 1.80 | +48.19% | 56.20x |
| `composite_yield_reversal` | 10/5 | 2,000,000 | +249.71% | +37.96% | 12.06% | 1.70 | +4.76% | 53.15x |
| `composite_yield_reversal` | 100/10 | 0 | +189.04% | +31.37% | 13.43% | 1.36 | +23.41% | 48.61x |
| `composite_yield_reversal` | 100/10 | 500,000 | +189.04% | +31.37% | 13.43% | 1.36 | +4.55% | 48.61x |
| `composite_yield_reversal` | 100/10 | 2,000,000 | +177.11% | +29.95% | 13.43% | 1.27 | -17.98% | 46.10x |
| `composite_yield_reversal` | 180/15 | 0 | +134.40% | +24.48% | 14.62% | 0.96 | -23.24% | 42.88x |
| `composite_yield_reversal` | 180/15 | 500,000 | +134.40% | +24.48% | 14.62% | 0.96 | -22.25% | 42.88x |
| `composite_yield_reversal` | 180/15 | 2,000,000 | +125.52% | +23.25% | 14.61% | 0.89 | -30.83% | 40.74x |

## 6. Key Limitations & Interpretation Rules

1. **Unrecorded historical splits & vendor ticks:** Discontinuities flagged in Section 2 (e.g., bonus issues without a `split` document in `documents.json`) can distort raw single-stock returns until reconciled against official NSE corporate-action circulars.
2. **Catalog breadth:** `dividend_yield` and `earnings_yield` cover only issuers with ingested point-in-time disclosures in the local catalog; expanding verified `ex_date`/`record_date` coverage across all ~60 NSE issuers is required before drawing broad fundamental-factor conclusions.
3. **Excess return hurdle:** In KES markets where 91-day Treasury Bills yielded double-digit rates across 2023–2026, positive raw equity returns do not automatically imply risk-adjusted alpha over risk-free cash or an equal-weight liquid NSE benchmark.
