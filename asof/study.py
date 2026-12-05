"""Reproducible empirical NSE factor study runner (Newey-West HAC, BH-FDR, IS/OOS, cost & liquidity sweeps)."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from math import isfinite, sqrt

from .audit import audit_universe
from .factor_backtest import (
    FactorBacktestConfig,
    _load_catalog_dividend_revisions,
    _nse_ex_date_after_books_closure,
    backtest_factor,
)
from .factors import (
    FACTOR_NAMES,
    _split_multiplier_between,
    compute_composite_scores,
    compute_factor_panel,
    load_catalog_splits,
    load_universe,
    parse_factor_blend,
    spearman_rank_ic,
)
from .risk import (
    benjamini_hochberg_fdr,
    newey_west_tstat,
    period_rf_series,
    resolve_tax_profile,
    sharpe_ratio,
    sortino_ratio,
)


def _fval(field):
    return field.get("value") if isinstance(field, dict) else field


def _build_ic_dividend_revisions(universe, catalog_dir, all_sessions):
    """Build per-symbol chronological dividend disclosure timelines for point-in-time total-return Rank-IC."""
    by_sym = defaultdict(list)
    for sym, ds in universe.items():
        s_up = sym.upper()
        for idx, doc in enumerate(ds.documents):
            if "dividend" not in doc:
                continue
            ev = doc["dividend"]
            avail_day = doc["available_at"].date().isoformat()
            ex_d = _fval(ev.get("ex_date"))
            rec_d = _fval(ev.get("record_date"))
            ex_sess = ex_d or (_nse_ex_date_after_books_closure(all_sessions, rec_d) if rec_d else None)
            by_sym[s_up].append((
                avail_day, f"doc:{idx}", str(_fval(ev.get("id")) or idx),
                _fval(ev.get("status")), ex_sess, float(_fval(ev.get("amount")) or 0.0),
            ))
    for avail_day, notice_day, doc_id, event_id, sym, fields in _load_catalog_dividend_revisions(catalog_dir):
        ex_d = _fval(fields.get("ex_date"))
        rec_d = _fval(fields.get("record_date"))
        ex_sess = ex_d or (_nse_ex_date_after_books_closure(all_sessions, rec_d) if rec_d else None)
        by_sym[sym].append((
            avail_day, f"{notice_day}:{doc_id}", str(event_id or doc_id),
            _fval(fields.get("status")), ex_sess, float(_fval(fields.get("amount")) or 0.0),
        ))
    for sym in by_sym:
        by_sym[sym].sort(key=lambda r: (r[0], r[1]))
    return dict(by_sym)


def _accrued_net_dividends_between(revs, splits, entry_sess, exit_sess, exit_time, wht_rate):
    """Point-in-time net cash dividends per entry share whose ex-session falls in (entry_sess, exit_sess]."""
    if not revs or entry_sess >= exit_sess:
        return 0.0
    state = {}
    for avail_day, _, event_id, status, ex_sess, gross in revs:
        if avail_day > exit_sess:
            break
        state[event_id] = (status, ex_sess, gross)
    total = 0.0
    for status, ex_sess, gross in state.values():
        if status not in ("approved", "paid") or not ex_sess or gross <= 0.0:
            continue
        if entry_sess < ex_sess <= exit_sess:
            prev_day = (date.fromisoformat(ex_sess) - timedelta(days=1)).isoformat()
            mult = _split_multiplier_between(splits, entry_sess, prev_day, exit_time)
            total += gross * (1.0 - wht_rate) * mult
    return total


def _ic_inputs(universe, catalog_dir, *, min_adv, require_trade=False, blend=None,
               common_equity_only=True, wht_pct=5.0):
    """Build factor panel, close/volume series, and total-return context for Rank-IC evaluation."""
    panel, closes_by_sym = compute_factor_panel(
        universe, catalog_dir=catalog_dir, min_adv=min_adv,
        require_trade=require_trade, common_equity_only=common_equity_only,
    )
    bar_closes = {sym: [float(b.close) for b in ds.bars] for sym, ds in universe.items()}
    bar_vols = {sym: [float(b.volume) for b in ds.bars] for sym, ds in universe.items()}
    bar_sessions = {sym: [b.session for b in ds.bars] for sym, ds in universe.items()}
    bar_times = {sym: [b.close_time for b in ds.bars] for sym, ds in universe.items()}
    all_sessions = sorted({s for seq in bar_sessions.values() for s in seq})
    return_ctx = {
        "bar_sessions": bar_sessions,
        "bar_times": bar_times,
        "splits_by_sym": load_catalog_splits(catalog_dir, universe=universe),
        "divs_by_sym": _build_ic_dividend_revisions(universe, catalog_dir, all_sessions),
        "wht_rate": float(wht_pct) / 100.0,
    }
    parsed = parse_factor_blend(blend)
    if parsed:
        for sess in panel:
            for sym, val in compute_composite_scores(panel[sess], parsed).items():
                panel[sess][sym]["composite"] = val
    return panel, closes_by_sym, bar_closes, bar_vols, return_ctx


def _evaluate_ic_window(panel, closes_by_sym, bar_closes, sessions, factor_names, horizons,
                        *, bar_vols=None, skip=0, require_trade=False, return_ctx=None,
                        include_dividends=True):
    """Evaluate daily cross-sectional Rank-IC with overlap-adjusted Newey-West HAC t-stats and BH-FDR q-values.

    skip: sessions between signal close and entry close (skip=1 removes same-day bid-ask bounce).
    require_trade: drop pairs where the signal, entry, or exit session had zero volume (stale prices).
    return_ctx: optional dict supplying split and point-in-time dividend timelines for total-return Rank-IC.
    """
    results = {}
    p_map = {}
    b_sess = return_ctx["bar_sessions"] if return_ctx else None
    b_times = return_ctx["bar_times"] if return_ctx else None
    splits_map = return_ctx["splits_by_sym"] if return_ctx else {}
    divs_map = return_ctx["divs_by_sym"] if return_ctx else {}
    wht_rate = return_ctx.get("wht_rate", 0.05) if return_ctx else 0.05

    for factor in factor_names:
        results[factor] = {}
        for h in horizons:
            ics, price_ics, spreads, sizes = [], [], [], []
            for session in sessions:
                cross = panel.get(session, {})
                pairs = []
                price_pairs = []
                for sym, fdict in cross.items():
                    fval = fdict.get(factor)
                    if fval is None or not isfinite(fval):
                        continue
                    idx, _ = closes_by_sym[sym][session]
                    series = bar_closes[sym]
                    entry = idx + skip
                    exit_ = entry + h
                    if exit_ >= len(series):
                        continue
                    if require_trade and bar_vols is not None:
                        vols = bar_vols[sym]
                        if vols[idx] <= 0 or vols[entry] <= 0 or vols[exit_] <= 0:
                            continue
                    c_entry = series[entry]
                    if c_entry <= 0:
                        continue
                    c_exit = series[exit_]
                    div_cash = 0.0
                    if b_sess is not None:
                        e_sess = b_sess[sym][entry]
                        x_sess = b_sess[sym][exit_]
                        x_time = b_times[sym][exit_]
                        sp_list = splits_map.get(sym)
                        mult = _split_multiplier_between(sp_list, e_sess, x_sess, x_time)
                        c_exit = c_exit * mult
                        if include_dividends and sym in divs_map:
                            div_cash = _accrued_net_dividends_between(
                                divs_map[sym], sp_list, e_sess, x_sess, x_time, wht_rate,
                            )
                    price_ret = (c_exit / c_entry) - 1.0
                    fwd_ret = ((c_exit + div_cash) / c_entry) - 1.0
                    if isfinite(fwd_ret):
                        pairs.append((fval, fwd_ret))
                        price_pairs.append((fval, price_ret))
                if len(pairs) < 3:
                    continue
                ic = spearman_rank_ic([p[0] for p in pairs], [p[1] for p in pairs])
                if ic is None:
                    continue
                ics.append(ic)
                p_ic = spearman_rank_ic([p[0] for p in price_pairs], [p[1] for p in price_pairs])
                if p_ic is not None:
                    price_ics.append(p_ic)
                sizes.append(len(pairs))
                ordered = sorted(pairs, key=lambda p: p[0])
                k = max(1, len(ordered) // 3)
                spreads.append((sum(p[1] for p in ordered[-k:]) / k) - (sum(p[1] for p in ordered[:k]) / k))

            key = f"{factor}:{h}"
            if not ics:
                results[factor][str(h)] = {
                    "evaluated_sessions": 0, "avg_universe_size": 0.0,
                    "mean_ic": None, "mean_ic_price_only": None, "ic_std": None, "ic_ir": None, "hit_rate": None,
                    "mean_spread": None, "hac_lags": max(0, h - 1),
                    "hac_se": None, "hac_t_stat": None, "p_value": None, "fdr_q_value": None,
                }
                p_map[key] = None
            else:
                n = len(ics)
                mean_ic = sum(ics) / n
                mean_price_ic = (sum(price_ics) / len(price_ics)) if price_ics else mean_ic
                var_ic = sum((v - mean_ic) ** 2 for v in ics) / (n - 1) if n > 1 else 0.0
                std_ic = sqrt(var_ic) if var_ic > 0 else None
                hac = newey_west_tstat(ics, max_lag=max(0, h - 1))
                p_map[key] = hac["p_value"]
                results[factor][str(h)] = {
                    "evaluated_sessions": n,
                    "avg_universe_size": sum(sizes) / n,
                    "mean_ic": mean_ic,
                    "mean_ic_price_only": mean_price_ic,
                    "ic_std": std_ic,
                    "ic_ir": (mean_ic / std_ic) if std_ic else None,
                    "hit_rate": sum(1 for v in ics if v > 0) / n,
                    "mean_spread": sum(spreads) / len(spreads),
                    "hac_lags": hac["lags"],
                    "hac_se": hac["hac_se"],
                    "hac_t_stat": hac["t_stat"],
                    "p_value": hac["p_value"],
                    "fdr_q_value": None,
                }

    q_map = benjamini_hochberg_fdr(p_map)
    for factor in factor_names:
        for h in horizons:
            results[factor][str(h)]["fdr_q_value"] = q_map[f"{factor}:{h}"]
    return results


def _run_strategy_summary(universe, catalog_dir, cfg):
    """Run one factor backtest and return a compact summary including individual (15%), corporate (30%), and rf=0 Sharpes."""
    try:
        rep = backtest_factor(universe, cfg, catalog_dir=catalog_dir)
    except ValueError as exc:
        return {"error": str(exc)}
    navs = [cfg.cash, *(r["nav"] for r in rep["ledger"])]
    led_sessions = [r["session"] for r in rep["ledger"]]
    corp_rf = period_rf_series(
        led_sessions, risk_free_rate=cfg.risk_free_rate,
        rf_schedule=cfg.rf_schedule, periods_per_year=cfg.periods_per_year, rf_tax_pct=30.0,
    )
    attr = rep["benchmark_attribution"] or {}
    sub_attr = rep.get("eligible_subset_attribution") or {}
    return {
        "start_session": rep["start_session"],
        "end_session": rep["end_session"],
        "sessions": rep["sessions"],
        "return_basis": rep["return_basis"],
        "net_return": float(rep["net_return"]),
        "cagr": rep["cagr"],
        "max_drawdown": float(rep["max_drawdown"]),
        "sharpe_rf0": sharpe_ratio(navs, periods_per_year=cfg.periods_per_year, risk_free_rate=0.0),
        "sortino_rf0": sortino_ratio(navs, periods_per_year=cfg.periods_per_year, risk_free_rate=0.0),
        "sharpe_excess_rf": rep["sharpe_ratio"],
        "sortino_excess_rf": rep["sortino_ratio"],
        "sharpe_excess_rf_corporate": sharpe_ratio(navs, periods_per_year=cfg.periods_per_year, period_rf_rates=corp_rf),
        "sortino_excess_rf_corporate": sortino_ratio(navs, periods_per_year=cfg.periods_per_year, period_rf_rates=corp_rf),
        "benchmark_return": attr.get("benchmark_return"),
        "active_return": attr.get("active_return"),
        "information_ratio": attr.get("information_ratio"),
        "subset_benchmark_return": sub_attr.get("benchmark_return"),
        "active_vs_subset_return": sub_attr.get("active_return"),
        "subset_information_ratio": sub_attr.get("information_ratio"),
        "trades_count": rep["trades_count"],
        "turnover_over_initial_nav": float(rep["turnover_over_initial_nav"]),
        "total_dividends_net": float(rep["total_dividends_net"]),
        "dividend_events_count": rep["dividend_events_count"],
        "unverified_dividend_events_count": rep["unverified_dividend_events_count"],
        "final_holdings_count": len(rep["final_holdings"]),
        "sector_exposure": rep["sector_exposure"],
        "yearly": [
            {
                "year": y["year"], "sessions": y["sessions"],
                "net_return": float(y["net_return"]),
                "benchmark_return": float(y["benchmark_return"]),
                "active_return": float(y["active_return"]),
                "max_drawdown": float(y["max_drawdown"]),
                "sharpe_excess_rf": y["sharpe_ratio"],
                "dividends_net": float(y["dividends_net"]),
            }
            for y in rep["yearly"]
        ],
    }


def run_empirical_study(
    universe_dir,
    *,
    catalog_dir=None,
    split_date="2025-01-01",
    horizons=(1, 5, 20),
    min_adv=500_000.0,
    min_adv_grid=(0.0, 500_000.0, 2_000_000.0),
    cost_grid=((10, 5), (100, 10), (180, 15)),
    blend="dividend_yield:0.5,momentum_20d:-0.5",
    top_n=5,
    max_sector_weight=Decimal("0.40"),
    tax_profile="resident_individual",
    wht_pct=None,
    risk_free_rate=0.0,
    rf_schedule=None,
    rf_source=None,
    rf_wht_pct=None,
    common_equity_only=True,
    record_date_convention="nse_books_closure",
):
    """Execute a reproducible, multi-year, walk-forward empirical NSE factor study with HAC & BH-FDR controls."""
    tax = resolve_tax_profile(tax_profile, wht_pct=wht_pct, rf_wht_pct=rf_wht_pct)
    eff_wht = tax["dividend_wht_pct"]
    eff_rf_wht = tax["rf_wht_pct"]

    audit = audit_universe(universe_dir, catalog_dir=catalog_dir)
    universe = load_universe(universe_dir)
    parsed_blend = parse_factor_blend(blend)
    panel, closes_by_sym, bar_closes, bar_vols, ret_ctx = _ic_inputs(
        universe, catalog_dir, min_adv=min_adv, blend=blend,
        common_equity_only=common_equity_only, wht_pct=float(eff_wht),
    )
    all_sessions = sorted(panel)

    factor_names = list(FACTOR_NAMES)
    if parsed_blend:
        factor_names.append("composite")

    is_sessions = [s for s in all_sessions if s < split_date]
    oos_sessions = [s for s in all_sessions if s >= split_date]

    ic_windows = {
        "full": _evaluate_ic_window(panel, closes_by_sym, bar_closes, all_sessions, factor_names, horizons, return_ctx=ret_ctx),
        "in_sample": _evaluate_ic_window(panel, closes_by_sym, bar_closes, is_sessions, factor_names, horizons, return_ctx=ret_ctx),
        "out_of_sample": _evaluate_ic_window(panel, closes_by_sym, bar_closes, oos_sessions, factor_names, horizons, return_ctx=ret_ctx),
    }

    # Microstructure robustness: stale-price filter and skip-a-day entry on reversal-sensitive factors.
    rob_factors = [f for f in ("momentum_20d", "momentum_60d", "composite") if f in factor_names]
    rob_horizons = tuple(h for h in horizons if h >= 5) or tuple(horizons)
    traded_inputs = _ic_inputs(
        universe, catalog_dir, min_adv=min_adv, require_trade=True, blend=blend,
        common_equity_only=common_equity_only, wht_pct=float(eff_wht),
    )
    liquid_inputs = _ic_inputs(
        universe, catalog_dir, min_adv=max(2_000_000.0, min_adv), require_trade=True, blend=blend,
        common_equity_only=common_equity_only, wht_pct=float(eff_wht),
    )
    variants = [
        ("baseline", (panel, closes_by_sym, bar_closes, bar_vols, ret_ctx), 0, False),
        ("traded_both_days", traded_inputs, 0, True),
        ("traded_skip1", traded_inputs, 1, True),
        ("traded_skip1_adv2m", liquid_inputs, 1, True),
    ]
    robustness = {}
    for v_name, (v_panel, v_cbs, v_closes, v_vols, v_ctx), v_skip, v_req in variants:
        v_sessions = sorted(v_panel)
        windows = {
            "full": v_sessions,
            "in_sample": [s for s in v_sessions if s < split_date],
            "out_of_sample": [s for s in v_sessions if s >= split_date],
        }
        robustness[v_name] = {
            "skip": v_skip,
            "require_trade": v_req,
            "windows": {
                w: _evaluate_ic_window(v_panel, v_cbs, v_closes, w_sess, rob_factors, rob_horizons,
                                       bar_vols=v_vols, skip=v_skip, require_trade=v_req, return_ctx=v_ctx)
                for w, w_sess in windows.items()
            },
        }

    strategy_specs = [
        ("momentum_20d_top", {"factor": "momentum_20d", "direction": "top", "top_n": top_n, "max_weight": Decimal("0.35"), "rebalance": "monthly"}),
        ("reversal_20d_bottom", {"factor": "momentum_20d", "direction": "bottom", "top_n": top_n, "max_weight": Decimal("0.35"), "rebalance": "monthly"}),
        ("reversal_20d_quarterly_buffer", {"factor": "momentum_20d", "direction": "bottom", "top_n": top_n, "max_weight": Decimal("0.35"), "rebalance": "quarterly", "rank_buffer": top_n}),
        ("reversal_60d_quarterly_buffer", {"factor": "momentum_60d", "direction": "bottom", "top_n": top_n, "max_weight": Decimal("0.35"), "rebalance": "quarterly", "rank_buffer": top_n}),
        ("dividend_yield_top", {"factor": "dividend_yield", "direction": "top", "top_n": min(3, top_n), "max_weight": Decimal("0.40"), "rebalance": "monthly"}),
        ("composite_yield_reversal", {"factor_blend": parsed_blend, "direction": "top", "top_n": top_n, "max_weight": Decimal("0.35"), "rebalance": "monthly"}),
    ]

    window_bounds = {
        "full": (None, None),
        "in_sample": (None, is_sessions[-1] if is_sessions else split_date),
        "out_of_sample": (split_date, None),
    }

    # Walk-forward table at realistic NSE retail friction (180/15 bps) comparing strict vs. scenario dividends.
    walk_forward = {}
    for name, s_kwargs in strategy_specs:
        walk_forward[name] = {}
        for mode in ("strict", "scenario"):
            walk_forward[name][mode] = {}
            for w_name, (start_s, end_s) in window_bounds.items():
                if w_name == "in_sample" and len(is_sessions) < 2:
                    walk_forward[name][mode][w_name] = {"error": "insufficient in-sample sessions"}
                    continue
                if w_name == "out_of_sample" and len(oos_sessions) < 2:
                    walk_forward[name][mode][w_name] = {"error": "insufficient out-of-sample sessions"}
                    continue
                cfg = FactorBacktestConfig(
                    **s_kwargs,
                    min_adv=min_adv,
                    common_equity_only=common_equity_only,
                    fee_bps=Decimal("180"),
                    slippage_bps=Decimal("15"),
                    max_sector_weight=max_sector_weight,
                    include_dividends=True,
                    dividend_mode=mode,
                    record_date_convention=record_date_convention,
                    tax_profile=tax_profile,
                    wht_pct=eff_wht,
                    risk_free_rate=risk_free_rate,
                    rf_schedule=rf_schedule,
                    rf_wht_pct=eff_rf_wht,
                    start=start_s,
                    end=end_s,
                )
                walk_forward[name][mode][w_name] = _run_strategy_summary(universe, catalog_dir, cfg)

    # Cost x Liquidity sensitivity grid (full sample, strict dividends).
    sensitivity = []
    for name, s_kwargs in strategy_specs:
        for fee_bps, slip_bps in cost_grid:
            for adv in min_adv_grid:
                cfg = FactorBacktestConfig(
                    **s_kwargs,
                    min_adv=float(adv),
                    common_equity_only=common_equity_only,
                    fee_bps=Decimal(str(fee_bps)),
                    slippage_bps=Decimal(str(slip_bps)),
                    max_sector_weight=max_sector_weight,
                    include_dividends=True,
                    dividend_mode="strict",
                    record_date_convention=record_date_convention,
                    tax_profile=tax_profile,
                    wht_pct=eff_wht,
                    risk_free_rate=risk_free_rate,
                    rf_schedule=rf_schedule,
                    rf_wht_pct=eff_rf_wht,
                )
                summary = _run_strategy_summary(universe, catalog_dir, cfg)
                sensitivity.append({
                    "strategy": name,
                    "fee_bps": fee_bps,
                    "slippage_bps": slip_bps,
                    "min_adv_kes": float(adv),
                    **summary,
                })

    return {
        "study": "asof_empirical_factor_study",
        "split_date": split_date,
        "horizons": list(horizons),
        "primary_min_adv_kes": float(min_adv),
        "common_equity_only": bool(common_equity_only),
        "record_date_convention": record_date_convention,
        "blend": parsed_blend,
        "risk_conventions": {
            "tax_profile": tax["tax_profile"],
            "tax_statute": tax["statute"],
            "dividend_wht_pct": float(eff_wht),
            "risk_free_rate_annual": float(risk_free_rate),
            "rf_schedule_used": bool(rf_schedule),
            "rf_schedule_points": len(rf_schedule) if rf_schedule else 0,
            "rf_source": rf_source or ("dated_schedule" if rf_schedule else f"constant_{risk_free_rate:.4f}"),
            "rf_wht_pct": float(eff_rf_wht),
            "corporate_rf_tax_pct": 30.0,
            "periods_per_year": 252,
        },
        "sample_windows": {
            "full": {"sessions": len(all_sessions), "start": all_sessions[0] if all_sessions else None, "end": all_sessions[-1] if all_sessions else None},
            "in_sample": {"sessions": len(is_sessions), "start": is_sessions[0] if is_sessions else None, "end": is_sessions[-1] if is_sessions else None},
            "out_of_sample": {"sessions": len(oos_sessions), "start": oos_sessions[0] if oos_sessions else None, "end": oos_sessions[-1] if oos_sessions else None},
        },
        "audit": audit,
        "factor_ic": ic_windows,
        "robustness": robustness,
        "walk_forward": walk_forward,
        "sensitivity": sensitivity,
    }


def _pct(val):
    return "—" if val is None else f"{val * 100:+.2f}%"


def _num(val, digits=2):
    return "—" if val is None else f"{val:.{digits}f}"


def render_study_markdown(report):
    """Render a publication-grade, transparent empirical research memo from a study report dict."""
    audit = report["audit"]
    sw = report["sample_windows"]
    rf_info = report["risk_conventions"]
    cat_aud = audit.get("catalog_audit") or {}
    div_aud = cat_aud.get("dividends") or {}
    fin_aud = cat_aud.get("financials") or {}
    split_aud = cat_aud.get("splits") or {}
    common_n = audit.get("common_equities_count", audit["tickers_total"])
    non_common = audit.get("non_common_instruments") or []

    lines = [
        "# ASOF Empirical NSE Factor Study",
        "",
        "> **Status: EXPLORATORY (Methods Frozen at v0.8.2).** Strategy and blend choices below were informed by earlier full-sample exploration that included the 2025-2026 window, so the out-of-sample split is a *pseudo* out-of-sample check, not a confirmatory test. Confirmatory evaluation is reserved for the hash-pinned pre-registered holdout in `docs/preregistration/`.",
        "",
        "> **Research question:** Across a multi-year Nairobi Securities Exchange common-equity universe, do point-in-time price and fundamental factors provide statistically and economically measurable excess value after realistic Kenyan transaction costs, liquidity constraints, corporate-action adjustments, and statutory after-tax KES risk-free benchmarks?",
        "",
        "## 1. Provenance & Study Design",
        "",
        f"- **Universe snapshot:** `{audit['universe']}` (`{audit['tickers_total']}` total listings; `{common_n}` common equities analyzed, `{len(non_common)}` non-common instruments excluded `{[x['symbol'] for x in non_common]}` when `common_equity_only={report.get('common_equity_only', True)}`; `{audit['bars_total']:,}` daily bars, SHA-256 `{audit['universe_sha256'][:16]}…`)",
        f"- **Full sample:** `{sw['full']['start']}` → `{sw['full']['end']}` (`{sw['full']['sessions']}` sessions)",
        f"- **In-sample / Discovery:** `{sw['in_sample']['start']}` → `{sw['in_sample']['end']}` (`{sw['in_sample']['sessions']}` sessions)",
        f"- **Pseudo Out-of-Sample (exploratory):** `{sw['out_of_sample']['start']}` → `{sw['out_of_sample']['end']}` (`{sw['out_of_sample']['sessions']}` sessions, cutoff `{report['split_date']}`)",
        f"- **Primary liquidity & corporate-action conventions:** 20D KES ADV ≥ `{report['primary_min_adv_kes']:,.0f}` KES; monthly rebalance; `40%` max sector cap; `5%` daily volume participation cap; NSE Books Closure convention (`record_date_convention={report.get('record_date_convention', 'nse_books_closure')}`, `record_date` = last cum-dividend `cd` session, next trading session = `xd`)",
        f"- **Kenyan statutory tax profiles (*Income Tax Act*, Cap. 470):** Primary default `{rf_info.get('tax_profile', 'resident_individual')}` (`{rf_info.get('rf_wht_pct', 15):.0f}%` final WHT on CBK 91-day T-Bill interest under s. 35(5); `{rf_info.get('dividend_wht_pct', 5):.0f}%` WHT on listed dividends; `0%` CGT under 8th Sched.), reported alongside `resident_corporate` (`30%` corporate income tax on T-Bill interest under s. 35(5) & s. 39) and `rf = 0%`.",
        "- **Benchmark attribution:** `Active vs EW` measures excess return over a strategy-invariant monthly Equal-Weight Liquid Common-Equity NSE Index (`0` index fee); `Active vs Subset` measures excess return over an equal-weight portfolio of the factor's own scored universe on its rebalance dates (isolating within-subset selection from catalog coverage breadth).",
    ]
    if div_aud:
        lines.append(f"- **Dividend catalog:** `{div_aud['notices']}` notices, `{div_aud['approved_or_paid_events']}` approved/paid events (`{div_aud['verified_ex_or_record_date']}` verified ex/record dates, `{div_aud['missing_ex_and_record_date']}` missing ex/record dates; SHA-256 `{div_aud['corpus_sha256'][:16]}…`)")
    if fin_aud:
        lines.append(f"- **Financials catalog:** `{fin_aud['records_total']}` records (`{fin_aud['eps_annual_12m_records']}` comparable 12m EPS records; SHA-256 `{fin_aud['catalog_sha256'][:16]}…`)")
    if split_aud:
        lines.append(f"- **Split / bonus-issue catalog:** `{split_aud['records_total']}` verified corporate actions (`{split_aud.get('symbols', [])}`)")

    common_unexp = audit["discontinuities"].get("common_equity_unexplained_count", audit["discontinuities"]["unexplained_count"])
    lines.extend([
        "",
        "## 2. Data Hygiene & Survivorship Disclosure",
        "",
        f"- **Zero-volume sessions:** `{audit['zero_volume_bars']:,}` / `{audit['bars_total']:,}` (`{audit['zero_volume_pct']:.2f}%`) — confirming why strict ADV liquidity filters and multi-day exit caps are essential on the NSE.",
        f"- **Stale / delisted / inactive listings:** `{audit['survivorship']['stale_or_inactive_tickers_count']}` listings ceased trading prior to `{audit['exchange_calendar']['last_session']}`.",
        f"- **Unexplained price discontinuities (≥ `{audit['discontinuities']['threshold_pct']}%` without recorded split):** `{audit['discontinuities']['unexplained_count']}` across all 74 listings (`{common_unexp}` on common equities after reconciling verified bonus issues and excluding rights/ETFs).",
    ])
    top_disc = audit["discontinuities"]["top_events"][:6]
    if top_disc:
        lines.append("")
        lines.append("| Symbol | Asset Class | Session | Prev Close | Close | 1D Move | Recorded Split |")
        lines.append("|---|---|---|---:|---:|---:|---|")
        for ev in top_disc:
            lines.append(
                f"| `{ev['symbol']}` | `{ev.get('asset_class', 'common_equity')}` | {ev['session']} | "
                f"{ev['prev_close']} | {ev['close']} | {ev['pct_change']:+.2f}% | {'Yes' if ev.get('recorded_split') else 'No'} |"
            )

    lines.extend([
        "",
        "## 3. Cross-Sectional Rank-IC with Newey-West HAC & Benjamini-Hochberg FDR",
        "",
        "Forward returns are evaluated on a point-in-time split-and-dividend total-return basis across `(entry, exit]`. Overlapping `h`-day forward returns exhibit lag `h - 1` autocorrelation; all t-statistics use Bartlett-kernel Newey-West HAC standard errors (`lags = h - 1`), and `q-value` applies Benjamini-Hochberg FDR correction across all tested `(factor, horizon)` hypotheses within each window.",
        "",
    ])
    for w_label, w_key in (("Full Sample", "full"), ("In-Sample", "in_sample"), ("Pseudo Out-of-Sample", "out_of_sample")):
        lines.append(f"### {w_label}")
        lines.append("")
        lines.append("| Factor | Horizon | Sessions | Avg N | Mean IC | HAC t-stat | p-value | BH FDR q | Hit Rate | Quantile Spread |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        w_data = report["factor_ic"][w_key]
        for fname, hmap in w_data.items():
            for h in report["horizons"]:
                m = hmap[str(h)]
                if m["evaluated_sessions"] == 0:
                    continue
                sig = " **" if (m["fdr_q_value"] is not None and m["fdr_q_value"] < 0.05) else ""
                end_sig = "**" if sig else ""
                lines.append(
                    f"| `{fname}` | {h}d | {m['evaluated_sessions']} | {m['avg_universe_size']:.1f} | "
                    f"{_num(m['mean_ic'], 4)} | {_num(m['hac_t_stat'], 2)} | {_num(m['p_value'], 4)} | "
                    f"{sig}{_num(m['fdr_q_value'], 4)}{end_sig} | {_pct(m['hit_rate'])} | {_pct(m['mean_spread'])} |"
                )
        lines.append("")

    rob = report.get("robustness") or {}
    if rob:
        lines.extend([
            "## 3b. Microstructure Robustness (Stale Prices & Bid-Ask Bounce)",
            "",
            "About a quarter of NSE bars have zero volume, so many closes are stale marks that mechanically manufacture short-term reversal. "
            "Variants: `baseline` (as above); `traded_both_days` (signal, entry and exit sessions must all have volume > 0); "
            "`traded_skip1` (additionally enter one session after the signal close); `traded_skip1_adv2m` (same, with 20D ADV >= 2M KES).",
            "",
            "| Variant | Factor | Horizon | Window | Sessions | Avg N | Mean IC | HAC t-stat | BH FDR q |",
            "|---|---|---:|---|---:|---:|---:|---:|---:|",
        ])
        for v_name, v in rob.items():
            for w_key in ("full", "in_sample", "out_of_sample"):
                for fname, hmap in v["windows"][w_key].items():
                    for h, m in hmap.items():
                        if m["evaluated_sessions"] == 0:
                            continue
                        lines.append(
                            f"| `{v_name}` | `{fname}` | {h}d | {w_key} | {m['evaluated_sessions']} | "
                            f"{m['avg_universe_size']:.1f} | {_num(m['mean_ic'], 4)} | {_num(m['hac_t_stat'], 2)} | "
                            f"{_num(m['fdr_q_value'], 4)} |"
                        )
        lines.append("")

    lines.extend([
        "## 4. Walk-Forward Portfolio Performance at Realistic NSE Retail Costs (180/15 bps)",
        "",
        "Compares **strict** verified-entitlement dividends (default) against **scenario** notice-date fallback dividends, reporting `Sharpe (0%)`, **Excess Sharpe (RF)** (`resident_individual` 15% T-Bill WHT), **Excess Sharpe (Corp 30%)** (`resident_corporate` 30% T-Bill CIT), `Active vs EW` (full liquid common-equity index), and `Active vs Subset` (within-catalog selection).",
        "",
        "| Strategy | Div Mode | Window | Net Return | CAGR | Max DD | Sharpe (0%) | Excess Sharpe (RF) | Excess Sharpe (Corp 30%) | Active vs EW | Active vs Subset | Net Divs (KES) | Trades |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for sname, mode_map in report["walk_forward"].items():
        for mode in ("strict", "scenario"):
            for w_key in ("full", "in_sample", "out_of_sample"):
                r = mode_map[mode][w_key]
                if "error" in r:
                    lines.append(f"| `{sname}` | {mode} | {w_key} | — | — | — | — | — | — | — | — | — | *{r['error']}* |")
                else:
                    lines.append(
                        f"| `{sname}` | {mode} | {w_key} | {_pct(r['net_return'])} | {_pct(r['cagr'])} | "
                        f"{r['max_drawdown']*100:.2f}% | {_num(r['sharpe_rf0'])} | {_num(r['sharpe_excess_rf'])} | "
                        f"{_num(r.get('sharpe_excess_rf_corporate'))} | {_pct(r['active_return'])} | "
                        f"{_pct(r.get('active_vs_subset_return'))} | {r['total_dividends_net']:,.0f} | {r['trades_count']} |"
                    )

    lines.extend([
        "",
        "## 5. Transaction-Cost × Liquidity Sensitivity Matrix (Full Sample, Strict Dividends)",
        "",
        "| Strategy | Fee / Slip (bps) | Min 20D ADV (KES) | Net Return | CAGR | Max DD | Excess Sharpe (RF) | Excess Sharpe (Corp 30%) | Active vs EW | Active vs Subset | Turnover |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for row in report["sensitivity"]:
        if "error" in row:
            continue
        lines.append(
            f"| `{row['strategy']}` | {row['fee_bps']}/{row['slippage_bps']} | {row['min_adv_kes']:,.0f} | "
            f"{_pct(row['net_return'])} | {_pct(row['cagr'])} | {row['max_drawdown']*100:.2f}% | "
            f"{_num(row['sharpe_excess_rf'])} | {_num(row.get('sharpe_excess_rf_corporate'))} | "
            f"{_pct(row['active_return'])} | {_pct(row.get('active_vs_subset_return'))} | {row['turnover_over_initial_nav']:.2f}x |"
        )

    lines.extend([
        "",
        "## 6. Key Limitations & Interpretation Rules",
        "",
        "1. **Vendor tick anomalies on illiquid counters:** Verified NSE bonus issues (`KNRE` 1:1 on `2024-06-26` and `CIC` 1:10 on `2025-04-23`) are reconciled in `splits.json`, and non-common instruments (`GLD`, `SMWF`, `ALP`, `LAPR`, `KPLC-P4`, `KPLC-P7`, `HFCK-R`) are excluded. Remaining discontinuities in Section 2 occur on low-ADV counters below the primary `500,000` KES filter.",
        "2. **Fundamental catalog breadth vs. subset selection:** `dividend_yield` and `earnings_yield` cover 14 liquid NSE blue chips with verified primary PDFs in `data/nse-catalog/`. Always inspect `Active vs Subset` alongside `Active vs EW` to distinguish genuine within-catalog ranking skill from 14-blue-chip subset performance.",
        "3. **After-tax KES risk-free hurdle:** Under the Kenyan *Income Tax Act* (Cap. 470), 91-day CBK Treasury Bills carry `15%` final WHT for resident individuals (`s. 35(5)`) and `30%` corporate income tax for resident companies (`s. 35(5)` & `s. 39`). Positive nominal equity returns do not imply positive risk-adjusted alpha unless they clear the investor's statutory after-tax T-Bill hurdle.",
        "",
    ])
    return "\n".join(lines)
