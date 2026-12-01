"""US1 price check. Deterministic: SQL filters, code computes rates and gaps.

The LLM never selects comparables or does arithmetic (PRD §1, §3).
"""
from statistics import median

from . import store

WINDOW_MONTHS = 24
AREA_BAND = 0.25      # comparables within ±25% of subject carpet area
OUTLIER_BAND = 0.25   # exclude rows >25% off society median rate (PRD §4)


def comparables(society: str, carpet_sqft: float, exclude_flat: str | None = None) -> dict:
    con = store.sales_db()
    as_of = store.extract_date()
    sql = """
        SELECT society, flat, carpet_sqft, price_inr, reg_no, reg_date, sro,
               CAST(ROUND(price_inr * 1.0 / carpet_sqft) AS INTEGER) AS rate_psf
        FROM sales
        WHERE society = :society
          AND reg_date >= date(:as_of, :window)
          AND carpet_sqft BETWEEN :lo AND :hi
          AND (:exclude IS NULL OR flat <> :exclude)
        ORDER BY reg_date DESC
    """
    params = {
        "society": society,
        "as_of": as_of,
        "window": f"-{WINDOW_MONTHS} months",
        "lo": carpet_sqft * (1 - AREA_BAND),
        "hi": carpet_sqft * (1 + AREA_BAND),
        "exclude": exclude_flat,
    }
    rows = [dict(r) for r in con.execute(sql, params)]
    kept, outliers = rows, []
    if len(rows) >= 3:
        med = median(r["rate_psf"] for r in rows)
        kept = [r for r in rows if abs(r["rate_psf"] - med) / med <= OUTLIER_BAND]
        outliers = [r for r in rows if r not in kept]
    return {"rows": kept, "outliers": outliers, "as_of": as_of, "window_months": WINDOW_MONTHS}


def price_check(society: str, carpet_sqft: float, asking_inr: float | None, flat: str | None = None) -> dict:
    comp = comparables(society, carpet_sqft, exclude_flat=flat)
    rows = comp["rows"]
    out = {**comp, "count": len(rows), "carpet_sqft": carpet_sqft, "asking_inr": asking_inr}
    if not rows:
        return out
    rates = [r["rate_psf"] for r in rows]
    out["min_rate"], out["max_rate"] = min(rates), max(rates)
    out["median_rate"] = int(round(median(rates)))
    if asking_inr:
        ask_rate = int(round(asking_inr / carpet_sqft))
        out["asking_rate"] = ask_rate
        out["gap_vs_max_pct"] = round((ask_rate - out["max_rate"]) / out["max_rate"] * 100, 1)
        out["gap_vs_median_pct"] = round((ask_rate - out["median_rate"]) / out["median_rate"] * 100, 1)
        out["value_at_max_rate"] = int(round(out["max_rate"] * carpet_sqft))
        out["gap_to_max_inr"] = int(round(asking_inr - out["value_at_max_rate"]))
    return out
