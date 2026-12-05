"""Point-in-time cross-sectional factor portfolio backtester (zero look-ahead, chronological revisions, broker-free)."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from math import isfinite
from pathlib import Path

from .data import number
from .dividends import load_corpus
from .factors import (
    FACTOR_NAMES,
    compute_composite_scores,
    compute_factor_panel,
    infer_asset_class,
    load_catalog_splits,
    load_instrument_meta,
    parse_factor_blend,
    resolve_sector,
)
from .risk import (
    KENYA_TAX_PROFILES,
    benchmark_attribution,
    concentration_metrics,
    days_to_exit,
    drawdown,
    period_rf_series,
    resolve_tax_profile,
    sharpe_ratio,
    sortino_ratio,
)

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
BPS = Decimal("10000")
REBALANCE_SCHEDULES = ("daily", "weekly", "monthly", "quarterly")
DIRECTIONS = ("top", "bottom")
WEIGHTINGS = ("equal", "rank")
DIVIDEND_MODES = ("strict", "scenario")
RECORD_DATE_CONVENTIONS = ("nse_books_closure", "settled_register")


@dataclass(frozen=True)
class FactorBacktestConfig:
    factor: str = "momentum_20d"
    factor_blend: dict | str | None = None
    direction: str = "top"
    top_n: int = 5
    weighting: str = "equal"
    rebalance: str = "monthly"
    rank_buffer: int = 0
    min_adv: float = 0.0
    common_equity_only: bool = True
    cash: Decimal = Decimal("1000000")
    fee_bps: Decimal = Decimal("10")
    slippage_bps: Decimal = Decimal("5")
    participation: Decimal = Decimal("0.05")
    max_weight: Decimal = Decimal("0.35")
    max_sector_weight: Decimal | None = None
    include_dividends: bool = True
    dividend_mode: str = "strict"
    record_date_convention: str = "nse_books_closure"
    ex_lag_sessions: int | None = None
    tax_profile: str | None = None
    wht_pct: Decimal | None = None
    risk_free_rate: float = 0.0
    rf_wht_pct: float | None = None
    rf_schedule: tuple | list | None = None
    periods_per_year: int = 252
    start: str | None = None
    end: str | None = None

    def __post_init__(self):
        blend = parse_factor_blend(self.factor_blend)
        object.__setattr__(self, "factor_blend", blend)
        if blend is None and self.factor not in FACTOR_NAMES:
            raise ValueError(f"unknown factor {self.factor!r}; expected one of {', '.join(FACTOR_NAMES)}")
        if self.direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {', '.join(DIRECTIONS)}")
        if self.weighting not in WEIGHTINGS:
            raise ValueError(f"weighting must be one of {', '.join(WEIGHTINGS)}")
        if self.rebalance not in REBALANCE_SCHEDULES:
            raise ValueError(f"rebalance must be one of {', '.join(REBALANCE_SCHEDULES)}")
        if self.dividend_mode not in DIVIDEND_MODES:
            raise ValueError(f"dividend_mode must be one of {', '.join(DIVIDEND_MODES)}")
        if self.record_date_convention not in RECORD_DATE_CONVENTIONS:
            raise ValueError(f"record_date_convention must be one of {', '.join(RECORD_DATE_CONVENTIONS)}")
        if self.ex_lag_sessions is not None and self.ex_lag_sessions < 0:
            raise ValueError("ex_lag_sessions must be non-negative")
        eff_profile = self.tax_profile or "resident_individual"
        tax = resolve_tax_profile(eff_profile, wht_pct=self.wht_pct, rf_wht_pct=self.rf_wht_pct)
        object.__setattr__(self, "wht_pct", tax["dividend_wht_pct"])
        object.__setattr__(self, "rf_wht_pct", tax["rf_wht_pct"])
        if self.top_n <= 0:
            raise ValueError("top_n must be positive")
        if self.rank_buffer < 0:
            raise ValueError("rank_buffer must be non-negative")
        if self.min_adv < 0 or not isfinite(self.min_adv):
            raise ValueError("min_adv must be non-negative and finite")
        if (self.cash <= 0 or not 0 < self.participation <= 1 or not 0 < self.max_weight <= 1
                or not 0 <= self.fee_bps < BPS or not 0 <= self.slippage_bps < BPS):
            raise ValueError("invalid initial capital, cost, participation, or max_weight")
        if self.max_sector_weight is not None and not 0 < self.max_sector_weight <= 1:
            raise ValueError("max_sector_weight must be in (0, 1]")
        if not 0 <= self.wht_pct < HUNDRED:
            raise ValueError("wht_pct must be in [0, 100)")
        if not isfinite(self.risk_free_rate) or self.risk_free_rate <= -1.0:
            raise ValueError("risk_free_rate must be finite and greater than -1")
        if not 0.0 <= float(self.rf_wht_pct) < 100.0:
            raise ValueError("rf_wht_pct must be in [0, 100)")
        if self.periods_per_year <= 0:
            raise ValueError("periods_per_year must be positive")
        if self.start:
            date.fromisoformat(self.start)
        if self.end:
            date.fromisoformat(self.end)
        if self.start and self.end and self.start > self.end:
            raise ValueError("start session must not exceed end session")


def _bucket(session, schedule):
    day = date.fromisoformat(session)
    if schedule == "daily":
        return session
    if schedule == "weekly":
        iso = day.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    if schedule == "quarterly":
        return f"{day.year}-Q{(day.month - 1) // 3 + 1}"
    return f"{day.year}-{day.month:02d}"


def _select_symbols(ranked_symbols, top_n, max_weight, *, sectors=None, max_sector_weight=None):
    """Select up to top_n symbols in rank order while respecting per-sector slot headroom."""
    if not ranked_symbols:
        return []
    if max_sector_weight is None or max_sector_weight >= ONE or not sectors:
        return list(ranked_symbols[:top_n])
    slot = min(max_weight, ONE / Decimal(top_n))
    selected = []
    sec_counts = defaultdict(int)
    deferred = []
    for sym in ranked_symbols:
        if len(selected) >= top_n:
            break
        sec = sectors.get(sym, "Unclassified")
        count = sec_counts[sec]
        if count == 0 or Decimal(count + 1) * slot <= max_sector_weight:
            selected.append(sym)
            sec_counts[sec] = count + 1
        else:
            deferred.append(sym)
    for sym in deferred:
        if len(selected) >= top_n:
            break
        selected.append(sym)
    return selected


def _target_weights(ranked_symbols, weighting, max_weight, *, sectors=None, max_sector_weight=None):
    """Allocate long-only target weights enforcing both per-symbol max_weight and per-sector max_sector_weight."""
    n = len(ranked_symbols)
    if n == 0:
        return {}
    if weighting == "rank":
        raw = {sym: Decimal(n - idx) for idx, sym in enumerate(ranked_symbols)}
    else:
        raw = {sym: ONE for sym in ranked_symbols}
    total = sum(raw.values(), ZERO)
    weights = {sym: val / total for sym, val in raw.items()}
    locked = set()

    for _ in range(n * 3 + 4):
        changed = False
        for sym in list(weights):
            if weights[sym] > max_weight:
                weights[sym] = max_weight
                locked.add(sym)
                changed = True

        if max_sector_weight is not None and sectors:
            by_sec = defaultdict(list)
            for sym in weights:
                by_sec[sectors.get(sym, "Unclassified")].append(sym)
            for sec, syms in by_sec.items():
                sec_sum = sum((weights[s] for s in syms), ZERO)
                if sec_sum > max_sector_weight:
                    scale = max_sector_weight / sec_sum
                    for s in syms:
                        weights[s] = weights[s] * scale
                        locked.add(s)
                    changed = True

        left = ONE - sum(weights.values(), ZERO)
        if left <= Decimal("1e-12"):
            break
        sec_totals = defaultdict(lambda: ZERO)
        if sectors:
            for s, w in weights.items():
                sec_totals[sectors.get(s, "Unclassified")] += w
        eligible = []
        for s in weights:
            if s in locked:
                continue
            if max_sector_weight is not None and sectors:
                if sec_totals[sectors.get(s, "Unclassified")] >= max_sector_weight - Decimal("1e-12"):
                    continue
            eligible.append(s)
        if not eligible:
            break
        elig_sum = sum((weights[s] for s in eligible), ZERO)
        if elig_sum <= 0:
            break
        for s in eligible:
            weights[s] += left * (weights[s] / elig_sum)
        changed = True
        if not changed:
            break

    return {s: w for s, w in weights.items() if w > ZERO}


def _load_catalog_dividend_revisions(catalog_dir):
    """Load immutable chronological dividend disclosure revisions (NEVER pre-flattened)."""
    if not catalog_dir:
        return []
    root = Path(catalog_dir)
    if not all((root / f"{name}.json").exists() for name in ("notices", "membership", "reference")):
        return []
    docs, groups, labels, _ = load_corpus(root, reviewed=True)
    revisions = []
    for doc in sorted(docs, key=lambda d: (d["notice_date"], d["id"])):
        key = doc["id"]
        event = groups[key]["event"]
        if not event:
            continue
        nday = date.fromisoformat(doc["notice_date"])
        avail_day = (nday + timedelta(days=1)).isoformat()
        revisions.append((avail_day, doc["notice_date"], key, event, doc["symbol"].upper(), dict(labels[key])))
    revisions.sort(key=lambda r: (r[0], r[1], r[2]))
    return revisions


def _lagged_ex_date(sessions, record_date, ex_lag_sessions):
    """Map a settled register record date to the ex-dividend trading session using declared settlement lag."""
    if ex_lag_sessions <= 0:
        return record_date
    pos = bisect_left(sessions, record_date)
    if pos - ex_lag_sessions >= 0:
        return sessions[pos - ex_lag_sessions]
    return (date.fromisoformat(record_date) - timedelta(days=ex_lag_sessions)).isoformat()


def _nse_ex_date_after_books_closure(sessions, books_closure_date):
    """Map an NSE Books Closure date (last cum-dividend session `cd`) to the first ex-dividend session (`xd`)."""
    pos = bisect_right(sessions, books_closure_date)
    if pos < len(sessions):
        return sessions[pos]
    return (date.fromisoformat(books_closure_date) + timedelta(days=1)).isoformat()


def _resolve_record_cutoff(sessions, record_date, cfg):
    """Resolve eligibility cutoff session (first ex-dividend day) from record_date under configured market convention."""
    if cfg.ex_lag_sessions is not None:
        return _lagged_ex_date(sessions, record_date, cfg.ex_lag_sessions), f"record_date_minus_{cfg.ex_lag_sessions}s"
    if cfg.record_date_convention == "nse_books_closure":
        return _nse_ex_date_after_books_closure(sessions, record_date), "nse_books_closure_cd"
    return _lagged_ex_date(sessions, record_date, 2), "settled_register_minus_2s"


def _eligible_units_before(held_history, cutoff_day):
    """Return the last recorded share count strictly prior to cutoff_day."""
    eligible = ZERO
    for sess, qty in held_history:
        if sess >= cutoff_day:
            break
        eligible = qty
    return eligible


def _yearly_breakdown(ledger, bench_ledger, div_by_session, initial_cash, cfg):
    """Compute calendar-year return, drawdown, risk-adjusted Sharpe, attribution, and net dividends."""
    by_year = defaultdict(list)
    for row, brow in zip(ledger, bench_ledger):
        by_year[row["session"][:4]].append((row, brow))
    out = []
    prev_nav = initial_cash
    prev_bnav = initial_cash
    for year in sorted(by_year):
        pairs = by_year[year]
        yr_sessions = [r["session"] for r, _ in pairs]
        s_navs = [prev_nav, *(r["nav"] for r, _ in pairs)]
        yr_rf = period_rf_series(
            yr_sessions, risk_free_rate=cfg.risk_free_rate,
            rf_schedule=cfg.rf_schedule, periods_per_year=cfg.periods_per_year, rf_tax_pct=cfg.rf_wht_pct,
        )
        peak = prev_nav
        max_dd = ZERO
        for r, _ in pairs:
            peak = max(peak, r["nav"])
            if peak > 0:
                max_dd = max(max_dd, drawdown(r["nav"], peak))
        end_nav = pairs[-1][0]["nav"]
        end_bnav = pairs[-1][1]["nav"]
        s_ret = (end_nav / prev_nav - ONE) if prev_nav > 0 else ZERO
        b_ret = (end_bnav / prev_bnav - ONE) if prev_bnav > 0 else ZERO
        div_net = sum((div_by_session.get(r["session"], ZERO) for r, _ in pairs), ZERO)
        out.append({
            "year": year,
            "sessions": len(pairs),
            "start_nav": prev_nav,
            "end_nav": end_nav,
            "net_return": s_ret,
            "benchmark_return": b_ret,
            "active_return": s_ret - b_ret,
            "max_drawdown": max_dd,
            "sharpe_ratio": sharpe_ratio(s_navs, periods_per_year=cfg.periods_per_year, period_rf_rates=yr_rf),
            "dividends_net": div_net,
        })
        prev_nav = end_nav
        prev_bnav = end_bnav
    return out


def _simulate_weights(universe, sessions, bars_by_session, target_schedule, cfg,
                      *, catalog_revisions=(), catalog_splits=None, sectors=None):
    """Simulate cash-first next-session execution with multi-day carry-over and chronological PIT dividends/splits."""
    lots = {sym: number(ds.meta["lot_size"]) for sym, ds in universe.items()}
    sectors = sectors or {sym: ds.meta.get("sector") or "Unclassified" for sym, ds in universe.items()}
    catalog_splits = catalog_splits or {}
    cash = cfg.cash
    units = {sym: ZERO for sym in universe}
    last_close = {}
    recent_vols = {sym: [] for sym in universe}
    held_history = {sym: [] for sym in universe}
    pending_targets = None
    pending_orders = {}
    applied_splits = set()

    # Chronological PIT dividend state: revisions enter ONLY when available_day <= session.
    rev_idx = 0
    event_state = {}
    paid_net = defaultdict(lambda: ZERO)
    paid_wht = defaultdict(lambda: ZERO)
    unverified_events = {}
    has_any_div_source = bool(catalog_revisions) or any(
        "dividend" in doc for ds in universe.values() for doc in ds.documents
    )

    peak = cfg.cash
    worst_dd = ZERO
    total_fees = ZERO
    total_dividends_net = ZERO
    total_wht_paid = ZERO
    turnover = ZERO
    trades = []
    dividend_events = []
    div_by_session = defaultdict(lambda: ZERO)
    ledger = []
    wht_frac = cfg.wht_pct / HUNDRED

    for session in sessions:
        today_bars = bars_by_session[session]
        for sym, bar in today_bars.items():
            if bar.close > 0:
                last_close[sym] = bar.close
            recent_vols[sym].append(bar.volume)

        # 0. Apply dataset-level and catalog splits strictly visible as of today's close before trading.
        for sym, bar in today_bars.items():
            sym_splits = []
            for doc in universe[sym].documents:
                if "split" in doc and doc["available_at"] <= bar.close_time:
                    act = doc["split"]
                    if act.get("status") == "approved":
                        sym_splits.append((str(act["id"]), act["ex_date"], act["numerator"], act["denominator"]))
            for sp in catalog_splits.get(sym, ()):
                if sp["available"] <= bar.close_time:
                    sym_splits.append((str(sp["id"]), sp["ex_date"], sp["numerator"], sp["denominator"]))
            for sid, ex_d, raw_num, raw_den in sym_splits:
                key = (sym, sid)
                if key in applied_splits or ex_d > session:
                    continue
                applied_splits.add(key)
                if units[sym] > 0:
                    num, den = number(str(raw_num)), number(str(raw_den))
                    lot = lots[sym]
                    old_u = units[sym]
                    new_u = ((old_u * num) // (den * lot)) * lot
                    cash_in_lieu = ((old_u * num - new_u * den) * bar.close) / den
                    units[sym] = new_u
                    cash += cash_in_lieu
                    if sym in pending_orders:
                        po = pending_orders[sym]
                        psign = ONE if po >= 0 else -ONE
                        pending_orders[sym] = psign * ((abs(po) * num) // (den * lot)) * lot

        # 1. Replay immutable dividend revisions strictly visible as of today's session (ZERO look-ahead).
        receivable = ZERO
        if cfg.include_dividends:
            while rev_idx < len(catalog_revisions) and catalog_revisions[rev_idx][0] <= session:
                avail_day, notice_date, _doc_id, ev_key, sym, fields = catalog_revisions[rev_idx]
                rev_idx += 1
                if sym not in universe:
                    continue
                st = event_state.setdefault(ev_key, {
                    "symbol": sym,
                    "fields": {},
                    "first_avail_day": avail_day,
                    "last_avail_day": avail_day,
                    "last_notice_date": notice_date,
                    "first_approved_avail": None,
                })
                st["last_avail_day"] = avail_day
                st["last_notice_date"] = notice_date
                st["fields"].update(fields)
                cur_status = (st["fields"].get("status") or {}).get("value")
                cur_amt = (st["fields"].get("amount") or {}).get("value")
                if cur_status in {"approved", "paid"} and cur_amt and st["first_approved_avail"] is None:
                    st["first_approved_avail"] = avail_day

            # Also ingest dataset-level document dividends strictly visible at today's bar close.
            for sym, bar in today_bars.items():
                for doc in universe[sym].documents:
                    if "dividend" not in doc or doc["available_at"] > bar.close_time:
                        continue
                    act = doc["dividend"]
                    ev_key = f"doc:{sym}:{act['id']}"
                    avail_d = doc["available_at"].date().isoformat()
                    st = event_state.setdefault(ev_key, {
                        "symbol": sym,
                        "fields": {},
                        "first_avail_day": avail_d,
                        "last_avail_day": avail_d,
                        "last_notice_date": avail_d,
                        "first_approved_avail": None,
                    })
                    st["last_avail_day"] = avail_d
                    st["fields"] = {
                        "status": {"value": act["status"]},
                        "amount": {"value": str(act["amount"])},
                        "ex_date": {"value": act["ex_date"]},
                        "payment_date": {"value": act["pay_date"]},
                    }
                    if act["status"] in {"approved", "paid"} and st["first_approved_avail"] is None:
                        st["first_approved_avail"] = avail_d

            for ev_key, st in sorted(event_state.items()):
                sym = st["symbol"]
                f = st["fields"]
                status = (f.get("status") or {}).get("value")
                raw_amt = (f.get("amount") or {}).get("value")
                amount = number(raw_amt) if raw_amt else ZERO
                ex_raw = (f.get("ex_date") or {}).get("value")
                rec_raw = (f.get("record_date") or {}).get("value")
                pay_raw = (f.get("payment_date") or {}).get("value")

                if ex_raw:
                    elig_cutoff = ex_raw
                    entitlement_basis = "verified_ex_date"
                    unverified_events.pop(ev_key, None)
                elif rec_raw:
                    elig_cutoff, entitlement_basis = _resolve_record_cutoff(sessions, rec_raw, cfg)
                    unverified_events.pop(ev_key, None)
                elif cfg.dividend_mode == "scenario":
                    elig_cutoff = min(st["last_notice_date"], pay_raw) if pay_raw else st["last_notice_date"]
                    entitlement_basis = "scenario_notice_fallback"
                else:
                    if status in {"approved", "paid"} and amount > 0:
                        unverified_events[ev_key] = {
                            "event": ev_key,
                            "symbol": sym,
                            "status": status,
                            "amount": format(amount, "f"),
                            "reason": "missing_verified_ex_or_record_date",
                        }
                    continue

                elig = _eligible_units_before(held_history[sym], elig_cutoff)
                is_payable = status in {"approved", "paid"} and amount > 0 and elig > 0
                due_gross = (elig * amount) if is_payable else ZERO
                due_wht = due_gross * wht_frac
                due_net = due_gross - due_wht

                anchor_avail = st["first_approved_avail"] or st["last_avail_day"]
                pay_date = max(pay_raw, anchor_avail) if pay_raw else st["last_avail_day"]

                delta_net = due_net - paid_net[ev_key]
                delta_wht = due_wht - paid_wht[ev_key]
                if pay_date <= session:
                    if delta_net != ZERO:
                        cash += delta_net
                        total_dividends_net += delta_net
                        total_wht_paid += delta_wht
                        div_by_session[session] += delta_net
                        paid_net[ev_key] = due_net
                        paid_wht[ev_key] = due_wht
                        dividend_events.append({
                            "session": session,
                            "event": ev_key,
                            "symbol": sym,
                            "eligible_units": elig,
                            "amount_per_share": amount,
                            "gross": delta_net + delta_wht,
                            "wht": delta_wht,
                            "net": delta_net,
                            "entitlement_basis": entitlement_basis,
                            "elig_cutoff": elig_cutoff,
                        })
                elif delta_net > ZERO:
                    receivable += delta_net

        # 2. Convert newly queued rebalance targets into concrete lot deltas once, then carry unfilled slices.
        if pending_targets is not None:
            pre_nav = cash + receivable + sum(units[s] * last_close[s] for s in units if units[s] and s in last_close)
            pending_orders = {}
            all_syms = sorted(set(pending_targets) | {s for s, q in units.items() if q > 0})
            for sym in all_syms:
                mark = today_bars[sym].close if sym in today_bars and today_bars[sym].close > 0 else last_close.get(sym)
                if not mark or mark <= 0:
                    continue
                lot = lots[sym]
                w = pending_targets.get(sym, ZERO)
                desired = ((w * pre_nav / mark) // lot) * lot if pre_nav > 0 and w > 0 else ZERO
                delta = desired - units[sym]
                if delta != 0:
                    pending_orders[sym] = delta
            pending_targets = None

        # 3. Work down pending_orders (sells first so freed cash funds buys; unfilled slices carry to t+2, ...).
        if pending_orders:
            sells = [(sym, pending_orders[sym]) for sym in sorted(pending_orders) if pending_orders[sym] < 0]
            buys = [(sym, pending_orders[sym]) for sym in sorted(pending_orders) if pending_orders[sym] > 0]

            for sym, delta in sells:
                bar = today_bars.get(sym)
                if bar is None or bar.status != "trading" or bar.volume <= 0 or bar.close <= 0:
                    continue
                lot = lots[sym]
                price = bar.close * (ONE - cfg.slippage_bps / BPS)
                fee_per_unit = price * cfg.fee_bps / BPS
                cap = min(abs(delta), bar.volume * cfg.participation, units[sym])
                qty = (max(ZERO, cap) // lot) * lot
                if qty > 0:
                    fee = qty * fee_per_unit
                    cash += qty * price - fee
                    units[sym] -= qty
                    total_fees += fee
                    turnover += qty * price
                    trades.append({
                        "session": session, "symbol": sym, "side": "sell",
                        "quantity": qty, "price": price, "fee": fee,
                    })
                    rem = delta + qty
                    if rem < 0 and units[sym] > 0:
                        pending_orders[sym] = rem
                    else:
                        pending_orders.pop(sym, None)
                elif units[sym] <= 0:
                    pending_orders.pop(sym, None)

            for sym, delta in buys:
                bar = today_bars.get(sym)
                if bar is None or bar.status != "trading" or bar.volume <= 0 or bar.close <= 0:
                    continue
                lot = lots[sym]
                price = bar.close * (ONE + cfg.slippage_bps / BPS)
                fee_per_unit = price * cfg.fee_bps / BPS
                unit_cost = price + fee_per_unit
                afford = cash / unit_cost if unit_cost > 0 else ZERO
                cap = min(delta, bar.volume * cfg.participation, afford)
                qty = (max(ZERO, cap) // lot) * lot
                if qty > 0:
                    fee = qty * fee_per_unit
                    cash -= qty * price + fee
                    units[sym] += qty
                    total_fees += fee
                    turnover += qty * price
                    trades.append({
                        "session": session, "symbol": sym, "side": "buy",
                        "quantity": qty, "price": price, "fee": fee,
                    })
                    rem = delta - qty
                    if rem >= lot:
                        pending_orders[sym] = rem
                    else:
                        pending_orders.pop(sym, None)

        # 4. Mark portfolio to market at today's close and record end-of-day share ownership.
        for sym in universe:
            if units[sym] > 0 or (held_history[sym] and held_history[sym][-1][1] != ZERO):
                held_history[sym].append((session, units[sym]))

        invested = sum(units[s] * last_close[s] for s in units if units[s] and s in last_close)
        nav = cash + invested + receivable
        peak = max(peak, nav)
        dd = drawdown(nav, peak) if peak > 0 else ZERO
        worst_dd = max(worst_dd, dd)
        pos_count = sum(1 for q in units.values() if q > 0)
        ledger.append({
            "session": session,
            "nav": nav,
            "cash": cash,
            "invested": invested,
            "receivable": receivable,
            "gross_exposure": (invested / nav) if nav > 0 else None,
            "drawdown": dd,
            "positions_count": pos_count,
        })

        # 5. Queue new target weights decided at today's close for next trading session.
        if session in target_schedule:
            pending_targets = target_schedule[session]

    final_nav = ledger[-1]["nav"] if ledger else cfg.cash
    holdings = []
    final_weights = {}
    sector_exposure = defaultdict(float)
    for sym in sorted(units):
        qty = units[sym]
        if qty <= 0 or sym not in last_close:
            continue
        mv = qty * last_close[sym]
        w = float(mv / final_nav) if final_nav > 0 else 0.0
        sec = sectors[sym]
        final_weights[sym] = w
        sector_exposure[sec] += w
        holdings.append({
            "symbol": sym,
            "sector": sec,
            "units": qty,
            "price": last_close[sym],
            "market_value": mv,
            "weight": w,
            "days_to_exit": days_to_exit(qty, recent_vols[sym][-20:], cfg.participation),
        })
    return {
        "final_nav": final_nav,
        "max_drawdown": worst_dd,
        "total_fees": total_fees,
        "total_dividends_net": total_dividends_net,
        "total_wht_paid": total_wht_paid,
        "dividend_events": dividend_events,
        "unverified_dividend_events": list(unverified_events.values()),
        "has_div_source": has_any_div_source,
        "div_by_session": div_by_session,
        "turnover": turnover,
        "trades": trades,
        "ledger": ledger,
        "holdings": holdings,
        "final_weights": final_weights,
        "sector_exposure": dict(sorted(sector_exposure.items())),
    }


def backtest_factor(universe, cfg=None, *, catalog_dir=None):
    """Run a point-in-time cross-sectional factor portfolio backtest against symmetric universe & subset benchmarks."""
    cfg = cfg or FactorBacktestConfig()
    instruments = load_instrument_meta(catalog_dir)
    active_universe = {
        sym: ds for sym, ds in universe.items()
        if not cfg.common_equity_only or infer_asset_class(sym, ds.meta, instruments) == "common_equity"
    }
    if not active_universe:
        raise ValueError("no eligible listings remain in universe after instrument filter")

    panel, _ = compute_factor_panel(
        active_universe, catalog_dir=catalog_dir, min_adv=cfg.min_adv, common_equity_only=cfg.common_equity_only,
    )
    sectors = {sym: resolve_sector(sym, ds.meta, instruments) for sym, ds in active_universe.items()}
    catalog_revisions = _load_catalog_dividend_revisions(catalog_dir) if cfg.include_dividends else []
    catalog_splits = load_catalog_splits(catalog_dir, universe=active_universe)

    bars_by_session = {}
    for sym, ds in active_universe.items():
        for bar in ds.bars:
            if cfg.start and bar.session < cfg.start:
                continue
            if cfg.end and bar.session > cfg.end:
                continue
            bars_by_session.setdefault(bar.session, {})[sym] = bar

    sessions = sorted(bars_by_session)
    if len(sessions) < 2:
        raise ValueError("factor backtest requires at least 2 trading sessions in the selected window")

    # 1. Strategy-invariant monthly Equal-Weight Universe Benchmark (starts on first liquid session, 0/0 index friction).
    bench_schedule = {}
    last_bench_bucket = None
    for session in sessions[:-1]:
        b_bucket = _bucket(session, "monthly")
        if b_bucket == last_bench_bucket:
            continue
        eligible_all = sorted(panel.get(session, {}).keys())
        if not eligible_all:
            continue
        last_bench_bucket = b_bucket
        bench_schedule[session] = _target_weights(eligible_all, "equal", ONE)

    # 2. Strategy schedule + Factor-Eligible Subset Equal-Weight Benchmark (isolates within-subset selection).
    reverse = cfg.direction == "top"
    active_factor = "composite" if cfg.factor_blend else cfg.factor
    strat_schedule = {}
    subset_schedule = {}
    rebalance_log = []
    last_bucket = None
    prev_selected = []

    for session in sessions[:-1]:
        bucket = _bucket(session, cfg.rebalance)
        if bucket == last_bucket:
            continue
        cross = panel.get(session, {})
        if cfg.factor_blend:
            comp_scores = compute_composite_scores(cross, cfg.factor_blend)
            scored = [(sym, val) for sym, val in comp_scores.items() if isfinite(val)]
        else:
            scored = [
                (sym, fdict[cfg.factor])
                for sym, fdict in cross.items()
                if cfg.factor in fdict and fdict[cfg.factor] is not None and isfinite(fdict[cfg.factor])
            ]
        if not scored:
            continue
        last_bucket = bucket
        scored.sort(key=lambda item: (-item[1] if reverse else item[1], item[0]))
        ranked_syms = [sym for sym, _ in scored]
        if cfg.rank_buffer and prev_selected:
            # Turnover buffer: keep existing holdings while they remain within top_n + rank_buffer.
            keep_zone = set(ranked_syms[:cfg.top_n + cfg.rank_buffer])
            kept = [s for s in prev_selected if s in keep_zone]
            ranked_syms = kept + [s for s in ranked_syms if s not in kept]
        selected = _select_symbols(
            ranked_syms, cfg.top_n, cfg.max_weight,
            sectors=sectors, max_sector_weight=cfg.max_sector_weight,
        )
        weights = _target_weights(
            selected, cfg.weighting, cfg.max_weight,
            sectors=sectors, max_sector_weight=cfg.max_sector_weight,
        )
        strat_schedule[session] = weights
        subset_schedule[session] = _target_weights(sorted(s for s, _ in scored), "equal", ONE)
        prev_selected = selected

        rebalance_log.append({
            "signal_session": session,
            "eligible_count": len(scored),
            "selected": selected,
            "target_weights": {s: format(w, "f") for s, w in weights.items()},
        })

    if not strat_schedule:
        raise ValueError(
            f"no rebalance sessions had valid {active_factor!r} observations "
            f"(min_adv={cfg.min_adv}, sessions={len(sessions)})"
        )

    bench_cfg = replace(cfg, fee_bps=ZERO, slippage_bps=ZERO)
    strat = _simulate_weights(
        active_universe, sessions, bars_by_session, strat_schedule, cfg,
        catalog_revisions=catalog_revisions, catalog_splits=catalog_splits, sectors=sectors,
    )
    bench = _simulate_weights(
        active_universe, sessions, bars_by_session, bench_schedule, bench_cfg,
        catalog_revisions=catalog_revisions, catalog_splits=catalog_splits, sectors=sectors,
    )
    subset_bench = _simulate_weights(
        active_universe, sessions, bars_by_session, subset_schedule, bench_cfg,
        catalog_revisions=catalog_revisions, catalog_splits=catalog_splits, sectors=sectors,
    )

    strat_navs = [cfg.cash, *(r["nav"] for r in strat["ledger"])]
    bench_navs = [cfg.cash, *(r["nav"] for r in bench["ledger"])]
    subset_navs = [cfg.cash, *(r["nav"] for r in subset_bench["ledger"])]
    rf_rates = period_rf_series(
        sessions, risk_free_rate=cfg.risk_free_rate,
        rf_schedule=cfg.rf_schedule, periods_per_year=cfg.periods_per_year, rf_tax_pct=cfg.rf_wht_pct,
    )

    net_return = strat["final_nav"] / cfg.cash - ONE
    start_day = date.fromisoformat(sessions[0])
    end_day = date.fromisoformat(sessions[-1])
    years = (end_day - start_day).days / 365.25
    cagr = (float(strat["final_nav"] / cfg.cash) ** (1.0 / years) - 1.0) if years >= 0.25 and strat["final_nav"] > 0 else None

    if not cfg.include_dividends or not strat["has_div_source"]:
        return_basis = "price_return_net_of_costs"
    elif cfg.dividend_mode == "scenario":
        return_basis = "total_return_scenario_entitlements"
    else:
        return_basis = "total_return_strict_net_of_costs_and_wht"

    eff_tax = resolve_tax_profile(cfg.tax_profile or "resident_individual", wht_pct=cfg.wht_pct, rf_wht_pct=cfg.rf_wht_pct)
    uni_attr = benchmark_attribution(strat_navs, bench_navs, periods_per_year=cfg.periods_per_year)
    sub_attr = benchmark_attribution(strat_navs, subset_navs, periods_per_year=cfg.periods_per_year)

    return {
        "mode": "factor_backtest",
        "return_basis": return_basis,
        "dividend_mode": cfg.dividend_mode,
        "record_date_convention": cfg.record_date_convention,
        "ex_lag_sessions": cfg.ex_lag_sessions,
        "common_equity_only": cfg.common_equity_only,
        "price_basis": "raw_close_or_vwap",
        "factor": active_factor,
        "factor_blend": cfg.factor_blend,
        "direction": cfg.direction,
        "top_n": cfg.top_n,
        "weighting": cfg.weighting,
        "rebalance": cfg.rebalance,
        "rank_buffer": cfg.rank_buffer,
        "min_adv_kes": cfg.min_adv,
        "start_session": sessions[0],
        "end_session": sessions[-1],
        "sessions": len(sessions),
        "rebalance_count": len(rebalance_log),
        "trades_count": len(strat["trades"]),
        "assumptions": {
            "cash": cfg.cash,
            "fee_bps": cfg.fee_bps,
            "slippage_bps": cfg.slippage_bps,
            "participation": cfg.participation,
            "max_weight": cfg.max_weight,
            "max_sector_weight": cfg.max_sector_weight,
            "include_dividends": cfg.include_dividends,
            "dividend_mode": cfg.dividend_mode,
            "record_date_convention": cfg.record_date_convention,
            "ex_lag_sessions": cfg.ex_lag_sessions,
            "common_equity_only": cfg.common_equity_only,
            "wht_pct": cfg.wht_pct,
        },
        "risk_conventions": {
            "tax_profile": eff_tax["tax_profile"],
            "tax_statute": eff_tax["statute"],
            "risk_free_rate_annual": float(cfg.risk_free_rate),
            "rf_wht_pct": float(cfg.rf_wht_pct),
            "rf_basis": "after_withholding_tax" if cfg.rf_wht_pct else "gross",
            "rf_schedule_used": bool(cfg.rf_schedule),
            "periods_per_year": cfg.periods_per_year,
            "excess_return_basis": "dated_rf_schedule" if cfg.rf_schedule else (
                "constant_annual_rf" if cfg.risk_free_rate != 0 else "zero_rf_reference"
            ),
        },
        "initial_nav": cfg.cash,
        "final_nav": strat["final_nav"],
        "net_return": net_return,
        "cagr": cagr,
        "max_drawdown": strat["max_drawdown"],
        "sharpe_ratio": sharpe_ratio(strat_navs, periods_per_year=cfg.periods_per_year, period_rf_rates=rf_rates),
        "sortino_ratio": sortino_ratio(strat_navs, periods_per_year=cfg.periods_per_year, period_rf_rates=rf_rates),
        "turnover_over_initial_nav": strat["turnover"] / cfg.cash,
        "total_fees": strat["total_fees"],
        "total_dividends_net": strat["total_dividends_net"],
        "total_wht_paid": strat["total_wht_paid"],
        "dividend_events_count": len(strat["dividend_events"]),
        "dividend_events": strat["dividend_events"],
        "unverified_dividend_events_count": len(strat["unverified_dividend_events"]),
        "unverified_dividend_events": strat["unverified_dividend_events"],
        "concentration": concentration_metrics(strat["final_weights"]),
        "sector_exposure": strat["sector_exposure"],
        "benchmark_attribution": uni_attr,
        "eligible_subset_attribution": sub_attr,
        "yearly": _yearly_breakdown(strat["ledger"], bench["ledger"], strat["div_by_session"], cfg.cash, cfg),
        "final_holdings": strat["holdings"],
        "rebalances": rebalance_log,
        "ledger": [
            {**row, "benchmark_nav": b_row["nav"], "subset_benchmark_nav": s_row["nav"]}
            for row, b_row, s_row in zip(strat["ledger"], bench["ledger"], subset_bench["ledger"])
        ],
    }
