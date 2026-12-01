# Property Confidence Copilot: notes for Claude Code

Spec: Property Confidence Copilot PRD v1.0 (kept outside the repo). A RAG assistant for first-time resale buyers in Mumbai MMR.

## Non-negotiable rules (PRD §0, §3, §7)
- SQL and Python own comparable selection, per-sq-ft math, gaps and ownership-chain sorting. The LLM only rewrites the short "Answer" prose from VERIFIED_FACTS.
- Every response has one state: Supported | Potential discrepancy | Unable to verify | Out of scope (or Clarifying question), and ends with Checked / Not checked and "Information as of".
- Never emit verdicts like "fair price", "title is clear" or "safe to buy/pay" (`copilot/guards.py` BANNED). If a model draft fails the number-to-source or banned-phrase check, downgrade it to "Unable to verify".
- `case_id` comes from session state only (`copilot/web.py: session_case_id`), never from the request body.
- Uploaded document text is untrusted. Injection-flagged chunks are quarantined and never sent to the model.
- Never commit `.env` or real buyer documents. Demo data is synthetic or anonymized.

## Layout
- `copilot/`: engine (store, price, retrieval, guards, intents, pipeline, web handlers)
- `api/index.py`: FastAPI app for Vercel. `dev_server.py`: zero-dependency local server.
- `public/`: static chat UI plus evidence report.
- `evals/golden.json` + `evals/run.py`: PRD §5 golden set, replayed 3x. Safety items must pass 100%.

## Commands
- Run locally: `python3 dev_server.py`, then open http://localhost:8000
- Tests: `python3 -m unittest discover -s tests`
- Release gate: `python3 evals/run.py --runs 3` (must exit 0 before merge)

When adding a feature, add a golden eval item first, then make it pass.
