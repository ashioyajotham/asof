"""Pre-registered, hash-pinned holdout evaluation: confirmatory tests on sessions unseen at freeze time."""

import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from .factor_backtest import FactorBacktestConfig, backtest_factor
from .factors import load_universe
from .risk import benjamini_hochberg_fdr, resolve_tax_profile
from .study import _evaluate_ic_window, _ic_inputs

HYPOTHESIS_KINDS = ("rank_ic", "strategy")
STRATEGY_METRICS = ("sharpe_excess_rf", "active_return", "net_return")
DECIMAL_KEYS = ("cash", "fee_bps", "slippage_bps", "participation", "max_weight", "max_sector_weight", "wht_pct")
OUTCOMES = ("supported", "not_supported")


def load_spec(path):
    """Load and validate a pre-registration spec; returns (spec, sha256 of the exact file bytes)."""
    raw = Path(path).read_bytes()
    spec = json.loads(raw)
    for key in ("id", "frozen_at", "holdout", "hypotheses"):
        if key not in spec:
            raise ValueError(f"pre-registration spec missing required key: {key}")
    date.fromisoformat(spec["frozen_at"])
    date.fromisoformat(spec["holdout"]["start"])
    if int(spec["holdout"]["min_sessions"]) <= 0:
        raise ValueError("holdout.min_sessions must be positive")
    explored_to = spec.get("exploration_data_end")
    if explored_to:
        date.fromisoformat(explored_to)
        if spec["holdout"]["start"] <= explored_to:
            raise ValueError("holdout.start must fall strictly after exploration_data_end (no peeking)")
    seen = set()
    for hyp in spec["hypotheses"]:
        if hyp["id"] in seen:
            raise ValueError(f"duplicate hypothesis id: {hyp['id']}")
        seen.add(hyp["id"])
        if hyp["kind"] not in HYPOTHESIS_KINDS:
            raise ValueError(f"unknown hypothesis kind: {hyp['kind']}")
        if hyp.get("prediction") not in OUTCOMES:
            raise ValueError(f"hypothesis {hyp['id']} needs prediction in {OUTCOMES}")
        if hyp["kind"] == "strategy" and hyp["decision"]["metric"] not in STRATEGY_METRICS:
            raise ValueError(f"unsupported strategy metric: {hyp['decision']['metric']}")
    return spec, hashlib.sha256(raw).hexdigest()


def _strategy_config(hyp, start, end, risk_free_rate, rf_schedule, rf_wht_pct, *,
                     tax_profile=None, common_equity_only=False, record_date_convention=None, ex_lag_sessions=None):
    kwargs = dict(hyp["config"])
    for key in DECIMAL_KEYS:
        if kwargs.get(key) is not None:
            kwargs[key] = Decimal(str(kwargs[key]))
    kwargs.setdefault("common_equity_only", common_equity_only)
    if tax_profile is not None:
        kwargs.setdefault("tax_profile", tax_profile)
    if record_date_convention is not None:
        kwargs.setdefault("record_date_convention", record_date_convention)
    elif ex_lag_sessions is not None and "ex_lag_sessions" not in kwargs and "record_date_convention" not in kwargs:
        kwargs["ex_lag_sessions"] = ex_lag_sessions
    return FactorBacktestConfig(**kwargs, risk_free_rate=risk_free_rate, rf_schedule=rf_schedule,
                                rf_wht_pct=rf_wht_pct, start=start, end=end)


def evaluate_preregistration(spec_path, universe_dir, *, catalog_dir=None, risk_free_rate=0.0, rf_schedule=None):
    """Evaluate a frozen spec strictly on holdout sessions; refuses to score before min_sessions accrue."""
    spec, digest = load_spec(spec_path)
    if catalog_dir is None and spec.get("catalog") and Path(spec["catalog"]).exists():
        catalog_dir = spec["catalog"]
    # Mechanics and tax conventions are part of the frozen spec, never a run-time choice. Specs that predate
    # a field are evaluated under the exact conventions under which they were frozen.
    tax_profile = spec.get("tax_profile")
    if tax_profile:
        tax = resolve_tax_profile(tax_profile, rf_wht_pct=spec.get("risk_free_wht_pct"))
        rf_wht_pct = tax["rf_wht_pct"]
        div_wht_pct = float(tax["dividend_wht_pct"])
    else:
        rf_wht_pct = float(spec.get("risk_free_wht_pct", 0.0))
        div_wht_pct = 5.0
    common_equity_only = bool(spec.get("common_equity_only", False))
    rec_conv = spec.get("record_date_convention")
    legacy_ex_lag = None if rec_conv is not None else int(spec.get("ex_lag_sessions", 1))
    total_return_ic = bool(spec.get("total_return_ic", False))

    universe = load_universe(universe_dir)
    hold = spec["holdout"]
    start, end = hold["start"], hold.get("end")
    all_sessions = sorted({b.session for ds in universe.values() for b in ds.bars})
    hold_sessions = [s for s in all_sessions if s >= start and (not end or s <= end)]
    base = {
        "spec_id": spec["id"],
        "spec_sha256": digest,
        "frozen_at": spec["frozen_at"],
        "holdout_start": start,
        "holdout_end": end,
        "holdout_sessions": len(hold_sessions),
        "min_sessions_required": int(hold["min_sessions"]),
        "hypotheses_count": len(spec["hypotheses"]),
        "tax_profile": tax_profile,
        "risk_free_wht_pct": rf_wht_pct,
        "common_equity_only": common_equity_only,
        "record_date_convention": rec_conv or f"legacy_ex_lag_{legacy_ex_lag}",
        "total_return_ic": total_return_ic,
        "supersedes": spec.get("supersedes"),
    }
    if len(hold_sessions) < int(hold["min_sessions"]):
        return {
            **base,
            "status": "insufficient_holdout",
            "message": (f"holdout has {len(hold_sessions)} of {hold['min_sessions']} required sessions; "
                        "no hypothesis is scored until the threshold is reached"),
        }

    results, p_map, cache = [], {}, {}
    for hyp in spec["hypotheses"]:
        if hyp["kind"] == "rank_ic":
            min_adv = float(hyp.get("min_adv", 0.0))
            require_trade = bool(hyp.get("require_trade", False))
            blend = hyp.get("blend")
            key = (min_adv, require_trade, blend, common_equity_only)
            if key not in cache:
                cache[key] = _ic_inputs(
                    universe, catalog_dir, min_adv=min_adv, require_trade=require_trade,
                    blend=blend, common_equity_only=common_equity_only, wht_pct=div_wht_pct,
                )
            panel, cbs, closes, vols, r_ctx = cache[key]
            horizon = int(hyp["horizon"])
            window = [s for s in hold_sessions if s in panel]
            metrics = _evaluate_ic_window(
                panel, cbs, closes, window, [hyp["factor"]], (horizon,),
                bar_vols=vols, skip=int(hyp.get("skip", 0)), require_trade=require_trade,
                return_ctx=r_ctx if total_return_ic else None,
            )[hyp["factor"]][str(horizon)]
            p_map[hyp["id"]] = metrics["p_value"]
            results.append({"id": hyp["id"], "kind": "rank_ic", "statement": hyp["statement"],
                            "prediction": hyp["prediction"], "decision": hyp["decision"], "metrics": metrics})
        else:
            try:
                cfg = _strategy_config(
                    hyp, start, end, risk_free_rate, rf_schedule, rf_wht_pct,
                    tax_profile=tax_profile, common_equity_only=common_equity_only,
                    record_date_convention=rec_conv, ex_lag_sessions=legacy_ex_lag,
                )
                rep = backtest_factor(universe, cfg, catalog_dir=catalog_dir)
                attr = rep["benchmark_attribution"] or {}
                metrics = {
                    "sharpe_excess_rf": rep["sharpe_ratio"],
                    "active_return": attr.get("active_return"),
                    "net_return": float(rep["net_return"]),
                    "sessions": rep["sessions"],
                    "trades_count": rep["trades_count"],
                }
            except ValueError as exc:
                metrics = {"error": str(exc)}
            results.append({"id": hyp["id"], "kind": "strategy", "statement": hyp["statement"],
                            "prediction": hyp["prediction"], "decision": hyp["decision"], "metrics": metrics})

    q_map = benjamini_hochberg_fdr(p_map)
    for res in results:
        dec, m = res["decision"], res["metrics"]
        if res["kind"] == "rank_ic":
            res["metrics"]["fdr_q_value"] = q_map.get(res["id"])
            t, q, ic = m.get("hac_t_stat"), m.get("fdr_q_value"), m.get("mean_ic")
            sign_ok = ic is not None and ((ic < 0) if dec["expected_sign"] == "negative" else (ic > 0))
            supported = bool(sign_ok and t is not None and abs(t) >= float(dec["min_abs_t"])
                             and q is not None and q <= float(dec["max_q"]))
        else:
            val = m.get(dec["metric"])
            supported = val is not None and float(val) > float(dec["greater_than"])
        res["outcome"] = "supported" if supported else "not_supported"
        res["prediction_correct"] = res["outcome"] == res["prediction"]

    return {
        **base,
        "status": "evaluated",
        "supported_count": sum(1 for r in results if r["outcome"] == "supported"),
        "predictions_correct": sum(1 for r in results if r["prediction_correct"]),
        "results": results,
    }
