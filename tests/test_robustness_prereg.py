"""Tests for stale-price/skip-day robustness, turnover buffers, and hash-pinned pre-registered holdouts."""

import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal
from math import sin

from asof.cli import get_parser, run as run_cli
from asof.factor_backtest import FactorBacktestConfig, _bucket, backtest_factor
from asof.factors import load_universe
from asof.nse_pricelist import import_nse_universe
from asof.prereg import evaluate_preregistration, load_spec
from asof.study import _evaluate_ic_window, _ic_inputs


def _noisy_universe(tmp_path, n_days=130, start=date(2026, 6, 1), stale_symbol=None):
    csv_path = tmp_path / "noisy.csv"
    lines = ["Date,Code,Name,Day Low,Day High,Day Price,Previous,Volume"]
    specs = [("SCOM", 20.0), ("EQTY", 45.0), ("KCB", 35.0), ("EABL", 160.0), ("COOP", 15.0), ("ABSA", 14.0)]
    days = []
    cur = start
    while len(days) < n_days:
        if cur.weekday() < 5:
            days.append(cur)
        cur += timedelta(days=1)
    for s_idx, (code, p0) in enumerate(specs):
        prev = p0
        for idx, d in enumerate(days):
            price = round(p0 * (1.0 + 0.06 * sin(idx * 0.5 + s_idx * 1.3)), 2)
            vol = 0 if (code == stale_symbol and idx % 3 == 0) else 1_000_000
            lines.append(f"{d.isoformat()},{code},{code},{price},{price},{price},{prev},{vol}")
            prev = price
    csv_path.write_text("\n".join(lines) + "\n")
    uni_dir = tmp_path / "universe"
    import_nse_universe(csv_path, uni_dir)
    return uni_dir, days


def test_stale_price_filter_and_skip_day_change_the_evaluated_cross_section(tmp_path):
    uni_dir, _ = _noisy_universe(tmp_path, stale_symbol="EABL")
    universe = load_universe(uni_dir)

    base = _ic_inputs(universe, None, min_adv=0.0)
    traded = _ic_inputs(universe, None, min_adv=0.0, require_trade=True)
    sessions = sorted(base[0])

    m_base = _evaluate_ic_window(*base[:3], sessions, ["momentum_20d"], (5,))["momentum_20d"]["5"]
    m_traded = _evaluate_ic_window(*traded[:3], sorted(traded[0]), ["momentum_20d"], (5,),
                                   bar_vols=traded[3], require_trade=True)["momentum_20d"]["5"]
    m_skip = _evaluate_ic_window(*traded[:3], sorted(traded[0]), ["momentum_20d"], (5,),
                                 bar_vols=traded[3], skip=1, require_trade=True)["momentum_20d"]["5"]

    # Zero-volume EABL observations are dropped from the cross-section when trades are required.
    assert m_traded["avg_universe_size"] < m_base["avg_universe_size"]
    # Skipping a day measures a different (later) return window, so the IC changes.
    assert m_skip["mean_ic"] != m_traded["mean_ic"]
    assert m_skip["hac_lags"] == 4


def test_quarterly_rebalance_and_rank_buffer_reduce_turnover(tmp_path):
    uni_dir, _ = _noisy_universe(tmp_path)
    universe = load_universe(uni_dir)
    assert _bucket("2026-02-14", "quarterly") == "2026-Q1"
    assert _bucket("2026-11-02", "quarterly") == "2026-Q4"

    common = dict(factor="momentum_20d", direction="bottom", top_n=2, max_weight=Decimal("0.5"),
                  fee_bps=Decimal("0"), slippage_bps=Decimal("0"), include_dividends=False)
    monthly = backtest_factor(universe, FactorBacktestConfig(**common, rebalance="monthly"))
    quarterly = backtest_factor(universe, FactorBacktestConfig(**common, rebalance="quarterly"))
    buffered = backtest_factor(universe, FactorBacktestConfig(**common, rebalance="monthly", rank_buffer=3))

    assert quarterly["rebalance_count"] < monthly["rebalance_count"]
    assert buffered["trades_count"] <= monthly["trades_count"]
    assert buffered["rank_buffer"] == 3


def _write_spec(path, *, start, min_sessions):
    spec = {
        "id": "test-holdout",
        "frozen_at": "2026-06-01",
        "holdout": {"start": start, "min_sessions": min_sessions},
        "hypotheses": [
            {"id": "H1", "kind": "rank_ic", "statement": "20d losers beat winners over 5d",
             "factor": "momentum_20d", "horizon": 5, "skip": 1, "require_trade": True, "min_adv": 0,
             "prediction": "supported",
             "decision": {"expected_sign": "negative", "min_abs_t": 2.0, "max_q": 0.05}},
            {"id": "S1", "kind": "strategy", "statement": "Monthly reversal beats cash after costs",
             "config": {"factor": "momentum_20d", "direction": "bottom", "top_n": 2, "max_weight": "0.5",
                        "fee_bps": "180", "slippage_bps": "15", "include_dividends": False},
             "prediction": "not_supported",
             "decision": {"metric": "sharpe_excess_rf", "greater_than": 0}},
        ],
    }
    path.write_text(json.dumps(spec, indent=2) + "\n")
    return path


def test_preregistration_refuses_to_score_early_and_pins_spec_hash(tmp_path):
    uni_dir, days = _noisy_universe(tmp_path)
    spec_path = _write_spec(tmp_path / "spec.json", start=days[100].isoformat(), min_sessions=250)

    _, digest = load_spec(spec_path)
    assert digest == hashlib.sha256(spec_path.read_bytes()).hexdigest()

    early = run_cli(get_parser().parse_args(["prereg", "--spec", str(spec_path), "--universe", str(uni_dir)]))
    assert early["status"] == "insufficient_holdout"
    assert early["holdout_sessions"] == 30
    assert early["spec_sha256"] == digest
    assert "results" not in early


def test_preregistration_scores_only_holdout_sessions_once_threshold_met(tmp_path):
    uni_dir, days = _noisy_universe(tmp_path)
    spec_path = _write_spec(tmp_path / "spec.json", start=days[60].isoformat(), min_sessions=40)

    rep = evaluate_preregistration(spec_path, uni_dir, risk_free_rate=0.08)
    assert rep["status"] == "evaluated"
    assert rep["holdout_sessions"] == 70
    by_id = {r["id"]: r for r in rep["results"]}
    assert by_id["H1"]["metrics"]["evaluated_sessions"] <= 70
    assert by_id["H1"]["metrics"]["fdr_q_value"] is not None
    assert by_id["S1"]["metrics"]["sessions"] == 70
    for res in rep["results"]:
        assert res["outcome"] in {"supported", "not_supported"}
        assert isinstance(res["prediction_correct"], bool)


def test_after_tax_risk_free_hurdle_is_lower_and_frozen_in_spec(tmp_path):
    from asof.risk import period_rf_series

    gross = period_rf_series(["2024-06-03"], risk_free_rate=0.16, periods_per_year=252)[0]
    net = period_rf_series(["2024-06-03"], risk_free_rate=0.16, periods_per_year=252, rf_tax_pct=15)[0]
    assert net < gross
    assert abs(((1 + net) ** 252 - 1) - 0.16 * 0.85) < 1e-9

    uni_dir, days = _noisy_universe(tmp_path)
    universe = load_universe(uni_dir)
    common = dict(factor="momentum_20d", direction="bottom", top_n=2, max_weight=Decimal("0.5"),
                  include_dividends=False, risk_free_rate=0.16)
    rep_net = backtest_factor(universe, FactorBacktestConfig(**common))  # default rf_wht_pct=15
    rep_gross = backtest_factor(universe, FactorBacktestConfig(**common, rf_wht_pct=0))
    assert rep_net["risk_conventions"]["rf_basis"] == "after_withholding_tax"
    assert rep_net["sharpe_ratio"] > rep_gross["sharpe_ratio"]

    # A spec's tax basis governs evaluation; a spec without the field is evaluated as frozen (gross).
    spec_path = _write_spec(tmp_path / "spec.json", start=days[60].isoformat(), min_sessions=40)
    spec = json.loads(spec_path.read_text())
    spec["id"] = "test-holdout-v2"
    spec["risk_free_wht_pct"] = 15
    spec_v2 = tmp_path / "spec_v2.json"
    spec_v2.write_text(json.dumps(spec, indent=2) + "\n")
    rep_v1 = evaluate_preregistration(spec_path, uni_dir, risk_free_rate=0.16)
    rep_v2 = evaluate_preregistration(spec_v2, uni_dir, risk_free_rate=0.16)
    assert rep_v1["risk_free_wht_pct"] == 0.0 and rep_v2["risk_free_wht_pct"] == 15.0
    s1_v1 = {r["id"]: r for r in rep_v1["results"]}["S1"]["metrics"]["sharpe_excess_rf"]
    s1_v2 = {r["id"]: r for r in rep_v2["results"]}["S1"]["metrics"]["sharpe_excess_rf"]
    assert s1_v2 > s1_v1
