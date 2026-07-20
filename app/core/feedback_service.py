import json
import os

from app.core.model_singleton import get_embed_model


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
FEEDBACK_FILE = os.path.join(BASE_DIR, "feedback", "feedback.json")
USER_PREFS_FILE = os.path.join(BASE_DIR, "feedback", "user_preferences.json")
GLOBAL_INSIGHTS_FILE = os.path.join(BASE_DIR, "feedback", "global_insights.json")
CORRECTIONS_FILE = os.path.join(BASE_DIR, "feedback", "corrections.json")


def ensure_feedback_files() -> None:
    os.makedirs(os.path.dirname(FEEDBACK_FILE), exist_ok=True)
    defaults = [
        (FEEDBACK_FILE, []),
        (USER_PREFS_FILE, {}),
        (GLOBAL_INSIGHTS_FILE, {
            "total_feedback": 0,
            "total_injected": 0,
            "tag_counts": {},
            "common_issues": [],
            "high_rated_topics": [],
        }),
        (CORRECTIONS_FILE, []),
    ]
    for path, default in defaults:
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(default, fh, indent=2, ensure_ascii=False)


def _load_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save_json(path: str, payload) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def load_user_prefs() -> dict:
    return _load_json(USER_PREFS_FILE, {})


def load_global_insights() -> dict:
    return _load_json(GLOBAL_INSIGHTS_FILE, {})


def _feedback_pattern_entry(item: dict) -> dict:
    feedback = item.get("feedback", {}) or {}
    return {
        "question": item.get("question", ""),
        "tags": feedback.get("tags", []),
        "manual_feedback": feedback.get("manual_feedback") or item.get("manual_feedback") or "",
        "bot_response": item.get("bot_response", ""),
        "agent_response": item.get("agent_response", ""),
        "action": item.get("action", ""),
        "rating": item.get("rating", 3),
    }


def get_feedback_patterns(limit: int = 10) -> dict:
    """Return recent positive and negative feedback with full metadata for retrieval."""
    data = _load_json(FEEDBACK_FILE, [])
    positive, negative = [], []
    for item in reversed(data):
        action = str(item.get("action", "")).lower()
        rating = int(item.get("rating", 3) or 3)
        entry = _feedback_pattern_entry(item)
        if action in ("approved", "edited") or rating >= 4:
            if len(positive) < limit:
                positive.append(entry)
        elif action == "rejected" or rating <= 2:
            if len(negative) < limit:
                negative.append(entry)
        if len(positive) >= limit and len(negative) >= limit:
            break
    return {"positive": positive, "negative": negative}


def get_negative_feedback_patterns(limit: int = 5) -> list:
    return get_feedback_patterns(limit=limit)["negative"]


def get_positive_feedback_patterns(limit: int = 5) -> list:
    return get_feedback_patterns(limit=limit)["positive"]


def increment_total_injected() -> None:
    g = load_global_insights()
    g["total_injected"] = g.get("total_injected", 0) + 1
    _save_json(GLOBAL_INSIGHTS_FILE, g)



def search_similar_corrections(query: str, top_k: int = 3, min_score: float = 0.25) -> list:
    """Find past agent corrections semantically similar to the current query."""
    corrections = read_corrections()
    if not corrections or not query:
        return []
    try:
        model = get_embed_model()
        query_emb = model.encode([query])[0]
        scored = []
        for item in corrections:
            text = item.get("query", "")
            if not text:
                continue
            emb = model.encode([text])[0]
            dot = sum(a * b for a, b in zip(query_emb, emb))
            norm_q = sum(a * a for a in query_emb) ** 0.5
            norm_t = sum(b * b for b in emb) ** 0.5
            score = dot / (norm_q * norm_t) if norm_q and norm_t else 0.0
            if score >= min_score:
                scored.append((score, item))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:top_k]]
    except Exception:
        return corrections[-top_k:]


def update_user_prefs(user_id: str, rating: int, tags: list, manual_feedback: str) -> None:
    prefs = load_user_prefs()
    p = prefs.get(user_id, {
        "total_feedback": 0,
        "avg_rating": 0.0,
        "tag_counts": {},
        "manual_notes": [],
        "preferred_style": None,
        "high_rated_count": 0,
    })
    n = p["total_feedback"]
    p["avg_rating"] = round((p["avg_rating"] * n + rating) / (n + 1), 2)
    p["total_feedback"] = n + 1
    if rating >= 4:
        p["high_rated_count"] = p.get("high_rated_count", 0) + 1
    for tag in (tags or []):
        p["tag_counts"][tag] = p["tag_counts"].get(tag, 0) + 1
    if manual_feedback and manual_feedback.strip():
        p["manual_notes"].append(manual_feedback.strip())
        p["manual_notes"] = p["manual_notes"][-10:]
    top_tags = sorted(p["tag_counts"].items(), key=lambda x: -x[1])
    p["preferred_style"] = ", ".join(t for t, _ in top_tags[:3]) if top_tags else None
    prefs[user_id] = p
    _save_json(USER_PREFS_FILE, prefs)


def update_global_insights(rating: int, tags: list, question: str) -> None:
    g = load_global_insights()
    g["total_feedback"] = g.get("total_feedback", 0) + 1
    for tag in (tags or []):
        g["tag_counts"][tag] = g["tag_counts"].get(tag, 0) + 1
    top = sorted(g["tag_counts"].items(), key=lambda x: -x[1])
    g["common_issues"] = [t for t, _ in top[:5]]
    if rating >= 4 and question:
        topic = question[:120].strip()
        if topic not in g.get("high_rated_topics", []):
            g.setdefault("high_rated_topics", []).append(topic)
            g["high_rated_topics"] = g["high_rated_topics"][-20:]
    _save_json(GLOBAL_INSIGHTS_FILE, g)


def save_feedback_record(record: dict) -> list:
    data = _load_json(FEEDBACK_FILE, [])
    data.append(record)
    _save_json(FEEDBACK_FILE, data)
    try:
        from app.core.reward_dataset_export import export_reward_dataset
        export_reward_dataset()
    except Exception:
        pass
    return data


def save_correction_pair(pair: dict) -> list:
    data = _load_json(CORRECTIONS_FILE, [])
    data.append(pair)
    _save_json(CORRECTIONS_FILE, data)
    try:
        from app.core.reward_dataset_export import export_reward_dataset
        export_reward_dataset()
    except Exception:
        pass
    return data


def read_all_feedback() -> list:
    return _load_json(FEEDBACK_FILE, [])


def read_corrections() -> list:
    return _load_json(CORRECTIONS_FILE, [])


def read_feedback_stats() -> dict:
    data = read_all_feedback()
    if not data:
        return {"total": 0}
    actions = {"approved": 0, "edited": 0, "rejected": 0}
    ratings = []
    for r in data:
        action = r.get("action", "unknown")
        if action in actions:
            actions[action] += 1
        if r.get("rating"):
            ratings.append(r["rating"])
    global_insights = load_global_insights()
    return {
        "total": len(data),
        "actions": actions,
        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else 0,
        "injected_into_milvus": global_insights.get("total_injected", 0),
    }


def read_corrections_stats() -> dict:
    data = read_corrections()
    if not data:
        return {"total": 0, "message": "No corrections yet. Edit a response to create the first pair."}
    tag_counts = {}
    for c in data:
        for tag in c.get("tags", []):
            tag_counts[tag] = tag_counts.get(tag, 0) + 1
    top_issues = sorted(tag_counts.items(), key=lambda x: -x[1])
    return {
        "total_pairs": len(data),
        "top_issues_corrected": [t for t, _ in top_issues[:5]],
        "fine_tuning_ready": len(data) >= 50,
        "message": f"{len(data)} correction pairs collected. Need 500+ for fine-tuning." if len(data) < 500
        else f"{len(data)} pairs - enough to start fine-tuning!",
    }
