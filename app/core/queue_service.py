import json
import os
from datetime import datetime, timezone

from pymilvus import MilvusClient
from app.core.model_singleton import get_embed_model


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
RLHF_QUEUE_FILE = os.path.join(BASE_DIR, "feedback", "rlhf_queue.json")
COLLECTION = "mirae_chunks"
URL_MAX_LENGTH = 500
TITLE_MAX_LENGTH = 500
TEXT_MAX_LENGTH = 10000
MIN_ANSWER_WORDS = 12


def _trim_varchar(value, max_bytes: int) -> str:
    text = str(value or "")
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def _validation_errors(item: dict) -> list:
    question = str(item.get("question") or "").strip()
    answer = str(item.get("agent_response") or "").strip()
    rating = int(item.get("rating", 0) or 0)
    errors = []
    if not question:
        errors.append("question is empty")
    if not answer:
        errors.append("approved answer is empty")
    if len(answer.split()) < MIN_ANSWER_WORDS:
        errors.append(f"approved answer must have at least {MIN_ANSWER_WORDS} words")
    if rating < 4 and str(item.get("action", "")).lower() != "edited":
        errors.append("approval requires rating >= 4 unless the answer was edited")
    return errors


def ensure_queue_file() -> None:
    os.makedirs(os.path.dirname(RLHF_QUEUE_FILE), exist_ok=True)
    if not os.path.exists(RLHF_QUEUE_FILE):
        with open(RLHF_QUEUE_FILE, "w", encoding="utf-8") as fh:
            json.dump([], fh, indent=2)


def _load_queue() -> list:
    try:
        with open(RLHF_QUEUE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save_queue(queue: list) -> None:
    with open(RLHF_QUEUE_FILE, "w", encoding="utf-8") as f:
        json.dump(queue, f, indent=2, ensure_ascii=False)


def add_to_queue(request, quality: str) -> int:
    queue = _load_queue()
    queue.append({
        "id": len(queue) + 1,
        "question": request.question,
        "bot_response": request.bot_response,
        "agent_response": request.agent_response,
        "action": request.action,
        "rating": request.rating,
        "manual_feedback": request.manual_feedback,
        "tags": request.tags,
        "quality": quality,
        "status": "pending",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reviewed_at": None,
    })
    _save_queue(queue)
    return queue[-1]["id"]


def get_queue() -> dict:
    queue = _load_queue()
    return {
        "total": len(queue),
        "pending": len([q for q in queue if q.get("status") == "pending"]),
        "approved": len([q for q in queue if q.get("status") == "approved"]),
        "rejected": len([q for q in queue if q.get("status") == "rejected"]),
        "data": queue,
    }


def _inject_rlhf_item_to_milvus(item: dict) -> bool:
    milvus = MilvusClient(uri=os.getenv("MILVUS_URI", "http://localhost:19530"))
    embed_model = get_embed_model()
    quality = item.get("quality", "APPROVED")
    combined = f"Question: {item['question']}\nAnswer: {item['agent_response']}"

    stored_text = _trim_varchar(combined, TEXT_MAX_LENGTH)
    embedding = embed_model.encode([stored_text]).tolist()
    milvus.insert(COLLECTION, [{
        "url": _trim_varchar(f"internal://rlhf/{quality.lower()}", URL_MAX_LENGTH),
        "title": _trim_varchar(f"[{quality}] {item['question']}", TITLE_MAX_LENGTH),
        "text": stored_text,
        "embedding": embedding[0],
    }])
    return True


def approve_queue_item(queue_id: int) -> dict:
    queue = _load_queue()
    item = next((q for q in queue if q.get("id") == queue_id), None)
    if not item:
        return {"status": "error", "detail": "Queue item not found", "code": 404}
    if item.get("status") != "pending":
        return {"status": "error", "detail": f"Queue item already {item.get('status')}", "code": 400}
    errors = _validation_errors(item)
    if errors:
        return {
            "status": "error",
            "detail": "Queue item failed quality checks: " + "; ".join(errors),
            "code": 400,
        }
    _inject_rlhf_item_to_milvus(item)
    item["status"] = "approved"
    item["reviewed_at"] = datetime.now(timezone.utc).isoformat()
    _save_queue(queue)
    try:
        from app.core.feedback_service import increment_total_injected
        increment_total_injected()
    except Exception:
        pass
    return {
        "status": "success",
        "message": f"Queue item #{queue_id} approved and injected into Milvus.",
        "queue_id": queue_id,
        "injected_into_milvus": True,
    }


def reject_queue_item(queue_id: int) -> dict:
    queue = _load_queue()
    item = next((q for q in queue if q.get("id") == queue_id), None)
    if not item:
        return {"status": "error", "detail": "Queue item not found", "code": 404}
    if item.get("status") != "pending":
        return {"status": "error", "detail": f"Queue item already {item.get('status')}", "code": 400}
    item["status"] = "rejected"
    item["reviewed_at"] = datetime.now(timezone.utc).isoformat()
    _save_queue(queue)
    return {
        "status": "success",
        "message": f"Queue item #{queue_id} rejected. It was not injected into Milvus.",
        "queue_id": queue_id,
    }
