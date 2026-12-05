"""Deterministic market-data hygiene, exchange-calendar, survivorship, and corporate-action auditor."""

import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from .dividends import load_corpus
from .factors import infer_asset_class, load_catalog_splits, load_instrument_meta, load_universe
from .financials import infer_period_meta, load_financials


def universe_digest(universe_dir):
    """Compute a deterministic SHA-256 digest over all ticker manifests, sessions, prices, and documents."""
    root = Path(universe_dir)
    digest = hashlib.sha256()
    files = sorted(
        p for p in root.rglob("*")
        if p.is_file() and p.name in {"manifest.json", "sessions.csv", "prices.csv", "documents.json"}
    )
    for path in files:
        rel = path.relative_to(root).as_posix()
        digest.update(rel.encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def _audit_reconciliation(root):
    path = Path(root) / "reconciliation.jsonl"
    if not path.is_file():
        return {"log_present": False, "total_records": 0, "overlap_warnings": 0, "overwrite_corrections": 0, "recent": []}
    records = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line:
            records.append(json.loads(line))
    overlaps = sum(1 for r in records if r.get("kind") == "overlap_warning")
    overwrites = sum(1 for r in records if r.get("kind") == "overwrite_correction")
    return {
        "log_present": True,
        "total_records": len(records),
        "overlap_warnings": overlaps,
        "overwrite_corrections": overwrites,
        "recent": records[-15:],
    }


def _audit_catalog(catalog_dir):
    if not catalog_dir:
        return None
    root = Path(catalog_dir)
    out = {"catalog": str(root)}
    if all((root / f"{name}.json").exists() for name in ("notices", "membership", "reference")):
        docs, groups, labels, digest = load_corpus(root, reviewed=True)
        state = {}
        for doc in sorted(docs, key=lambda d: (d["notice_date"], d["id"])):
            ev = groups[doc["id"]]["event"]
            if not ev:
                continue
            cur = state.setdefault(ev, {"symbol": doc["symbol"], "fields": {}})
            cur["fields"].update(labels[doc["id"]])
        verified_entitlement = 0
        unverified_entitlement = 0
        approved_or_paid = 0
        for ev, info in state.items():
            f = info["fields"]
            st = (f.get("status") or {}).get("value")
            amt = (f.get("amount") or {}).get("value")
            if st in {"approved", "paid"} and amt:
                approved_or_paid += 1
                if (f.get("ex_date") or {}).get("value") or (f.get("record_date") or {}).get("value"):
                    verified_entitlement += 1
                else:
                    unverified_entitlement += 1
        out["dividends"] = {
            "corpus_sha256": digest,
            "notices": len(docs),
            "events_total": len(state),
            "approved_or_paid_events": approved_or_paid,
            "verified_ex_or_record_date": verified_entitlement,
            "missing_ex_and_record_date": unverified_entitlement,
        }
    if (root / "financials.json").exists():
        rows, digest = load_financials(root)
        by_cadence = Counter()
        eps_annual = 0
        eps_non_annual = 0
        for rec in rows:
            ptype, pmonths = infer_period_meta(rec.get("period"), rec)
            by_cadence[ptype] += 1
            if "eps" in rec.get("metrics", {}):
                ep_t, ep_m = infer_period_meta(rec.get("period"), rec["metrics"]["eps"])
                if ep_m == 12 or pmonths == 12:
                    eps_annual += 1
                else:
                    eps_non_annual += 1
        out["financials"] = {
            "catalog_sha256": digest,
            "records_total": len(rows),
            "by_period_type": dict(sorted(by_cadence.items())),
            "eps_annual_12m_records": eps_annual,
            "eps_non_annual_excluded": eps_non_annual,
        }
    if (root / "splits.json").exists():
        sp = json.loads((root / "splits.json").read_text(encoding="utf-8"))
        out["splits"] = {"records_total": len(sp), "symbols": sorted({r["symbol"] for r in sp})}
    if (root / "instruments.json").exists():
        inst = json.loads((root / "instruments.json").read_text(encoding="utf-8"))
        by_cls = Counter(v.get("asset_class", "unknown") for v in inst.values())
        out["instruments"] = {"total": len(inst), "by_asset_class": dict(sorted(by_cls.items()))}
    return out


def audit_universe(universe_dir, *, catalog_dir=None, discontinuity_threshold=0.35, stale_days=5):
    """Audit calendar completeness, survivorship/membership, unrecorded split discontinuities, and catalog hygiene."""
    root = Path(universe_dir)
    universe = load_universe(root)
    digest = universe_digest(root)
    instruments = load_instrument_meta(catalog_dir)
    splits_by_sym = load_catalog_splits(catalog_dir, universe=universe)

    # 1. Infer exchange trading calendar: sessions observed across >= min(5, len(universe)) listings.
    session_counts = Counter()
    for ds in universe.values():
        for bar in ds.bars:
            session_counts[bar.session] += 1
    quorum = min(5, max(1, (len(universe) + 1) // 2))
    exchange_calendar = sorted(s for s, c in session_counts.items() if c >= quorum)
    if not exchange_calendar:
        exchange_calendar = sorted(session_counts)
    cal_set = set(exchange_calendar)
    cal_first, cal_last = exchange_calendar[0], exchange_calendar[-1]
    latest_date = date.fromisoformat(cal_last)

    # 2. Per-ticker calendar coverage, survivorship (entry/exit), stale runs, and unrecorded split scans.
    membership_years = defaultdict(lambda: {"active": set(), "entrants": [], "exits": []})
    discontinuities = []
    stale_tickers = []
    missing_session_tickers = []
    zero_volume_bars = 0
    total_bars = 0
    asset_classes = Counter()
    non_common_symbols = []

    for sym, ds in sorted(universe.items()):
        aclass = infer_asset_class(sym, ds.meta, instruments)
        asset_classes[aclass] += 1
        if aclass != "common_equity":
            non_common_symbols.append({"symbol": sym, "asset_class": aclass})
        bars = ds.bars
        total_bars += len(bars)
        first_s, last_s = bars[0].session, bars[-1].session
        first_yr, last_yr = first_s[:4], last_s[:4]

        sym_years = sorted({b.session[:4] for b in bars})
        for yr in sym_years:
            membership_years[yr]["active"].add(sym)
        if first_s > cal_first:
            membership_years[first_yr]["entrants"].append({"symbol": sym, "first_session": first_s})
        if (latest_date - date.fromisoformat(last_s)).days > stale_days:
            membership_years[last_yr]["exits"].append({"symbol": sym, "last_session": last_s})
            stale_tickers.append({"symbol": sym, "last_session": last_s, "sessions": len(bars)})

        # Check calendar gaps strictly between this listing's own first_s and last_s.
        sym_sessions = {b.session for b in bars}
        expected_span = [s for s in exchange_calendar if first_s <= s <= last_s]
        missing = [s for s in expected_span if s not in sym_sessions]
        if missing:
            missing_session_tickers.append({
                "symbol": sym,
                "expected_sessions": len(expected_span),
                "missing_count": len(missing),
                "missing_pct": round(len(missing) / len(expected_span) * 100.0, 2),
                "sample_missing": missing[:5],
            })

        # Split ex-dates recorded in dataset documents or catalog splits.json.
        known_split_days = {sp["ex_date"] for sp in splits_by_sym.get(sym, ())}

        for i, bar in enumerate(bars):
            if bar.volume <= 0:
                zero_volume_bars += 1
            if i == 0:
                continue
            prev_c = float(bars[i - 1].close)
            curr_c = float(bar.close)
            if prev_c <= 0 or curr_c <= 0:
                continue
            ret = (curr_c / prev_c) - 1.0
            if abs(ret) >= discontinuity_threshold and bar.session not in known_split_days:
                discontinuities.append({
                    "symbol": sym,
                    "asset_class": aclass,
                    "session": bar.session,
                    "prev_session": bars[i - 1].session,
                    "prev_close": format(bars[i - 1].close, "f"),
                    "close": format(bar.close, "f"),
                    "volume": format(bar.volume, "f"),
                    "pct_change": round(ret * 100.0, 2),
                    "has_recorded_split": False,
                })

    membership_summary = [
        {
            "year": yr,
            "active_tickers": len(info["active"]),
            "late_entrants_count": len(info["entrants"]),
            "early_exits_count": len(info["exits"]),
            "late_entrants": info["entrants"],
            "early_exits": info["exits"],
        }
        for yr, info in sorted(membership_years.items())
    ]

    discontinuities.sort(key=lambda item: (-abs(item["pct_change"]), item["symbol"], item["session"]))
    missing_session_tickers.sort(key=lambda item: (-item["missing_count"], item["symbol"]))

    common_discs = [d for d in discontinuities if d["asset_class"] == "common_equity"]

    return {
        "universe": str(root),
        "universe_sha256": digest,
        "tickers_total": len(universe),
        "common_equities_count": asset_classes.get("common_equity", 0),
        "non_common_instruments": non_common_symbols,
        "by_asset_class": dict(sorted(asset_classes.items())),
        "bars_total": total_bars,
        "zero_volume_bars": zero_volume_bars,
        "zero_volume_pct": round((zero_volume_bars / total_bars) * 100.0, 2) if total_bars else 0.0,
        "exchange_calendar": {
            "inferred_quorum": quorum,
            "first_session": cal_first,
            "last_session": cal_last,
            "sessions_total": len(cal_set),
            "tickers_with_calendar_gaps": len(missing_session_tickers),
            "top_gap_tickers": missing_session_tickers[:15],
        },
        "survivorship": {
            "stale_or_inactive_tickers_count": len(stale_tickers),
            "stale_or_inactive_tickers": stale_tickers,
            "membership_by_year": membership_summary,
        },
        "discontinuities": {
            "threshold_pct": round(discontinuity_threshold * 100.0, 1),
            "unexplained_count": len(discontinuities),
            "common_equity_unexplained_count": len(common_discs),
            "top_events": discontinuities[:25],
        },
        "reconciliation": _audit_reconciliation(root),
        "catalog_audit": _audit_catalog(catalog_dir),
    }
