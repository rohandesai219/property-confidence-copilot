"""Framework-agnostic request handlers shared by the FastAPI app (Vercel) and the stdlib dev server."""
import time
from collections import defaultdict, deque

from . import check as checker
from . import pipeline, store

DEMO_CASE = "demo-b702"   # public demo: every visitor sees the same read-only sample case
RATE = 20                 # requests per IP per minute (per serverless instance)
_hits: dict[str, deque] = defaultdict(deque)


def rate_limited(ip: str) -> bool:
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE:
        return True
    q.append(now)
    return False


def session_case_id(_request_cookies: dict | None = None) -> str:
    # Production: resolve from the authenticated session + Postgres RLS (PRD §3). Never from the request body.
    return DEMO_CASE


def chat(payload: dict, ip: str = "-") -> tuple[int, dict]:
    if rate_limited(ip):
        return 429, {"error": "Too many requests. Please wait a minute."}
    q = str((payload or {}).get("question", "")).strip()
    if not q:
        return 400, {"error": "Ask a question."}
    return 200, pipeline.answer(q, session_case_id())


def societies() -> tuple[int, dict]:
    return 200, {"societies": store.societies(), "info_as_of": store.extract_date()}


def check(payload: dict, ip: str = "-") -> tuple[int, dict]:
    if rate_limited(ip):
        return 429, {"error": "Too many requests. Please wait a minute."}
    return checker.check_flat(payload)


def report() -> tuple[int, dict]:
    return 200, pipeline.report(session_case_id())


def brief() -> tuple[int, dict]:
    return 200, pipeline.lawyer_brief(session_case_id())


def health() -> tuple[int, dict]:
    import os
    return 200, {"ok": True, "llm": bool(os.environ.get("ANTHROPIC_API_KEY")),
                 "embeddings": bool(os.environ.get("VOYAGE_API_KEY")), "model": pipeline.MODEL}
