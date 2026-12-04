# ASOF Empirical NSE Factor Study

> **Status: EXPLORATORY.** Strategy and blend choices below were informed by earlier full-sample exploration that included the 2025-2026 window, so the out-of-sample split is a *pseudo* out-of-sample check, not a confirmatory test. Confirmatory evaluation is reserved for the hash-pinned pre-registered holdout in `docs/preregistration/`.

> **Research question:** Across a multi-year Nairobi Securities Exchange equity universe, do point-in-time price and fundamental factors provide statistically and economically measurable excess value after realistic Kenyan transaction costs, liquidity constraints, and KES risk-free benchmarks?

## 1. Provenance & Study Design

- **Universe snapshot:** `local-data/universe` (`74` listings, `62,970` daily bars, SHA-256 `646ea41e4e263610…`)
- **Full sample:** `2023-01-03` → `2026-11-24` (`966` sessions)
- **In-sample / Discovery:** `2023-01-03` → `2024-12-31` (`492` sessions)
- **Pseudo Out-of-Sample (exploratory):** `2025-01-02` → `2026-11-24` (`474` sessions, cutoff `2025-01-01`)
- **Primary liquidity filter:** 20D KES ADV ≥ `500,000` KES; monthly rebalance; `40%` max sector cap; `5%` daily volume participation cap; `5%` resident dividend WHT
- **Risk-free benchmark:** `docs/cbk-91d-tbill-rates.csv` (reported alongside `rf = 0%` reference)
- **Dividend catalog:** `49` notices, `17` approved/paid events (`2` verified ex/record dates, `15` missing ex/record dates; SHA-256 `822064d429e07ec9…`)
- **Financials catalog:** `4` records (`3` comparable 12m EPS records; SHA-256 `980cdfb4f3b91b17…`)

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
| `momentum_20d` | 1d | 938 | 24.9 | -0.0213 | -2.67 | 0.0075 |  **0.0189** | +47.12% | -0.20% |
| `momentum_20d` | 5d | 941 | 24.8 | -0.0709 | -5.07 | 0.0000 |  **0.0000** | +40.81% | -0.67% |
| `momentum_20d` | 20d | 926 | 24.6 | -0.0850 | -3.60 | 0.0003 |  **0.0016** | +38.98% | -1.34% |
| `momentum_60d` | 1d | 900 | 25.1 | -0.0228 | -2.96 | 0.0030 |  **0.0114** | +46.22% | -0.15% |
| `momentum_60d` | 5d | 901 | 25.0 | -0.0686 | -4.65 | 0.0000 |  **0.0000** | +39.96% | -0.56% |
| `momentum_60d` | 20d | 886 | 24.9 | -0.0734 | -2.56 | 0.0104 |  **0.0223** | +37.92% | -1.00% |
| `liquidity_adv20` | 1d | 957 | 24.7 | -0.0018 | -0.24 | 0.8068 | 0.8068 | +50.47% | -0.08% |
| `liquidity_adv20` | 5d | 961 | 24.6 | 0.0037 | 0.27 | 0.7907 | 0.8068 | +50.36% | -0.30% |
| `liquidity_adv20` | 20d | 946 | 24.5 | 0.0071 | 0.30 | 0.7626 | 0.8068 | +49.05% | -0.70% |
| `dividend_yield` | 1d | 580 | 5.1 | 0.0171 | 0.84 | 0.4020 | 0.5482 | +48.62% | +0.10% |
| `dividend_yield` | 5d | 575 | 5.1 | 0.0600 | 1.76 | 0.0779 | 0.1461 | +53.74% | +0.50% |
| `dividend_yield` | 20d | 560 | 5.1 | 0.1091 | 1.51 | 0.1299 | 0.2165 | +55.54% | +2.36% |
| `composite` | 1d | 572 | 5.1 | 0.0078 | 0.38 | 0.7073 | 0.8068 | +50.35% | +0.17% |
| `composite` | 5d | 567 | 5.1 | 0.0862 | 2.83 | 0.0047 |  **0.0141** | +54.14% | +0.98% |
| `composite` | 20d | 552 | 5.2 | 0.0730 | 1.30 | 0.1950 | 0.2925 | +57.25% | +1.36% |

### In-Sample

| Factor | Horizon | Sessions | Avg N | Mean IC | HAC t-stat | p-value | BH FDR q | Hit Rate | Quantile Spread |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d` | 1d | 465 | 19.1 | -0.0205 | -1.71 | 0.0879 | 0.1464 | +48.39% | -0.24% |
| `momentum_20d` | 5d | 472 | 19.0 | -0.0730 | -3.53 | 0.0004 |  **0.0030** | +40.47% | -0.83% |
| `momentum_20d` | 20d | 472 | 19.0 | -0.1140 | -3.35 | 0.0008 |  **0.0030** | +35.81% | -1.97% |
| `momentum_60d` | 1d | 427 | 19.3 | -0.0388 | -3.40 | 0.0007 |  **0.0030** | +43.09% | -0.27% |
| `momentum_60d` | 5d | 432 | 19.3 | -0.0737 | -3.13 | 0.0018 |  **0.0053** | +41.20% | -0.88% |
| `momentum_60d` | 20d | 432 | 19.3 | -0.0750 | -1.62 | 0.1046 | 0.1568 | +36.11% | -1.64% |
| `liquidity_adv20` | 1d | 484 | 18.9 | -0.0135 | -1.16 | 0.2479 | 0.3099 | +46.90% | -0.10% |
| `liquidity_adv20` | 5d | 492 | 18.8 | -0.0221 | -1.00 | 0.3195 | 0.3686 | +46.95% | -0.40% |
| `liquidity_adv20` | 20d | 492 | 18.8 | -0.0242 | -0.65 | 0.5132 | 0.5132 | +41.26% | -1.08% |
| `dividend_yield` | 1d | 107 | 4.7 | 0.0630 | 1.43 | 0.1521 | 0.2074 | +51.40% | +0.63% |
| `dividend_yield` | 5d | 107 | 4.7 | 0.1369 | 1.91 | 0.0564 | 0.1057 | +57.01% | +2.87% |
| `dividend_yield` | 20d | 107 | 4.7 | 0.4252 | 2.63 | 0.0086 |  **0.0216** | +76.64% | +12.73% |
| `composite` | 1d | 101 | 4.7 | 0.0446 | 0.84 | 0.4031 | 0.4319 | +56.44% | +0.73% |
| `composite` | 5d | 101 | 4.7 | 0.1529 | 1.94 | 0.0523 | 0.1057 | +61.39% | +2.76% |
| `composite` | 20d | 101 | 4.7 | 0.2622 | 3.42 | 0.0006 |  **0.0030** | +79.21% | +6.11% |

### Pseudo Out-of-Sample

| Factor | Horizon | Sessions | Avg N | Mean IC | HAC t-stat | p-value | BH FDR q | Hit Rate | Quantile Spread |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d` | 1d | 473 | 30.5 | -0.0220 | -2.10 | 0.0356 | 0.1137 | +45.88% | -0.15% |
| `momentum_20d` | 5d | 469 | 30.5 | -0.0688 | -3.66 | 0.0003 |  **0.0033** | +41.15% | -0.51% |
| `momentum_20d` | 20d | 454 | 30.5 | -0.0549 | -1.74 | 0.0815 | 0.1746 | +42.29% | -0.69% |
| `momentum_60d` | 1d | 473 | 30.3 | -0.0084 | -0.81 | 0.4189 | 0.5713 | +49.05% | -0.04% |
| `momentum_60d` | 5d | 469 | 30.3 | -0.0640 | -3.51 | 0.0004 |  **0.0033** | +38.81% | -0.25% |
| `momentum_60d` | 20d | 454 | 30.2 | -0.0719 | -2.08 | 0.0379 | 0.1137 | +39.65% | -0.38% |
| `liquidity_adv20` | 1d | 473 | 30.7 | 0.0101 | 1.09 | 0.2742 | 0.4113 | +54.12% | -0.05% |
| `liquidity_adv20` | 5d | 469 | 30.7 | 0.0308 | 1.84 | 0.0656 | 0.1639 | +53.94% | -0.19% |
| `liquidity_adv20` | 20d | 454 | 30.6 | 0.0410 | 1.58 | 0.1142 | 0.2142 | +57.49% | -0.28% |
| `dividend_yield` | 1d | 473 | 5.2 | 0.0067 | 0.29 | 0.7705 | 0.8256 | +47.99% | -0.02% |
| `dividend_yield` | 5d | 468 | 5.2 | 0.0424 | 1.11 | 0.2673 | 0.4113 | +52.99% | -0.05% |
| `dividend_yield` | 20d | 453 | 5.3 | 0.0344 | 0.47 | 0.6359 | 0.7337 | +50.55% | -0.09% |
| `composite` | 1d | 471 | 5.2 | -0.0001 | -0.01 | 0.9954 | 0.9954 | +49.04% | +0.05% |
| `composite` | 5d | 466 | 5.2 | 0.0718 | 2.19 | 0.0289 | 0.1137 | +52.58% | +0.60% |
| `composite` | 20d | 451 | 5.3 | 0.0307 | 0.48 | 0.6334 | 0.7337 | +52.33% | +0.30% |

## 3b. Microstructure Robustness (Stale Prices & Bid-Ask Bounce)

About a quarter of NSE bars have zero volume, so many closes are stale marks that mechanically manufacture short-term reversal. Variants: `baseline` (as above); `traded_both_days` (signal, entry and exit sessions must all have volume > 0); `traded_skip1` (additionally enter one session after the signal close); `traded_skip1_adv2m` (same, with 20D ADV >= 2M KES).

| Variant | Factor | Horizon | Window | Sessions | Avg N | Mean IC | HAC t-stat | BH FDR q |
|---|---|---:|---|---:|---:|---:|---:|---:|
| `baseline` | `momentum_20d` | 5d | full | 941 | 24.8 | -0.0709 | -5.07 | 0.0000 |
| `baseline` | `momentum_20d` | 20d | full | 926 | 24.6 | -0.0850 | -3.60 | 0.0006 |
| `baseline` | `momentum_60d` | 5d | full | 901 | 25.0 | -0.0686 | -4.65 | 0.0000 |
| `baseline` | `momentum_60d` | 20d | full | 886 | 24.9 | -0.0734 | -2.56 | 0.0125 |
| `baseline` | `composite` | 5d | full | 567 | 5.1 | 0.0862 | 2.83 | 0.0070 |
| `baseline` | `composite` | 20d | full | 552 | 5.2 | 0.0730 | 1.30 | 0.1950 |
| `baseline` | `momentum_20d` | 5d | in_sample | 472 | 19.0 | -0.0730 | -3.53 | 0.0016 |
| `baseline` | `momentum_20d` | 20d | in_sample | 472 | 19.0 | -0.1140 | -3.35 | 0.0016 |
| `baseline` | `momentum_60d` | 5d | in_sample | 432 | 19.3 | -0.0737 | -3.13 | 0.0027 |
| `baseline` | `momentum_60d` | 20d | in_sample | 432 | 19.3 | -0.0750 | -1.62 | 0.1046 |
| `baseline` | `composite` | 5d | in_sample | 101 | 4.7 | 0.1529 | 1.94 | 0.0628 |
| `baseline` | `composite` | 20d | in_sample | 101 | 4.7 | 0.2622 | 3.42 | 0.0016 |
| `baseline` | `momentum_20d` | 5d | out_of_sample | 469 | 30.5 | -0.0688 | -3.66 | 0.0013 |
| `baseline` | `momentum_20d` | 20d | out_of_sample | 454 | 30.5 | -0.0549 | -1.74 | 0.0978 |
| `baseline` | `momentum_60d` | 5d | out_of_sample | 469 | 30.3 | -0.0640 | -3.51 | 0.0013 |
| `baseline` | `momentum_60d` | 20d | out_of_sample | 454 | 30.2 | -0.0719 | -2.08 | 0.0568 |
| `baseline` | `composite` | 5d | out_of_sample | 466 | 5.2 | 0.0718 | 2.19 | 0.0568 |
| `baseline` | `composite` | 20d | out_of_sample | 451 | 5.3 | 0.0307 | 0.48 | 0.6334 |
| `traded_both_days` | `momentum_20d` | 5d | full | 941 | 23.9 | -0.0705 | -5.06 | 0.0000 |
| `traded_both_days` | `momentum_20d` | 20d | full | 926 | 23.7 | -0.0908 | -3.82 | 0.0003 |
| `traded_both_days` | `momentum_60d` | 5d | full | 901 | 24.1 | -0.0677 | -4.61 | 0.0000 |
| `traded_both_days` | `momentum_60d` | 20d | full | 886 | 24.0 | -0.0765 | -2.72 | 0.0079 |
| `traded_both_days` | `composite` | 5d | full | 567 | 5.1 | 0.0862 | 2.83 | 0.0070 |
| `traded_both_days` | `composite` | 20d | full | 552 | 5.2 | 0.0730 | 1.30 | 0.1950 |
| `traded_both_days` | `momentum_20d` | 5d | in_sample | 472 | 17.8 | -0.0693 | -3.37 | 0.0015 |
| `traded_both_days` | `momentum_20d` | 20d | in_sample | 472 | 17.8 | -0.1229 | -3.57 | 0.0015 |
| `traded_both_days` | `momentum_60d` | 5d | in_sample | 432 | 18.0 | -0.0739 | -3.18 | 0.0022 |
| `traded_both_days` | `momentum_60d` | 20d | in_sample | 432 | 18.0 | -0.0862 | -1.91 | 0.0557 |
| `traded_both_days` | `composite` | 5d | in_sample | 101 | 4.7 | 0.1529 | 1.94 | 0.0557 |
| `traded_both_days` | `composite` | 20d | in_sample | 101 | 4.7 | 0.2622 | 3.42 | 0.0015 |
| `traded_both_days` | `momentum_20d` | 5d | out_of_sample | 469 | 30.0 | -0.0718 | -3.81 | 0.0008 |
| `traded_both_days` | `momentum_20d` | 20d | out_of_sample | 454 | 29.9 | -0.0575 | -1.85 | 0.0768 |
| `traded_both_days` | `momentum_60d` | 5d | out_of_sample | 469 | 29.7 | -0.0619 | -3.38 | 0.0022 |
| `traded_both_days` | `momentum_60d` | 20d | out_of_sample | 454 | 29.6 | -0.0673 | -1.97 | 0.0734 |
| `traded_both_days` | `composite` | 5d | out_of_sample | 466 | 5.2 | 0.0718 | 2.19 | 0.0578 |
| `traded_both_days` | `composite` | 20d | out_of_sample | 451 | 5.3 | 0.0307 | 0.48 | 0.6334 |
| `traded_skip1` | `momentum_20d` | 5d | full | 940 | 23.7 | -0.0527 | -3.90 | 0.0006 |
| `traded_skip1` | `momentum_20d` | 20d | full | 925 | 23.5 | -0.0762 | -3.22 | 0.0025 |
| `traded_skip1` | `momentum_60d` | 5d | full | 900 | 23.9 | -0.0534 | -3.56 | 0.0011 |
| `traded_skip1` | `momentum_60d` | 20d | full | 885 | 23.8 | -0.0593 | -2.12 | 0.0409 |
| `traded_skip1` | `composite` | 5d | full | 566 | 5.1 | 0.0937 | 3.03 | 0.0037 |
| `traded_skip1` | `composite` | 20d | full | 551 | 5.2 | 0.0691 | 1.19 | 0.2332 |
| `traded_skip1` | `momentum_20d` | 5d | in_sample | 472 | 17.6 | -0.0498 | -2.50 | 0.0251 |
| `traded_skip1` | `momentum_20d` | 20d | in_sample | 472 | 17.6 | -0.1047 | -3.00 | 0.0082 |
| `traded_skip1` | `momentum_60d` | 5d | in_sample | 432 | 17.8 | -0.0529 | -2.22 | 0.0399 |
| `traded_skip1` | `momentum_60d` | 20d | in_sample | 432 | 17.8 | -0.0622 | -1.39 | 0.1637 |
| `traded_skip1` | `composite` | 5d | in_sample | 101 | 4.7 | 0.1517 | 1.98 | 0.0572 |
| `traded_skip1` | `composite` | 20d | in_sample | 101 | 4.7 | 0.2501 | 2.99 | 0.0082 |
| `traded_skip1` | `momentum_20d` | 5d | out_of_sample | 468 | 29.9 | -0.0556 | -3.06 | 0.0112 |
| `traded_skip1` | `momentum_20d` | 20d | out_of_sample | 453 | 29.8 | -0.0464 | -1.54 | 0.1493 |
| `traded_skip1` | `momentum_60d` | 5d | out_of_sample | 468 | 29.7 | -0.0538 | -2.90 | 0.0112 |
| `traded_skip1` | `momentum_60d` | 20d | out_of_sample | 453 | 29.5 | -0.0565 | -1.66 | 0.1461 |
| `traded_skip1` | `composite` | 5d | out_of_sample | 465 | 5.2 | 0.0811 | 2.41 | 0.0323 |
| `traded_skip1` | `composite` | 20d | out_of_sample | 450 | 5.3 | 0.0285 | 0.43 | 0.6671 |
| `traded_skip1_adv2m` | `momentum_20d` | 5d | full | 940 | 16.3 | -0.0761 | -4.49 | 0.0000 |
| `traded_skip1_adv2m` | `momentum_20d` | 20d | full | 925 | 16.2 | -0.1099 | -3.80 | 0.0004 |
| `traded_skip1_adv2m` | `momentum_60d` | 5d | full | 900 | 16.4 | -0.0583 | -3.24 | 0.0024 |
| `traded_skip1_adv2m` | `momentum_60d` | 20d | full | 885 | 16.3 | -0.0619 | -1.87 | 0.0737 |
| `traded_skip1_adv2m` | `composite` | 5d | full | 566 | 5.0 | 0.0906 | 2.88 | 0.0060 |
| `traded_skip1_adv2m` | `composite` | 20d | full | 551 | 5.1 | 0.0696 | 1.18 | 0.2391 |
| `traded_skip1_adv2m` | `momentum_20d` | 5d | in_sample | 472 | 11.3 | -0.0732 | -2.76 | 0.0173 |
| `traded_skip1_adv2m` | `momentum_20d` | 20d | in_sample | 472 | 11.4 | -0.1423 | -3.17 | 0.0091 |
| `traded_skip1_adv2m` | `momentum_60d` | 5d | in_sample | 432 | 11.4 | -0.0511 | -1.73 | 0.1141 |
| `traded_skip1_adv2m` | `momentum_60d` | 20d | in_sample | 432 | 11.5 | -0.0796 | -1.45 | 0.1480 |
| `traded_skip1_adv2m` | `composite` | 5d | in_sample | 101 | 4.1 | 0.1389 | 1.67 | 0.1141 |
| `traded_skip1_adv2m` | `composite` | 20d | in_sample | 101 | 4.1 | 0.2569 | 2.59 | 0.0192 |
| `traded_skip1_adv2m` | `momentum_20d` | 5d | out_of_sample | 468 | 21.2 | -0.0791 | -3.77 | 0.0010 |
| `traded_skip1_adv2m` | `momentum_20d` | 20d | out_of_sample | 453 | 21.1 | -0.0762 | -2.20 | 0.0413 |
| `traded_skip1_adv2m` | `momentum_60d` | 5d | out_of_sample | 468 | 21.1 | -0.0649 | -3.05 | 0.0068 |
| `traded_skip1_adv2m` | `momentum_60d` | 20d | out_of_sample | 453 | 21.0 | -0.0451 | -1.20 | 0.2750 |
| `traded_skip1_adv2m` | `composite` | 5d | out_of_sample | 465 | 5.2 | 0.0801 | 2.38 | 0.0351 |
| `traded_skip1_adv2m` | `composite` | 20d | out_of_sample | 450 | 5.3 | 0.0275 | 0.42 | 0.6774 |

## 4. Walk-Forward Portfolio Performance at Realistic NSE Retail Costs (180/15 bps)

Compares **strict** verified-entitlement dividends (default) against **scenario** notice-date fallback dividends, reporting both `Sharpe (rf=0%)` and **Excess Sharpe over the KES risk-free benchmark**.

| Strategy | Div Mode | Window | Net Return | CAGR | Max DD | Sharpe (0%) | Excess Sharpe (RF) | Active vs EW | Net Divs (KES) | Trades |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d_top` | strict | full | -56.20% | -19.12% | 60.40% | -0.81 | -1.26 | -163.45% | 0 | 1752 |
| `momentum_20d_top` | strict | in_sample | -36.48% | -20.36% | 51.66% | -0.90 | -1.46 | -47.98% | 0 | 1013 |
| `momentum_20d_top` | strict | out_of_sample | -34.00% | -19.72% | 44.20% | -0.83 | -1.17 | -113.26% | 0 | 915 |
| `momentum_20d_top` | scenario | full | -56.20% | -19.12% | 60.40% | -0.81 | -1.26 | -170.57% | 0 | 1752 |
| `momentum_20d_top` | scenario | in_sample | -36.48% | -20.36% | 51.66% | -0.90 | -1.46 | -50.05% | 0 | 1013 |
| `momentum_20d_top` | scenario | out_of_sample | -34.00% | -19.72% | 44.20% | -0.83 | -1.17 | -115.85% | 0 | 915 |
| `reversal_20d_bottom` | strict | full | -24.92% | -7.10% | 33.55% | -0.33 | -0.91 | -132.17% | 0 | 2030 |
| `reversal_20d_bottom` | strict | in_sample | -23.85% | -12.78% | 33.55% | -0.70 | -1.42 | -35.35% | 0 | 977 |
| `reversal_20d_bottom` | strict | out_of_sample | -0.13% | -0.07% | 22.01% | 0.08 | -0.36 | -79.39% | 0 | 1189 |
| `reversal_20d_bottom` | scenario | full | -19.34% | -5.37% | 33.55% | -0.22 | -0.80 | -133.71% | 40,358 | 2068 |
| `reversal_20d_bottom` | scenario | in_sample | -20.99% | -11.15% | 33.55% | -0.58 | -1.29 | -34.57% | 26,054 | 987 |
| `reversal_20d_bottom` | scenario | out_of_sample | +3.16% | +1.66% | 20.96% | 0.18 | -0.27 | -78.69% | 18,241 | 1202 |
| `reversal_20d_quarterly_buffer` | strict | full | +32.31% | +7.46% | 28.88% | 0.50 | -0.09 | -103.98% | 2,691 | 713 |
| `reversal_20d_quarterly_buffer` | strict | in_sample | -2.05% | -1.04% | 28.88% | 0.02 | -0.72 | -27.67% | 0 | 296 |
| `reversal_20d_quarterly_buffer` | strict | out_of_sample | +27.35% | +13.63% | 21.02% | 0.80 | 0.36 | -54.59% | 0 | 420 |
| `reversal_20d_quarterly_buffer` | scenario | full | +38.12% | +8.66% | 28.88% | 0.56 | -0.03 | -104.77% | 36,205 | 728 |
| `reversal_20d_quarterly_buffer` | scenario | in_sample | +0.41% | +0.20% | 28.88% | 0.10 | -0.63 | -27.21% | 27,102 | 304 |
| `reversal_20d_quarterly_buffer` | scenario | out_of_sample | +31.61% | +15.62% | 20.91% | 0.91 | 0.46 | -53.32% | 25,111 | 420 |
| `reversal_60d_quarterly_buffer` | strict | full | +27.87% | +6.52% | 27.28% | 0.50 | -0.19 | -110.67% | 0 | 530 |
| `reversal_60d_quarterly_buffer` | strict | in_sample | -3.36% | -1.70% | 27.28% | -0.06 | -0.98 | -30.22% | 0 | 233 |
| `reversal_60d_quarterly_buffer` | strict | out_of_sample | +27.14% | +13.53% | 12.34% | 0.92 | 0.39 | -54.79% | 0 | 277 |
| `reversal_60d_quarterly_buffer` | scenario | full | +31.53% | +7.30% | 27.28% | 0.54 | -0.14 | -113.93% | 25,328 | 540 |
| `reversal_60d_quarterly_buffer` | scenario | in_sample | -0.62% | -0.31% | 27.28% | 0.05 | -0.86 | -29.50% | 25,328 | 235 |
| `reversal_60d_quarterly_buffer` | scenario | out_of_sample | +27.14% | +13.53% | 12.34% | 0.92 | 0.39 | -57.78% | 0 | 277 |
| `dividend_yield_top` | strict | full | +148.29% | +26.33% | 13.67% | 1.61 | 0.93 | +0.46% | 0 | 131 |
| `dividend_yield_top` | strict | in_sample | +32.87% | +15.33% | 11.86% | 1.20 | 0.20 | -1.03% | 0 | 29 |
| `dividend_yield_top` | strict | out_of_sample | +78.79% | +35.95% | 13.67% | 1.81 | 1.37 | -0.47% | 0 | 96 |
| `dividend_yield_top` | scenario | full | +164.51% | +28.41% | 13.67% | 1.71 | 1.04 | +10.58% | 64,041 | 132 |
| `dividend_yield_top` | scenario | in_sample | +32.87% | +15.33% | 11.86% | 1.20 | 0.20 | -2.22% | 0 | 29 |
| `dividend_yield_top` | scenario | out_of_sample | +90.43% | +40.56% | 13.67% | 1.99 | 1.55 | +8.58% | 46,110 | 98 |
| `composite_yield_reversal` | strict | full | +116.51% | +21.96% | 13.76% | 1.62 | 0.81 | -31.32% | 3,513 | 173 |
| `composite_yield_reversal` | strict | in_sample | +25.01% | +11.85% | 8.75% | 1.18 | -0.09 | -8.89% | 0 | 38 |
| `composite_yield_reversal` | strict | out_of_sample | +67.16% | +31.20% | 13.76% | 1.86 | 1.34 | -12.10% | 2,712 | 136 |
| `composite_yield_reversal` | scenario | full | +128.42% | +23.65% | 13.76% | 1.73 | 0.92 | -25.51% | 72,304 | 176 |
| `composite_yield_reversal` | scenario | in_sample | +25.01% | +11.85% | 8.75% | 1.18 | -0.09 | -10.09% | 0 | 38 |
| `composite_yield_reversal` | scenario | out_of_sample | +76.40% | +34.99% | 13.76% | 2.04 | 1.52 | -5.45% | 55,816 | 137 |

## 5. Transaction-Cost × Liquidity Sensitivity Matrix (Full Sample, Strict Dividends)

| Strategy | Fee / Slip (bps) | Min 20D ADV (KES) | Net Return | CAGR | Max DD | Excess Sharpe (RF) | Active vs EW | Turnover |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `momentum_20d_top` | 10/5 | 0 | +12.19% | +3.00% | 39.53% | -0.23 | -156.09% | 47.15x |
| `momentum_20d_top` | 10/5 | 500,000 | +31.91% | +7.38% | 27.99% | -0.04 | -133.68% | 67.59x |
| `momentum_20d_top` | 10/5 | 2,000,000 | +76.92% | +15.79% | 25.05% | 0.31 | -86.01% | 69.45x |
| `momentum_20d_top` | 100/10 | 0 | -27.49% | -7.93% | 48.01% | -0.71 | -185.79% | 39.27x |
| `momentum_20d_top` | 100/10 | 500,000 | -26.36% | -7.56% | 41.28% | -0.71 | -158.70% | 50.38x |
| `momentum_20d_top` | 100/10 | 2,000,000 | +0.24% | +0.06% | 38.31% | -0.35 | -117.23% | 51.39x |
| `momentum_20d_top` | 180/15 | 0 | -56.14% | -19.09% | 63.63% | -1.22 | -205.93% | 33.12x |
| `momentum_20d_top` | 180/15 | 500,000 | -56.20% | -19.12% | 60.40% | -1.26 | -163.45% | 39.91x |
| `momentum_20d_top` | 180/15 | 2,000,000 | -40.28% | -12.41% | 48.36% | -0.91 | -123.63% | 39.97x |
| `reversal_20d_bottom` | 10/5 | 0 | +190.59% | +31.55% | 15.87% | 1.38 | +22.31% | 84.63x |
| `reversal_20d_bottom` | 10/5 | 500,000 | +154.58% | +27.15% | 21.02% | 0.90 | -11.01% | 107.09x |
| `reversal_20d_bottom` | 10/5 | 2,000,000 | +185.79% | +30.99% | 27.16% | 1.12 | +22.87% | 113.53x |
| `reversal_20d_bottom` | 100/10 | 0 | +103.07% | +19.97% | 23.53% | 0.66 | -55.23% | 72.46x |
| `reversal_20d_bottom` | 100/10 | 500,000 | +35.76% | +8.17% | 25.41% | -0.06 | -96.58% | 75.03x |
| `reversal_20d_bottom` | 100/10 | 2,000,000 | +55.40% | +12.00% | 33.73% | 0.14 | -62.07% | 79.64x |
| `reversal_20d_bottom` | 180/15 | 0 | +50.01% | +10.99% | 30.18% | 0.08 | -99.78% | 63.78x |
| `reversal_20d_bottom` | 180/15 | 500,000 | -24.92% | -7.10% | 33.55% | -0.91 | -132.17% | 55.38x |
| `reversal_20d_bottom` | 180/15 | 2,000,000 | -9.79% | -2.61% | 39.08% | -0.66 | -93.15% | 58.89x |
| `reversal_20d_quarterly_buffer` | 10/5 | 0 | +173.41% | +29.50% | 33.62% | 0.82 | +6.37% | 34.54x |
| `reversal_20d_quarterly_buffer` | 10/5 | 500,000 | +77.84% | +15.95% | 24.44% | 0.35 | -84.48% | 21.43x |
| `reversal_20d_quarterly_buffer` | 10/5 | 2,000,000 | +98.34% | +19.25% | 31.70% | 0.52 | -76.48% | 18.08x |
| `reversal_20d_quarterly_buffer` | 100/10 | 0 | +137.97% | +24.96% | 34.40% | 0.65 | -22.49% | 32.24x |
| `reversal_20d_quarterly_buffer` | 100/10 | 500,000 | +52.09% | +11.38% | 26.80% | 0.11 | -96.44% | 19.48x |
| `reversal_20d_quarterly_buffer` | 100/10 | 2,000,000 | +75.22% | +15.51% | 32.42% | 0.33 | -79.18% | 16.66x |
| `reversal_20d_quarterly_buffer` | 180/15 | 0 | +109.31% | +20.91% | 34.55% | 0.50 | -45.44% | 30.30x |
| `reversal_20d_quarterly_buffer` | 180/15 | 500,000 | +32.31% | +7.46% | 28.88% | -0.09 | -103.98% | 17.90x |
| `reversal_20d_quarterly_buffer` | 180/15 | 2,000,000 | +57.30% | +12.35% | 33.01% | 0.16 | -79.37% | 15.57x |
| `reversal_60d_quarterly_buffer` | 10/5 | 0 | +92.93% | +18.40% | 27.91% | 0.46 | -76.14% | 21.58x |
| `reversal_60d_quarterly_buffer` | 10/5 | 500,000 | +72.95% | +15.12% | 25.46% | 0.33 | -91.09% | 21.77x |
| `reversal_60d_quarterly_buffer` | 10/5 | 2,000,000 | +85.18% | +17.16% | 29.85% | 0.43 | -87.07% | 17.03x |
| `reversal_60d_quarterly_buffer` | 100/10 | 0 | +72.32% | +15.01% | 29.12% | 0.29 | -90.42% | 20.58x |
| `reversal_60d_quarterly_buffer` | 100/10 | 500,000 | +47.52% | +10.51% | 26.01% | 0.05 | -103.05% | 19.78x |
| `reversal_60d_quarterly_buffer` | 100/10 | 2,000,000 | +64.14% | +13.58% | 30.45% | 0.23 | -88.54% | 15.93x |
| `reversal_60d_quarterly_buffer` | 180/15 | 0 | +55.69% | +12.05% | 30.10% | 0.15 | -101.46% | 19.67x |
| `reversal_60d_quarterly_buffer` | 180/15 | 500,000 | +27.87% | +6.52% | 27.28% | -0.19 | -110.67% | 18.14x |
| `reversal_60d_quarterly_buffer` | 180/15 | 2,000,000 | +47.57% | +10.52% | 30.98% | 0.06 | -87.63% | 15.03x |
| `dividend_yield_top` | 10/5 | 0 | +185.71% | +30.98% | 13.61% | 1.17 | +19.97% | 15.41x |
| `dividend_yield_top` | 10/5 | 500,000 | +185.71% | +30.98% | 13.61% | 1.17 | -7.33% | 15.41x |
| `dividend_yield_top` | 10/5 | 2,000,000 | +179.63% | +30.25% | 13.60% | 1.14 | -48.19% | 16.48x |
| `dividend_yield_top` | 100/10 | 0 | +165.22% | +28.49% | 13.64% | 1.04 | +7.66% | 14.69x |
| `dividend_yield_top` | 100/10 | 500,000 | +165.22% | +28.49% | 13.64% | 1.04 | -2.85% | 14.69x |
| `dividend_yield_top` | 100/10 | 2,000,000 | +156.22% | +27.36% | 13.64% | 0.99 | -36.09% | 15.56x |
| `dividend_yield_top` | 180/15 | 0 | +148.29% | +26.33% | 13.67% | 0.93 | -2.31% | 14.09x |
| `dividend_yield_top` | 180/15 | 500,000 | +148.29% | +26.33% | 13.67% | 0.93 | +0.46% | 14.09x |
| `dividend_yield_top` | 180/15 | 2,000,000 | +137.01% | +24.83% | 13.67% | 0.85 | -26.61% | 14.79x |
| `composite_yield_reversal` | 10/5 | 0 | +151.01% | +26.69% | 13.35% | 1.12 | -14.73% | 13.68x |
| `composite_yield_reversal` | 10/5 | 500,000 | +151.01% | +26.69% | 13.35% | 1.12 | -42.03% | 13.68x |
| `composite_yield_reversal` | 10/5 | 2,000,000 | +150.87% | +26.67% | 13.35% | 1.11 | -76.96% | 15.38x |
| `composite_yield_reversal` | 100/10 | 0 | +132.16% | +24.17% | 13.57% | 0.96 | -25.40% | 13.05x |
| `composite_yield_reversal` | 100/10 | 500,000 | +132.16% | +24.17% | 13.57% | 0.96 | -35.91% | 13.05x |
| `composite_yield_reversal` | 100/10 | 2,000,000 | +128.82% | +23.71% | 13.57% | 0.93 | -63.49% | 14.56x |
| `composite_yield_reversal` | 180/15 | 0 | +116.51% | +21.96% | 13.76% | 0.81 | -34.09% | 12.54x |
| `composite_yield_reversal` | 180/15 | 500,000 | +116.51% | +21.96% | 13.76% | 0.81 | -31.32% | 12.54x |
| `composite_yield_reversal` | 180/15 | 2,000,000 | +110.77% | +21.12% | 13.76% | 0.76 | -52.85% | 13.87x |

## 6. Key Limitations & Interpretation Rules

1. **Unrecorded historical splits & vendor ticks:** Discontinuities flagged in Section 2 (e.g., bonus issues without a `split` document in `documents.json`) can distort raw single-stock returns until reconciled against official NSE corporate-action circulars.
2. **Catalog breadth:** `dividend_yield` and `earnings_yield` cover only issuers with ingested point-in-time disclosures in the local catalog; expanding verified `ex_date`/`record_date` coverage across all ~60 NSE issuers is required before drawing broad fundamental-factor conclusions.
3. **Excess return hurdle:** In KES markets where 91-day Treasury Bills yielded double-digit rates across 2023–2026, positive raw equity returns do not automatically imply risk-adjusted alpha over risk-free cash or an equal-weight liquid NSE benchmark.
