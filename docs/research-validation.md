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

## E. NSE factor study, December 2026 (exploratory)

The full tables are in [nse-empirical-study-2023-2026.md](nse-empirical-study-2023-2026.md). They cover 74 NSE listings and 966 sessions from 2023-01-03 to 2026-11-24, with the excess-return benchmark taken from 204 weekly CBK 91-day auction rates ([cbk-91d-tbill-rates.csv](cbk-91d-tbill-rates.csv)). These results are **exploratory**. The strategies and the dividend/reversal blend were chosen after earlier passes over the same data, so the 2025–2026 split is a pseudo out-of-sample check.

What the data supports:

- **Short-horizon reversal exists and is not mainly a stale-price artifact.** About 24% of bars have zero volume, which can manufacture reversal. Requiring trades on the signal, entry and exit days, and entering one session after the signal, cut the 2025–2026 five-day Rank-IC on 20-day momentum from −0.072 to −0.056 (HAC t = −3.06, BH q = 0.011). In names with at least 2M KES of daily turnover it was −0.079 (t = −3.77). Roughly a quarter of the effect looks like bid-ask bounce; the rest survives.
- **The reversal is not tradable long-only at retail costs.** It decays within about five sessions, while the 20-session IC is not significant once a day is skipped. Monthly bottom-5 portfolios lose to T-Bills at 180/15 bps (excess Sharpe −0.91, about 55× turnover). Quarterly rebalancing with a rank buffer cuts turnover to about 18× and turns returns positive (+32%), but still trails the equal-weight liquid benchmark by about 104 points. Trading often enough to capture the signal costs too much; trading rarely enough to avoid the costs misses the signal.
- **Chasing 20-day winners lost money** in every cost and liquidity setting tested (−56% at 180/15 bps).
- **CBK T-Bills are a demanding hurdle.** Through 2023–2024, when rates rose from 9.4% to 16.7%, strategies with a positive raw Sharpe often had zero or negative excess Sharpe.

What the data does not support:

- **Dividend-yield stock selection.** The cross-section averages about five names. Its in-sample IC did not hold in 2025–2026 (20-day q = 0.73). The top-3 portfolio's +148% matched the equal-weight benchmark (+0.5 points active) and, under strict entitlement rules, credited no dividends at all, because only 2 of 17 approved dividends have verified entitlement dates.
- **Earnings yield.** There were too few comparable 12-month EPS records to evaluate it.

Confirmatory tests are pre-registered in [preregistration/](preregistration/README.md). The spec (SHA-256 `1887d15a…`) fixes eight hypotheses and their predictions before any holdout data exists. It is scored only once 250 sessions after 2026-11-24 have accumulated.
