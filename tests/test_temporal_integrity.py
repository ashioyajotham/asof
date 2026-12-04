"""Adversarial temporal-integrity regression tests (revision replay, entitlements, EPS comparability)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from asof.dividends import promote_filing
from asof.factor_backtest import FactorBacktestConfig, backtest_factor
from asof.factors import compute_factor_panel, load_universe
from asof.filing_statements import extract_financials
from asof.financials import promote_financials
from asof.nse_pricelist import import_nse_universe


def _make_flat_universe(tmp_path, n_days=25, start=date(2025, 1, 2)):
    csv_path = tmp_path / "flat.csv"
    lines = ["Date,Code,Name,Day Low,Day High,Day Price,Previous,Volume"]
    days = []
    cur = start
    while len(days) < n_days:
        if cur.weekday() < 5:
            days.append(cur)
        cur += timedelta(days=1)
    for d in days:
        lines.append(f"{d.isoformat()},EQTY,Equity Group,50.0,50.0,50.0,50.0,2000000")
    csv_path.write_text("\n".join(lines) + "\n")
    uni_dir = tmp_path / "universe"
    import_nse_universe(csv_path, uni_dir)
    return uni_dir, days


def _div_report(symbol, event_id, *, status, amount, record_date=None, payment_date=None, period="2024"):
    quote = f"{status} final dividend of KES {amount}"
    fields = {
        "status": {"value": status, "citations": [{"page": 1, "quote": quote}]},
        "amount": {"value": str(amount), "citations": [{"page": 1, "quote": quote}]},
        "currency": {"value": "KES", "citations": [{"page": 1, "quote": quote}]},
        "distribution_type": {"value": "final", "citations": [{"page": 1, "quote": quote}]},
        "period": {"value": period, "citations": [{"page": 1, "quote": quote}]},
    }
    if record_date:
        fields["record_date"] = {"value": record_date, "citations": [{"page": 1, "quote": quote}]}
    if payment_date:
        fields["payment_date"] = {"value": payment_date, "citations": [{"page": 1, "quote": quote}]}
    return {
        "symbol": symbol,
        "source": f"https://example.test/{symbol}-{event_id}.pdf",
        "pdf_sha256": f"sha-{event_id}",
        "events": [{"event_id": event_id, "fields": fields}],
    }


def test_adversarial_dividend_amount_revision_does_not_leak_backward(tmp_path):
    """Counterfactual proof: adding a Day-12 revision (1.00 -> 1.50) must leave Days 0..12 bit-identical."""
    uni_dir, days = _make_flat_universe(tmp_path, n_days=20)
    universe = load_universe(uni_dir)

    rec_day = days[5].isoformat()
    pay_day = days[9].isoformat()

    # Catalog A: only the Day-7 approval of KES 1.00 (visible Day 8, paid Day 9).
    cat_a = tmp_path / "cat_a"
    promote_filing(
        _div_report("EQTY", "rev1", status="approved", amount="1.00", record_date=rec_day, payment_date=pay_day),
        days[7].isoformat(), cat_a,
    )

    # Catalog B: identical through Day 12, then adds a Day-12 correction to KES 1.50 (visible Day 13).
    cat_b = tmp_path / "cat_b"
    promote_filing(
        _div_report("EQTY", "rev1", status="approved", amount="1.00", record_date=rec_day, payment_date=pay_day),
        days[7].isoformat(), cat_b,
    )
    promote_filing(
        _div_report("EQTY", "rev2", status="approved", amount="1.50", record_date=rec_day, payment_date=pay_day),
        days[12].isoformat(), cat_b,
    )

    cfg = FactorBacktestConfig(
        factor="liquidity_adv20", direction="top", top_n=1, rebalance="monthly",
        cash=Decimal("100000"), max_weight=Decimal("1"), fee_bps=Decimal("0"),
        slippage_bps=Decimal("0"), wht_pct=Decimal("0"), dividend_mode="strict",
    )
    rep_a = backtest_factor(universe, cfg, catalog_dir=cat_a)
    rep_b = backtest_factor(universe, cfg, catalog_dir=cat_b)

    # Every single session up to and including days[12] MUST be bit-identical (zero look-ahead!).
    for idx in range(13):
        assert rep_b["ledger"][idx]["cash"] == rep_a["ledger"][idx]["cash"]
        assert rep_b["ledger"][idx]["nav"] == rep_a["ledger"][idx]["nav"]
        assert rep_b["ledger"][idx]["receivable"] == rep_a["ledger"][idx]["receivable"]

    # On days[13] (next Nairobi day after Day-12 revision), Catalog B must post ONLY the +0.50 incremental delta.
    elig_units = rep_a["dividend_events"][0]["eligible_units"]
    assert elig_units > 0
    assert rep_b["ledger"][13]["cash"] - rep_a["ledger"][13]["cash"] == elig_units * Decimal("0.50")
    assert rep_b["total_dividends_net"] == elig_units * Decimal("1.50")


def test_adversarial_dividend_cancellation_does_not_erase_prior_receivable(tmp_path):
    """Counterfactual proof: a Day-10 cancellation must NOT erase Days 6..10 receivables retroactively."""
    uni_dir, days = _make_flat_universe(tmp_path, n_days=20)
    universe = load_universe(uni_dir)

    rec_day = days[4].isoformat()
    pay_day = days[15].isoformat()

    cat_a = tmp_path / "cat_a"
    promote_filing(
        _div_report("EQTY", "rev1", status="approved", amount="2.00", record_date=rec_day, payment_date=pay_day),
        days[5].isoformat(), cat_a,
    )

    cat_b = tmp_path / "cat_b"
    promote_filing(
        _div_report("EQTY", "rev1", status="approved", amount="2.00", record_date=rec_day, payment_date=pay_day),
        days[5].isoformat(), cat_b,
    )
    promote_filing(
        _div_report("EQTY", "rev2", status="cancelled", amount="2.00", record_date=rec_day, payment_date=pay_day),
        days[10].isoformat(), cat_b,
    )

    cfg = FactorBacktestConfig(
        factor="liquidity_adv20", direction="top", top_n=1, rebalance="monthly",
        cash=Decimal("100000"), max_weight=Decimal("1"), fee_bps=Decimal("0"),
        slippage_bps=Decimal("0"), wht_pct=Decimal("0"), dividend_mode="strict",
    )
    rep_a = backtest_factor(universe, cfg, catalog_dir=cat_a)
    rep_b = backtest_factor(universe, cfg, catalog_dir=cat_b)

    # Days 6..10 must show identical positive receivable in BOTH worlds (cancellation not yet disclosed).
    assert rep_a["ledger"][8]["receivable"] > 0
    for idx in range(11):
        assert rep_b["ledger"][idx]["receivable"] == rep_a["ledger"][idx]["receivable"]
        assert rep_b["ledger"][idx]["nav"] == rep_a["ledger"][idx]["nav"]

    # Strictly on days[11] (after Day-10 cancellation), Catalog B zeroes out receivable and never pays cash.
    assert rep_b["ledger"][11]["receivable"] == Decimal("0")
    assert rep_b["total_dividends_net"] == Decimal("0")
    assert rep_a["total_dividends_net"] > Decimal("0")


def test_strict_vs_scenario_entitlement_mode_and_record_date_lag(tmp_path):
    """Events missing ex_date/record_date skip in strict mode and post only in explicit scenario mode."""
    uni_dir, days = _make_flat_universe(tmp_path, n_days=15)
    universe = load_universe(uni_dir)

    cat_unverified = tmp_path / "cat_unverified"
    promote_filing(
        _div_report("EQTY", "nodates", status="approved", amount="3.00"),  # No record_date, no payment_date
        days[6].isoformat(), cat_unverified,
    )

    strict_rep = backtest_factor(
        universe,
        FactorBacktestConfig(
            factor="liquidity_adv20", top_n=1, rebalance="monthly",
            cash=Decimal("100000"), max_weight=Decimal("1"), dividend_mode="strict",
        ),
        catalog_dir=cat_unverified,
    )
    assert strict_rep["return_basis"] == "total_return_strict_net_of_costs_and_wht"
    assert strict_rep["total_dividends_net"] == Decimal("0")
    assert strict_rep["unverified_dividend_events_count"] == 1

    scen_rep = backtest_factor(
        universe,
        FactorBacktestConfig(
            factor="liquidity_adv20", top_n=1, rebalance="monthly",
            cash=Decimal("100000"), max_weight=Decimal("1"), dividend_mode="scenario",
        ),
        catalog_dir=cat_unverified,
    )
    assert scen_rep["return_basis"] == "total_return_scenario_entitlements"
    assert scen_rep["total_dividends_net"] > Decimal("0")

    # Record-date lag check: position enters on days[1] (close). If record_date == days[2] with ex_lag_sessions=1,
    # ex_date is days[1] -> shares bought AT close of days[1] are NOT held strictly prior to days[1] -> 0 dividend!
    cat_lag = tmp_path / "cat_lag"
    promote_filing(
        _div_report("EQTY", "lag", status="approved", amount="4.00",
                    record_date=days[2].isoformat(), payment_date=days[8].isoformat()),
        days[4].isoformat(), cat_lag,
    )
    lag_rep = backtest_factor(
        universe,
        FactorBacktestConfig(
            factor="liquidity_adv20", top_n=1, rebalance="monthly",
            cash=Decimal("100000"), max_weight=Decimal("1"), dividend_mode="strict", ex_lag_sessions=1,
        ),
        catalog_dir=cat_lag,
    )
    assert lag_rep["total_dividends_net"] == Decimal("0")


def test_eps_period_cadence_comparability_ttm_and_staleness(tmp_path):
    """Interim H1/Q3 EPS never mix raw into earnings_yield; verified TTM works; stale EPS expires."""
    # 1. Verify filing_statements detects cadence and EPS basis.
    h1_fin = extract_financials([
        "Half year results for the six months ended 30 June 2025\n"
        "Item                     2025    2024\n"
        "Basic earnings per share  4.50    3.00\n"
    ])
    assert h1_fin["eps"]["period_type"] == "interim_h1"
    assert h1_fin["eps"]["period_months"] == 6
    assert h1_fin["eps"]["eps_basis"] == "basic"

    # 2. Verify factors.py excludes standalone H1/Q3 EPS, computes verified TTM, and expires >450d EPS.
    uni_dir, days = _make_flat_universe(tmp_path, n_days=15, start=date(2025, 7, 1))
    universe = load_universe(uni_dir)

    # Standalone 6-month H1 EPS with NO prior annual FY -> must NOT appear in earnings_yield!
    cat_h1_only = tmp_path / "cat_h1"
    promote_financials({
        "symbol": "EQTY", "source": "https://example.test/h1.pdf", "pdf_sha256": "h1",
        "financials": {"eps": {
            "value": "4.5", "raw_value": "4.5", "currency": "KES", "unit": "KES/share", "scale": "1",
            "period": "2025-H1", "period_type": "interim_h1", "period_months": 6,
            "citations": [{"page": 1, "quote": "H1 EPS 4.50"}],
        }},
    }, "2025-07-01", cat_h1_only)
    panel_h1, _ = compute_factor_panel(universe, catalog_dir=cat_h1_only)
    assert "earnings_yield" not in panel_h1[days[-1].isoformat()]["EQTY"]

    # Annual FY2024 (EPS=10.0) + H1 2025 (EPS=6.0, prior H1 2024=4.0) -> verified TTM = 10 + 6 - 4 = 12.0!
    cat_ttm = tmp_path / "cat_ttm"
    promote_financials({
        "symbol": "EQTY", "source": "https://example.test/fy24.pdf", "pdf_sha256": "fy24",
        "financials": {"eps": {
            "value": "10.0", "raw_value": "10.0", "currency": "KES", "unit": "KES/share", "scale": "1",
            "period": "2024", "period_type": "annual", "period_months": 12,
            "citations": [{"page": 1, "quote": "FY24 EPS 10.00"}],
        }},
    }, "2025-03-15", cat_ttm)
    promote_financials({
        "symbol": "EQTY", "source": "https://example.test/h125.pdf", "pdf_sha256": "h125",
        "financials": {"eps": {
            "value": "6.0", "raw_value": "6.0", "prior_value": "4.0",
            "currency": "KES", "unit": "KES/share", "scale": "1",
            "period": "2025-H1", "period_type": "interim_h1", "period_months": 6,
            "citations": [{"page": 1, "quote": "H1 25 EPS 6.00 vs 4.00"}],
        }},
    }, days[5].isoformat(), cat_ttm)
    panel_ttm, _ = compute_factor_panel(universe, catalog_dir=cat_ttm)
    # Before H1 disclosure (days[5]): uses FY2024 = 10.0 / 50.0 = 0.20.
    assert panel_ttm[days[5].isoformat()]["EQTY"]["earnings_yield"] == pytest.approx(10.0 / 50.0)
    # After H1 disclosure (days[6]): uses verified TTM = 12.0 / 50.0 = 0.24.
    assert panel_ttm[days[6].isoformat()]["EQTY"]["earnings_yield"] == pytest.approx(12.0 / 50.0)

    # Stale annual EPS (>450 days old) must expire cleanly.
    cat_stale = tmp_path / "cat_stale"
    promote_financials({
        "symbol": "EQTY", "source": "https://example.test/fy22.pdf", "pdf_sha256": "fy22",
        "financials": {"eps": {
            "value": "8.0", "raw_value": "8.0", "currency": "KES", "unit": "KES/share", "scale": "1",
            "period": "2022", "period_type": "annual", "period_months": 12,
            "citations": [{"page": 1, "quote": "FY22 EPS 8.00"}],
        }},
    }, "2023-03-01", cat_stale)
    panel_stale, _ = compute_factor_panel(universe, catalog_dir=cat_stale)
    assert "earnings_yield" not in panel_stale[days[-1].isoformat()]["EQTY"]
