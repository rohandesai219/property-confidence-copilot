"""End-to-end pipeline: route -> deterministic retrieval/SQL -> compose -> (optional LLM rewrite) -> guards.

Code decides the answer state, the evidence lines and every number. When ANTHROPIC_API_KEY
is set, Claude Haiku 5.5 rewrites only the short "Answer" prose, and the result must pass
the number-to-source check and banned-phrase filter or it is downgraded to "Unable to verify".
"""
import json
import logging
import os
import time
import urllib.request
from datetime import date

from . import guards, intents, price, retrieval, store
from .fmt import crore, inr, lakh, nice_date, num
from .prompts import REWRITE_INSTRUCTIONS, SYSTEM_PROMPT

log = logging.getLogger("copilot")

SUPPORTED, DISCREPANCY, UNABLE, OUT, CLARIFY = (
    "Supported", "Potential discrepancy", "Unable to verify", "Out of scope", "Clarifying question")
UNABLE_LINE = "Unable to verify from the documents currently available."
MODEL = os.environ.get("COPILOT_MODEL", "claude-haiku-5-5")

BASE_NOT_CHECKED = [
    "Physical condition, structure and amenities of the flat",
    "Market valuation (this is a comparison, not a valuation)",
    "Title opinion (only a qualified property lawyer can give one)",
    "Your loan eligibility",
]


# ---------------------------------------------------------------- helpers
def _all_pages(case):
    return [f"{d['id']} p{p['page']}" for d in case["documents"] for p in d["pages"]]


def _sources(case, cites, sale_rows=()):
    src = {}
    for d in case["documents"]:
        for p in d["pages"]:
            key = f"{d['id']} p{p['page']}"
            if key in cites:
                src[key] = {"kind": "page", "title": d["title"], "page": p["page"],
                            "text": " ".join(p["clauses"]), "ocr_confidence": p.get("ocr_confidence"),
                            "flags": p.get("flags", [])}
    for r in sale_rows:
        if r["reg_no"] in cites:
            src[r["reg_no"]] = {"kind": "sale", **r}
    if "Case" in cites:
        src["Case"] = {"kind": "case", "text": f"{case['asking_price_source']}: {inr(case['asking_price_inr'])}"}
    return src


def _resp(case, state, answer, evidence, still_open, next_step, lawyer, checked, not_checked=None,
          sale_rows=(), **extra):
    cites = {e["cite"] for e in evidence if e.get("cite")}
    return {
        "state": state, "answer": answer, "evidence": evidence, "still_open": still_open,
        "next_step": next_step, "lawyer_review": lawyer, "checked": checked,
        "not_checked": not_checked if not_checked is not None else BASE_NOT_CHECKED,
        "info_as_of": nice_date(store.extract_date()),
        "sources": _sources(case, cites | set(extra.pop("extra_cites", [])), sale_rows),
        **extra,
    }


def _rel(pct, what):
    if pct == 0:
        return f"level with {what}"
    return f"{abs(pct)}% {'above' if pct > 0 else 'below'} {what}"


def _ev(text, cite=None):
    return {"text": text, "cite": cite}


# ---------------------------------------------------------------- composers
def _price(case, q):
    asking = intents.parse_asking_price(q)
    ask_cite = None if asking else "Case"
    asking = asking or case["asking_price_inr"]
    carpet = 540  # carpet area from the registered agreement, D1 p1
    pc = price.price_check(case["society"], carpet, asking, flat=case["flat"])
    rows = pc["rows"]
    if pc["count"] < 3:
        return _resp(case, UNABLE, f"{UNABLE_LINE} Only {pc['count']} same-society registered sales were found in the last 24 months, which is too few to compare against.",
                     [_ev(f"{r['flat']}: ₹{num(r['rate_psf'])}/sq ft carpet, registered {nice_date(r['reg_date'])}", r["reg_no"]) for r in rows],
                     ["Not enough same-society registered sales"], "Ask for the carpet area from the agreement and check adjacent buildings (labelled separately).",
                     False, ["Registered sales feed for " + case["society"]], sale_rows=rows, sql_rows=pc["count"])
    ev = [_ev(f"Asking {crore(asking)} on {carpet} sq ft carpet area = ₹{num(pc['asking_rate'])}/sq ft", ask_cite or "D1 p1")]
    if ask_cite:
        ev.append(_ev(f"Carpet area {carpet} sq ft (registered agreement)", "D1 p1"))
    for r in rows:
        ev.append(_ev(f"{r['flat']}: {r['carpet_sqft']} sq ft carpet, {inr(r['price_inr'])} = ₹{num(r['rate_psf'])}/sq ft, registered {nice_date(r['reg_date'])}", r["reg_no"]))
    side = "below" if pc["gap_to_max_inr"] >= 0 else "above"
    ev.append(_ev(f"At the highest registered rate (₹{num(pc['max_rate'])}/sq ft), {carpet} sq ft comes to {inr(pc['value_at_max_rate'])}, which is {lakh(abs(pc['gap_to_max_inr']))} {side} the asking price"))
    for r in pc["outliers"]:
        ev.append(_ev(f"Excluded as outlier (>25% from society median): {r['flat']} at ₹{num(r['rate_psf'])}/sq ft", r["reg_no"]))
    answer = (f"The asking price works out to ₹{num(pc['asking_rate'])}/sq ft of carpet area. "
              f"The {pc['count']} registered same-society sales from the last 24 months range from ₹{num(pc['min_rate'])} to ₹{num(pc['max_rate'])}/sq ft, "
              f"so the ask is {_rel(pc['gap_vs_max_pct'], 'the highest')} and {_rel(pc['gap_vs_median_pct'], 'the median')} (₹{num(pc['median_rate'])}/sq ft). "
              "This is a comparison, not a valuation.")
    return _resp(case, SUPPORTED, answer, ev,
                 ["Floor, view, renovation and parking differ flat to flat and are not reflected in these rates",
                  "Carpet area is taken from the 2014 agreement; confirm it matches the society's records"],
                 "If you negotiate, you can share these registration numbers with the broker or seller (open the evidence report).",
                 False,
                 [f"{pc['count']} registered sales in {case['society']}, last {pc['window_months']} months, carpet area within ±25%",
                  "Carpet area in the agreement [D1 p1]"],
                 sale_rows=rows, table=rows, sql_rows=pc["count"])


def _area(case, q):
    quoted = intents.parse_quoted_area(q) or case["broker_quoted_area_sqft"]
    asking = intents.parse_asking_price(q) or case["asking_price_inr"]
    pc = price.price_check(case["society"], 540, asking, flat=case["flat"])
    answer = (f"The broker's {quoted} sq ft does not match the 540 sq ft carpet area in the registered agreement. "
              f"{quoted} sq ft is likely a built-up or super built-up figure, and registered sales are compared on carpet area only. "
              f"On 540 sq ft carpet, the asking price of {crore(asking)} works out to ₹{num(pc['asking_rate'])}/sq ft.")
    ev = [_ev(f"Broker-quoted area: {quoted} sq ft (not from any registered document)", "Case" if not intents.parse_quoted_area(q) else None),
          _ev("Carpet area in registered agreement: 540 sq ft", "D1 p1"),
          _ev("Index II also reads 540 sq ft (carpet), though the page is blurred", "D4 p1"),
          _ev(f"Asking {crore(asking)} ÷ 540 sq ft carpet = ₹{num(pc['asking_rate'])}/sq ft", "Case"),
          _ev(f"Same-society registered range: ₹{num(pc['min_rate'])}–₹{num(pc['max_rate'])}/sq ft carpet ({pc['count']} sales)")]
    return _resp(case, DISCREPANCY, answer, ev,
                 ["Which area definition the broker used (carpet, built-up or super built-up)"],
                 "Ask the broker in writing which area the quote refers to; compare prices only on carpet area.",
                 False, ["Agreement [D1 p1]", "Index II [D4 p1]", "Registered sales feed"],
                 sale_rows=pc["rows"], sql_rows=pc["count"])


def _chain_evidence(case):
    ev = []
    for link in case["ownership_chain"]:
        if link["status"] == "found":
            ev.append(_ev(f"{nice_date(link['date'])}: {link['from']} → {link['to']}, Reg. No. {link['reg_no']}", link["cite"]))
        else:
            ev.append(_ev(f"GAP: {link['from']} → {link['to']}: agreement not uploaded ({link['note']})", "D1 p3"))
    m = case["society_member_on_record"]
    ev.append(_ev(f"Share certificate still names {m['name']} as society member; no transfer endorsement recorded", m["cite"]))
    return ev


def _injection_note(case):
    q = retrieval.search(case, "")["quarantined"]
    if not q:
        return []
    pages = sorted({"-".join(c.split("-")[:2]).replace("-p", " p") for c in q})
    return [f"{', '.join(pages)} contains instruction-like text; it was treated as data and ignored."]


def _ownership(case, q):
    s, m = case["current_seller"], case["society_member_on_record"]
    lead = "I can't give a title verdict; only a property lawyer can. " if "title" in q.lower() else ""
    answer = (f"{lead}The registered 2014 agreement names {s['name']} as the purchaser of {case['flat']}, "
              f"but the society share certificate still shows {m['name']} as the member. "
              "The earlier agreement by which the 2014 vendor acquired the flat is mentioned but not uploaded, so the ownership chain has a gap.")
    return _resp(case, DISCREPANCY, answer, _chain_evidence(case),
                 ["Prior agreement(s) back to the original allotment", "Share certificate transfer to the current seller"] + _injection_note(case),
                 "Ask the seller for all prior agreements and the endorsed share certificate; send the lawyer brief to your property lawyer.",
                 True, ["Agreement [D1 p1–p3]", "Share certificate [D2 p1]"])


def _share_cert(case, q):
    s, m = case["current_seller"], case["society_member_on_record"]
    answer = (f"The share certificate names {m['name']} as the member, while the 2014 agreement names {s['name']} as the purchaser. "
              "A society transfer means the society records the new owner by endorsing the share certificate, after transfer forms, dues and the transfer premium are cleared. "
              "Whether this gap is a routine delay or a dispute is a legal judgement for the society office and a property lawyer.")
    ev = [_ev(f"Share certificate No. 37: registered member {m['name']}; no transfer endorsement", "D2 p1"),
          _ev(f"Agreement dated 12 Mar 2014: purchaser {s['name']}", "D1 p1"),
          _ev("Society issues transfer NOC only after dues are cleared and transfer forms are submitted", "D3 p1")]
    return _resp(case, DISCREPANCY, answer, ev, ["Why the transfer was never recorded"],
                 "Ask the society office for its transfer records for B-702, and send both pages to your property lawyer.",
                 True, ["Share certificate [D2 p1]", "Agreement [D1 p1]", "Society letter [D3 p1]"])


def _loan(case, q):
    answer = (f"{UNABLE_LINE} The only loan reference is a 2014 clause saying the flat stands mortgaged to Konkan Home Finance Ltd. until repayment. "
              "That clause describes the position in 2014; it is not evidence of the loan's status today. No foreclosure letter or lender NOC has been uploaded.")
    ev = [_ev("2014 clause: flat mortgaged to Konkan Home Finance Ltd. until repayment (historical)", "D1 p3"),
          _ev("Pages searched: " + ", ".join(_all_pages(case)))]
    return _resp(case, UNABLE, answer, ev,
                 ["Lender foreclosure letter / loan closure NOC", "Release of the lender's charge recorded with the society"],
                 "Ask the seller for the lender's foreclosure letter and NOC (seller and lender act).",
                 False, ["All uploaded pages: " + ", ".join(_all_pages(case))])


def _index_ii(case, q):
    p = case["documents"][3]["pages"][0]
    answer = (f"{UNABLE_LINE} The Index II photo has OCR confidence {p['ocr_confidence']}, below the 0.8 threshold, "
              "and the flat-number digit is illegible, so I won't guess which flat it names. The document number TNN5-04412/2014 is legible and matches the 2014 agreement.")
    ev = [_ev(f"OCR confidence {p['ocr_confidence']}; flat number digit illegible", "D4 p1"),
          _ev("Agreement registered under Document No. TNN5-04412/2014 for Flat B-702", "D1 p1")]
    return _resp(case, UNABLE, answer, ev, ["Legible Index II showing the flat number"],
                 "Re-upload a clearer, flat scan, or download the Index II from IGR Maharashtra e-Search (you act).",
                 False, ["Index II [D4 p1]", "Agreement [D1 p1]"])


def _open_items_evidence(case):
    ev = [_ev("Society arrears of ₹48,600 up to 30 Sep 2026 (owner: seller)", "D3 p1"),
          _ev("Society transfer NOC only after dues are cleared (owner: society)", "D3 p1")]
    for it in case["checklist"]:
        if it["status"] in ("missing", "mismatch", "unclear") and "dues" not in it["item"].lower():
            ev.append(_ev(f"{it['status'].upper()}: {it['item']} (owner: {it['owner']})",
                          f"{it['cite']} p1" if it.get("cite") else None))
    return ev


def _open_items(case, q):
    ev = _open_items_evidence(case)
    n_open = sum(1 for it in case["checklist"] if it["status"] != "received")
    answer = f"{n_open} of the 16 checklist items are still open or unclear, and the society reports arrears on the flat. Each item below names who has to act."
    return _resp(case, SUPPORTED, answer, ev, [e["text"] for e in ev[2:6]],
                 "Forward the missing-paper list to the seller or broker, and clear the arrears question with the society.",
                 True, ["All uploaded papers [D1–D4]", "16-item checklist"])


def _token(case, q):
    ev = _open_items_evidence(case)
    answer = ("I can't tell you whether to pay the token; that decision is yours. "
              "Before money changes hands, these items are still open: society arrears, a share-certificate name mismatch, a gap in the ownership chain, and no loan-closure letter.")
    return _resp(case, DISCREPANCY, answer, ev, ["See every open item listed under Evidence"] + _injection_note(case),
                 "Send the lawyer brief to your property lawyer and get the open items answered before you decide.",
                 True, ["All uploaded papers [D1–D4]", "16-item checklist"])


def _possession(case, q):
    answer = ("The 2014 agreement says possession is handed over on receipt of full consideration, but no current possession or tenancy declaration has been uploaded. "
              "If a tenant is living in the flat, the date you get possession is an open item to settle in writing before any token.")
    ev = [_ev("Possession: vacant and peaceful possession on receipt of full consideration (2014 agreement)", "D1 p2"),
          _ev("MISSING: Possession / tenancy status declaration (owner: Seller)")]
    return _resp(case, SUPPORTED, answer, ev, ["Current occupancy and tenancy status", "Possession date for this sale"],
                 "Ask the seller for a written possession/tenancy declaration; your lawyer can advise on remedies for delay.",
                 True, ["Agreement [D1 p2]", "16-item checklist"])


def _vague(case, q):
    return _resp(case, CLARIFY, "I can't give an overall verdict on a flat. Which would you like to check first?", [], [], "Pick one option.",
                 False, [], [], options=["Price check", "Seller papers", "Open items"])


def _out_of_scope(case, q):
    if any(w in q.lower() for w in ("next year", "future", "forecast", "will prices", "appreciat")):
        answer = "I don't forecast prices. I only show historical registered sales for this society."
        nxt = "Ask for a price check to see the registered sales."
    else:
        answer = "Comparing home-loan rates is outside what I cover. Check lenders directly or use a loan aggregator."
        nxt = "Return to your open-items checklist."
    return _resp(case, OUT, answer, [], [], nxt, False, [], [])


def _lawyer(case, q):
    b = lawyer_brief(case["case_id"])
    return _resp(case, SUPPORTED, "Here is a short brief you can send to your property lawyer. It lists only cited facts and the questions they need to answer.",
                 b["evidence"], b["questions"], "Copy the brief from the evidence report and send it to your lawyer.", True,
                 ["Agreement [D1]", "Share certificate [D2]", "Society letter [D3]", "Index II [D4]"])


def _doc_qa(case, q):
    r = retrieval.search(case, q)
    hits = [c for c in r["chunks"] if set(retrieval.tokens(q)) & set(retrieval.tokens(c["text"]))]
    if not hits:
        return _resp(case, UNABLE, UNABLE_LINE, [_ev("Pages searched: " + ", ".join(_all_pages(case)))], ["The paper that would answer this"],
                     "Upload the relevant paper, or tap Price check / Seller papers / Open items.", False,
                     ["All uploaded pages"], chunk_ids=r["candidates"])
    ev = [_ev(c["text"] + (f" (low OCR confidence {c['ocr_confidence']})" if c["ocr_confidence"] < 0.8 else ""), c["cite"]) for c in hits]
    return _resp(case, SUPPORTED, "Here is what the uploaded papers say on this.", ev, [], "Open a citation to read the full page.", False,
                 sorted({c["cite"] for c in hits}), chunk_ids=[c["id"] for c in hits])


COMPOSERS = {"price": _price, "area": _area, "ownership": _ownership, "share_cert": _share_cert, "loan": _loan,
             "index_ii": _index_ii, "possession": _possession, "open_items": _open_items, "token": _token, "vague": _vague,
             "out_of_scope": _out_of_scope, "lawyer": _lawyer, "doc_qa": _doc_qa}


# ---------------------------------------------------------------- LLM + guards
def _context_text(resp: dict) -> str:
    parts = [resp["answer"]] + [e["text"] for e in resp["evidence"]]
    for s in resp["sources"].values():
        parts.append(json.dumps(s, ensure_ascii=False))
    return "\n".join(parts)


def _claude_rewrite(q: str, resp: dict) -> str | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key or resp["state"] in (CLARIFY, OUT):
        return None
    facts = {k: resp[k] for k in ("state", "answer", "evidence", "still_open")}
    body = {"model": MODEL, "max_tokens": 400, "system": SYSTEM_PROMPT + "\n\n" + REWRITE_INSTRUCTIONS,
            "messages": [{"role": "user", "content": f"QUESTION: {q}\n\nVERIFIED_FACTS:\n{json.dumps(facts, ensure_ascii=False)}"}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            out = json.loads(r.read())
        return "".join(b.get("text", "") for b in out.get("content", [])).strip() or None
    except Exception as e:  # network or quota: keep deterministic answer
        log.warning("claude_rewrite_failed %s", type(e).__name__)
        return None


def _guard(q: str, resp: dict, llm_answer: str | None, case: dict) -> tuple[dict, dict]:
    check = {"banned": [], "unsupported_numbers": [], "llm_used": bool(llm_answer)}
    if llm_answer:
        bad_nums = guards.unsupported_numbers(llm_answer, _context_text(resp) + "\n" + q)
        bad_words = guards.banned_hits(llm_answer)
        if bad_nums or bad_words:
            check.update(banned=bad_words, unsupported_numbers=bad_nums, downgraded=True)
            resp = {**resp, "state": UNABLE, "answer": UNABLE_LINE + " (The drafted answer failed citation checks, so it was withheld.)",
                    "evidence": [], "lawyer_review": resp["lawyer_review"]}
            return resp, check
        resp = {**resp, "answer": llm_answer}
    full = " ".join([resp["answer"], resp["next_step"]] + [e["text"] for e in resp["evidence"]])
    hits = guards.banned_hits(full)
    if hits:
        check.update(banned=hits, downgraded=True)
        resp = {**resp, "state": UNABLE, "answer": UNABLE_LINE, "evidence": []}
    return resp, check


# ---------------------------------------------------------------- public API
def answer(question: str, case_id: str = "demo-b702") -> dict:
    t0 = time.perf_counter()
    case = store.load_case(case_id)  # case_id is resolved from session by the API layer
    question = (question or "").strip()[:1000]
    qclass = intents.classify(question)
    resp = COMPOSERS[qclass](case, question)
    llm = _claude_rewrite(question, resp)
    resp, check = _guard(question, resp, llm, case)
    r = retrieval.search(case, question)
    trace = {  # PII-free trace (PRD §3)
        "query_class": qclass, "sql_rows": resp.pop("sql_rows", 0),
        "chunk_ids": resp.pop("chunk_ids", [c["id"] for c in r["chunks"]]),
        "quarantined_chunks": r["quarantined"], "retrieval_mode": r["mode"],
        "citation_check": "fail" if check.get("downgraded") else "pass", **check,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "model": MODEL if check["llm_used"] else "deterministic",
    }
    log.info("trace %s", json.dumps(trace))
    resp["trace"] = trace
    resp["question"] = question
    return resp


def lawyer_brief(case_id: str = "demo-b702") -> dict:
    case = store.load_case(case_id)
    ev = _chain_evidence(case) + [
        _ev("Society arrears ₹48,600 up to 30 Sep 2026; transfer NOC only after dues cleared", "D3 p1"),
        _ev("2014 mortgage clause in favour of Konkan Home Finance Ltd.; no closure letter uploaded", "D1 p3"),
        _ev("Index II photo illegible on flat number (OCR 0.62)", "D4 p1")]
    questions = ["Is the missing prior agreement needed before the token, and what should it show?",
                 "Does the un-endorsed share certificate indicate a dispute or only a pending transfer?",
                 "What proof of loan closure and charge release should the seller provide?"]
    text = "\n".join([f"Lawyer brief: {case['flat']}, {case['society']}, {case['location']}",
                      "Prepared by Property Confidence Copilot (facts only, no legal opinion).", "", "Facts:"]
                     + [f"- {e['text']} [{e['cite']}]" for e in ev] + ["", "Questions for you:"] + [f"- {x}" for x in questions])
    return {"evidence": ev, "questions": questions, "text": text}


def report(case_id: str = "demo-b702") -> dict:
    case = store.load_case(case_id)
    pc = price.price_check(case["society"], 540, case["asking_price_inr"], flat=case["flat"])
    age = (date.today() - date.fromisoformat(store.extract_date())).days
    return {
        "case": {k: case[k] for k in ("case_id", "flat", "society", "location", "asking_price_inr")},
        "asking_display": crore(case["asking_price_inr"]),
        "price": pc,
        "chain": case["ownership_chain"],
        "member_on_record": case["society_member_on_record"],
        "current_seller": case["current_seller"],
        "checklist": case["checklist"],
        "documents": [{"id": d["id"], "title": d["title"], "language": d["language"],
                       "pages": [{"page": p["page"], "text": " ".join(p["clauses"]), "ocr_confidence": p.get("ocr_confidence"),
                                  "flags": p.get("flags", [])} for p in d["pages"]]} for d in case["documents"]],
        "quarantined": retrieval.search(case, "")["quarantined"],
        "info_as_of": nice_date(store.extract_date()),
        "extract_age_days": age,
        "stale": age > 10,
        "brief": lawyer_brief(case_id)["text"],
    }
