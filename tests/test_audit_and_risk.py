"""Tests for risk-free excess Sharpe/Sortino, Newey-West HAC, BH-FDR, reconciliation log, and universe-audit."""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from asof.audit import audit_universe
from asof.cli import get_parser, run as run_cli
from asof.nse_pricelist import import_nse_universe
from asof.nse_sync import sync_nse_universe
from asof.risk import (
    benjamini_hochberg_fdr,
    load_rf_schedule,
    newey_west_tstat,
    period_rf_series,
    sharpe_ratio,
    sortino_ratio,
)

NAIROBI = ZoneInfo("Africa/Nairobi")


def test_risk_free_excess_sharpe_sortino_and_dated_schedule(tmp_path):
    # Steadily growing NAV (~12% annualized -> ~0.045% per day with slight oscillation).
    navs = [100.0]
    for i in range(1, 60):
        r = 0.0012 if i % 2 == 0 else -0.0002
        navs.append(navs[-1] * (1.0 + r))
    sh_zero = sharpe_ratio(navs, risk_free_rate=0.0)
    sh_kes = sharpe_ratio(navs, risk_free_rate=0.12)
    so_zero = sortino_ratio(navs, risk_free_rate=0.0)
    so_kes = sortino_ratio(navs, risk_free_rate=0.12)
    assert sh_zero is not None and sh_kes is not None
    assert sh_kes < sh_zero
    assert so_kes < so_zero

    rf_csv = tmp_path / "cbk_tbill.csv"
    rf_csv.write_text("date,annual_rate\n2024-01-01,0.16\n2025-01-01,0.10\n")
    sched = load_rf_schedule(rf_csv)
    per = period_rf_series(["2024-06-01", "2025-06-01"], rf_schedule=sched, periods_per_year=252)
    assert per[0] > per[1] > 0


def test_newey_west_hac_penalizes_autocorrelation_and_bh_fdr_adjusts():
    # Positively autocorrelated overlapping-style series: HAC SE with lags=5 must exceed lag-0 (naive) SE.
    series = [0.05 + (0.04 if (i // 20) % 2 == 0 else -0.02) for i in range(120)]
    naive = newey_west_tstat(series, max_lag=0)
    hac = newey_west_tstat(series, max_lag=5)
    assert hac["hac_se"] > naive["hac_se"]
    assert abs(hac["t_stat"]) < abs(naive["t_stat"])
    assert 0.0 <= hac["p_value"] <= 1.0

    q = benjamini_hochberg_fdr({"h1": 0.005, "h2": 0.04, "h3": 0.20, "h4": None})
    assert q["h1"] == pytest.approx(0.015)
    assert q["h2"] == pytest.approx(0.06)
    assert q["h3"] == pytest.approx(0.20)
    assert q["h4"] is None


def test_universe_audit_detects_discontinuities_calendar_gaps_survivorship_and_reconciliation(tmp_path):
    csv_path = tmp_path / "nse_audit.csv"
    csv_path.write_text(
        "Date,Code,Name,Day Low,Day High,Day Price,Previous,Volume\n"
        # SCOM & KCB: full 4 sessions, clean prices
        "2025-01-02,SCOM,Safaricom,20,20,20,20,1000000\n"
        "2025-01-03,SCOM,Safaricom,20.5,20.5,20.5,20,1000000\n"
        "2025-01-06,SCOM,Safaricom,21,21,21,20.5,1000000\n"
        "2025-01-07,SCOM,Safaricom,21.5,21.5,21.5,21,1000000\n"
        "2025-01-02,KCB,KCB Group,40,40,40,40,800000\n"
        "2025-01-03,KCB,KCB Group,40.5,40.5,40.5,40,800000\n"
        "2025-01-06,KCB,KCB Group,41,41,41,40.5,800000\n"
        "2025-01-07,KCB,KCB Group,41.5,41.5,41.5,41,800000\n"
        # EQTY: missing 2025-01-06 + unexplained -50% split-like discontinuity on 2025-01-07!
        "2025-01-02,EQTY,Equity,50,50,50,50,500000\n"
        "2025-01-03,EQTY,Equity,50,50,50,50,500000\n"
        "2025-01-07,EQTY,Equity,25,25,25,50,500000\n"
        # ARM: suspended/stale after 2025-01-02 -> early exit!
        "2025-01-02,ARM,ARM Cement,5,5,5,5,0\n"
    )
    uni_dir = tmp_path / "universe"
    import_nse_universe(csv_path, uni_dir)

    # Trigger a persistent reconciliation overlap warning via nse-sync.
    sync_nse_universe(
        uni_dir,
        provider="stockanalysis",
        symbols=["SCOM"],
        delay_seconds=0,
        now=datetime(2025, 1, 8, 16, 0, tzinfo=NAIROBI),
        fetcher=lambda _u: json.dumps({
            "data": [{"t": "2025-01-07", "o": 25.0, "h": 25.0, "l": 25.0, "c": 25.0, "a": 25.0, "v": 100000}]
        }).encode("utf-8"),
    )
    assert (uni_dir / "reconciliation.jsonl").is_file()

    rep = run_cli(get_parser().parse_args([
        "universe-audit", "--universe", str(uni_dir), "--discontinuity-threshold", "0.35",
    ]))
    assert rep["tickers_total"] == 4
    assert rep["universe_sha256"]
    assert rep["discontinuities"]["unexplained_count"] == 1
    assert rep["discontinuities"]["top_events"][0]["symbol"] == "EQTY"
    assert rep["discontinuities"]["top_events"][0]["pct_change"] == -50.0
    assert rep["reconciliation"]["overlap_warnings"] == 1
    assert rep["exchange_calendar"]["tickers_with_calendar_gaps"] >= 1
