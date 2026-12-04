"""Offline end-to-end tests for the reproducible empirical factor study runner (`asof study`)."""

from datetime import date, timedelta
from decimal import Decimal
from math import sin

from asof.cli import get_parser, run as run_cli
from asof.dividends import promote_filing
from asof.nse_pricelist import import_nse_universe
from asof.study import render_study_markdown


def _build_two_year_universe(tmp_path):
    csv_path = tmp_path / "nse_2yr.csv"
    lines = ["Date,Code,Name,Day Low,Day High,Day Price,Previous,Volume"]
    specs = [
        ("SCOM", "Safaricom", 20.0, 0.004, 4_000_000),
        ("EQTY", "Equity Group", 45.0, 0.002, 2_000_000),
        ("KCB", "KCB Group", 35.0, 0.0005, 1_500_000),
        ("EABL", "EABL", 160.0, -0.001, 500_000),
    ]
    days = []
    cur = date(2024, 10, 1)
    while len(days) < 110:
        if cur.weekday() < 5:
            days.append(cur)
        cur += timedelta(days=1)
    for s_idx, (code, name, p0, drift, vol) in enumerate(specs):
        prev = p0
        for idx, d in enumerate(days):
            wiggle = 1.0 + 0.04 * sin(idx * 0.45 + s_idx * 1.7)
            price = round(p0 * ((1.0 + drift) ** idx) * wiggle, 2)
            lines.append(f"{d.isoformat()},{code},{name},{round(price*0.99,2)},{round(price*1.01,2)},{price},{prev},{vol}")
            prev = price
    csv_path.write_text("\n".join(lines) + "\n")
    uni_dir = tmp_path / "universe"
    import_nse_universe(csv_path, uni_dir)
    return uni_dir, days


def test_asof_study_end_to_end_hac_fdr_is_oos_and_markdown(tmp_path):
    uni_dir, days = _build_two_year_universe(tmp_path)
    cat_dir = tmp_path / "catalog"
    promote_filing({
        "symbol": "SCOM", "source": "https://example.test/scom.pdf", "pdf_sha256": "s1",
        "events": [{
            "event_id": "ev1",
            "fields": {
                "status": {"value": "approved", "citations": [{"page": 1, "quote": "approved final dividend KES 1.00"}]},
                "amount": {"value": "1.00", "citations": [{"page": 1, "quote": "approved final dividend KES 1.00"}]},
                "currency": {"value": "KES", "citations": [{"page": 1, "quote": "approved final dividend KES 1.00"}]},
                "record_date": {"value": days[40].isoformat(), "citations": [{"page": 1, "quote": "approved final dividend KES 1.00"}]},
                "payment_date": {"value": days[45].isoformat(), "citations": [{"page": 1, "quote": "approved final dividend KES 1.00"}]},
                "distribution_type": {"value": "final", "citations": [{"page": 1, "quote": "approved final dividend KES 1.00"}]},
                "period": {"value": "2024", "citations": [{"page": 1, "quote": "approved final dividend KES 1.00"}]},
            },
        }],
    }, days[35].isoformat(), cat_dir)

    rf_csv = tmp_path / "rf.csv"
    rf_csv.write_text("date,annual_rate\n2024-01-01,0.14\n2025-01-01,0.10\n")
    md_out = tmp_path / "study.md"
    json_out = tmp_path / "study.json"

    rep = run_cli(get_parser().parse_args([
        "study",
        "--universe", str(uni_dir),
        "--catalog", str(cat_dir),
        "--split-date", "2025-01-01",
        "--min-adv", "0",
        "--rf-schedule", str(rf_csv),
        "--out-md", str(md_out),
        "--out-json", str(json_out),
    ]))

    assert rep["study"] == "asof_empirical_factor_study"
    assert rep["audit"]["universe_sha256"]
    assert rep["risk_conventions"]["rf_schedule_used"] is True
    assert rep["sample_windows"]["in_sample"]["sessions"] > 20
    assert rep["sample_windows"]["out_of_sample"]["sessions"] > 20
    mom20 = rep["factor_ic"]["full"]["momentum_20d"]["5"]
    assert mom20["evaluated_sessions"] > 10
    assert mom20["hac_lags"] == 4
    assert mom20["fdr_q_value"] is not None
    assert md_out.is_file() and json_out.is_file()
    md_text = md_out.read_text(encoding="utf-8")
    assert "Newey-West HAC" in md_text
    assert "Benjamini-Hochberg FDR" in md_text
    assert "Excess Sharpe (RF)" in md_text
    assert render_study_markdown(rep) == md_text
