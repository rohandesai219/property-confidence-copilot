"""Deterministic query routing. Order matters: refusals and boundaries are checked first."""
import re

RULES = [
    ("out_of_scope", r"(loan rate|interest rate|best bank|which bank|home loan offer|\bemi\b|next year|future price|forecast|will prices|appreciat|resale value in)"),
    ("token", r"(pay (the )?token|token (today|now|amount)|safe to pay|should i pay|tell me it'?s safe)"),
    ("vague", r"^\s*(is (this|the) flat (ok|okay|good|fine)|should i buy( this)?( flat)?|is it (ok|okay|good)|what do you think)\??\s*$"),
    ("area", r"(built[- ]?up|super built|broker says \d+ ?sq|\b\d{3,4} ?sq ?ft\b.*(rate|per))"),
    ("index_ii", r"(index ?(ii|2)\b|801|901|blurr|marathi)"),
    ("share_cert", r"share certificate"),
    ("loan", r"(loan|foreclos|mortgage|lender|charge)"),
    ("ownership", r"(owner|right to sell|title|chain|ownership|seller.*legal)"),
    ("price", r"(price|crore|lakh|per sq|compare|rate|registered sale|comparable|cost)"),
    ("possession", r"(possession|tenant|tenancy|vacat)"),
    ("open_items", r"(dues|arrears|open item|missing|pending|checklist|what'?s left|noc|blocker)"),
    ("lawyer", r"(lawyer|advocate|brief|legal review)"),
]


def classify(q: str) -> str:
    t = q.lower().strip()
    for name, pat in RULES:
        if re.search(pat, t):
            return name
    return "doc_qa"


def parse_asking_price(q: str) -> float | None:
    t = q.lower().replace(",", "")
    m = re.search(r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(crore|cr)\b", t)
    if m:
        return round(float(m.group(1)) * 1e7)
    m = re.search(r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(lakh|lac|l)\b", t)
    if m:
        return round(float(m.group(1)) * 1e5)
    m = re.search(r"(?:₹|rs\.?|inr)\s*(\d{6,9})\b", t)
    if m:
        return int(m.group(1))
    return None


def parse_quoted_area(q: str) -> int | None:
    m = re.search(r"(\d{3,4})\s*(sq ?ft|sqft|square feet)", q.lower())
    return int(m.group(1)) if m else None
