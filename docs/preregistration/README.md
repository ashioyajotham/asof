# Pre-registered holdout: `asof-nse-holdout-2027`

> **Active spec: v2** ([`asof-nse-holdout-2027-v2.json`](asof-nse-holdout-2027-v2.json), SHA-256 `9f32f8074f3d608eb8fe47def0a38a785ee5ac4b538426f5ad7c5caefa5abdc1`).
> v1 is kept unchanged for the record and is **superseded**. v1 compared after-tax equity returns against gross T-Bill yields. v2 applies the 15% final withholding tax on Kenyan T-Bill interest so both sides use the same resident tax basis (5% WHT on dividends, no CGT on NSE-listed share gains, 15% WHT on T-Bill interest). The amendment was made on 2026-12-04, when the holdout had 0 of 250 sessions. Hypotheses, thresholds and predictions are unchanged.

This folder holds the confirmatory test plan for ASOF's NSE factor research. Everything in
`docs/nse-empirical-study-2023-2026.md` is **exploratory**: strategy and blend choices there were made after
looking at data through 2026-11-24. The hypotheses here are tested only on sessions that did not exist when
the plan was frozen.

| Field | Value |
| --- | --- |
| Spec | [`asof-nse-holdout-2027-v2.json`](asof-nse-holdout-2027-v2.json) (supersedes [v1](asof-nse-holdout-2027.json)) |
| Spec SHA-256 | v2 `9f32f8074f3d608eb8fe47def0a38a785ee5ac4b538426f5ad7c5caefa5abdc1` (v1 `1887d15a…19381b65`) |
| Frozen | 2026-12-04 |
| Exploration data ended | 2026-11-24 (universe SHA-256 `646ea41e…98a72df`) |
| Holdout | sessions from 2026-11-25 onward |
| Scored when | at least 250 holdout sessions exist (around late 2027) |

## Rules

1. **The spec file is immutable.** `asof prereg` prints the SHA-256 of the exact bytes it evaluated. If it does not
   match the hash above, the result is not the pre-registered test. Any change goes in a new spec with a new id and a
   note explaining why. The original is never edited.
2. **No early scoring.** The evaluator returns `insufficient_holdout` and computes nothing until `min_sessions` is met.
   Running it early to "peek" is pointless by design.
3. **Decision rules are fixed in the spec.** Rank-IC hypotheses need the predicted sign, `|HAC t| >= 2.0`, and
   Benjamini-Hochberg `q <= 0.05` across all Rank-IC hypotheses. Strategy hypotheses compare one named metric
   against a fixed threshold.
4. **Predictions are recorded in advance**, including the ones we expect to fail (S1–S4). Results are reported in full
   whether they support the predictions or not.
5. **Data handling.** Holdout prices come from `asof nse-sync` appends. Any overwrite or provider disagreement is
   logged in `universe/reconciliation.jsonl` and must be disclosed with the result. The T-Bill schedule must be
   extended with CBK weekly 91-day auction rates covering the holdout before evaluation.
6. **Tax basis is frozen in the spec.** `asof prereg` reads `risk_free_wht_pct` from the spec, not from the command line.

## Known limitations, stated in advance

- **Power.** H1 has only moderate power at 250 sessions (expected |t| near 2.2). A miss is weak evidence against.
- **Fundamental factors are thin.** Dividend-yield cross-sections average about five names, and only 2 of 17
  approved dividends had verified entitlement dates at freeze time. S3 tests a portfolio, not a broad factor.
- **Single venue and period.** These results say nothing about other markets or rate regimes.

## How to evaluate

```sh
asof nse-sync --universe ./local-data/universe
asof prereg \
  --spec docs/preregistration/asof-nse-holdout-2027-v2.json \
  --universe ./local-data/universe \
  --catalog ./local-data/catalog \
  --rf-schedule docs/cbk-91d-tbill-rates.csv
```
