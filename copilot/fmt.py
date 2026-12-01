"""Indian-number formatting helpers. All money math happens in code, never in the LLM."""
from datetime import date


def inr(n: float) -> str:
    """12823650 -> '₹1,28,23,650' (Indian digit grouping)."""
    n = int(round(n))
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return ("-" if n < 0 else "") + "₹" + s


def crore(n: float) -> str:
    return f"₹{n / 1e7:.2f} crore"


def lakh(n: float) -> str:
    return f"₹{n / 1e5:.1f} lakh"


def num(n: float) -> str:
    """Plain Indian-grouped number without the rupee sign."""
    return inr(n).replace("₹", "")


def nice_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return d.strftime("%d %b %Y").lstrip("0")
