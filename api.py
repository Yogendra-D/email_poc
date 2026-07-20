import json
import os
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from app.core.feedback_service import (
    ensure_feedback_files,
    read_all_feedback,
    read_corrections,
    read_corrections_stats,
    read_feedback_stats,
    load_global_insights,
    get_feedback_patterns,
    load_user_prefs,
    save_correction_pair,
    save_feedback_record,
    update_global_insights,
    update_user_prefs,
)
from app.core.semantic_memory_service import add_memory_from_feedback, backfill_semantic_memory_from_feedback

from app.core.queue_service import (
    add_to_queue,
    approve_queue_item,
    ensure_queue_file,
    get_queue,
    reject_queue_item,
)
from app.core.retrieval_service import build_answer
from app.core.reddis import qa_cache
from app.core.limit import EmailRateLimiter
from app.core.reward_dataset_export import build_rlhf_readiness_report, export_sft_and_dpo_datasets

_rate_limiter = EmailRateLimiter()


app = FastAPI(title="m.Stock Email POC - Milvus RAG")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_ALLOWED_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
_ALLOWED_PDF_EXT = (".pdf",)
_ALLOWED_VOICE_EXT = (".mp3", ".wav", ".ogg", ".m4a", ".webm", ".flac")
_ALLOWED_FILE_EXT = _ALLOWED_IMAGE_EXT + _ALLOWED_PDF_EXT + _ALLOWED_VOICE_EXT

ensure_feedback_files()


@app.on_event("startup")
def _on_startup():
    """Complete startup instantly — run heavy Milvus I/O in a background thread."""
    ensure_queue_file()

    import threading

    def _bg_load():
        try:
            backfill_semantic_memory_from_feedback()
        except Exception as exc:
            import logging
            logging.warning(f"backfill_semantic_memory error: {exc}")
        try:
            from app.core.retrieval_service import _ensure_collection_loaded
            _ensure_collection_loaded()
        except Exception as exc:
            import logging
            logging.warning(f"Could not pre-load mirae_chunks: {exc}")

    threading.Thread(target=_bg_load, daemon=True, name="milvus-preload").start()



class EmailRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {
        "user_id": "user123",
        "email_content": "How do I update my mobile number?",
        "file": [],
        "save_output": False,
        "uuid_path": None,
    }})
    user_id: Optional[str] = Field(None)
    email_content: Optional[str] = Field(None)
    file: List[Any] = Field(default_factory=list)
    save_output: bool = Field(False)
    uuid_path: Optional[str] = Field(None)
    session_id: Optional[str] = Field(None, description="Optional conversation session id")


class FeedbackRequest(BaseModel):
    question: str
    bot_response: str
    agent_response: str
    action: str
    rating: int = 3
    accuracy: Optional[int] = None
    helpfulness: Optional[int] = None
    tone: Optional[int] = None
    missing_steps: bool = False
    too_generic: bool = False
    manual_feedback: Optional[str] = None
    tags: List[str] = []
    user_id: str = "unknown"


SESSIONS_FILE = os.path.join(os.path.dirname(__file__), "feedback", "sessions.json")
MAX_HISTORY = 5


def _session_key(user_id: str, session_id: str) -> str:
    return f"{user_id}:{session_id}"


def _load_all_sessions() -> dict:
    if os.path.exists(SESSIONS_FILE):
        try:
            with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_all_sessions(sessions: dict) -> None:
    os.makedirs(os.path.dirname(SESSIONS_FILE), exist_ok=True)
    try:
        with open(SESSIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(sessions, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def _get_history(user_id: str, session_id: str) -> List[Dict]:
    sessions = _load_all_sessions()
    return sessions.get(_session_key(user_id, session_id), [])


def _add_to_history(user_id: str, session_id: str, question: str, answer: str):
    sessions = _load_all_sessions()
    key = _session_key(user_id, session_id)
    history = sessions.get(key, [])
    history.append({
        "question": question,
        "answer": answer,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    if len(history) > MAX_HISTORY:
        history = history[-MAX_HISTORY:]
    sessions[key] = history
    _save_all_sessions(sessions)


def _clear_session(user_id: str, session_id: str):
    sessions = _load_all_sessions()
    sessions.pop(_session_key(user_id, session_id), None)
    _save_all_sessions(sessions)


@app.get("/")
def root():
    return {"status": "ok", "service": "m.Stock RAG API (Milvus)"}


@app.get("/health")
def health():
    try:
        from pymilvus import MilvusClient
        m = MilvusClient(uri="http://localhost:19530")
        m.list_collections()
        milvus_status = "connected"
    except Exception:
        milvus_status = "disconnected"
    return {"status": "ok", "milvus": milvus_status}


@app.post("/email")
async def email_response(payload: EmailRequest) -> Dict[str, Any]:
    user_id = str(payload.user_id or "default_user")
    email_content = payload.email_content
    raw_files = payload.file if isinstance(payload.file, list) else []
    save_output = payload.save_output
    uuid_path = payload.uuid_path

    files: List[str] = []
    for f in raw_files:
        s = str(f).strip()
        if not s:
            continue
        ext = os.path.splitext(s)[1].lower()
        if ext not in _ALLOWED_FILE_EXT:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")
        files.append(s)

    has_email = bool(email_content and str(email_content).strip())
    if not has_email and not files:
        raise HTTPException(status_code=400, detail="email_content or valid files are required.")

    # --- Rate limit check --------------------------------------------------
    limit_check = _rate_limiter.check_limit(user_id)
    if not limit_check["allowed"]:
        raise HTTPException(
            status_code=429,
            detail={
                "error": "rate_limit_exceeded",
                "message": limit_check["message"],
                "wait_seconds": limit_check["wait_time"],
                "remaining": 0,
            },
        )
    # -----------------------------------------------------------------------

    sid = str(payload.session_id or uuid.uuid4())
    feedback_patterns = get_feedback_patterns()
    result = build_answer(
        email_content=email_content,
        user_preferences=load_user_prefs().get(user_id, {}),
        global_insights=load_global_insights(),
        conversation_history=_get_history(user_id, sid),
        positive_feedback_patterns=feedback_patterns["positive"],
        negative_feedback_patterns=feedback_patterns["negative"],
    )

    if result.get("status") == "success" and result.get("output"):
        _add_to_history(user_id, sid, email_content or "", result["output"])
        result["session_id"] = sid

    response: Dict[str, Any] = {"response": result}
    if save_output:
        output_file = uuid_path or f"output_{uuid.uuid4()}.json"
        with open(output_file, "w", encoding="utf-8") as json_file:
            json.dump(result, json_file, indent=4, default=lambda x: float(x) if isinstance(x, Decimal) else x)
        response["saved_to"] = output_file
    return response


UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


def _cleanup_old_uploads(max_age_days: int = 2) -> int:
    """Delete uploaded files older than max_age_days. Runs on startup."""
    import time
    cutoff = time.time() - (max_age_days * 86400)
    removed = 0
    for fname in os.listdir(UPLOAD_DIR):
        fpath = os.path.join(UPLOAD_DIR, fname)
        if os.path.isfile(fpath) and os.path.getmtime(fpath) < cutoff:
            try:
                os.remove(fpath)
                removed += 1
            except Exception:
                pass
    if removed:
        print(f"Uploads cleanup: removed {removed} file(s) older than {max_age_days} days.")
    return removed


_cleanup_old_uploads(max_age_days=2)


@app.post("/email/upload")
async def email_upload(
    email_content: Optional[str] = Form(None),
    user_id: Optional[str] = Form("default_user"),
    session_id: Optional[str] = Form(None),
    files: List[UploadFile] = File(default=[]),
) -> Dict[str, Any]:
    image_paths, pdf_paths, voice_paths = [], [], []

    for upload in files:
        if not upload.filename:
            continue
        ext = os.path.splitext(upload.filename)[1].lower()
        if ext not in _ALLOWED_FILE_EXT:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")
        dest = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}{ext}")
        with open(dest, "wb") as f:
            f.write(await upload.read())
        if ext in _ALLOWED_IMAGE_EXT:
            image_paths.append(dest)
        elif ext in _ALLOWED_PDF_EXT:
            pdf_paths.append(dest)
        elif ext in _ALLOWED_VOICE_EXT:
            voice_paths.append(dest)

    has_email = bool(email_content and str(email_content).strip())
    if not has_email and not image_paths and not pdf_paths and not voice_paths:
        raise HTTPException(status_code=400, detail="email_content or valid files are required.")

    uid = str(user_id or "default_user")

    # --- Rate limit check --------------------------------------------------
    limit_check = _rate_limiter.check_limit(uid)
    if not limit_check["allowed"]:
        raise HTTPException(
            status_code=429,
            detail={
                "error": "rate_limit_exceeded",
                "message": limit_check["message"],
                "wait_seconds": limit_check["wait_time"],
                "remaining": 0,
            },
        )
    # -----------------------------------------------------------------------

    sid = str(session_id or uuid.uuid4())
    conversation_history = _get_history(uid, sid)

    feedback_patterns = get_feedback_patterns()
    result = build_answer(
        email_content=email_content,
        user_preferences=load_user_prefs().get(uid, {}),
        global_insights=load_global_insights(),
        conversation_history=conversation_history,
        positive_feedback_patterns=feedback_patterns["positive"],
        negative_feedback_patterns=feedback_patterns["negative"],
    )

    if result.get("status") == "success" and result.get("output"):
        _add_to_history(uid, sid, email_content or "", result["output"])

    result["session_id"] = sid
    return {"response": result}


@app.delete("/session/{user_id}/{session_id}")
def clear_session(user_id: str, session_id: str):
    _clear_session(user_id, session_id)
    return {"status": "cleared", "session_id": session_id}


@app.get("/session/{user_id}/{session_id}")
def get_session_history(user_id: str, session_id: str):
    history = _get_history(user_id, session_id)
    return {"session_id": session_id, "exchanges": len(history), "history": history}


@app.get("/rate-limit/status/{user_id}")
def rate_limit_status(user_id: str):
    """Check how many queries a user has left in the current window."""
    status = _rate_limiter.get_status(user_id)
    return {
        "user_id": user_id,
        "remaining": status["remaining"],
        "max_per_window": _rate_limiter.MAX_EMAILS,
        "window_seconds": _rate_limiter.WINDOW_SECONDS,
        "wait_seconds": status["wait_time"],
        "allowed": status["remaining"] > 0,
    }


@app.post("/feedback")
def save_feedback(request: FeedbackRequest) -> Dict[str, Any]:
    if request.action not in ("approved", "edited", "rejected"):
        raise HTTPException(status_code=400, detail="action must be: approved / edited / rejected")
    if not 1 <= request.rating <= 5:
        raise HTTPException(status_code=400, detail="rating must be between 1 and 5")

    accuracy = request.accuracy
    helpfulness = request.helpfulness
    tone = request.tone
    missing_steps = request.missing_steps
    too_generic = request.too_generic

    if accuracy is None or helpfulness is None or tone is None:
        try:
            from app.core.retrieval_service import search_milvus, search_faq
            from app.core.prompt import judge_feedback_metrics
            
            # Retrieve context for judging
            chunks = search_milvus(request.question, top_k=5)
            faqs = search_faq(request.question, top_k=2)
            context_parts = []
            if faqs:
                context_parts.append("FAQ ANSWERS:\n" + "\n".join(f.get("text", "") for f in faqs))
            if chunks:
                context_parts.append("SCRAPED CONTEXT:\n" + "\n".join(c.get("text", "") for c in chunks))
            context_text = "\n\n".join(context_parts)
            
            # Use agent_response if available, fallback to bot_response
            response_to_judge = request.agent_response.strip() if request.agent_response and request.agent_response.strip() else request.bot_response
            
            judge_metrics = judge_feedback_metrics(request.question, context_text, response_to_judge)
            
            if accuracy is None:
                accuracy = judge_metrics.get("accuracy")
            if helpfulness is None:
                helpfulness = judge_metrics.get("helpfulness")
            if tone is None:
                tone = judge_metrics.get("tone")
            if not missing_steps:
                missing_steps = judge_metrics.get("missing_steps", False)
            if not too_generic:
                too_generic = judge_metrics.get("too_generic", False)
        except Exception as exc:
            import logging
            logging.exception(f"Failed to run LLM judge on feedback: {exc}")

    record = {
        "id": len(read_all_feedback()) + 1,
        "question": request.question,
        "bot_response": request.bot_response,
        "agent_response": request.agent_response,
        "action": request.action,
        "rating": request.rating,
        "feedback": {
            "accuracy": accuracy,
            "helpfulness": helpfulness,
            "tone": tone,
            "missing_steps": missing_steps,
            "too_generic": too_generic,
            "manual_feedback": request.manual_feedback,
            "tags": request.tags,
        },
        "user_id": request.user_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    data = save_feedback_record(record)
    update_user_prefs(request.user_id, request.rating, request.tags, request.manual_feedback or "")
    update_global_insights(request.rating, request.tags, request.question)
    
    # Invalidate Redis cache if negative feedback is given
    if request.rating < 3 or request.action in ("rejected", "edited"):
        try:
            qa_cache.delete_answer(request.question)
        except Exception as exc:
            import logging
            logging.warning(f"Failed to invalidate cache entry on feedback: {exc}")

    try:
        add_memory_from_feedback(record)
    except Exception:
        pass

    injected = False
    injection_reason = ""
    should_inject = request.action == "edited" or (request.action == "approved" and request.rating >= 4)
    if should_inject and request.agent_response.strip():
        auto_approve = str(os.getenv("AUTO_APPROVE_RLHF", "0")).strip().lower() in ("1", "true", "yes", "y")
        quality = "EDITED" if request.action == "edited" else f"RATED_{request.rating}STAR"
        queue_id = add_to_queue(request, quality)
        if auto_approve:
            try:
                approve_result = approve_queue_item(queue_id)
                if approve_result.get("status") == "success":
                    injected = True
                    injection_reason = f"Auto-approved and injected into Milvus from queue item #{queue_id}."
                else:
                    injection_reason = f"Saved to RLHF review queue as item #{queue_id}. Pending human approval."
            except Exception:
                injection_reason = f"Saved to RLHF review queue as item #{queue_id}. Pending human approval."
        else:
            injection_reason = f"Saved to RLHF review queue as item #{queue_id}. Pending human approval."
    elif request.action == "rejected":
        injection_reason = "Rejected - not injected. Noted for improvement tracking."
    else:
        injection_reason = f"Rating {request.rating}/5 - saved to your personal profile only."

    if request.action == "edited" and request.bot_response.strip() and request.agent_response.strip():
        corrections = save_correction_pair({
            "id": len(read_corrections()) + 1,
            "query": request.question,
            "bad_response": request.bot_response.strip(),
            "good_response": request.agent_response.strip(),
            "tags": request.tags,
            "manual_feedback": request.manual_feedback or "",
            "rating": request.rating,
            "user_id": request.user_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        injection_reason += f" Correction pair #{len(corrections)} saved for future fine-tuning."

    return {
        "status": "success",
        "id": record["id"],
        "injected_into_milvus": injected,
        "injection_reason": injection_reason,
        "total_feedback": len(data),
        "message": f"Feedback saved. {injection_reason}",
    }

@app.get("/feedback/all")
def feedback_all():
    data = read_all_feedback()
    return {"total": len(data), "data": data}


@app.get("/insights")
def insights():
    return load_global_insights()


@app.get("/corrections")
def corrections():
    data = read_corrections()
    return {
        "total": len(data),
        "note": "Each pair has query, bad_response (original GPT), good_response (agent-edited). Use these for fine-tuning.",
        "data": data,
    }


@app.get("/corrections/stats")
def corrections_stats():
    return read_corrections_stats()


@app.get("/feedback/stats")
def feedback_stats():
    return read_feedback_stats()

@app.get("/user/preferences/{user_id}")
def user_preferences(user_id: str):
    prefs = load_user_prefs()
    return {"user_id": user_id, "preferences": prefs.get(user_id, {})}

@app.get("/rlhf/queue")
def rlhf_queue():
    return get_queue()


@app.post("/rlhf/queue/{queue_id}/approve")
def approve_rlhf_queue_item(queue_id: int):
    result = approve_queue_item(queue_id)
    if result.get("status") == "error":
        raise HTTPException(status_code=result.get("code", 500), detail=result.get("detail", "Unknown error"))
    return result



@app.post("/rlhf/queue/{queue_id}/reject")
def reject_rlhf_queue_item(queue_id: int):
    result = reject_queue_item(queue_id)
    if result.get("status") == "error":
        raise HTTPException(status_code=result.get("code", 500), detail=result.get("detail", "Unknown error"))
    return result


@app.get("/cache/stats")
def cache_stats():
    """Show Redis cache status and number of cached answers."""
    return qa_cache.stats()


@app.post("/cache/flush")
def cache_flush():
    """Clear all cached answers (use after knowledge base update)."""
    removed = qa_cache.flush()
    return {"status": "ok", "removed": removed, "message": f"Flushed {removed} cached answers."}


@app.get("/rlhf/export")
def rlhf_export():
    """Compile and export all approved RLHF/feedback entries into SFT and DPO training sets."""
    result = export_sft_and_dpo_datasets()
    if result.get("status") != "success":
        raise HTTPException(status_code=500, detail="Failed to compile and export datasets.")
    return result


@app.get("/rlhf/readiness")
def rlhf_readiness():
    """Show whether current feedback data is enough for fine-tuning or reward-model training."""
    return build_rlhf_readiness_report()
