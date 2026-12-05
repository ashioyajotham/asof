# Pre-registered holdout: `asof-nse-holdout-2027`

> **Active spec: v3** ([`asof-nse-holdout-2027-v3.json`](asof-nse-holdout-2027-v3.json), SHA-256 `a23111a346adb1dbb2776ef4f0d90e589df487e9c5b56b075d628bfe09fe5d21`).
> [v1](asof-nse-holdout-2027.json) (`1887d15a…19381b65`) and [v2](asof-nse-holdout-2027-v2.json) (`9f32f807…fa5abdc1`) are kept byte-for-byte unchanged for the historical record and are **superseded**.
> - **v1 → v2 (`2026-12-04`):** Applied the statutory 15% final withholding tax on Kenyan CBK 91-day T-Bill interest (`resident_individual`) so equity returns and risk-free yields share the same after-tax basis.
> - **v2 → v3 (`2026-12-05`):** Recorded the four `v0.8.2` pre-holdout mechanics fixes (`nse_books_closure` `cd`/`xd` convention, `common_equity_only: true`, split + total-return Rank-IC, strategy-invariant EW common-equity benchmark, and committed `data/nse-catalog`).
> Both amendments were issued while the holdout had **0 of 250 sessions**. All 8 hypotheses (`H1–H4`, `S1–S4`), decision thresholds, and predictions are unchanged since `v1`. See [`docs/methods-freeze-v0.8.md`](../methods-freeze-v0.8.md).

This folder holds the confirmatory test plan for ASOF's NSE factor research. Everything in
`docs/nse-empirical-study-2023-2026.md` is **exploratory**: strategy and blend choices there were made after
looking at data through 2026-11-24. The hypotheses here are tested only on sessions that did not exist when
the plan was frozen.

| Field | Value |
| --- | --- |
| Spec | [`asof-nse-holdout-2027-v3.json`](asof-nse-holdout-2027-v3.json) (supersedes [v2](asof-nse-holdout-2027-v2.json) & [v1](asof-nse-holdout-2027.json)) |
| Spec SHA-256 | v3 `a23111a346adb1dbb2776ef4f0d90e589df487e9c5b56b075d628bfe09fe5d21` (v2 `9f32f807…fa5abdc1`, v1 `1887d15a…19381b65`) |
| Frozen | 2026-12-05 |
| Exploration data ended | 2026-11-24 (snapshot SHA-256 `646ea41e…98a72df`, canonical bars SHA-256 `9667e1be…4472228`) |
| Holdout | sessions from 2026-11-25 onward |
| Scored when | at least 250 holdout sessions exist (around late 2027) |

## Rules

1. **The spec file is immutable.** `asof prereg` prints the SHA-256 of the exact bytes it evaluated. If it does not
   match the hash above, the result is not the pre-registered test. Any change goes in a new spec with a new id and a
   note explaining why. Prior specs (`v1`, `v2`, `v3`) are never edited.
2. **No early scoring.** The evaluator returns `insufficient_holdout` and computes nothing until `min_sessions` is met.
   Running it early to "peek" is pointless by design.
3. **Decision rules are fixed in the spec.** Rank-IC hypotheses need the predicted sign, `|HAC t| >= 2.0`, and
   Benjamini-Hochberg `q <= 0.05` across all Rank-IC hypotheses. Strategy hypotheses compare one named metric
   against a fixed threshold.
4. **Predictions are recorded in advance**, including the ones we expect to fail (`S1–S4`). Results are reported in full
   whether they support the predictions or not.
5. **Data handling.** Holdout prices come from `asof nse-sync` appends. Any overwrite or provider disagreement is
   logged in `universe/reconciliation.jsonl` and must be disclosed with the result. The T-Bill schedule must be
   extended with CBK weekly 91-day auction rates covering the holdout before evaluation.
6. **Tax and mechanics conventions are frozen in the spec.** `asof prereg` reads `tax_profile`, `risk_free_wht_pct`,
   `common_equity_only`, `record_date_convention`, and `total_return_ic` directly from the spec JSON.

## Known limitations, stated in advance

- **Power.** H1 has only moderate power at 250 sessions (expected `|t|` near 2.2). A miss is weak evidence against.
- **Fundamental catalog breadth.** `data/nse-catalog/` covers 48/48 verified dividend events and 31 comparable annual EPS disclosures across 14 liquid NSE blue chips rather than all 67 common equities. `S3` tests a 14-blue-chip dividend portfolio, not full-exchange breadth.
- **Single venue and period.** These results say nothing about other markets or rate regimes.

## How to evaluate

```sh
asof nse-sync --universe ./local-data/universe
asof prereg \
  --spec docs/preregistration/asof-nse-holdout-2027-v3.json \
  --universe ./local-data/universe \
  --catalog ./data/nse-catalog \
  --rf-schedule docs/cbk-91d-tbill-rates.csv
```
