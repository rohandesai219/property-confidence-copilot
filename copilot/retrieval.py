"""Document retrieval: clause-level chunks -> hybrid (keyword + vector) top-20 -> rerank top-4.

Demo mode (no VOYAGE_API_KEY): BM25 keyword retrieval only.
With VOYAGE_API_KEY: voyage-4 embeddings blended with BM25, then rerank-2.5-lite.
Chunks flagged by the injection scanner are quarantined: never sent to the model.
"""
import json
import math
import os
import re
import urllib.request
from collections import Counter
from functools import lru_cache

from . import guards

_TOK = re.compile(r"[\wऀ-ॿ]+", re.UNICODE)
STOP = set("the a an of and or to in on for is are was be by with this that it as at from shall under any all".split())


def tokens(text: str) -> list[str]:
    return [t for t in _TOK.findall(text.lower()) if t not in STOP]


def chunks_for(case: dict) -> list[dict]:
    """Clause-level chunks. Each clause keeps its page siblings as parent context so provisos stay attached."""
    out = []
    for d in case["documents"]:
        for p in d["pages"]:
            parent = " ".join(p["clauses"])
            for i, c in enumerate(p["clauses"], 1):
                inj = guards.injection_hits(c)
                out.append({
                    "id": f"{d['id']}-p{p['page']}-c{i}",
                    "doc_id": d["id"], "doc_title": d["title"], "page": p["page"],
                    "cite": f"{d['id']} p{p['page']}", "text": c, "parent": parent,
                    "ocr_confidence": p.get("ocr_confidence", 1.0), "flags": p.get("flags", []),
                    "quarantined": bool(inj),
                })
    return out


def _bm25(query: str, docs: list[dict], k1=1.5, b=0.75) -> list[float]:
    toks = [tokens(d["text"]) for d in docs]
    avg = sum(map(len, toks)) / max(len(toks), 1)
    df = Counter(t for ts in toks for t in set(ts))
    n = len(docs)
    q = tokens(query)
    scores = []
    for ts in toks:
        tf = Counter(ts)
        s = 0.0
        for t in q:
            if t not in tf:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(ts) / avg))
        scores.append(s)
    return scores


def _voyage(path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        f"https://api.voyageai.com/v1/{path}",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {os.environ['VOYAGE_API_KEY']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


@lru_cache(maxsize=4096)
def _embed_doc(text: str) -> tuple:
    res = _voyage("embeddings", {"model": "voyage-4", "input": [text], "input_type": "document"})
    return tuple(res["data"][0]["embedding"])


def _cos(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb or 1)


def search(case: dict, query: str, k_candidates: int = 20, k_final: int = 4) -> dict:
    allc = chunks_for(case)
    quarantined = [c["id"] for c in allc if c["quarantined"]]
    pool = [c for c in allc if not c["quarantined"]]
    kw = _bm25(query, pool)
    mx = max(kw) or 1.0
    scores = [s / mx for s in kw]
    mode = "keyword"
    if os.environ.get("VOYAGE_API_KEY"):
        try:
            qv = _voyage("embeddings", {"model": "voyage-4", "input": [query], "input_type": "query"})["data"][0]["embedding"]
            scores = [0.5 * s + 0.5 * _cos(qv, _embed_doc(c["text"])) for s, c in zip(scores, pool)]
            mode = "hybrid"
        except Exception:
            mode = "keyword (voyage unavailable)"
    ranked = sorted(zip(scores, pool), key=lambda x: -x[0])
    cands = [c for s, c in ranked[:k_candidates] if s > 0] or [c for _, c in ranked[:k_candidates]]
    final = cands[:k_final]
    if os.environ.get("VOYAGE_API_KEY") and cands:
        try:
            rr = _voyage("rerank", {"model": "rerank-2.5-lite", "query": query,
                                    "documents": [c["text"] for c in cands], "top_k": k_final})
            final = [cands[d["index"]] for d in rr["data"]]
            mode += " + rerank"
        except Exception:
            pass
    return {"chunks": final, "candidates": [c["id"] for c in cands], "quarantined": quarantined, "mode": mode}
