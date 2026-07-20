from __future__ import annotations

import json
import os
from typing import Any, Dict, Iterable, List

from app.core.feedback_service import read_all_feedback, read_corrections


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
EXPORT_DIR = os.path.join(BASE_DIR, "feedback")
EXPORT_FILE = os.path.join(EXPORT_DIR, "reward_dataset.jsonl")
MIN_SFT_FOR_FINE_TUNE = 500
MIN_DPO_FOR_FINE_TUNE = 200
MIN_REWARD_FOR_REWARD_MODEL = 1000


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split()).strip()


def _tags_from_record(record: dict) -> List[str]:
    tags = []
    if isinstance(record.get("tags"), list):
        tags.extend(str(t) for t in record["tags"] if str(t).strip())
    feedback = record.get("feedback", {})
    if isinstance(feedback, dict) and isinstance(feedback.get("tags"), list):
        tags.extend(str(t) for t in feedback["tags"] if str(t).strip())
    if isinstance(record.get("missing_steps"), bool) and record["missing_steps"]:
        tags.append("missing_steps")
    if isinstance(record.get("too_generic"), bool) and record["too_generic"]:
        tags.append("too_generic")
    return sorted(set(tags))


def _feedback_block(record: dict) -> dict:
    feedback = record.get("feedback", {})
    return feedback if isinstance(feedback, dict) else {}


def _record_metadata(record: dict) -> Dict[str, Any]:
    feedback = _feedback_block(record)
    return {
        "record_id": record.get("id"),
        "user_id": record.get("user_id"),
        "timestamp": record.get("timestamp"),
        "manual_feedback": feedback.get("manual_feedback") or record.get("manual_feedback") or "",
        "accuracy": feedback.get("accuracy") if "accuracy" in feedback else record.get("accuracy"),
        "helpfulness": feedback.get("helpfulness") if "helpfulness" in feedback else record.get("helpfulness"),
        "tone": feedback.get("tone") if "tone" in feedback else record.get("tone"),
        "missing_steps": bool(feedback.get("missing_steps") or record.get("missing_steps", False)),
        "too_generic": bool(feedback.get("too_generic") or record.get("too_generic", False)),
    }


def _dedupe_by_query(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    priority = {"edited": 4, "approved": 3, "rejected": 2, "": 1}
    best = {}
    for row in rows:
        key = _normalize_text(row.get("query", "")).lower()
        if not key:
            continue
        current = best.get(key)
        row_rank = (priority.get(str(row.get("action", "")).lower(), 1), int(row.get("rating", 0) or 0))
        current_rank = (
            priority.get(str(current.get("action", "")).lower(), 1),
            int(current.get("rating", 0) or 0),
        ) if current else (-1, -1)
        if current is None or row_rank > current_rank:
            best[key] = row
    return list(best.values())


def _question_from_record(record: dict) -> str:
    return _normalize_text(record.get("question") or record.get("prompt") or record.get("email_content"))


def _answer_from_record(record: dict) -> str:
    return _normalize_text(
        record.get("agent_response")
        or record.get("edited_response")
        or record.get("answer")
        or record.get("bot_response")
    )


def _base_answer_from_record(record: dict) -> str:
    return _normalize_text(record.get("bot_response") or record.get("base_response") or record.get("answer"))


def _preference_examples(feedback: List[dict]) -> Iterable[Dict[str, Any]]:
    for record in feedback:
        question = _question_from_record(record)
        base_answer = _base_answer_from_record(record)
        human_answer = _answer_from_record(record)
        action = str(record.get("action", "")).lower()
        rating = int(record.get("rating", 3) or 3)
        tags = _tags_from_record(record)
        if not question or not human_answer:
            continue

        base_norm = _normalize_text(base_answer).lower()
        human_norm = _normalize_text(human_answer).lower()
        has_real_rejected = bool(base_answer and base_norm != human_norm)

        if action in ("approved", "edited") or rating >= 4:
            if has_real_rejected:
                # Agent edited → real (chosen, rejected) preference pair
                yield {
                    "type": "preference",
                    "query": question,
                    "chosen": human_answer,
                    "rejected": base_answer,
                    "label": "human_edited_better_than_bot",
                    "rating": rating,
                    "action": action or "edited",
                    "tags": tags,
                    "source": "feedback",
                    "metadata": _record_metadata(record),
                }
            else:
                # Agent approved without editing → SFT positive example
                # Store original bot response so synthetic pipeline can use it
                yield {
                    "type": "positive",
                    "query": question,
                    "chosen": human_answer,
                    "rejected": "",
                    "label": "approved_sft_positive",
                    "rating": rating,
                    "action": action or "approved",
                    "tags": tags,
                    "source": "feedback",
                    "original_bot_response": base_answer,  # kept for synthetic generation
                    "metadata": _record_metadata(record),
                }
        elif action == "rejected" or rating <= 2:
            if human_answer:
                yield {
                    "type": "avoid",
                    "query": question,
                    "chosen": base_answer or human_answer,
                    "rejected": human_answer if has_real_rejected else "",
                    "label": "rejected_response",
                    "rating": rating,
                    "action": action or "rejected",
                    "tags": tags,
                    "source": "feedback",
                    "metadata": _record_metadata(record),
                }


def _correction_examples(corrections: List[dict]) -> Iterable[Dict[str, Any]]:
    for record in corrections:
        question = _question_from_record(record)
        corrected = _answer_from_record(record)
        base_answer = _base_answer_from_record(record)
        tags = _tags_from_record(record)
        if not question or not corrected:
            continue
        if base_answer:
            if _normalize_text(base_answer).lower() == _normalize_text(corrected).lower():
                yield {
                    "type": "positive",
                    "query": question,
                    "chosen": corrected,
                    "rejected": "",
                    "label": "human_corrected_answer_no_rejected_variant",
                    "rating": int(record.get("rating", 3) or 3),
                    "action": "edited",
                    "tags": tags,
                    "source": "corrections",
                    "metadata": _record_metadata(record),
                }
                continue
            yield {
                "type": "preference",
                "query": question,
                "chosen": corrected,
                "rejected": base_answer,
                "label": "human_corrected_pair",
                "rating": int(record.get("rating", 3) or 3),
                "action": "edited",
                "tags": tags,
                "source": "corrections",
                "metadata": _record_metadata(record),
            }
        else:
            yield {
                "type": "positive",
                "query": question,
                "chosen": corrected,
                "rejected": "",
                "label": "human_corrected_answer",
                "rating": int(record.get("rating", 3) or 3),
                "action": "edited",
                "tags": tags,
                "source": "corrections",
                "metadata": _record_metadata(record),
            }


def build_reward_dataset() -> List[Dict[str, Any]]:
    dataset = []
    dataset.extend(_preference_examples(read_all_feedback()))
    dataset.extend(_correction_examples(read_corrections()))
    return _dedupe_by_query(dataset)


def build_rlhf_readiness_report(dataset: List[Dict[str, Any]] | None = None) -> Dict[str, Any]:
    dataset = dataset if dataset is not None else build_reward_dataset()
    sft_count = sum(1 for row in dataset if row.get("query") and row.get("chosen"))
    dpo_count = sum(1 for row in dataset if row.get("query") and row.get("chosen") and row.get("rejected"))
    avoid_count = sum(1 for row in dataset if row.get("type") == "avoid")
    positive_count = sum(1 for row in dataset if row.get("type") == "positive")
    preference_count = sum(1 for row in dataset if row.get("type") == "preference")

    recommendations = []
    if sft_count < MIN_SFT_FOR_FINE_TUNE:
        recommendations.append(
            f"Collect {MIN_SFT_FOR_FINE_TUNE - sft_count} more approved/edited examples before SFT fine-tuning."
        )
    if dpo_count < MIN_DPO_FOR_FINE_TUNE:
        recommendations.append(
            f"Collect {MIN_DPO_FOR_FINE_TUNE - dpo_count} more chosen/rejected pairs before DPO training."
        )
    if len(dataset) < MIN_REWARD_FOR_REWARD_MODEL:
        recommendations.append(
            f"Collect {MIN_REWARD_FOR_REWARD_MODEL - len(dataset)} more scored feedback rows before reward-model training."
        )
    if not recommendations:
        recommendations.append("Dataset size is enough to start a training experiment after manual quality review.")

    return {
        "mode_now": "feedback_driven_rag",
        "fine_tune_ready": sft_count >= MIN_SFT_FOR_FINE_TUNE,
        "dpo_ready": dpo_count >= MIN_DPO_FOR_FINE_TUNE,
        "reward_model_ready": len(dataset) >= MIN_REWARD_FOR_REWARD_MODEL,
        "counts": {
            "reward_rows": len(dataset),
            "sft_examples": sft_count,
            "dpo_pairs": dpo_count,
            "positive_examples": positive_count,
            "preference_pairs": preference_count,
            "avoid_examples": avoid_count,
        },
        "targets": {
            "sft_examples": MIN_SFT_FOR_FINE_TUNE,
            "dpo_pairs": MIN_DPO_FOR_FINE_TUNE,
            "reward_rows": MIN_REWARD_FOR_REWARD_MODEL,
        },
        "recommendations": recommendations,
    }


def export_reward_dataset(path: str = EXPORT_FILE) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    dataset = build_reward_dataset()
    with open(path, "w", encoding="utf-8") as fh:
        for row in dataset:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path


def export_sft_and_dpo_datasets() -> dict:
    sft_path = os.path.join(EXPORT_DIR, "sft_dataset.jsonl")
    dpo_path = os.path.join(EXPORT_DIR, "dpo_dataset.jsonl")
    
    dataset = build_reward_dataset()
    sft_count = 0
    dpo_count = 0
    
    system_content = "You are a professional customer support assistant for m.Stock by Mirae Asset. Write structured, helpful responses grounded strictly in the provided context."
    
    with open(sft_path, "w", encoding="utf-8") as f_sft, open(dpo_path, "w", encoding="utf-8") as f_dpo:
        for row in dataset:
            query = row.get("query")
            chosen = row.get("chosen")
            rejected = row.get("rejected")
            
            # SFT includes positive and preference chosen samples
            if query and chosen:
                sft_item = {
                    "messages": [
                        {"role": "system", "content": system_content},
                        {"role": "user", "content": query},
                        {"role": "assistant", "content": chosen}
                    ]
                }
                f_sft.write(json.dumps(sft_item, ensure_ascii=False) + "\n")
                sft_count += 1
            
            # DPO requires prompt, chosen, and a non-empty rejected sample
            if query and chosen and rejected:
                dpo_item = {
                    "prompt": query,
                    "chosen": chosen,
                    "rejected": rejected
                }
                f_dpo.write(json.dumps(dpo_item, ensure_ascii=False) + "\n")
                dpo_count += 1
                
    readiness = build_rlhf_readiness_report(dataset)
    return {
        "status": "success",
        "sft_file": sft_path,
        "sft_count": sft_count,
        "dpo_file": dpo_path,
        "dpo_count": dpo_count,
        "readiness": readiness,
    }


if __name__ == "__main__":
    output = export_reward_dataset()
    print(output)
