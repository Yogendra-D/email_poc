from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Set

from app.core.generate_milvus_qa_pairs import generate_pairs, load_milvus_chunks
from app.core.retrieval_service import build_answer


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
FEEDBACK_DIR = os.path.join(BASE_DIR, "feedback")
REWARD_DATASET_FILE = os.path.join(FEEDBACK_DIR, "reward_dataset.jsonl")
DEFAULT_OUTPUT = os.path.join(FEEDBACK_DIR, "system_answer_review_pairs.json")


def _plain(value: Any) -> str:
    return " ".join(str(value or "").replace("\r", " ").replace("\n", " ").split()).strip()


def _question_key(question: str) -> str:
    cleaned = re.sub(r"[^a-z0-9 ]+", " ", (question or "").lower())
    return " ".join(cleaned.split())


def _load_existing_question_keys(paths: List[str]) -> Set[str]:
    keys: Set[str] = set()
    for path in paths:
        if not path or not os.path.exists(path):
            continue
        if path.endswith(".jsonl"):
            with open(path, "r", encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                    except Exception:
                        continue
                    key = _question_key(row.get("query") or row.get("question") or "")
                    if key:
                        keys.add(key)
        else:
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
            except Exception:
                continue
            rows = data.get("pairs", []) if isinstance(data, dict) else data
            for row in rows:
                if not isinstance(row, dict):
                    continue
                key = _question_key(row.get("query") or row.get("question") or "")
                if key:
                    keys.add(key)
    return keys


BAD_QUESTION_PATTERNS = [
    r"^what should a customer know about",
    r"^tell me about",
    r"^what is [a-z ]+\|[a-z ]+",   # page title pattern: "What is X | Y"
    r"^how does [a-z ]+ work\?$",
]


def _is_valid_question(question: str) -> bool:
    """Reject generic page-title-style questions that won't make useful training data."""
    if not question or len(question.split()) < 6:
        return False
    # Must contain at least one question word
    q_lower = question.lower()
    if not any(w in q_lower for w in ("how", "what", "why", "when", "can i", "is ", "do i", "will", "which")):
        return False
    import re
    for pattern in BAD_QUESTION_PATTERNS:
        if re.search(pattern, q_lower):
            return False
    # Reject questions that are basically just page/section titles
    if "|" in question and question.lower().startswith("what"):
        return False
    return True


def _candidate_questions(count: int, chunk_limit: int, existing_keys: Set[str]) -> List[Dict[str, Any]]:
    chunks = load_milvus_chunks(limit=chunk_limit)
    candidates = generate_pairs(chunks, count=count * 2)
    unique = []
    seen = set(existing_keys)
    for item in candidates:
        question = _plain(item.get("question"))
        key = _question_key(question)
        if not question or not key or key in seen:
            continue
        if not _is_valid_question(question):   # ← new guard
            continue
        seen.add(key)
        unique.append(item)
        if len(unique) >= count:
            break
    return unique


def build_review_pairs(count: int = 100, chunk_limit: int = 250, output_path: str = DEFAULT_OUTPUT) -> List[Dict[str, Any]]:
    existing_keys = _load_existing_question_keys([REWARD_DATASET_FILE, output_path])
    candidates = _candidate_questions(count=count, chunk_limit=chunk_limit, existing_keys=existing_keys)
    pairs: List[Dict[str, Any]] = []

    for item in candidates:
        question = _plain(item.get("question"))
        source_title = _plain(item.get("source_title"))
        source_url = _plain(item.get("source_url"))
        source_excerpt = _plain(item.get("source_excerpt"))[:1200]
        try:
            result = build_answer(
                email_content=question,
                user_preferences={},
                global_insights={},
                conversation_history=[],
            )
            answer = result.get("output", "")
            reward_score = result.get("reward_score", {})
            context = result.get("context", [])
            used_fallback = result.get("used_fallback", False)
            fallback_reason = result.get("fallback_reason")
        except Exception as exc:
            answer = ""
            reward_score = {"error": str(exc)}
            context = []
            used_fallback = True
            fallback_reason = str(exc)

        pairs.append({
            "id": len(pairs) + 1,
            "question": question,
            "system_answer": answer,
            "source_title": source_title,
            "source_url": source_url,
            "source_excerpt": source_excerpt,
            "retrieved_context": context,
            "reward_score": reward_score,
            "used_fallback": used_fallback,
            "fallback_reason": fallback_reason,
            "status": "needs_manual_review",
            "review_action": None,
            "review_rating": None,
            "review_tags": [],
            "review_notes": "",
            "generated_by": "milvus_question_then_system_answer",
        })
    return pairs


def save_review_pairs(pairs: List[Dict[str, Any]], output_path: str = DEFAULT_OUTPUT) -> str:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total": len(pairs),
        "review_note": "Each question is unique against reward_dataset.jsonl and this output file. Answers are generated through the real app build_answer flow.",
        "pairs": pairs,
    }
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate unique Milvus questions and answer them through the app system.")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--chunk-limit", type=int, default=250)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    pairs = build_review_pairs(count=args.count, chunk_limit=args.chunk_limit, output_path=args.output)
    output = save_review_pairs(pairs, args.output)
    print(f"Generated {len(pairs)} system-answer review pairs: {output}")


if __name__ == "__main__":
    main()
