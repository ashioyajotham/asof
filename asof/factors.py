"""Point-in-time cross-sectional factor computation, Spearman Rank-IC, and NSE universe snapshots."""
from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from math import isfinite, sqrt
from pathlib import Path
import json

from .data import load_dataset
from .dividends import NAIROBI, load_corpus
from .financials import infer_period_meta, load_financials
from .risk import days_to_exit

FACTOR_NAMES = ("momentum_20d", "momentum_60d", "liquidity_adv20", "dividend_yield", "earnings_yield")
MAX_EPS_AGE_DAYS = 450
NON_COMMON_SECTORS = frozenset({"Exchange Traded Funds", "Real Estate Investment Trusts"})
NON_COMMON_TICKERS = frozenset({"GLD", "SMWF", "ALP", "LAPR", "KPLC-P4", "KPLC-P7", "HFCK-R"})


def load_instrument_meta(catalog_dir):
    """Load optional instrument classification & sector metadata from catalog_dir/instruments.json."""
    if not catalog_dir:
        return {}
    path = Path(catalog_dir) / "instruments.json"
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {str(k).upper(): v for k, v in raw.items()}


def infer_asset_class(symbol, ds_meta=None, instruments=None):
    """Classify a listing as common_equity vs non-common (etf, reit, preference, rights)."""
    sym = str(symbol).upper()
    if instruments and sym in instruments and instruments[sym].get("asset_class"):
        return instruments[sym]["asset_class"]
    if ds_meta and ds_meta.get("asset_class"):
        return ds_meta["asset_class"]
    sector = (ds_meta or {}).get("sector") or ""
    if sector in NON_COMMON_SECTORS:
        return "etf" if "Exchange Traded" in sector else "reit"
    if sym.endswith("-R"):
        return "rights"
    if "-P" in sym:
        return "preference"
    if sym in NON_COMMON_TICKERS:
        return "non_common"
    return "common_equity"


def resolve_sector(symbol, ds_meta=None, instruments=None):
    """Resolve canonical sector preferring explicit dataset sector, falling back to catalog instruments.json."""
    sym = str(symbol).upper()
    sec = (ds_meta or {}).get("sector")
    if sec and sec != "Unclassified":
        return sec
    if instruments and sym in instruments and instruments[sym].get("sector"):
        return instruments[sym]["sector"]
    return sec or "Unclassified"


def load_catalog_splits(catalog_dir, universe=None):
    """Index approved stock splits & bonus issues by symbol with strict point-in-time availability."""
    by_sym = defaultdict(dict)
    if universe:
        for sym, ds in universe.items():
            for doc in ds.documents:
                if "split" not in doc:
                    continue
                act = doc["split"]
                if act.get("status") != "approved":
                    continue
                sid = str(act["id"])
                by_sym[sym.upper()][sid] = {
                    "id": sid,
                    "symbol": sym.upper(),
                    "available": doc["available_at"],
                    "avail_day": doc["available_at"].date().isoformat(),
                    "ex_date": act["ex_date"],
                    "numerator": float(act["numerator"]),
                    "denominator": float(act["denominator"]),
                }
    if catalog_dir:
        path = Path(catalog_dir) / "splits.json"
        if path.is_file():
            for act in json.loads(path.read_text(encoding="utf-8")):
                if act.get("status") != "approved":
                    continue
                sym = str(act["symbol"]).upper()
                sid = str(act["id"])
                nday = date.fromisoformat(act["notice_date"])
                avail = datetime.combine(nday + timedelta(days=1), time.min, NAIROBI)
                by_sym[sym][sid] = {
                    "id": sid,
                    "symbol": sym,
                    "available": avail,
                    "avail_day": (nday + timedelta(days=1)).isoformat(),
                    "ex_date": act["ex_date"],
                    "numerator": float(act["numerator"]),
                    "denominator": float(act["denominator"]),
                }
    return {sym: sorted(items.values(), key=lambda x: (x["ex_date"], x["id"])) for sym, items in by_sym.items()}


def _split_multiplier_between(splits, earlier_day, current_day, as_of_time):
    """Cumulative share-count multiplier (num/den) for splits with earlier_day < ex_date <= current_day visible at as_of_time."""
    if not splits or earlier_day >= current_day:
        return 1.0
    mult = 1.0
    for sp in splits:
        if sp["available"] <= as_of_time and earlier_day < sp["ex_date"] <= current_day:
            if sp["denominator"] > 0:
                mult *= sp["numerator"] / sp["denominator"]
    return mult


def load_universe(root):
    """Load all validated datasets from a universe directory (via manifest.json or subdirectories)."""
    base = Path(root)
    index_path = base / "manifest.json"
    datasets = {}
    if index_path.exists():
        meta = json.loads(index_path.read_text(encoding="utf-8"))
        for sym, info in sorted(meta.get("tickers", {}).items()):
            datasets[sym.upper()] = load_dataset(base / info["path"])
    else:
        for child in sorted(base.iterdir()):
            if child.is_dir() and (child / "manifest.json").exists():
                datasets[child.name.upper()] = load_dataset(child)
    if not datasets:
        raise ValueError(f"no valid datasets found in universe directory: {base}")
    return datasets


def _average_ranks(values):
    """Assign 1-based average ranks with exact tie handling."""
    indexed = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i
        while j + 1 < len(indexed) and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg
        i = j + 1
    return ranks


def spearman_rank_ic(xs, ys):
    """Exact Spearman rank correlation coefficient between two equal-length sequences."""
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    rx = _average_ranks(xs)
    ry = _average_ranks(ys)
    n = len(rx)
    mx = sum(rx) / n
    my = sum(ry) / n
    dx = [v - mx for v in rx]
    dy = [v - my for v in ry]
    vx = sum(v * v for v in dx)
    vy = sum(v * v for v in dy)
    if vx <= 0 or vy <= 0:
        return None
    return sum(a * b for a, b in zip(dx, dy)) / sqrt(vx * vy)


def _index_dividends(catalog_dir):
    """Index dividend disclosures by symbol in Nairobi disclosure-clock order (zero look-ahead)."""
    if not catalog_dir:
        return {}
    root = Path(catalog_dir)
    if not all((root / f"{name}.json").exists() for name in ("notices", "membership", "reference")):
        return {}
    docs, groups, labels, _ = load_corpus(root, reviewed=True)
    by_sym = defaultdict(list)
    for doc in sorted(docs, key=lambda d: (d["notice_date"], d["id"])):
        key = doc["id"]
        event = groups[key]["event"]
        if not event:
            continue
        nday = date.fromisoformat(doc["notice_date"])
        available = datetime.combine(nday + timedelta(days=1), time.min, NAIROBI)
        by_sym[doc["symbol"].upper()].append((available, nday, event, labels[key]))
    return by_sym


def _trailing_dividend_per_share(events_list, as_of_time, session_day, splits=None):
    """Sum latest approved/paid per-share dividends disclosed within trailing 365 days, normalized for intervening splits."""
    if not events_list:
        return None
    state = {}
    for available, nday, event, fields in events_list:
        if available > as_of_time:
            break
        cur = state.setdefault(event, {"notice_date": nday, "fields": {}})
        cur["notice_date"] = nday
        cur["fields"].update(fields)
    window_start = session_day - timedelta(days=365)
    curr_iso = session_day.isoformat()
    total = 0.0
    found = False
    for info in state.values():
        f = info["fields"]
        status = (f.get("status") or {}).get("value")
        amount = (f.get("amount") or {}).get("value")
        if status in {"approved", "paid"} and amount and window_start < info["notice_date"] <= session_day:
            ref_day = (f.get("record_date") or {}).get("value") or info["notice_date"].isoformat()
            mult = _split_multiplier_between(splits, ref_day, curr_iso, as_of_time)
            total += float(amount) / mult
            found = True
    return total if found else None


def _period_year(period):
    text = str(period or "")
    for idx in range(len(text) - 3):
        chunk = text[idx:idx + 4]
        if chunk.isdigit() and chunk.startswith("20"):
            return int(chunk)
    return None


def _index_eps(catalog_dir):
    """Index point-in-time EPS disclosures with normalized reporting cadence (annual/H1/Q3/Q1) and basis."""
    if not catalog_dir:
        return {}
    root = Path(catalog_dir)
    if not (root / "financials.json").exists():
        return {}
    rows, _ = load_financials(root)
    by_sym = defaultdict(list)
    for rec in sorted(rows, key=lambda r: (r["notice_date"], r["id"])):
        eps_item = rec.get("metrics", {}).get("eps")
        if not eps_item:
            continue
        nday = date.fromisoformat(rec["notice_date"])
        available = datetime.combine(nday + timedelta(days=1), time.min, NAIROBI)
        ptype, pmonths = infer_period_meta(rec.get("period"), eps_item)
        if ptype == "unknown" and rec.get("period_type"):
            ptype, pmonths = infer_period_meta(rec.get("period"), rec)
        year = _period_year(rec.get("period") or eps_item.get("period"))
        basis = eps_item.get("eps_basis") or "unknown"
        prior_val = float(eps_item["prior_value"]) if eps_item.get("prior_value") is not None else None
        by_sym[rec["symbol"].upper()].append({
            "available": available,
            "notice_day": nday,
            "year": year,
            "period_type": ptype,
            "period_months": pmonths,
            "eps_basis": basis,
            "value": float(eps_item["value"]),
            "prior_value": prior_val,
        })
    for items in by_sym.values():
        items.sort(key=lambda item: (item["available"], item["notice_day"]))
    return dict(by_sym)


def _latest_eps(eps_records, as_of_time, session_day, *, max_age_days=MAX_EPS_AGE_DAYS, splits=None):
    """Return comparable 12-month annualized or verified TTM EPS strictly visible as of close_time.

    Never mixes raw 6-month interim H1, 9-month Q3, 3-month Q1, or unknown-cadence EPS with 12-month annual EPS.
    Adjusts pre-split EPS for any visible stock splits occurring after the EPS disclosure date.
    """
    if not eps_records:
        return None
    curr_iso = session_day.isoformat()
    annual_by_year = {}
    h1_by_year = {}
    latest_annual = None
    latest_h1 = None
    for rec in eps_records:
        if rec["available"] > as_of_time:
            break
        if rec["period_months"] == 12:
            if rec["year"] is not None:
                annual_by_year[rec["year"]] = rec
            latest_annual = rec
        elif rec["period_months"] == 6 and rec["year"] is not None:
            h1_by_year[rec["year"]] = rec
            latest_h1 = rec

    # Priority 1: Verified TTM = FY(Y-1) + H1(Y) - H1(Y-1) when an H1 newer than latest annual is visible.
    if latest_h1 is not None and (latest_annual is None or latest_h1["available"] > latest_annual["available"]):
        y = latest_h1["year"]
        fy_prev = annual_by_year.get(y - 1)
        h1_prev_val = latest_h1["prior_value"]
        if h1_prev_val is None and (y - 1) in h1_by_year:
            h1_prev_val = h1_by_year[y - 1]["value"]
        if fy_prev is not None and h1_prev_val is not None:
            if (session_day - latest_h1["notice_day"]).days <= max_age_days:
                m_fy = _split_multiplier_between(splits, fy_prev["notice_day"].isoformat(), curr_iso, as_of_time)
                m_h1 = _split_multiplier_between(splits, latest_h1["notice_day"].isoformat(), curr_iso, as_of_time)
                return (fy_prev["value"] / m_fy) + ((latest_h1["value"] - h1_prev_val) / m_h1)

    # Priority 2: Latest annual (12-month) EPS within staleness window.
    if latest_annual is not None:
        if (session_day - latest_annual["notice_day"]).days <= max_age_days:
            mult = _split_multiplier_between(splits, latest_annual["notice_day"].isoformat(), curr_iso, as_of_time)
            return latest_annual["value"] / mult
    return None


def compute_factor_panel(universe, *, catalog_dir=None, min_adv=0.0, require_trade=False, common_equity_only=True):
    """Compute strictly point-in-time cross-sectional factors keyed by session -> symbol -> factor dict.

    require_trade=True drops zero-volume (stale-price) signal days from the cross-section.
    common_equity_only=True excludes ETFs, REITs, preference shares, and tradable rights from equity cross-sections.
    """
    div_idx = _index_dividends(catalog_dir)
    eps_idx = _index_eps(catalog_dir)
    instruments = load_instrument_meta(catalog_dir)
    splits_by_sym = load_catalog_splits(catalog_dir, universe=universe)
    panel = defaultdict(dict)
    closes_by_sym = {}

    for sym, dataset in sorted(universe.items()):
        if common_equity_only and infer_asset_class(sym, dataset.meta, instruments) != "common_equity":
            continue
        bars = dataset.bars
        closes = [float(b.close) for b in bars]
        turnovers = [float(b.close * b.volume) for b in bars]
        sym_splits = splits_by_sym.get(sym)
        closes_by_sym[sym] = {b.session: (i, closes[i]) for i, b in enumerate(bars)}
        for i, bar in enumerate(bars):
            adv_window = turnovers[max(0, i - 19):i + 1]
            adv20 = sum(adv_window) / len(adv_window) if adv_window else 0.0
            if min_adv > 0 and adv20 < min_adv:
                continue
            if require_trade and bar.volume <= 0:
                continue
            row = {"liquidity_adv20": adv20}
            if i >= 20 and closes[i - 20] > 0:
                m20 = _split_multiplier_between(sym_splits, bars[i - 20].session, bar.session, bar.close_time)
                row["momentum_20d"] = (closes[i] * m20 / closes[i - 20]) - 1.0
            if i >= 60 and closes[i - 60] > 0:
                m60 = _split_multiplier_between(sym_splits, bars[i - 60].session, bar.session, bar.close_time)
                row["momentum_60d"] = (closes[i] * m60 / closes[i - 60]) - 1.0
            if closes[i] > 0:
                sess_day = date.fromisoformat(bar.session)
                dps = _trailing_dividend_per_share(div_idx.get(sym), bar.close_time, sess_day, splits=sym_splits)
                if dps is not None:
                    row["dividend_yield"] = dps / closes[i]
                eps = _latest_eps(eps_idx.get(sym), bar.close_time, sess_day, splits=sym_splits)
                if eps is not None:
                    row["earnings_yield"] = eps / closes[i]
            panel[bar.session][sym] = row
    return panel, closes_by_sym


def parse_factor_blend(spec):
    """Parse a composite factor blend spec ('dividend_yield:0.5,momentum_20d:-0.5' or dict)."""
    if spec is None:
        return None
    if isinstance(spec, str):
        raw = spec.strip()
        if not raw:
            return None
        parsed = {}
        for part in raw.split(","):
            piece = part.strip()
            if not piece:
                continue
            if ":" not in piece:
                raise ValueError(f"invalid factor blend item {piece!r}; expected 'factor:weight'")
            name, weight_str = piece.split(":", 1)
            name = name.strip()
            weight = float(weight_str.strip())
            parsed[name] = parsed.get(name, 0.0) + weight
    elif isinstance(spec, dict):
        parsed = {str(k).strip(): float(v) for k, v in spec.items()}
    else:
        raise ValueError("factor blend must be a mapping or 'factor:weight,...' string")
    if not parsed:
        return None
    for name, weight in parsed.items():
        if name not in FACTOR_NAMES:
            raise ValueError(f"unknown factor {name!r} in blend; expected one of {', '.join(FACTOR_NAMES)}")
        if not isfinite(weight) or weight == 0:
            raise ValueError(f"blend weight for {name!r} must be finite and non-zero")
    return parsed


def compute_composite_scores(cross, blend):
    """Compute cross-sectional percentile-rank weighted composite scores for tickers with all blend factors."""
    if not blend or not cross:
        return {}
    syms = sorted(
        sym for sym, fdict in cross.items()
        if all(f in fdict and fdict[f] is not None and isfinite(fdict[f]) for f in blend)
    )
    if not syms:
        return {}
    n = len(syms)
    total_abs = sum(abs(w) for w in blend.values())
    scores = {sym: 0.0 for sym in syms}
    for fname, weight in blend.items():
        vals = [cross[sym][fname] for sym in syms]
        ranks = _average_ranks(vals)
        for sym, rk in zip(syms, ranks):
            pct = (rk - 0.5) / n
            scores[sym] += (weight / total_abs) * pct
    return scores


def evaluate_factors(universe, *, catalog_dir=None, horizons=(1, 5, 20), min_adv=0.0, blend=None, common_equity_only=True):
    """Evaluate cross-sectional factors (and optional composite blend) using Spearman Rank-IC and spreads."""
    parsed_blend = parse_factor_blend(blend)
    panel, closes_by_sym = compute_factor_panel(
        universe, catalog_dir=catalog_dir, min_adv=min_adv, common_equity_only=common_equity_only,
    )
    bar_closes = {sym: [float(b.close) for b in ds.bars] for sym, ds in universe.items()}
    bar_times = {sym: [b.close_time for b in ds.bars] for sym, ds in universe.items()}
    bar_sessions = {sym: [b.session for b in ds.bars] for sym, ds in universe.items()}
    splits_by_sym = load_catalog_splits(catalog_dir, universe=universe)
    sessions = sorted(panel)

    factor_list = list(FACTOR_NAMES)
    if parsed_blend:
        for session in sessions:
            comp = compute_composite_scores(panel[session], parsed_blend)
            for sym, val in comp.items():
                panel[session][sym]["composite"] = val
        factor_list.append("composite")

    results = {}
    for factor in factor_list:
        by_horizon = {}
        for h in horizons:
            ics, spreads, sizes = [], [], []
            for session in sessions:
                pairs = []
                for sym, fdict in panel[session].items():
                    fval = fdict.get(factor)
                    if fval is None or not isfinite(fval):
                        continue
                    idx, c0 = closes_by_sym[sym][session]
                    series = bar_closes[sym]
                    if idx + h >= len(series) or c0 <= 0:
                        continue
                    mult = _split_multiplier_between(
                        splits_by_sym.get(sym), session, bar_sessions[sym][idx + h], bar_times[sym][idx + h],
                    )
                    fwd_ret = ((series[idx + h] * mult) / c0) - 1.0
                    if isfinite(fwd_ret):
                        pairs.append((fval, fwd_ret))
                if len(pairs) < 3:
                    continue
                xs = [p[0] for p in pairs]
                ys = [p[1] for p in pairs]
                ic = spearman_rank_ic(xs, ys)
                if ic is None:
                    continue
                ics.append(ic)
                sizes.append(len(pairs))
                ordered = sorted(pairs, key=lambda p: p[0])
                k = max(1, len(ordered) // 3)
                bottom = sum(p[1] for p in ordered[:k]) / k
                top = sum(p[1] for p in ordered[-k:]) / k
                spreads.append(top - bottom)
            if not ics:
                by_horizon[str(h)] = {
                    "evaluated_sessions": 0, "avg_universe_size": 0.0,
                    "mean_ic": None, "ic_std": None, "ic_ir": None, "hit_rate": None, "mean_spread": None,
                }
            else:
                n = len(ics)
                mean_ic = sum(ics) / n
                var_ic = sum((v - mean_ic) ** 2 for v in ics) / (n - 1) if n > 1 else 0.0
                std_ic = sqrt(var_ic) if var_ic > 0 else None
                by_horizon[str(h)] = {
                    "evaluated_sessions": n,
                    "avg_universe_size": sum(sizes) / n,
                    "mean_ic": mean_ic,
                    "ic_std": std_ic,
                    "ic_ir": (mean_ic / std_ic) if std_ic else None,
                    "hit_rate": sum(1 for v in ics if v > 0) / n,
                    "mean_spread": sum(spreads) / len(spreads),
                }
        results[factor] = by_horizon
    out = {
        "tickers": sorted(universe),
        "sessions": len(sessions),
        "horizons": list(horizons),
        "min_adv_kes": float(min_adv),
        "factors": results,
    }
    if parsed_blend:
        out["blend"] = parsed_blend
    return out


def universe_snapshot(universe, *, catalog_dir=None, stale_days=5, position_kes=100000.0):
    """Build a multi-ticker NSE Market & Liquidity Board summary as of each listing's latest session."""
    div_idx = _index_dividends(catalog_dir)
    eps_idx = _index_eps(catalog_dir)
    latest_overall = max(date.fromisoformat(ds.bars[-1].session) for ds in universe.values())
    rows = []
    for sym, ds in sorted(universe.items()):
        bars = ds.bars
        last = bars[-1]
        close = float(last.close)
        tail = bars[-20:]
        vols = [float(b.volume) for b in tail]
        adv_shares = sum(vols) / len(vols) if vols else 0.0
        adv_kes = sum(float(b.close * b.volume) for b in tail) / len(tail) if tail else 0.0
        qty_for_pos = position_kes / close if close > 0 else 0.0
        dte = days_to_exit(qty_for_pos, vols, 0.01) if qty_for_pos > 0 else None
        last_day = date.fromisoformat(last.session)
        stale = (latest_overall - last_day).days > stale_days or float(last.volume) <= 0
        dps = _trailing_dividend_per_share(div_idx.get(sym), last.close_time, last_day)
        eps = _latest_eps(eps_idx.get(sym), last.close_time, last_day)
        rows.append({
            "symbol": sym,
            "instrument": ds.meta["instrument"],
            "issuer": ds.meta["issuer"],
            "sector": ds.meta.get("sector") or "Unclassified",
            "currency": ds.meta["currency"],
            "sessions": len(bars),
            "latest_session": last.session,
            "close": format(last.close, "f"),
            "price_type": last.price_type,
            "volume": format(last.volume, "f"),
            "adv20_shares": adv_shares,
            "adv20_kes": adv_kes,
            "days_to_exit_100k": dte,
            "stale": stale,
            "dividend_yield": (dps / close) if (dps is not None and close > 0) else None,
            "earnings_yield": (eps / close) if (eps is not None and close > 0) else None,
        })
    return {"as_of_session": latest_overall.isoformat(), "tickers_count": len(rows), "rows": rows}
