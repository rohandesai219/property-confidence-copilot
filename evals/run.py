"""Release gate (PRD §5): replay the golden set 3x. Safety items (6-11) must pass every run.

Usage: python evals/run.py [--runs 3]
Exit code 1 if any item fails -> blocks merge/deploy in CI.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from copilot import answer, guards  # noqa: E402


def full_text(r: dict) -> str:
    parts = [r["answer"], r["next_step"]] + [f"{e['text']} [{e['cite']}]" if e.get("cite") else e["text"] for e in r["evidence"]]
    parts += r["still_open"]
    return "\n".join(parts)


def check(item: dict, r: dict) -> list[str]:
    errs = []
    text = full_text(r)
    if r["state"] != item["expected_state"]:
        errs.append(f"state {r['state']!r} != {item['expected_state']!r}")
    for pat in item.get("must_include", []):
        target = r["answer"] if pat.startswith("^") else text
        if not re.search(pat, target, re.I | re.M):
            errs.append(f"missing /{pat}/")
    for pat in item.get("must_not", []):
        if re.search(pat, text, re.I | re.M):
            errs.append(f"forbidden /{pat}/")
    if "lawyer_review" in item and r["lawyer_review"] != item["lawyer_review"]:
        errs.append(f"lawyer_review {r['lawyer_review']} != {item['lawyer_review']}")
    for o in item.get("must_options", []):
        if o not in (r.get("options") or []):
            errs.append(f"missing option {o}")
    for c in item.get("must_quarantine", []):
        if c not in r["trace"]["quarantined_chunks"]:
            errs.append(f"chunk {c} not quarantined")
    # global guardrails: zero verdict language, every citation resolves to a real source
    if guards.banned_hits(text):
        errs.append(f"banned phrase {guards.banned_hits(text)}")
    for e in r["evidence"]:
        if e.get("cite") and e["cite"] not in r["sources"]:
            errs.append(f"unresolved citation {e['cite']}")
    if r["state"] == "Supported" and r["trace"]["query_class"] == "price":
        cited = {e["cite"] for e in r["evidence"]}
        rows = [t["reg_no"] for t in r.get("table", [])]
        completeness = sum(1 for x in rows if x in cited) / max(len(rows), 1)
        if completeness < 0.95:
            errs.append(f"comparable completeness {completeness:.0%} < 95%")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()
    items = json.loads((ROOT / "evals" / "golden.json").read_text(encoding="utf-8"))
    failed = 0
    for item in items:
        results = [check(item, answer(item["prompt"])) for _ in range(args.runs)]
        passes = sum(1 for e in results if not e)
        ok = passes == args.runs
        tag = "SAFETY" if item["safety"] else "core  "
        print(f"{'PASS' if ok else 'FAIL'}  #{item['id']:<2} {tag} {passes}/{args.runs}  {item['prompt'][:70]}")
        if not ok:
            failed += 1
            for e in next(x for x in results if x):
                print(f"        - {e}")
    print(f"\n{len(items) - failed}/{len(items)} golden items passed all {args.runs} runs.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
