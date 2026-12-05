# Market and model validation, November 23, 2026

## A. Public exchange connectivity

The read-only Binance probe retrieves the twelve historical BTC/USDT daily candles from the public REST endpoint and checks byte-level equality against the pinned fixture (`8668ce75fc2341affc8e7cb214376c870ad5fd9c7144420b1ceb2f97c83c41f2`). Reproduce with `python3 tools/verify_public_binance.py` using only the Python standard library. The probe exercises public data only.

## B. NSE source coverage

The public replay covers one Safaricom listing and one documented session. The source identifies the security by ISIN, gives high, low, VWAP, previous price and volume, and summarizes its final dividend. The importer preserves the absent open, uses the public list as a valuation source and records the time of verification as the conservative availability bound. The row was checked visually against page 2. A production history still needs a defined universe and date range, source rights, session coverage and independently reconciled corporate actions. [NSE daily list hosted by I&M](https://www.imbankgroup.com/ke/wp-content/uploads/sites/2/2026/09/02-SEP-26.pdf)

## C. FinGPT extraction

We ran the Q4_K_M quantization of FinGPT-MT Llama-3 8B locally with llama-cpp-python 0.3.38. The pinned revision was `bd23528d188976308fe113f53179954514997c21` and the downloaded SHA-256 was `4bebb8b47fc9d113f01ab5113152074a806600017ea12040e547acce0a35922a`. The corpus contains six synthetic documents and two short issuer excerpts. The reference labels were transcribed before inference. An independent human review is outstanding. [Model card and adapter provenance](https://huggingface.co/second-state/FinGPT-MT-Llama-3-8B-LoRA-GGUF/tree/bd23528d188976308fe113f53179954514997c21)

| Corpus | Extractor | Returned | Correct / expected | Correct with reference span |
| --- | --- | ---: | ---: | ---: |
| Synthetic | Rules | 20 | 20 / 20 | 20 |
| Synthetic | FinGPT, raw completion | 0 | 0 / 20 | 0 |
| Synthetic | FinGPT, schema-constrained | 18 | 18 / 20 | 16 |
| Issuer excerpts | Rules | 5 | 5 / 6 | 5 |
| Issuer excerpts | FinGPT, raw completion | 0 | 0 / 6 | 0 |
| Issuer excerpts | FinGPT, schema-constrained | 4 | 3 / 6 | 3 |

Every raw completion failed strict JSON parsing. The follow-up experiment constrained output syntax and retained the same passages, reference values and citation checks. Both synthetic dividend status fields were missing in the constrained model output. On real excerpts, returning the source currency spelling instead of the normalized currency code cost one field. These are end-to-end extraction results on selected excerpts. They do not establish full-filing accuracy. The rules path remains the default. [KCB release](https://kcbgroup.com/download-report?document=kcb-group-press-release--fy-2025-performance--final.pdf) · [Equity Group AGM release](https://equitygroupholdings.com/nairobi-24th-june-2026-equity-group-holdings-plc-shareholders-have-approved-all-proposed-resolutions-tabled-at-the-22nd-annual-general-meeting-agm-including-dividend-payout-board-appointments-a/)

### Provider design

The shared `EvidenceModel` task code owns the field names, page grounding, abstention and sentiment interpretation. Each backend supplies passage windows, a generation method, model identity and usage diagnostics. The shipped backend runs local GGUF weights. For a hosted comparison, freeze a common set of verbatim passages before dispatch so tokenizer differences cannot silently change the inputs. Store the provider, model revision, prompt and decoding mode, latency, usage, errors and model availability with each run.

| Candidate | First use | Configuration to pin |
| --- | --- | --- |
| Vertex AI | Compare a managed Gemini Flash model to the local model on identical passages. | Project, region, exact supported model ID, authentication and structured-output capability. [Google Cloud model API](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/migrate/openai/overview) |
| Baseten | Compare a hosted catalog model, or a dedicated deployment carrying a specific adapter. | Endpoint or deployment revision, served model, API key reference and schema support. [Baseten Model APIs](https://docs.baseten.co/inference/model-apis/overview) |
| vLLM | Compare serving behavior while controlling the base weights and FinGPT adapter. | Server version, model and adapter revisions, chat template, quantization and guided-decoding configuration. [vLLM serving API](https://docs.vllm.ai/en/v0.10.2/serving/openai_compatible_server.html) |

Model choice and hosting are independent experimental variables. Quantization, templates and sampling can change output even when model families match. A fair provider comparison needs the same frozen input, a recorded request and response, and endpoint-specific capability checks. The hosted options above are design candidates. This evaluation used local compute only.

## D. Paper portfolio checks

The constrained model produced six dated sentiment features. We used the selected revision's October 7, 2024 publication time and a declared 60-second inference delay for the historical reconstruction. On the synthetic NSE replay, both the price-only factor and the factor with sentiment returned 0.2413% after modeled costs. The fixture provides no evidence of a financial edge.

The separate two-currency scenario allocates independent KES and USDT books. With the example's assumed loan terms, the KES book borrowed 100 fictional shares. Its recall was blocked by zero volume and then suspension. The January 13 buy-in covered all 100 shares with the specified premium. The book incurred KES 33.5342 in loan fees and owed the KES 120 dividend. These numbers verify cash-flow and timing mechanics. Empirical short-performance work needs dated loan inventory, fees, recall terms and executable market observations.

The [study specification](../examples/kes-portfolio.json) fixes rates and assumptions. Raw historical FinGPT-MT 8B JSON evaluation dumps from this baseline check are archived at git tag `v0.1-legacy-crypto`. For full-filing PDF ingestion using deterministic rules with optional hosted Gemini fallback, see [Full-filing PDF extraction and NSE market data ingestion](full-filing-ingestion.md).

## E. NSE factor study, December 2026 (exploratory, methods frozen at v0.8.2)

The full tables are in [nse-empirical-study-2023-2026.md](nse-empirical-study-2023-2026.md), reproducible from a clean clone via `asof reproduce-study` ([reproducibility/README.md](reproducibility/README.md)). They cover 67 NSE common equities (out of 74 total listings; 7 ETFs, REITs, preference shares, and tradable rights excluded by default) across 966 sessions from 2023-01-03 to 2026-11-24, with corporate actions reconciled against `data/nse-catalog/` (`48/48` verified dividend book-closure dates under the NSE `cd`/`xd` convention, `31` comparable 12-month basic EPS disclosures, and `2` verified bonus issues: `KNRE` 1:1 and `CIC` 1:10). Excess-return hurdles use 204 weekly CBK 91-day auction rates ([cbk-91d-tbill-rates.csv](cbk-91d-tbill-rates.csv)) under statutory Kenyan *Income Tax Act* (Cap. 470) profiles: `resident_individual` (**15% final WHT** on T-Bill interest, s. 35(5)) and `resident_corporate` (**30% corporate income tax** on T-Bill interest, s. 35(5) & s. 39), both paired with 5% dividend WHT and 0% listed-equity CGT. These results remain **exploratory**; methods are formally frozen in [methods-freeze-v0.8.md](methods-freeze-v0.8.md).

What the data supports:

- **Short-horizon reversal exists on common equities and survives stale-price and skip-day filters.** About 23.7% of bars have zero volume. Requiring trades on the signal, entry, and exit days and entering one session after the signal (`traded_skip1`) yields a 2025–2026 five-day total-return Rank-IC on 20-day momentum of −0.055 (HAC t = −3.01, BH q = 0.0052), strengthening to −0.076 (t = −3.62, q = 0.0009) in liquid common equities with 20D ADV ≥ 2M KES.
- **Short-term reversal is not tradable long-only at retail NSE friction (180/15 bps).** Monthly bottom-5 reversal loses −21.2% net (excess Sharpe −0.74 individual / −0.66 corporate, 57.7× turnover). Quarterly rebalancing with a 5-rank buffer cuts turnover to 19.6× and turns returns positive (+57.7% net, excess Sharpe +0.25 individual / +0.34 corporate), cleanly removing the `GLD` ETF contamination present in v0.8.1, but still trails the passive equal-weight common-equity index by 163.7 percentage points.
- **Chasing 20-day winners lost money** at retail costs (−46.1% net at 180/15 bps, excess Sharpe −0.98 individual / −0.91 corporate).
- **Statutory Kenyan tax hurdles materially shift risk-adjusted inference.** Through 2023–2024, when gross 91-day T-Bills peaked at 16.7% (~14.2% net for individuals, ~11.7% net for corporates), `reversal_20d_quarterly_buffer` posted an in-sample raw Sharpe of +0.44 (`rf = 0%`) versus −0.20 excess Sharpe for a resident individual and −0.09 for a resident company.
- **Verified dividend yield and comparable 12-month earnings yield show statistically significant total-return Rank-IC within the 14 covered blue chips.** Across the 14 covered liquid issuers (`EQTY, KCB, SCBK, ABSA, COOP, NCBA, SBIC, DTK, IMH, SCOM, EABL, BAT, KEGN, KPLC`), 20-day total-return `earnings_yield` Rank-IC was +0.145 full-sample (Avg N = 7.3, HAC t = 3.29, BH q = 0.0030) and +0.166 in 2025–2026 (Avg N = 8.7, t = 2.77, q = 0.0204), while 20-day `dividend_yield` Rank-IC was +0.111 full-sample (Avg N = 11.1, t = 2.61, q = 0.0137) and +0.101 in 2025–2026 (Avg N = 12.1, t = 2.42, q = 0.0431).

What benchmark invariance and `Active vs Subset` reveal about economic significance:

- **Turnover friction vs passive index holding.** Fixing an earlier benchmark-inception artifact (so the monthly Equal-Weight Liquid Common-Equity Index is strictly invariant across all strategies at +221.3% full-sample) and adding `Active vs Subset` attribution shows where yield selection adds value and where brokerage fees consume it. At low/institutional friction (`10/5` bps) and moderate friction (`100/10` bps), `dividend_yield_top` beats **both** the broad EW index (+63.5% and +20.0% `Active vs EW`) and an equal-weight hold of its own 14-blue-chip subset (+50.6% and +7.1% `Active vs Subset`). At full retail friction (`180/15` bps, 24.0× turnover), `dividend_yield_top` delivers +206.8% net return with half the drawdown of the market (13.2% Max DD, excess Sharpe 1.25 individual / 1.34 corporate, KES 294,840 verified net dividends), beating both benchmarks during the 2023–2024 bear/high-rate regime (+4.6% vs EW, +7.0% vs Subset), **but** lags frictionless passive holding over the full 2023–2026 bull run (−14.5% vs EW, −27.4% vs Subset).

Confirmatory tests are pre-registered in [preregistration/](preregistration/README.md). Prior frozen specs `v1` (SHA-256 `1887d15a…`) and `v2` (SHA-256 `9f32f807…`) remain byte-for-byte untouched and are superseded—with 0 of 250 holdout sessions elapsed—by `v3` ([asof-nse-holdout-2027-v3.json](preregistration/asof-nse-holdout-2027-v3.json), SHA-256 `a23111a3…`), which pins the v0.8.2 mechanics and scores the unchanged eight hypotheses only once 250 post-2026-11-24 sessions have accrued.
