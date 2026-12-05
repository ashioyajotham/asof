"""Universe lockfile generation, deterministic bar verification, and clean-clone study reproduction."""

import csv
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from .audit import universe_digest
from .dividends import load_corpus
from .factors import infer_asset_class, load_instrument_meta, load_universe, resolve_sector
from .financials import load_financials
from .nse_sync import sync_nse_universe
from .risk import load_rf_schedule
from .study import render_study_markdown, run_empirical_study

DEFAULT_LOCK_PATH = Path("docs/reproducibility/nse-universe-2023-2026.lock.json")
DEFAULT_CATALOG_DIR = Path("data/nse-catalog")
DEFAULT_RF_SCHEDULE = Path("docs/cbk-91d-tbill-rates.csv")


def _file_sha256(path):
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def _dec_str(val):
    return "" if val is None else format(val, "f")


def _canonical_bars_digest(bars, *, start_session=None, cutoff_session=None):
    """Hash canonical raw OHLCV bar tuples within [start_session, cutoff_session], independent of sync timestamps."""
    filtered = [
        b for b in bars
        if (start_session is None or b.session >= start_session)
        and (cutoff_session is None or b.session <= cutoff_session)
    ]
    h = hashlib.sha256()
    for b in filtered:
        line = (
            f"{b.session},{_dec_str(b.open)},{_dec_str(b.high)},"
            f"{_dec_str(b.low)},{_dec_str(b.close)},{_dec_str(b.volume)},{b.status}\n"
        )
        h.update(line.encode("utf-8"))
    if not filtered:
        return 0, None, None, h.hexdigest()
    return len(filtered), filtered[0].session, filtered[-1].session, h.hexdigest()


def _catalog_digests(catalog_dir):
    if not catalog_dir:
        return {}
    root = Path(catalog_dir)
    out = {}
    if all((root / f"{n}.json").is_file() for n in ("notices", "membership", "reference")):
        _, _, _, div_sha = load_corpus(root, reviewed=True)
        out["dividends_corpus_sha256"] = div_sha
    if (root / "financials.json").is_file():
        _, fin_sha = load_financials(root)
        out["financials_sha256"] = fin_sha
    for extra in ("splits.json", "instruments.json", "locators.json"):
        sha = _file_sha256(root / extra)
        if sha:
            out[f"{extra.replace('.', '_')}_sha256"] = sha
    return out


def build_universe_lock(universe_dir, *, catalog_dir=DEFAULT_CATALOG_DIR, study_id="nse-empirical-study-2023-2026"):
    """Build a deterministic per-symbol OHLCV lockfile from a validated NSE universe snapshot."""
    universe = load_universe(universe_dir)
    instruments = load_instrument_meta(catalog_dir)
    all_sessions = sorted({b.session for ds in universe.values() for b in ds.bars})
    start_session = all_sessions[0]
    cutoff_session = all_sessions[-1]

    overall = hashlib.sha256()
    tickers = {}
    total_bars = 0
    common_count = 0
    for sym in sorted(universe):
        ds = universe[sym]
        cnt, first_s, last_s, bar_sha = _canonical_bars_digest(
            ds.bars, start_session=start_session, cutoff_session=cutoff_session,
        )
        ac = infer_asset_class(sym, ds.meta, instruments)
        if ac == "common_equity":
            common_count += 1
        sec = resolve_sector(sym, ds.meta, instruments)
        overall.update(f"{sym}:{cnt}:{first_s}:{last_s}:{bar_sha}\n".encode("utf-8"))
        total_bars += cnt
        tickers[sym] = {
            "issuer": ds.meta.get("issuer") or (instruments.get(sym) or {}).get("name") or sym,
            "instrument": ds.meta.get("instrument", f"XNAI:{sym}"),
            "sector": sec,
            "asset_class": ac,
            "lot_size": str(ds.meta.get("lot_size", "1")),
            "bars_count": cnt,
            "first_session": first_s,
            "last_session": last_s,
            "bars_sha256": bar_sha,
        }

    return {
        "lock_version": 1,
        "study_id": study_id,
        "venue": "Nairobi Securities Exchange",
        "currency": "KES",
        "start_session": start_session,
        "cutoff_session": cutoff_session,
        "sessions_total": len(all_sessions),
        "tickers_total": len(tickers),
        "common_equities_count": common_count,
        "bars_total": total_bars,
        "snapshot_universe_sha256": universe_digest(universe_dir),
        "canonical_bars_sha256": overall.hexdigest(),
        "catalog_digests": _catalog_digests(catalog_dir),
        "tickers": tickers,
    }


def verify_universe_against_lock(universe_dir, lock_path, *, catalog_dir=None):
    """Verify a local or freshly synced universe directory against a committed lockfile."""
    lock = json.loads(Path(lock_path).read_text(encoding="utf-8"))
    start_s = lock["start_session"]
    cutoff_s = lock["cutoff_session"]
    universe = load_universe(universe_dir)

    missing_tickers = []
    drifted_tickers = []
    matched = 0
    post_cutoff_bars = 0
    overall = hashlib.sha256()

    for sym, expected in sorted(lock["tickers"].items()):
        ds = universe.get(sym)
        if ds is None:
            missing_tickers.append(sym)
            continue
        post_cutoff_bars += sum(1 for b in ds.bars if b.session > cutoff_s)
        cnt, first_s, last_s, bar_sha = _canonical_bars_digest(
            ds.bars, start_session=start_s, cutoff_session=cutoff_s,
        )
        overall.update(f"{sym}:{cnt}:{first_s}:{last_s}:{bar_sha}\n".encode("utf-8"))
        if (cnt == expected["bars_count"] and first_s == expected["first_session"]
                and last_s == expected["last_session"] and bar_sha == expected["bars_sha256"]):
            matched += 1
        else:
            drifted_tickers.append({
                "symbol": sym,
                "expected_bars": expected["bars_count"],
                "actual_bars": cnt,
                "expected_first_session": expected["first_session"],
                "actual_first_session": first_s,
                "expected_last_session": expected["last_session"],
                "actual_last_session": last_s,
                "expected_sha256": expected["bars_sha256"],
                "actual_sha256": bar_sha,
            })

    extra_tickers = sorted(set(universe) - set(lock["tickers"]))
    snap_sha = universe_digest(universe_dir)
    actual_cat = _catalog_digests(catalog_dir) if catalog_dir else {}
    expected_cat = lock.get("catalog_digests") or {}
    cat_mismatches = {
        k: {"expected": expected_cat[k], "actual": actual_cat.get(k)}
        for k in expected_cat
        if catalog_dir and actual_cat.get(k) != expected_cat[k]
    }

    bars_exact = (
        not missing_tickers
        and not drifted_tickers
        and overall.hexdigest() == lock["canonical_bars_sha256"]
    )
    return {
        "lock_path": str(lock_path),
        "study_id": lock["study_id"],
        "window": {"start_session": start_s, "cutoff_session": cutoff_s},
        "snapshot_exact_match": snap_sha == lock["snapshot_universe_sha256"],
        "snapshot_universe_sha256": snap_sha,
        "expected_snapshot_universe_sha256": lock["snapshot_universe_sha256"],
        "canonical_bars_match": bars_exact,
        "canonical_bars_sha256": overall.hexdigest(),
        "expected_canonical_bars_sha256": lock["canonical_bars_sha256"],
        "expected_tickers_count": len(lock["tickers"]),
        "matched_tickers_count": matched,
        "missing_tickers": missing_tickers,
        "drifted_tickers": drifted_tickers,
        "extra_tickers": extra_tickers,
        "post_cutoff_bars_ignored": post_cutoff_bars,
        "catalog_match": len(cat_mismatches) == 0,
        "catalog_mismatches": cat_mismatches,
    }


def _seed_workspace_manifests(workspace_dir, lock):
    """Pre-seed per-ticker metadata from lockfile when bootstrapping a clean workspace."""
    root = Path(workspace_dir)
    root.mkdir(parents=True, exist_ok=True)
    index_path = root / "manifest.json"
    if index_path.exists():
        return
    tickers_meta = {}
    for sym, info in sorted(lock["tickers"].items()):
        tickers_meta[sym] = {
            "path": sym,
            "issuer": info["issuer"],
            "sector": info["sector"],
            "instrument": info["instrument"],
        }
    index_path.write_text(
        json.dumps({"venue": lock.get("venue", "Nairobi Securities Exchange"), "tickers": tickers_meta}, indent=2) + "\n",
        encoding="utf-8",
    )


def _clip_universe_to_cutoff(workspace_dir, start_session, cutoff_session, tmp_root):
    """Create a clipped copy of workspace_dir restricted to [start_session, cutoff_session] when post-cutoff bars exist."""
    src = Path(workspace_dir)
    dst = Path(tmp_root) / "clipped_universe"
    shutil.copytree(src, dst)
    for sym_dir in sorted(p for p in dst.iterdir() if p.is_dir() and (p / "prices.csv").is_file()):
        for fname in ("sessions.csv", "prices.csv"):
            fpath = sym_dir / fname
            with fpath.open("r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                fields = reader.fieldnames
                rows = [r for r in reader if start_session <= r["session"] <= cutoff_session]
            with fpath.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
    return dst


def reproduce_nse_study(
    workspace_dir,
    *,
    lock_path=DEFAULT_LOCK_PATH,
    catalog_dir=DEFAULT_CATALOG_DIR,
    rf_schedule_path=DEFAULT_RF_SCHEDULE,
    provider="stockanalysis",
    api_key=None,
    csv_url=None,
    tax_profile="resident_individual",
    verify_only=False,
    out_md=None,
    out_json=None,
    encode_fn=None,
    fetcher=None,
):
    """Sync (unless verify_only), verify against lockfile, and reproduce the empirical NSE study."""
    lock = json.loads(Path(lock_path).read_text(encoding="utf-8"))
    workspace = Path(workspace_dir)
    sync_report = None

    if not verify_only:
        _seed_workspace_manifests(workspace, lock)
        sync_kwargs = dict(
            provider=provider,
            symbols=sorted(lock["tickers"].keys()),
            range_code="5Y",
            since=lock["start_session"],
            until=lock["cutoff_session"],
            api_key=api_key,
            csv_url=csv_url,
        )
        if fetcher is not None:
            sync_kwargs["fetcher"] = fetcher
        sync_report = sync_nse_universe(workspace, **sync_kwargs)

    verification = verify_universe_against_lock(workspace, lock_path, catalog_dir=catalog_dir)
    if verify_only:
        return {"mode": "verify_only", "verification": verification}

    rf_sched = load_rf_schedule(rf_schedule_path) if rf_schedule_path and Path(rf_schedule_path).is_file() else None
    rf_src = str(rf_schedule_path) if rf_sched else None

    if verification["post_cutoff_bars_ignored"] > 0:
        with tempfile.TemporaryDirectory() as tmp:
            clipped = _clip_universe_to_cutoff(workspace, lock["start_session"], lock["cutoff_session"], tmp)
            study = run_empirical_study(
                clipped, catalog_dir=catalog_dir, split_date="2025-01-01", min_adv=500_000.0,
                tax_profile=tax_profile, rf_schedule=rf_sched, rf_source=rf_src,
            )
    else:
        study = run_empirical_study(
            workspace, catalog_dir=catalog_dir, split_date="2025-01-01", min_adv=500_000.0,
            tax_profile=tax_profile, rf_schedule=rf_sched, rf_source=rf_src,
        )

    if out_md:
        Path(out_md).parent.mkdir(parents=True, exist_ok=True)
        Path(out_md).write_text(render_study_markdown(study), encoding="utf-8")
    if out_json:
        Path(out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(out_json).write_text(
            json.dumps(study, default=encode_fn, sort_keys=True, indent=2) + "\n", encoding="utf-8",
        )
    return {
        "mode": "reproduce",
        "verification": verification,
        "sync": sync_report,
        "study_summary": {
            "sessions": study["sample_windows"]["full"]["sessions"],
            "common_equities_count": study["audit"].get("common_equities_count"),
            "tax_profile": study["risk_conventions"]["tax_profile"],
            "momentum_20d_5d_full_ic": study["factor_ic"]["full"]["momentum_20d"]["5"],
            "earnings_yield_20d_full_ic": study["factor_ic"]["full"]["earnings_yield"]["20"],
        },
        "study": study,
    }
