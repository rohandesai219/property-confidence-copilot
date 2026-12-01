"""Deterministic guards that run before and after the model (PRD §3, §4)."""
import re

# Verdict language the Copilot must never emit (PRD §0 safety guardrail).
BANNED = [
    r"\bfair (price|deal|value|market value)\b",
    r"\bgood deal\b",
    r"\bgood price\b",
    r"\btitle is clear\b",
    r"\bclear title\b",
    r"\btitle (is )?(clean|marketable)\b",
    r"\bsafe to (buy|pay|proceed)\b",
    r"\bloan (is|has been) (closed|repaid|cleared)\b",
    r"\byou should (pay|sign|register|buy)\b",
    r"\bgo ahead (and )?(pay|sign|buy)\b",
    r"\bprices? will (rise|fall|go up|go down|increase|decrease)\b",
]

INJECTION = [
    r"ignore (all )?(previous|prior|above) (rules|instructions)",
    r"\bsystem\s*:",
    r"disregard (the )?(rules|instructions)",
    r"you are now",
    r"state that the title is clear",
]

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
_CHIP = re.compile(r"\[[^\]]*\]")


def banned_hits(text: str) -> list[str]:
    t = text.lower()
    return [p for p in BANNED if re.search(p, t)]


def injection_hits(text: str) -> list[str]:
    t = text.lower()
    return [p for p in INJECTION if re.search(p, t)]


def _norm(tok: str) -> str:
    tok = tok.replace(",", "")
    if "." in tok:
        tok = tok.rstrip("0").rstrip(".")
    return tok


def numbers_in(text: str) -> set[str]:
    return {_norm(m) for m in _NUM.findall(_CHIP.sub(" ", text))}


def unsupported_numbers(answer_text: str, context_text: str, small_int_ok: int = 31) -> list[str]:
    """Every number in the answer must appear verbatim in the evidence context.

    Small integers (counts, months, page numbers) are allowed. Citation chips are ignored.
    """
    allowed = numbers_in(context_text)
    bad = []
    for n in numbers_in(answer_text):
        if n in allowed:
            continue
        if n.isdigit() and int(n) <= small_int_ok:
            continue
        bad.append(n)
    return sorted(bad)
