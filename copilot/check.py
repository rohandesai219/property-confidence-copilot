"""'Check a flat': price check for any society in the (mock) registered-sales feed.

The buyer supplies society, carpet area and asking price. SQL filters comparables and code
computes every rate and gap, exactly like the B-702 sample case. Output uses the same
answer shape as /api/chat so the UI renders it the same way.
"""
import time

from . import guards, price, store
from .fmt import crore, inr, lakh, nice_date, num

MIN_SQFT, MAX_SQFT = 150, 5000
MAX_ASK = 100 * 10_000_000  # ₹100 crore

NOT_CHECKED = [
    "Seller's papers, ownership chain and society dues (use the sample case to see paper checks)",
    "Physical condition, floor, view and parking",
    "Market valuation (this is a comparison, not a valuation)",
]


def _rel(pct: float, what: str) -> str:
    if pct == 0:
        return f"level with {what}"
    return f"{abs(pct)}% {'above' if pct > 0 else 'below'} {what}"


def _bad(msg: str) -> tuple[int, dict]:
    return 400, {"error": msg}


def validate(payload: dict) -> tuple[dict | None, str | None]:
    payload = payload or {}
    known = {s["society"] for s in store.societies()}
    society = str(payload.get("society", "")).strip()
    if society not in known:
        return None, "Pick a society from the list."
    try:
        carpet = float(payload.get("carpet_sqft"))
    except (TypeError, ValueError):
        return None, "Enter the carpet area in sq ft (from the agreement)."
    if not MIN_SQFT <= carpet <= MAX_SQFT:
        return None, f"Carpet area should be between {MIN_SQFT} and {MAX_SQFT} sq ft."
    try:
        asking = float(payload.get("asking_inr"))
    except (TypeError, ValueError):
        return None, "Enter the asking price."
    if not 100_000 <= asking <= MAX_ASK:
        return None, "Asking price looks off. Enter it in lakh, e.g. 138 for ₹1.38 crore."
    flat = str(payload.get("flat", "")).strip()[:20] or None
    return {"society": society, "carpet": carpet, "asking": asking, "flat": flat}, None


def check_flat(payload: dict) -> tuple[int, dict]:
    t0 = time.perf_counter()
    inp, err = validate(payload)
    if err:
        return _bad(err)
    soc, carpet, asking, flat = inp["society"], inp["carpet"], inp["asking"], inp["flat"]
    carpet_s = f"{carpet:g}"
    pc = price.price_check(soc, carpet, asking, flat=flat)
    rows = pc["rows"]
    label = f"{flat}, {soc}" if flat else soc
    you = {"kind": "case", "text": f"You entered: {label}, {carpet_s} sq ft carpet, asking {inr(asking)}"}
    sources = {"Your input": you, **{r["reg_no"]: {"kind": "sale", **r} for r in rows + pc["outliers"]}}
    base = {
        "lawyer_review": False, "not_checked": NOT_CHECKED, "info_as_of": nice_date(store.extract_date()),
        "sources": sources, "options": None,
    }
    ask_rate = int(round(asking / carpet))
    if pc["count"] < 3:
        resp = {**base, "state": "Unable to verify",
                "answer": (f"Unable to verify from the records currently available. Only {pc['count']} registered sale(s) in {soc} "
                           f"from the last 24 months are close to {carpet_s} sq ft carpet, which is too few to compare against."),
                "evidence": [{"text": f"Your asking price works out to ₹{num(ask_rate)}/sq ft of carpet area", "cite": "Your input"}]
                + [{"text": f"{r['flat']}: {r['carpet_sqft']} sq ft, ₹{num(r['rate_psf'])}/sq ft, registered {nice_date(r['reg_date'])}", "cite": r["reg_no"]} for r in rows],
                "still_open": ["Check the carpet area is from the agreement, not the broker's built-up figure",
                               "Ask the broker for registration numbers of recent sales in this society"],
                "next_step": "Try the carpet area from the agreement, or check a nearby society separately.",
                "checked": [f"Registered sales in {soc}, last {pc['window_months']} months, carpet area within ±25%"],
                "table": rows}
    else:
        side = "below" if pc["gap_to_max_inr"] >= 0 else "above"
        resp = {**base, "state": "Supported",
                "answer": (f"The asking price works out to ₹{num(ask_rate)}/sq ft of carpet area. "
                           f"The {pc['count']} registered sales in {soc} from the last 24 months range from ₹{num(pc['min_rate'])} to ₹{num(pc['max_rate'])}/sq ft, "
                           f"so the ask is {_rel(pc['gap_vs_max_pct'], 'the highest')} and {_rel(pc['gap_vs_median_pct'], 'the median')} (₹{num(pc['median_rate'])}/sq ft). "
                           "This is a comparison, not a valuation."),
                "evidence": [{"text": f"Asking {crore(asking)} on {carpet_s} sq ft carpet area = ₹{num(ask_rate)}/sq ft", "cite": "Your input"}]
                + [{"text": f"{r['flat']}: {r['carpet_sqft']} sq ft carpet, {inr(r['price_inr'])} = ₹{num(r['rate_psf'])}/sq ft, registered {nice_date(r['reg_date'])}", "cite": r["reg_no"]} for r in rows]
                + [{"text": f"At the highest registered rate (₹{num(pc['max_rate'])}/sq ft), {carpet_s} sq ft comes to {inr(pc['value_at_max_rate'])}, which is {lakh(abs(pc['gap_to_max_inr']))} {side} the asking price", "cite": None}]
                + [{"text": f"Excluded as outlier (more than 25% from the society median): {r['flat']} at ₹{num(r['rate_psf'])}/sq ft", "cite": r["reg_no"]} for r in pc["outliers"]],
                "still_open": ["Floor, view, renovation and parking differ flat to flat and are not reflected in these rates",
                               "Use the carpet area from the agreement, not the broker's built-up figure"],
                "next_step": "If you negotiate, you can quote these registration numbers to the broker or seller.",
                "checked": [f"{pc['count']} registered sales in {soc}, last {pc['window_months']} months, carpet area within ±25%"],
                "table": rows}
    text = " ".join([resp["answer"], resp["next_step"]] + [e["text"] for e in resp["evidence"]])
    if guards.banned_hits(text):  # defensive: deterministic text should never trip this
        return 500, {"error": "Answer failed safety checks."}
    resp["summary"] = {"society": soc, "flat": flat, "carpet_sqft": carpet, "asking_inr": asking, "asking_rate": ask_rate,
                       "count": pc["count"], "gap_vs_max_pct": pc.get("gap_vs_max_pct"), "state": resp["state"]}
    resp["trace"] = {"query_class": "check_flat", "sql_rows": pc["count"], "model": "deterministic",
                     "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
    return 200, resp
