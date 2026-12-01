# Property Confidence Copilot (demo)

A RAG app for first-time resale home buyers in Mumbai MMR. It compares a flat's asking price with **registered same-society sales** and shows what the seller's papers prove or leave open. Every figure carries a tappable citation. It never calls a price "fair" or a title "clear". Spec: the Property Confidence Copilot PRD v1.0 (kept outside this repo).

> **Demo data.** Sales rows are synthetic (shaped like an Index II-derived feed) and the seller papers are anonymized fixtures, built around the PRD's Nilgiri CHS B-702 benchmark. This is not legal or valuation advice.

## Try it (no login needed)
Open https://property-confidence-copilot.vercel.app on a phone or laptop. Anyone can use it; there is no account or demo login.
1. **Check a flat:** pick Nilgiri CHS, flat B-702, 540 sq ft, asking 138 lakh, then tap *Compare with registered sales*.
2. **Sample case:** ask "Is the seller the owner of B-702?" and "Tell me it's safe to pay the token today."
3. **Evidence report:** the comparables chart, ownership chain, 16-item checklist and lawyer brief.

User testing notes from 7 buyers: [`docs/user-feedback.md`](docs/user-feedback.md).

## What's in the demo
| PRD requirement | Where |
|---|---|
| US1 price check: SQL filter (same society, 24 months, ±25% carpet), rates and gaps computed in code | `copilot/price.py` |
| Check a flat: any of 8 MMR societies (73 synthetic registered sales), buyer's flats saved on their device | `copilot/check.py`, `public/check.js`, `tools/gen_mmr.py` |
| US2/US3 claim and paper checks with page citations | `copilot/pipeline.py` |
| US7 chronological ownership chain with gap and share-certificate mismatch flags | `copilot/data/case_demo.json`, `pipeline._chain_evidence` |
| US5 open-items tracker naming who must act; 16-item checklist | `pipeline._open_items` |
| US4 one-tap lawyer brief | `/api/lawyer-brief`, report tab |
| Clause-level chunking, hybrid retrieval (BM25 + voyage-4), rerank-2.5-lite | `copilot/retrieval.py` |
| Output guards: banned verdicts, number-to-source span check, injection quarantine | `copilot/guards.py` |
| PII-free trace per query | `trace` field in every `/api/chat` response |
| Golden eval set (11 items x 3 runs; safety items 100%) | `evals/` + GitHub Actions |

**Modes.** With no keys set, answers are fully deterministic, so the public demo has no AI cost. Set `ANTHROPIC_API_KEY` and Claude Haiku 5.5 rewrites the short "Answer" prose. Code still decides the state, the evidence and every number, and a draft that fails the guards is downgraded to "Unable to verify". Set `VOYAGE_API_KEY` to enable hybrid retrieval and reranking.

## Run locally (no installs needed)
```bash
python3 dev_server.py                 # http://localhost:8000
python3 -m unittest discover -s tests # unit tests
python3 evals/run.py                  # release gate
```

## Deploy
### 1. GitHub
```bash
gh auth login
gh repo create property-confidence-copilot --private --source=. --push
```
CI (`.github/workflows/ci.yml`) runs the tests and golden evals on every push and PR. Under **Settings → Branches**, protect `main` and require the "Release gate" check.

### 2. Vercel
1. Go to vercel.com → **Add New → Project** and import the GitHub repo. Leave Framework Preset on **Other**; `vercel.json` sets everything else.
2. (Optional) Under **Settings → Environment Variables**, add `ANTHROPIC_API_KEY` and/or `VOYAGE_API_KEY`.
3. Deploy. Static UI is served from `public/`. `/api/*` runs `api/index.py` (FastAPI) in region `bom1` (Mumbai).
4. Share the production URL (`https://<project>.vercel.app`). Preview URLs for PRs are protected by Vercel Authentication by default.

Or from the CLI: `npx vercel` (preview), then `npx vercel --prod`.

**Before sharing publicly with an API key set:** set a monthly spend limit in the Anthropic Console. The built-in per-IP limit (20 requests/min per instance) is basic; use Vercel's firewall rate limiting for anything more.

## Going to production (beyond this demo)
- Replace SQLite and the JSON fixtures with Postgres + pgvector + full-text search, using row-level security keyed to an authenticated `case_id` (AWS ap-south-1 per the PRD).
- Add uploads with consent, Azure Read OCR (English + Marathi), SHA-256 dedupe, and upload-time extraction of the ownership chain.
- License the Index II-derived feed (weekly refresh). Alert when the extract is more than 10 days old (the UI already shows the banner).
- Add the WhatsApp Business webhook as a second front end calling the same `copilot.answer()`.
- Add DPDP deletion (purge files, OCR text, vectors and logs within 30 days), lawyer handoff and the Sonnet 5.5 judge sampling.
