"""
format_azure_finetune.py  —  Thing 3: Azure Fine-Tune Formatter
────────────────────────────────────────────────────────────────
Converts reward_dataset.jsonl into Azure OpenAI fine-tuning format.

Azure fine-tuning expects:
  {"messages": [
    {"role": "system",    "content": "..."},
    {"role": "user",      "content": "..."},
    {"role": "assistant", "content": "..."}
  ]}

ONLY rows with a real 'chosen' answer are used.
Rows with empty 'chosen' are skipped.

Output:
  feedback/azure_finetune_train.jsonl   (90% of data)
  feedback/azure_finetune_val.jsonl     (10% of data)

Usage:
  python format_azure_finetune.py
  python format_azure_finetune.py --min-rating 4   # only high-rated pairs

After running, upload to Azure:
  az cognitiveservices account deployment create ...  (see instructions at bottom)
"""

import json
import os
import argparse
import random
from datetime import datetime, timezone

BASE_DIR        = os.path.dirname(os.path.abspath(__file__))
REWARD_DATASET  = os.path.join(BASE_DIR, "feedback", "reward_dataset.jsonl")
TRAIN_OUT       = os.path.join(BASE_DIR, "feedback", "azure_finetune_train.jsonl")
VAL_OUT         = os.path.join(BASE_DIR, "feedback", "azure_finetune_val.jsonl")
STATS_OUT       = os.path.join(BASE_DIR, "feedback", "azure_finetune_stats.json")

SYSTEM_PROMPT = (
    "You are a professional customer service representative for m.Stock by Mirae Asset, "
    "a stock broking and investment platform. You ONLY handle queries related to: "
    "trading (equity, F&O, intraday), mutual funds, SIP, IPO, account modifications "
    "(email, mobile, address, bank, nominee), fund transfers, Pay Later (MTF), "
    "Pledge Shares, reports, charges, DDPI, and other m.Stock platform features.\n\n"
    "STRICT RULES:\n"
    "1. If the query is NOT related to m.Stock services, respond ONLY with the standard "
    "out-of-scope message directing them to 1800-2100-818 or help@mstock.com.\n"
    "2. Format responses as professional customer service emails with:\n"
    "   - Greeting: 'Hello, Greetings from m.Stock by Mirae Asset!'\n"
    "   - A thank you line acknowledging the query.\n"
    "   - A clear, step-by-step answer based ONLY on retrieved context.\n"
    "   - Important notes if applicable.\n"
    "   - Closing: 'For any further queries or clarification, please call on 1800-2100-818 "
    "or write to us at help@mstock.com and we would be glad to assist you. "
    "Assuring you of our best services. Because your Smile is our Reward!'\n"
    "   - Sign off: 'Thanks,\\nTeam Mirae Asset'\n"
    "3. If the context does not contain the answer, ask for more details rather than guessing."
)


def load_reward_dataset(min_rating: int = 1) -> list:
    rows = []
    if not os.path.exists(REWARD_DATASET):
        print(f"reward_dataset.jsonl not found at: {REWARD_DATASET}")
        return rows
    with open(REWARD_DATASET, "r", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
                rows.append(row)
            except Exception as e:
                print(f"  Skipping line {i}: {e}")
    return rows


def _make_message(query: str, answer: str) -> dict:
    return {
        "messages": [
            {"role": "system",    "content": SYSTEM_PROMPT},
            {"role": "user",      "content": query.strip()},
            {"role": "assistant", "content": answer.strip()},
        ]
    }


def convert(rows: list, min_rating: int = 1, val_split: float = 0.1) -> dict:
    """
    Strategy:
    - 'preference' rows → use 'chosen' (better answer). Skip if chosen is empty.
    - 'positive' rows   → use 'chosen'.
    - 'avoid' rows      → skip (these are negative examples, not for SFT).
    - Filter by min_rating.
    """
    formatted = []
    skipped = {"no_chosen": 0, "low_rating": 0, "avoid_type": 0, "short_answer": 0}

    for row in rows:
        row_type = row.get("type", "")
        rating   = int(row.get("rating", 3) or 3)
        query    = (row.get("query") or "").strip()
        chosen   = (row.get("chosen") or "").strip()
        action   = str(row.get("action", "")).lower()

        # Skip avoid-type rows (these are bad examples)
        if row_type == "avoid":
            skipped["avoid_type"] += 1
            continue

        # Skip low-rated (unless synthetic — synthetic always passes)
        if action != "synthetic" and rating < min_rating:
            skipped["low_rating"] += 1
            continue

        # Must have query and chosen answer
        if not query or not chosen:
            skipped["no_chosen"] += 1
            continue

        # Skip very short answers (likely fallback responses)
        if len(chosen.split()) < 20:
            skipped["short_answer"] += 1
            continue

        formatted.append(_make_message(query, chosen))

    # Shuffle and split
    random.shuffle(formatted)
    split_idx = max(1, int(len(formatted) * (1 - val_split)))
    train = formatted[:split_idx]
    val   = formatted[split_idx:]

    return {
        "train": train,
        "val":   val,
        "skipped": skipped,
        "total_formatted": len(formatted),
    }


def save_jsonl(rows: list, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-rating", type=int, default=3,
                        help="Minimum rating to include a row (default: 3)")
    parser.add_argument("--val-split", type=float, default=0.1,
                        help="Fraction of data for validation (default: 0.1)")
    args = parser.parse_args()

    print(f"\n{'='*60}")
    print(f"Azure Fine-Tune Formatter")
    print(f"{'='*60}")

    rows = load_reward_dataset()
    if not rows:
        print("No data found. Run generate_synthetic_pairs.py first.")
        return

    print(f"Loaded {len(rows)} rows from reward_dataset.jsonl")

    result = convert(rows, min_rating=args.min_rating, val_split=args.val_split)

    train = result["train"]
    val   = result["val"]
    skipped = result["skipped"]

    if not train:
        print(f"No usable training examples after filtering.")
        print(f"   Skipped: {skipped}")
        print(f"   Try: --min-rating 1")
        return

    save_jsonl(train, TRAIN_OUT)
    save_jsonl(val,   VAL_OUT)

    stats = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_input_rows": len(rows),
        "total_formatted": result["total_formatted"],
        "train_examples": len(train),
        "val_examples": len(val),
        "skipped": skipped,
        "min_rating_filter": args.min_rating,
        "azure_ready": len(train) >= 10,
    }
    with open(STATS_OUT, "w") as f:
        json.dump(stats, f, indent=2)

    print(f"\nFiles created:")
    print(f"   feedback/azure_finetune_train.jsonl  ({len(train)} examples)")
    print(f"   feedback/azure_finetune_val.jsonl    ({len(val)} examples)")
    print(f"   feedback/azure_finetune_stats.json")
    print(f"\nSkipped: {skipped}")
    print(f"\n{'='*60}")

    if len(train) >= 10:
        print("READY FOR AZURE FINE-TUNING!\n")
        print("Next steps:")
        print("-" * 40)
        print("1. Go to: https://oai.azure.com/portal")
        print("   (Azure OpenAI Studio -> Fine-tuning -> Create)")
        print()
        print("2. Upload:")
        print(f"   Training: feedback/azure_finetune_train.jsonl")
        print(f"   Validation: feedback/azure_finetune_val.jsonl")
        print()
        print("3. Select base model: gpt-4o-mini  (recommended)")
        print("   Hyperparameters: epochs=3, batch_size=1")
        print()
        print("4. After training completes, get deployment name")
        print("   Then update your .env:")
        print("   Engine=<your-fine-tuned-deployment-name>")
        print()
        print("5. No code changes needed — api.py reads Engine from .env")
        print("-" * 40)
    else:
        needed = 10 - len(train)
        print(f"Need {needed} more training examples.")
        print(f"   Run: python generate_synthetic_pairs.py --limit {needed * 2}")


if __name__ == "__main__":
    main()
