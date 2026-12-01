"""Data store.

Demo mode loads synthetic sales rows into an in-memory SQLite database so price
filtering is real SQL (swap for Postgres + pgvector + RLS in production; see
README "Going to production"). Case documents are scoped by case_id that the
caller resolves from session state, never from user input.
"""
import json
import sqlite3
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"


@lru_cache(maxsize=1)
def _sales_payload() -> dict:
    return json.loads((DATA / "sales.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _mmr_payload() -> dict:
    p = DATA / "sales_mmr.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"societies": [], "rows": []}


SOCIETY_META = {"Nilgiri CHS": "Thane (W)"}


def societies() -> list[dict]:
    """Societies with at least one registered-sale row, with locality and row count."""
    meta = {**SOCIETY_META, **{m["society"]: m["locality"] for m in _mmr_payload()["societies"]}}
    counts: dict[str, int] = {}
    for r in _sales_payload()["rows"] + _mmr_payload()["rows"]:
        counts[r["society"]] = counts.get(r["society"], 0) + 1
    return [{"society": s, "locality": meta.get(s, ""), "sales": n} for s, n in sorted(counts.items())]


def extract_date() -> str:
    return _sales_payload()["extract_date"]


@lru_cache(maxsize=1)
def sales_db() -> sqlite3.Connection:
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute(
        """CREATE TABLE sales (
            society TEXT, building TEXT, flat TEXT, carpet_sqft INTEGER,
            price_inr INTEGER, reg_no TEXT PRIMARY KEY, reg_date TEXT, sro TEXT)"""
    )
    con.executemany(
        "INSERT INTO sales VALUES (:society,:building,:flat,:carpet_sqft,:price_inr,:reg_no,:reg_date,:sro)",
        _sales_payload()["rows"] + _mmr_payload()["rows"],
    )
    con.commit()
    return con


_CASES = {"demo-b702": "case_demo.json"}


@lru_cache(maxsize=8)
def load_case(case_id: str) -> dict:
    if case_id not in _CASES:
        raise PermissionError("Unknown or unauthorised case")
    return json.loads((DATA / _CASES[case_id]).read_text(encoding="utf-8"))


def page_text(case: dict, doc_id: str, page: int) -> str:
    for d in case["documents"]:
        if d["id"] == doc_id:
            for p in d["pages"]:
                if p["page"] == page:
                    return " ".join(p["clauses"])
    return ""
