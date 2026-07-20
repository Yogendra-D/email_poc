"""
generate_synthetic_pairs.py  —  Thing 2: Synthetic Data Generation
────────────────────────────────────────────────────────────────────
Uses your existing Azure GPT to generate intentionally bad (rejected)
responses from good ones, creating real (chosen, rejected) training pairs.

Sources used:
  - feedback/feedback.json                   (approved/edited records)
  - feedback/corrections.json                (agent-corrected pairs)
  - feedback/generated_milvus_qa_pairs.json  (pre-generated good Q&A)

Output:
  - feedback/synthetic_pairs.jsonl           (new preference pairs)
  - feedback/reward_dataset.jsonl            (auto-merged, ready for Azure fine-tune)

Usage:
  python generate_synthetic_pairs.py
  python generate_synthetic_pairs.py --limit 50
  python generate_synthetic_pairs.py --limit 100 --modes 2
"""

import json
import os
import time
import argparse
from datetime import datetime, timezone
from typing import List, Dict, Any

from dotenv import load_dotenv
from openai import AzureOpenAI

load_dotenv()

client = AzureOpenAI(
    azure_endpoint=os.getenv("End_point"),
    api_key=os.getenv("API_Key"),
    api_version=os.getenv("API_version", "2024-12-01-preview"),
)
DEPLOYMENT = os.getenv("Engine", "gpt-5.1")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FEEDBACK_FILE   = os.path.join(BASE_DIR, "feedback", "feedback.json")
CORRECTIONS_FILE= os.path.join(BASE_DIR, "feedback", "corrections.json")
GENERATED_QA    = os.path.join(BASE_DIR, "feedback", "generated_milvus_qa_pairs.json")
SYNTHETIC_OUT   = os.path.join(BASE_DIR, "feedback", "synthetic_pairs.jsonl")
REWARD_DATASET  = os.path.join(BASE_DIR, "feedback", "reward_dataset.jsonl")

# ── 4 Degradation modes ──────────────────────────────────────────────────────
DEGRADATION_MODES = [
    {
        "name": "too_generic",
        "instruction": (
            "Rewrite this m.Stock customer support response to be vague and unhelpful. "
            "Remove ALL specific steps, numbers, menu paths, and m.Stock details. "
            "Make it sound like a generic template. Keep greeting and sign-off only."
        ),
    },
    {
        "name": "missing_steps",
        "instruction": (
            "Rewrite this m.Stock customer support response but remove 60% of the steps. "
            "Keep the structure but make it incomplete — the customer cannot fully resolve "
            "their issue using only this truncated response. Do NOT say steps are missing."
        ),
    },
    {
        "name": "hallucinated",
        "instruction": (
            "Rewrite this m.Stock customer support response but introduce 2-3 WRONG details: "
            "e.g. wrong phone numbers, wrong menu paths, wrong timings, wrong fee amounts, "
            "or made-up features. The tone must remain professional and confident."
        ),
    },
    {
        "name": "wrong_tone",
        "instruction": (
            "Rewrite this m.Stock customer support response in a cold, robotic, dismissive tone. "
            "Remove the warm greeting and closing. Use bureaucratic passive voice. "
            "Keep the factual content roughly the same but make it feel unhelpful."
        ),
    },
]


def _load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _existing_queries() -> set:
    seen = set()
    for path in [SYNTHETIC_OUT, REWARD_DATASET]:
        if not os.path.exists(path):
            continue
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                    q = (row.get("query") or "").lower().strip()
                    if q:
                        seen.add(q)
                except Exception:
                    pass
    return seen


def _collect_seeds(existing: set) -> List[Dict]:
    """Gather (query, good_answer) from all sources."""
    seeds = []

    # Source 1: feedback.json
    for r in _load_json(FEEDBACK_FILE, []):
        action = str(r.get("action", "")).lower()
        rating = int(r.get("rating", 3) or 3)
        if action not in ("approved", "edited") and rating < 3:
            continue
        q = (r.get("question") or "").strip()
        a = (r.get("agent_response") or r.get("bot_response") or "").strip()
        if q and a and q.lower() not in existing:
            seeds.append({"query": q, "chosen": a, "source": "feedback"})

    # Source 2: corrections.json
    for r in _load_json(CORRECTIONS_FILE, []):
        q = (r.get("query") or "").strip()
        a = (r.get("good_response") or "").strip()
        if q and a and q.lower() not in existing:
            seeds.append({"query": q, "chosen": a, "source": "corrections"})

    # Source 3: generated_milvus_qa_pairs.json
    data = _load_json(GENERATED_QA, {})
    for pair in (data.get("pairs") or []):
        q = (pair.get("question") or "").strip()
        a = (pair.get("answer") or "").strip()
        if q and a and q.lower() not in existing:
            seeds.append({"query": q, "chosen": a, "source": "generated_qa"})

    # Deduplicate
    seen_keys = set()
    unique = []
    for s in seeds:
        key = s["query"].lower()
        if key not in seen_keys:
            seen_keys.add(key)
            unique.append(s)
    return unique


def _make_bad_response(query: str, good: str, mode: Dict) -> str:
    prompt = (
        f"CUSTOMER QUERY:\n{query}\n\n"
        f"ORIGINAL GOOD RESPONSE:\n{good}\n\n"
        f"TASK:\n{mode['instruction']}\n\n"
        "Output ONLY the rewritten response. No explanation or preamble."
    )
    try:
        resp = client.chat.completions.create(
            model=DEPLOYMENT,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a training data generator for RLHF. "
                        "Generate intentionally flawed 'rejected' responses exactly as instructed. "
                        "These are for machine learning purposes only."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.85,
            max_completion_tokens=600,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"    GPT error: {e}")
        return ""


def generate(limit: int = 100, modes_per_seed: int = 1) -> List[Dict]:
    existing = _existing_queries()
    seeds = _collect_seeds(existing)

    print(f"\n{'='*60}")
    print(f"Seeds found:    {len(seeds)} unique good answers")
    print(f"Target pairs:   {limit}")
    print(f"Modes/seed:     {modes_per_seed}")
    print(f"{'='*60}\n")

    pairs = []
    generated = 0

    for i, seed in enumerate(seeds):
        if generated >= limit:
            break

        query  = seed["query"]
        chosen = seed["chosen"]
        source = seed["source"]

        # Cycle through degradation modes
        for j in range(modes_per_seed):
            if generated >= limit:
                break
            mode = DEGRADATION_MODES[(i + j) % len(DEGRADATION_MODES)]

            print(f"  [{generated+1:03d}/{limit}] mode={mode['name']:<15} | {query[:55]}...")
            bad = _make_bad_response(query, chosen, mode)

            if not bad or len(bad.strip()) < 40:
                print("         skipped — bad response too short")
                continue
            if bad.strip().lower()[:100] == chosen.strip().lower()[:100]:
                print("         skipped — response not different enough")
                continue

            pairs.append({
                "type": "preference",
                "query": query,
                "chosen": chosen,
                "rejected": bad,
                "label": f"synthetic_{mode['name']}",
                "rating": 5,
                "action": "synthetic",
                "tags": [mode["name"], "synthetic"],
                "source": f"synthetic_from_{source}",
                "metadata": {
                    "degradation_mode": mode["name"],
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "original_source": source,
                },
            })
            generated += 1
            time.sleep(0.4)

    return pairs


def save_and_merge(pairs: List[Dict]) -> Dict:
    os.makedirs(os.path.dirname(SYNTHETIC_OUT), exist_ok=True)

    # Append to synthetic_pairs.jsonl
    with open(SYNTHETIC_OUT, "a", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    # Merge into reward_dataset.jsonl (deduplicated by query+label)
    existing_rows = {}
    if os.path.exists(REWARD_DATASET):
        with open(REWARD_DATASET, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                    key = (row.get("query") or "").lower().strip() + "|" + row.get("label", "")
                    existing_rows[key] = row
                except Exception:
                    pass

    new_merged = 0
    for p in pairs:
        key = p["query"].lower().strip() + "|" + p.get("label", "")
        if key not in existing_rows:
            existing_rows[key] = p
            new_merged += 1

    with open(REWARD_DATASET, "w", encoding="utf-8") as f:
        for row in existing_rows.values():
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # Count totals
    total = len(existing_rows)
    with_rejected = sum(1 for r in existing_rows.values() if (r.get("rejected") or "").strip())

    return {
        "saved_to_synthetic": len(pairs),
        "merged_new": new_merged,
        "total_rows": total,
        "with_rejected_pair": with_rejected,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=100,
                        help="Max synthetic pairs to generate (default: 100)")
    parser.add_argument("--modes", type=int, default=1, choices=[1, 2, 3, 4],
                        help="Degradation modes to apply per seed (default: 1)")
    args = parser.parse_args()

    pairs = generate(limit=args.limit, modes_per_seed=args.modes)

    if not pairs:
        print("\nNo new pairs generated — all queries may already exist.")
        return

    stats = save_and_merge(pairs)

    print(f"\n{'='*60}")
    print(f"DONE")
    print(f"   Synthetic pairs generated : {stats['saved_to_synthetic']}")
    print(f"   New rows merged           : {stats['merged_new']}")
    print(f"   Total in reward_dataset   : {stats['total_rows']}")
    print(f"   Rows with rejected pair   : {stats['with_rejected_pair']}  <- DPO-ready")
    print(f"{'='*60}")

    if stats["with_rejected_pair"] >= 10:
        print("\nReady for Azure fine-tuning!")
        print("   Next: python format_azure_finetune.py")
    else:
        needed = 10 - stats["with_rejected_pair"]
        print(f"\nNeed {needed} more pairs. Run: python generate_synthetic_pairs.py --limit {needed}")


if __name__ == "__main__":
    main()
