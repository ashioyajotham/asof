"""Signed position values, drawdown, risk-adjusted returns, concentration, liquidity, and HAC/FDR inference."""

import csv
import json
from bisect import bisect_right
from datetime import date
from decimal import Decimal
from math import erfc, isfinite, sqrt
from pathlib import Path

KENYA_TAX_PROFILES = {
    "resident_individual": {
        "dividend_wht_pct": Decimal("5"),
        "rf_tax_pct": 15.0,
        "cgt_pct": Decimal("0"),
        "statute": (
            "Income Tax Act (Cap. 470) s. 35(1), s. 35(5), 3rd Sched. Head B & 8th Sched.: "
            "5% final WHT on listed dividends (<12.5% stake), 15% final WHT on CBK T-Bill discount/interest, "
            "0% CGT on CMA-licensed exchange share transfers."
        ),
    },
    "resident_corporate": {
        "dividend_wht_pct": Decimal("5"),
        "rf_tax_pct": 30.0,
        "cgt_pct": Decimal("0"),
        "statute": (
            "Income Tax Act (Cap. 470) s. 7(2), s. 35(5), s. 39 & 3rd Sched.: "
            "5% final WHT on portfolio dividends (<12.5% voting power); 15% WHT on CBK T-Bill interest is NOT "
            "final for companies and is credited against 30% corporate income tax; capital-account listed share "
            "transfers exempt under 8th Sched. (s. 3(2)(a)(i) trading-stock caveat applies if dealing as trader)."
        ),
    },
    "tax_exempt_fund": {
        "dividend_wht_pct": Decimal("0"),
        "rf_tax_pct": 0.0,
        "cgt_pct": Decimal("0"),
        "statute": (
            "Income Tax Act (Cap. 470) s. 20(1)(a) & 1st Sched.: "
            "CMA-registered Collective Investment Schemes and RBA-registered pension funds exempt from income tax."
        ),
    },
    "non_resident": {
        "dividend_wht_pct": Decimal("15"),
        "rf_tax_pct": 15.0,
        "cgt_pct": Decimal("0"),
        "statute": (
            "Income Tax Act (Cap. 470) s. 35(1) & 3rd Sched. Head B (non-DTA baseline): "
            "15% WHT on listed dividends, 15% final WHT on CBK T-Bill interest, 0% CGT on listed share transfers."
        ),
    },
    "gross": {
        "dividend_wht_pct": Decimal("0"),
        "rf_tax_pct": 0.0,
        "cgt_pct": Decimal("0"),
        "statute": "Pre-tax gross return reference (0% dividend WHT, 0% risk-free tax).",
    },
}


def resolve_tax_profile(profile="resident_individual", *, wht_pct=None, rf_wht_pct=None):
    """Resolve statutory Kenyan tax rates for an investor class with optional explicit overrides."""
    if profile not in KENYA_TAX_PROFILES:
        raise ValueError(f"unknown tax_profile {profile!r}; expected one of {', '.join(KENYA_TAX_PROFILES)}")
    spec = KENYA_TAX_PROFILES[profile]
    eff_div = Decimal(str(wht_pct)) if wht_pct is not None else spec["dividend_wht_pct"]
    eff_rf = float(rf_wht_pct) if rf_wht_pct is not None else float(spec["rf_tax_pct"])
    return {
        "tax_profile": profile,
        "dividend_wht_pct": eff_div,
        "rf_wht_pct": eff_rf,
        "cgt_pct": spec["cgt_pct"],
        "statute": spec["statute"],
        "overridden": (eff_div != spec["dividend_wht_pct"]) or (eff_rf != float(spec["rf_tax_pct"])),
    }


def exposures(values, nav):
    if not isfinite(nav) or nav <= 0 or any(not isfinite(v) for v in values):
        raise ValueError("exposure requires finite position values and positive NAV")
    return sum(abs(v) for v in values) / nav, sum(values) / nav


def drawdown(nav, peak):
    if peak <= 0:
        raise ValueError("drawdown requires a positive high-water mark")
    return max(0, (peak - nav) / peak)


def _period_returns(nav_series):
    values = [float(v) for v in nav_series]
    if len(values) < 3 or any(not isfinite(v) or v <= 0 for v in values):
        return None
    return [(b / a) - 1.0 for a, b in zip(values, values[1:])]


def load_rf_schedule(path):
    """Load dated annualized risk-free rates from CSV (date,annual_rate) or JSON."""
    src = Path(path)
    if not src.is_file():
        raise ValueError(f"risk-free rate schedule not found: {src}")
    rows = []
    if src.suffix.lower() == ".json":
        raw = json.loads(src.read_text(encoding="utf-8"))
        for item in raw:
            day = date.fromisoformat(str(item["date"]).strip()).isoformat()
            rate = float(item["annual_rate"])
            rows.append((day, rate))
    else:
        with src.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            for item in reader:
                day = date.fromisoformat(str(item["date"]).strip()).isoformat()
                rate = float(item["annual_rate"])
                rows.append((day, rate))
    if not rows:
        raise ValueError(f"empty risk-free rate schedule: {src}")
    for _, rate in rows:
        if not isfinite(rate) or not -0.2 < rate < 2.0:
            raise ValueError(f"invalid annualized risk-free rate in schedule: {rate}")
    rows.sort(key=lambda pair: pair[0])
    return rows


def period_rf_series(sessions, *, risk_free_rate=0.0, rf_schedule=None, periods_per_year=252, rf_tax_pct=0.0):
    """Compute per-session risk-free returns aligned with each return interval in a session list.

    rf_tax_pct applies a withholding tax to the risk-free yield (Kenyan T-Bill interest: 15% final tax for
    residents), so the hurdle is compared on the same after-tax basis as equity returns.
    """
    if not sessions:
        return []
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    if not 0.0 <= float(rf_tax_pct) < 100.0:
        raise ValueError("rf_tax_pct must be in [0, 100)")
    keep = 1.0 - float(rf_tax_pct) / 100.0
    if rf_schedule:
        days = [d for d, _ in rf_schedule]
        rates = [r for _, r in rf_schedule]
        out = []
        for sess in sessions:
            idx = bisect_right(days, sess) - 1
            ann = (rates[idx] if idx >= 0 else float(risk_free_rate)) * keep
            out.append((1.0 + ann) ** (1.0 / periods_per_year) - 1.0)
        return out
    ann = float(risk_free_rate)
    if not isfinite(ann) or ann <= -1.0:
        raise ValueError("risk_free_rate must be finite and greater than -1")
    ann *= keep
    per = (1.0 + ann) ** (1.0 / periods_per_year) - 1.0 if ann != 0.0 else 0.0
    return [per] * len(sessions)


def _excess_returns(returns, periods_per_year, risk_free_rate, period_rf_rates):
    if period_rf_rates is not None:
        if len(period_rf_rates) != len(returns):
            raise ValueError("period_rf_rates length must match return series length")
        return [r - float(rf) for r, rf in zip(returns, period_rf_rates)]
    ann = float(risk_free_rate)
    if not isfinite(ann) or ann <= -1.0:
        raise ValueError("risk_free_rate must be finite and greater than -1")
    rf_per = (1.0 + ann) ** (1.0 / periods_per_year) - 1.0 if ann != 0.0 else 0.0
    return [r - rf_per for r in returns]


def sharpe_ratio(nav_series, periods_per_year=252, risk_free_rate=0.0, period_rf_rates=None):
    """Annualized Sharpe ratio from positive NAV marks over a scalar or dated risk-free benchmark."""
    returns = _period_returns(nav_series)
    if returns is None:
        return None
    excess = _excess_returns(returns, periods_per_year, risk_free_rate, period_rf_rates)
    mean = sum(excess) / len(excess)
    variance = sum((r - mean) ** 2 for r in excess) / (len(excess) - 1)
    if variance <= 0:
        return None
    return (mean / sqrt(variance)) * sqrt(periods_per_year)


def sortino_ratio(nav_series, periods_per_year=252, risk_free_rate=0.0, period_rf_rates=None):
    """Annualized Sortino ratio using downside deviation below the risk-free hurdle."""
    returns = _period_returns(nav_series)
    if returns is None:
        return None
    excess = _excess_returns(returns, periods_per_year, risk_free_rate, period_rf_rates)
    mean = sum(excess) / len(excess)
    downside_sq = [min(0.0, r) ** 2 for r in excess]
    downside_var = sum(downside_sq) / len(excess)
    if downside_var <= 0:
        return None
    return (mean / sqrt(downside_var)) * sqrt(periods_per_year)


def newey_west_tstat(series, max_lag=None):
    """Bartlett-kernel Newey-West HAC mean, standard error, t-statistic, and two-sided p-value."""
    vals = [float(x) for x in series if x is not None and isfinite(float(x))]
    n = len(vals)
    if n < 3:
        return {"n": n, "mean": None, "hac_se": None, "t_stat": None, "p_value": None, "lags": 0}
    mean = sum(vals) / n
    centered = [v - mean for v in vals]
    lags = int(4 * ((n / 100.0) ** (2.0 / 9.0))) if max_lag is None else int(max_lag)
    lags = max(0, min(lags, n - 2))
    gamma0 = sum(c * c for c in centered) / n
    long_run = gamma0
    for k in range(1, lags + 1):
        weight = 1.0 - (k / (lags + 1.0))
        gamma_k = sum(centered[t] * centered[t - k] for t in range(k, n)) / n
        long_run += 2.0 * weight * gamma_k
    if long_run <= 0:
        long_run = gamma0
    if long_run <= 0:
        return {"n": n, "mean": mean, "hac_se": None, "t_stat": None, "p_value": None, "lags": lags}
    hac_se = sqrt(long_run / n)
    t_stat = mean / hac_se
    p_val = erfc(abs(t_stat) / sqrt(2.0))
    return {"n": n, "mean": mean, "hac_se": hac_se, "t_stat": t_stat, "p_value": p_val, "lags": lags}


def benjamini_hochberg_fdr(p_values):
    """Compute Benjamini-Hochberg FDR-adjusted q-values for a mapping of {hypothesis_id: p_value}."""
    valid = [(k, float(p)) for k, p in p_values.items() if p is not None and isfinite(float(p))]
    m = len(valid)
    out = {k: None for k in p_values}
    if m == 0:
        return out
    valid.sort(key=lambda item: item[1])
    raw_q = [min(1.0, p * m / (idx + 1)) for idx, (_, p) in enumerate(valid)]
    for i in range(m - 2, -1, -1):
        raw_q[i] = min(raw_q[i], raw_q[i + 1])
    for (key, _), q in zip(valid, raw_q):
        out[key] = q
    return out


def concentration_metrics(weights):
    """Return max absolute weight, Herfindahl-Hirschman Index (HHI), and effective position count."""
    vals = [abs(float(w)) for w in (weights.values() if isinstance(weights, dict) else weights)]
    total = sum(vals)
    if total <= 0:
        return {"max_weight": 0.0, "hhi": 0.0, "effective_positions": 0.0}
    norm = [v / total for v in vals]
    hhi = sum(w * w for w in norm)
    return {
        "max_weight": max(vals),
        "hhi": hhi,
        "effective_positions": (1.0 / hhi) if hhi > 0 else 0.0,
    }


def benchmark_attribution(portfolio_navs, benchmark_navs, periods_per_year=252):
    """Compute active return, tracking error, information ratio, and beta against a benchmark NAV series."""
    if len(portfolio_navs) != len(benchmark_navs) or len(portfolio_navs) < 3:
        return None
    p_vals = [float(v) for v in portfolio_navs]
    b_vals = [float(v) for v in benchmark_navs]
    if any(not isfinite(v) or v <= 0 for v in (*p_vals, *b_vals)):
        return None
    rp = [(b / a) - 1.0 for a, b in zip(p_vals, p_vals[1:])]
    rb = [(b / a) - 1.0 for a, b in zip(b_vals, b_vals[1:])]
    ra = [p - b for p, b in zip(rp, rb)]
    n = len(rp)
    mean_p = sum(rp) / n
    mean_b = sum(rb) / n
    mean_a = sum(ra) / n

    var_a = sum((x - mean_a) ** 2 for x in ra) / (n - 1)
    te = sqrt(var_a) * sqrt(periods_per_year) if var_a > 0 else None
    ir = (mean_a * periods_per_year) / te if te else None

    var_b = sum((x - mean_b) ** 2 for x in rb) / (n - 1)
    cov_pb = sum((p - mean_p) * (b - mean_b) for p, b in zip(rp, rb)) / (n - 1)
    beta = (cov_pb / var_b) if var_b > 0 else None

    p_ret = (p_vals[-1] / p_vals[0]) - 1.0
    b_ret = (b_vals[-1] / b_vals[0]) - 1.0
    return {
        "portfolio_return": p_ret,
        "benchmark_return": b_ret,
        "active_return": p_ret - b_ret,
        "tracking_error": te,
        "information_ratio": ir,
        "beta": beta,
    }


def days_to_exit(quantity, volumes, participation):
    """Estimated trading sessions required to liquidate a position at a given ADV participation rate."""
    qty = abs(float(quantity))
    part = float(participation)
    if qty == 0:
        return 0.0
    if not isfinite(part) or part <= 0:
        raise ValueError("participation must be positive")
    recent = [float(v) for v in volumes if isfinite(float(v)) and float(v) >= 0]
    if not recent:
        return None
    adv = sum(recent) / len(recent)
    if adv <= 0:
        return None
    return qty / (adv * part)
