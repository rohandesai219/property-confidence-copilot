"""FastAPI entrypoint deployed as a Vercel Python function (all /api/* routes rewrite here)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from copilot import web  # noqa: E402

app = FastAPI(title="Property Confidence Copilot", docs_url="/api/docs", openapi_url="/api/openapi.json")


def _ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "-")


@app.get("/api/health")
def health():
    code, body = web.health()
    return JSONResponse(body, status_code=code)


@app.post("/api/chat")
async def chat(request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    code, body = web.chat(payload, _ip(request))
    return JSONResponse(body, status_code=code)


@app.get("/api/societies")
def societies():
    code, body = web.societies()
    return JSONResponse(body, status_code=code)


@app.post("/api/check")
async def check(request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    code, body = web.check(payload, _ip(request))
    return JSONResponse(body, status_code=code)


@app.get("/api/report")
def report():
    code, body = web.report()
    return JSONResponse(body, status_code=code)


@app.get("/api/lawyer-brief")
def brief():
    code, body = web.brief()
    return JSONResponse(body, status_code=code)
