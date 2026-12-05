"""Adversarial tests for NSE books-closure boundaries, split accounting, benchmark invariance, tax profiles, and lockfile verification."""

import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal

import pytest

from asof.dividends import promote_filing
from asof.factor_backtest import FactorBacktestConfig, backtest_factor
from asof.factors import compute_factor_panel, load_universe
from asof.financials import promote_financials
from asof.nse_pricelist import import_nse_universe
from asof.prereg import evaluate_preregistration, load_spec
from asof.reproduce import build_universe_lock, reproduce_nse_study, verify_universe_against_lock
from asof.risk import resolve_tax_profile
from asof.study import _evaluate_ic_window, _ic_inputs


def _make_weekdays(start_day, count):
    out = []
    cur = start_day
    while len(out) < count:
        if cur.weekday() < 5:
            out.append(cur)
        cur += timedelta(days=1)
    return out


def _write_universe_csv(tmp_path, rows, name="uni"):
    csv_path = tmp_path / f"{name}.csv"
    header = "Date,Code,Name,Day Low,Day High,Day Price,Previous,Volume"
    csv_path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    uni_dir = tmp_path / name
    import_nse_universe(csv_path, uni_dir)
    return uni_dir


def test_nse_books_closure_prevents_cum_dividend_sniping_and_respects_xd_boundary(tmp_path):
    """Under NSE rules, record_date (Books Closure) is last cum-dividend session (cd); next session is xd."""
    days = _make_weekdays(date(2025, 3, 3), 35)
    # AAA drops from 100 cum-div on days[25] (Books Closure) to 90.50 ex-div on days[26] (10 KES gross, 9.50 net after 5% WHT).
    rows = []
    for idx, d in enumerate(days):
        p_aaa = 100.0 if idx <= 25 else 90.50
        prev_aaa = 100.0 if idx <= 26 else 90.50
        # BBB surges on days[24] so top-momentum switches from AAA to BBB on days[25] if rebalanced daily!
        p_bbb = 50.0 if idx < 24 else 75.0
        rows.append(f"{d.isoformat()},AAA,AAA Ltd,{p_aaa},{p_aaa},{p_aaa},{prev_aaa},10000000")
        rows.append(f"{d.isoformat()},BBB,BBB Ltd,{p_bbb},{p_bbb},{p_bbb},50.0,10000000")
        rows.append(f"{d.isoformat()},CCC,CCC Ltd,40.0,40.0,40.0,40.0,10000000")
    uni_dir = _write_universe_csv(tmp_path, rows)
    universe = load_universe(uni_dir)

    cat_dir = tmp_path / "cat"
    promote_filing({
        "symbol": "AAA", "source": "https://example.test/aaa.pdf", "pdf_sha256": "aaa1",
        "events": [{
            "event_id": "aaa-2024-final",
            "fields": {
                "status": {"value": "approved", "citations": [{"page": 1, "quote": "Books closure on record date KES 10.00"}]},
                "amount": {"value": "10.00", "citations": [{"page": 1, "quote": "Books closure on record date KES 10.00"}]},
                "currency": {"value": "KES", "citations": [{"page": 1, "quote": "Books closure on record date KES 10.00"}]},
                "record_date": {"value": days[25].isoformat(), "citations": [{"page": 1, "quote": "Books closure on record date KES 10.00"}]},
                "payment_date": {"value": days[30].isoformat(), "citations": [{"page": 1, "quote": "Books closure on record date KES 10.00"}]},
                "distribution_type": {"value": "final", "citations": [{"page": 1, "quote": "Books closure on record date KES 10.00"}]},
                "period": {"value": "2024", "citations": [{"page": 1, "quote": "Books closure on record date KES 10.00"}]},
            },
        }],
    }, days[20].isoformat(), cat_dir)

    # Strategy 1: daily top-1 momentum_20d sells AAA ON days[25] (at cum-dividend price 100.0) to buy BBB!
    # Under nse_books_closure, selling AAA on days[25] leaves 0 shares at close of days[25], so it MUST NOT collect the dividend!
    sells_on_cd = backtest_factor(
        universe,
        FactorBacktestConfig(
            factor="momentum_20d", direction="top", top_n=1, max_weight=Decimal("1"),
            rebalance="daily", fee_bps=Decimal("0"), slippage_bps=Decimal("0"),
            participation=Decimal("1"), record_date_convention="nse_books_closure",
        ),
        catalog_dir=cat_dir,
    )
    assert sells_on_cd["total_dividends_net"] == Decimal("0")

    # Under legacy ex_lag_sessions=1, elig_cutoff was days[24], so holding on days[23] and selling cum-div on days[25] double-dipped!
    legacy_double_dip = backtest_factor(
        universe,
        FactorBacktestConfig(
            factor="momentum_20d", direction="top", top_n=1, max_weight=Decimal("1"),
            rebalance="daily", fee_bps=Decimal("0"), slippage_bps=Decimal("0"),
            participation=Decimal("1"), ex_lag_sessions=1,
        ),
        catalog_dir=cat_dir,
    )
    assert legacy_double_dip["total_dividends_net"] > Decimal("0")

    # Strategy 2: monthly top-1 dividend_yield holds AAA through close of days[25] (cd) into days[26] (xd):
    # Price drops 100 -> 90.50 (-9.50) and net dividend +9.50 offsets the ex-dividend drop cleanly (0% artificial loss)!
    holds_across_cd = backtest_factor(
        universe,
        FactorBacktestConfig(
            factor="dividend_yield", direction="top", top_n=1, max_weight=Decimal("1"),
            rebalance="monthly", fee_bps=Decimal("0"), slippage_bps=Decimal("0"),
            participation=Decimal("1"), record_date_convention="nse_books_closure",
        ),
        catalog_dir=cat_dir,
    )
    assert holds_across_cd["total_dividends_net"] > Decimal("0")
    assert abs(float(holds_across_cd["net_return"])) < 1e-6


def test_post_approval_cancellation_and_post_payment_clawback_when_cash_is_zero(tmp_path):
    """Cancelled dividends pay zero; downward revision after payment reconciles NAV cleanly even at zero cash."""
    days = _make_weekdays(date(2025, 4, 1), 35)
    rows = []
    for d in days:
        rows.append(f"{d.isoformat()},AAA,AAA Ltd,100.0,100.0,100.0,100.0,50000000")
        rows.append(f"{d.isoformat()},BBB,BBB Ltd,50.0,50.0,50.0,50.0,50000000")
        rows.append(f"{d.isoformat()},CCC,CCC Ltd,25.0,25.0,25.0,25.0,50000000")
    uni_dir = _write_universe_csv(tmp_path, rows)
    universe = load_universe(uni_dir)

    # Case A: Approved on days[20], cancelled on days[27] before payment_date days[30].
    cat_cancel = tmp_path / "cat_cancel"
    promote_filing({
        "symbol": "AAA", "source": "https://example.test/a1.pdf", "pdf_sha256": "c1",
        "events": [{
            "event_id": "aaa-div",
            "fields": {
                "status": {"value": "approved", "citations": [{"page": 1, "quote": "approved KES 5.00"}]},
                "amount": {"value": "5.00", "citations": [{"page": 1, "quote": "approved KES 5.00"}]},
                "currency": {"value": "KES", "citations": [{"page": 1, "quote": "approved KES 5.00"}]},
                "record_date": {"value": days[24].isoformat(), "citations": [{"page": 1, "quote": "approved KES 5.00"}]},
                "payment_date": {"value": days[30].isoformat(), "citations": [{"page": 1, "quote": "approved KES 5.00"}]},
                "distribution_type": {"value": "interim", "citations": [{"page": 1, "quote": "approved KES 5.00"}]},
                "period": {"value": "2025", "citations": [{"page": 1, "quote": "approved KES 5.00"}]},
            },
        }],
    }, days[20].isoformat(), cat_cancel)
    promote_filing({
        "symbol": "AAA", "source": "https://example.test/a2.pdf", "pdf_sha256": "c2",
        "events": [{
            "event_id": "aaa-div",
            "fields": {
                "status": {"value": "cancelled", "citations": [{"page": 1, "quote": "dividend cancelled"}]},
                "currency": {"value": "KES", "citations": [{"page": 1, "quote": "dividend cancelled"}]},
                "distribution_type": {"value": "interim", "citations": [{"page": 1, "quote": "dividend cancelled"}]},
                "period": {"value": "2025", "citations": [{"page": 1, "quote": "dividend cancelled"}]},
            },
        }],
    }, days[26].isoformat(), cat_cancel)

    rep_cancel = backtest_factor(
        universe,
        FactorBacktestConfig(
            factor="dividend_yield", direction="top", top_n=1, max_weight=Decimal("1"),
            fee_bps=Decimal("0"), slippage_bps=Decimal("0"), participation=Decimal("1"),
        ),
        catalog_dir=cat_cancel,
    )
    assert rep_cancel["total_dividends_net"] == Decimal("0")
    assert rep_cancel["ledger"][-1]["receivable"] == Decimal("0")
    assert rep_cancel["final_nav"] == Decimal("1000000")

    # Case B: Paid KES 10.00 on days[25] while 100% invested (cash == 0 before payment), then amended down to KES 4.00 on days[29].
    cat_claw = tmp_path / "cat_claw"
    promote_filing({
        "symbol": "AAA", "source": "https://example.test/p1.pdf", "pdf_sha256": "p1",
        "events": [{
            "event_id": "aaa-claw",
            "fields": {
                "status": {"value": "paid", "citations": [{"page": 1, "quote": "paid KES 10.00"}]},
                "amount": {"value": "10.00", "citations": [{"page": 1, "quote": "paid KES 10.00"}]},
                "currency": {"value": "KES", "citations": [{"page": 1, "quote": "paid KES 10.00"}]},
                "record_date": {"value": days[22].isoformat(), "citations": [{"page": 1, "quote": "paid KES 10.00"}]},
                "payment_date": {"value": days[25].isoformat(), "citations": [{"page": 1, "quote": "paid KES 10.00"}]},
                "distribution_type": {"value": "final", "citations": [{"page": 1, "quote": "paid KES 10.00"}]},
                "period": {"value": "2024", "citations": [{"page": 1, "quote": "paid KES 10.00"}]},
            },
        }],
    }, days[19].isoformat(), cat_claw)
    promote_filing({
        "symbol": "AAA", "source": "https://example.test/p2.pdf", "pdf_sha256": "p2",
        "events": [{
            "event_id": "aaa-claw",
            "fields": {
                "status": {"value": "paid", "citations": [{"page": 1, "quote": "corrected dividend KES 4.00"}]},
                "amount": {"value": "4.00", "citations": [{"page": 1, "quote": "corrected dividend KES 4.00"}]},
                "currency": {"value": "KES", "citations": [{"page": 1, "quote": "corrected dividend KES 4.00"}]},
                "record_date": {"value": days[22].isoformat(), "citations": [{"page": 1, "quote": "corrected dividend KES 4.00"}]},
                "payment_date": {"value": days[25].isoformat(), "citations": [{"page": 1, "quote": "corrected dividend KES 4.00"}]},
                "distribution_type": {"value": "final", "citations": [{"page": 1, "quote": "corrected dividend KES 4.00"}]},
                "period": {"value": "2024", "citations": [{"page": 1, "quote": "corrected dividend KES 4.00"}]},
            },
        }],
    }, days[28].isoformat(), cat_claw)

    rep_claw = backtest_factor(
        universe,
        FactorBacktestConfig(
            factor="dividend_yield", direction="top", top_n=1, max_weight=Decimal("1"),
            fee_bps=Decimal("0"), slippage_bps=Decimal("0"), participation=Decimal("1"),
        ),
        catalog_dir=cat_claw,
    )
    # 10,000 shares * KES 10 * 0.95 = 95,000 reinvested into 950 shares at May rebalance (cash == 0),
    # then downward revision to KES 4.00 claws back 57,000 cleanly: final_nav = 1,095,000 - 57,000 = 1,038,000!
    assert rep_claw["total_dividends_net"] == Decimal("38000.00")
    claw_holdings = {h["symbol"]: h for h in rep_claw["final_holdings"]}
    assert claw_holdings["AAA"]["units"] == Decimal("10950")
    assert rep_claw["final_nav"] == Decimal("1038000")


def test_catalog_bonus_split_conserves_nav_normalizes_momentum_eps_and_rank_ic(tmp_path):
    """A 2:1 bonus split (price 40 -> 20) causes zero fake crash in NAV, momentum_20d, earnings_yield, or Rank-IC."""
    days = _make_weekdays(date(2025, 1, 2), 40)
    ex_day = days[25].isoformat()
    rows = []
    for idx, d in enumerate(days):
        p_knre = 40.0 if idx < 25 else 20.0
        prev_knre = 40.0 if idx <= 25 else 20.0
        rows.append(f"{d.isoformat()},KNRE,Kenya Re,{p_knre},{p_knre},{p_knre},{prev_knre},20000000")
        rows.append(f"{d.isoformat()},EQTY,Equity,{50.0 + idx * 0.1:.2f},{50.0 + idx * 0.1:.2f},{50.0 + idx * 0.1:.2f},50.0,20000000")
        rows.append(f"{d.isoformat()},KCB,KCB,{30.0 - idx * 0.05:.2f},{30.0 - idx * 0.05:.2f},{30.0 - idx * 0.05:.2f},30.0,20000000")
    uni_dir = _write_universe_csv(tmp_path, rows)
    universe = load_universe(uni_dir)

    cat_dir = tmp_path / "cat_split"
    cat_dir.mkdir()
    (cat_dir / "splits.json").write_text(json.dumps([{
        "id": "KNRE-2for1",
        "symbol": "KNRE",
        "status": "approved",
        "notice_date": days[15].isoformat(),
        "record_date": days[24].isoformat(),
        "ex_date": ex_day,
        "numerator": 2,
        "denominator": 1,
    }]), encoding="utf-8")

    # Pre-split EPS of KES 10.00 disclosed on days[10]: post-split per-share EPS is 5.00, so earnings_yield at price 20.0 stays 0.25!
    promote_financials({
        "symbol": "KNRE", "source": "https://example.test/knre-fy.pdf", "pdf_sha256": "k1",
        "financials": {
            "eps": {
                "value": "10.00", "period": "FY2024", "period_end": "2024-12-31",
                "currency": "KES", "citations": [{"page": 1, "quote": "Basic EPS KES 10.00"}],
            },
        },
    }, days[10].isoformat(), cat_dir)

    panel, _ = compute_factor_panel(universe, catalog_dir=cat_dir)
    # Without split normalization, momentum_20d on ex_day would be -50% and earnings_yield would double to 0.50!
    assert abs(panel[ex_day]["KNRE"]["momentum_20d"]) < 1e-9
    assert abs(panel[ex_day]["KNRE"]["earnings_yield"] - 0.25) < 1e-9

    # Forward return in _evaluate_ic_window across ex_day must treat 40 -> 20 * 2 = 0% return (#2 middle), not -50% (#1 loser)!
    ic_in = _ic_inputs(universe, cat_dir, min_adv=0.0)
    ic_with_split = _evaluate_ic_window(*ic_in[:3], [days[23].isoformat()], ["momentum_20d"], (5,), return_ctx=ic_in[4])
    ic_no_split = _evaluate_ic_window(*ic_in[:3], [days[23].isoformat()], ["momentum_20d"], (5,), return_ctx=None)
    assert ic_with_split["momentum_20d"]["5"]["mean_ic"] == 1.0
    assert ic_no_split["momentum_20d"]["5"]["mean_ic"] == 0.5

    # Portfolio holding KNRE across the 2:1 split doubles units and preserves exact NAV!
    bt = backtest_factor(
        universe,
        FactorBacktestConfig(
            factor="earnings_yield", direction="top", top_n=1, max_weight=Decimal("1"),
            fee_bps=Decimal("0"), slippage_bps=Decimal("0"), participation=Decimal("1"),
        ),
        catalog_dir=cat_dir,
    )
    bt_holdings = {h["symbol"]: h for h in bt["final_holdings"]}
    assert bt_holdings["KNRE"]["units"] == Decimal("50000")  # 25,000 shares @ 40 -> 50,000 shares @ 20
    assert bt["final_nav"] == Decimal("1000000")


def test_benchmark_invariance_across_rebalance_costs_and_factor_sparsity(tmp_path):
    """Equal-weight common-equity benchmark must not drift with strategy rebalance schedule, fees, or late factor start."""
    days = _make_weekdays(date(2025, 1, 2), 65)
    rows = []
    for idx, d in enumerate(days):
        # Early bear drop over days[0..35] followed by rally: sparse factors that start at days[40] previously dodged the bear market in benchmark!
        mult = (1.0 - 0.01 * idx) if idx <= 35 else (0.65 + 0.015 * (idx - 35))
        for sym, base_p in (("SCOM", 20.0), ("EQTY", 40.0), ("KCB", 30.0), ("EABL", 100.0)):
            p = round(base_p * mult, 2)
            rows.append(f"{d.isoformat()},{sym},{sym},{p},{p},{p},{p},10000000")
    uni_dir = _write_universe_csv(tmp_path, rows)
    universe = load_universe(uni_dir)

    cat_dir = tmp_path / "cat_sparse"
    promote_filing({
        "symbol": "SCOM", "source": "https://example.test/scom.pdf", "pdf_sha256": "s1",
        "events": [{
            "event_id": "scom-div",
            "fields": {
                "status": {"value": "approved", "citations": [{"page": 1, "quote": "approved KES 1.00"}]},
                "amount": {"value": "1.00", "citations": [{"page": 1, "quote": "approved KES 1.00"}]},
                "currency": {"value": "KES", "citations": [{"page": 1, "quote": "approved KES 1.00"}]},
                "record_date": {"value": days[45].isoformat(), "citations": [{"page": 1, "quote": "approved KES 1.00"}]},
                "payment_date": {"value": days[50].isoformat(), "citations": [{"page": 1, "quote": "approved KES 1.00"}]},
                "distribution_type": {"value": "final", "citations": [{"page": 1, "quote": "approved KES 1.00"}]},
                "period": {"value": "2024", "citations": [{"page": 1, "quote": "approved KES 1.00"}]},
            },
        }],
    }, days[38].isoformat(), cat_dir)

    bt_monthly_lowcost = backtest_factor(
        universe, FactorBacktestConfig(factor="momentum_20d", rebalance="monthly", fee_bps=Decimal("10")), catalog_dir=cat_dir,
    )
    bt_quarterly_highcost = backtest_factor(
        universe, FactorBacktestConfig(factor="momentum_20d", rebalance="quarterly", fee_bps=Decimal("180")), catalog_dir=cat_dir,
    )
    bt_sparse_div = backtest_factor(
        universe, FactorBacktestConfig(factor="dividend_yield", rebalance="monthly", fee_bps=Decimal("180")), catalog_dir=cat_dir,
    )

    b1 = bt_monthly_lowcost["benchmark_attribution"]["benchmark_return"]
    b2 = bt_quarterly_highcost["benchmark_attribution"]["benchmark_return"]
    b3 = bt_sparse_div["benchmark_attribution"]["benchmark_return"]
    assert abs(b1 - b2) < 1e-12
    assert abs(b1 - b3) < 1e-12
    # Sparse dividend_yield has only SCOM in its scored subset starting after days[38], so subset benchmark differs from full EW index!
    sub_b = bt_sparse_div["eligible_subset_attribution"]["benchmark_return"]
    assert sub_b != b3


def test_common_equity_filter_tax_profiles_lockfile_and_prereg_immutability(tmp_path):
    """Non-common listings excluded by default; Cap. 470 tax profiles ordered properly; lockfile catches 1-tick tampering; v1/v2 untouched."""
    days = _make_weekdays(date(2025, 2, 3), 30)
    rows = []
    for idx, d in enumerate(days):
        p = 20.0 + idx * 0.2
        for sym in ("SCOM", "EQTY", "KCB", "GLD", "KPLC-P4", "HFCK-R"):
            rows.append(f"{d.isoformat()},{sym},{sym},{p:.2f},{p:.2f},{p:.2f},20.0,5000000")
    uni_dir = _write_universe_csv(tmp_path, rows)
    universe = load_universe(uni_dir)

    panel_common, _ = compute_factor_panel(universe, common_equity_only=True)
    panel_all, _ = compute_factor_panel(universe, common_equity_only=False)
    last_s = days[-1].isoformat()
    assert set(panel_common[last_s].keys()) == {"SCOM", "EQTY", "KCB"}
    assert {"GLD", "KPLC-P4", "HFCK-R"}.issubset(panel_all[last_s].keys())

    # Kenyan statutory tax profiles under Cap. 470: 30% corporate CIT lowers T-Bill hurdle below 15% individual WHT < 0% gross.
    assert resolve_tax_profile("resident_individual")["rf_wht_pct"] == 15.0
    assert resolve_tax_profile("resident_corporate")["rf_wht_pct"] == 30.0
    assert resolve_tax_profile("tax_exempt_fund")["dividend_wht_pct"] == Decimal("0")
    assert resolve_tax_profile("non_resident")["dividend_wht_pct"] == Decimal("15")

    common_kw = dict(factor="momentum_20d", top_n=2, max_weight=Decimal("0.5"), include_dividends=False, risk_free_rate=0.15)
    bt_gross = backtest_factor(universe, FactorBacktestConfig(**common_kw, tax_profile="gross"))
    bt_indiv = backtest_factor(universe, FactorBacktestConfig(**common_kw, tax_profile="resident_individual"))
    bt_corp = backtest_factor(universe, FactorBacktestConfig(**common_kw, tax_profile="resident_corporate"))
    assert bt_corp["sharpe_ratio"] > bt_indiv["sharpe_ratio"] > bt_gross["sharpe_ratio"]

    # Lockfile generation & single-tick tamper detection + post-cutoff clipping.
    lock_path = tmp_path / "test.lock.json"
    lock_obj = build_universe_lock(uni_dir, catalog_dir=None)
    lock_path.write_text(json.dumps(lock_obj, indent=2), encoding="utf-8")
    ver_clean = verify_universe_against_lock(uni_dir, lock_path)
    assert ver_clean["canonical_bars_match"] is True
    assert ver_clean["drifted_tickers"] == []

    # Tamper with a single close tick on SCOM and verify exact detection.
    scom_prices = uni_dir / "SCOM" / "prices.csv"
    orig_bytes = scom_prices.read_bytes()
    scom_prices.write_text(orig_bytes.decode("utf-8").replace("20.2", "99.9", 1), encoding="utf-8")
    ver_tampered = verify_universe_against_lock(uni_dir, lock_path)
    assert ver_tampered["canonical_bars_match"] is False
    assert [d["symbol"] for d in ver_tampered["drifted_tickers"]] == ["SCOM"]
    scom_prices.write_bytes(orig_bytes)

    # Verify v1, v2, and v3 pre-registration specs in docs/preregistration/.
    _, sha_v1 = load_spec("docs/preregistration/asof-nse-holdout-2027.json")
    _, sha_v2 = load_spec("docs/preregistration/asof-nse-holdout-2027-v2.json")
    spec_v3, sha_v3 = load_spec("docs/preregistration/asof-nse-holdout-2027-v3.json")
    assert sha_v1 == "1887d15a0222f58cb830738d9ec6d6377c8f18e3d1f71b1630623dfb19381b65"
    assert sha_v2 == "9f32f8074f3d608eb8fe47def0a38a785ee5ac4b538426f5ad7c5caefa5abdc1"
    assert spec_v3["supersedes"]["sha256"] == sha_v2
    assert len(sha_v3) == 64
