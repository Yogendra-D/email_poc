import os
import json

from dotenv import load_dotenv
from loguru import logger
from openai import AzureOpenAI
from pymilvus import MilvusClient
from app.core.model_singleton import get_embed_model
from app.core.lang_trans import add_lang_support, translate_support_response
from app.core.limit import EmailRateLimiter
from app.core.prompt import analyze_email_content, format_grounded_answer, generate_dynamic_response, judge_response
from app.core.reddis import qa_cache
from app.core.reward_service import build_reward_feedback, merge_judge_result, needs_safe_fallback, score_answer
from app.core.semantic_memory_service import search_semantic_memory


load_dotenv(override=True)
azure_api_key = os.getenv("API_Key")
azure_endpoint = os.getenv("End_point")
azure_api_version = os.getenv("API_version")

client = AzureOpenAI(
    azure_endpoint=azure_endpoint,
    api_key=azure_api_key,
    api_version=azure_api_version,
)

milvus = MilvusClient(uri=os.getenv("MILVUS_URI", "http://localhost:19530"))
COLLECTION = "mirae_chunks"
rate_limiter = EmailRateLimiter()


def _guess_language_from_script(text: str) -> str:
    """
    Detect language from Unicode script ranges without any API call.
    Used as a fallback when LLM-based detection fails.
    Covers all major Indian scripts + common world scripts.
    """
    counts: dict[str, int] = {
        "Devanagari": 0, "Bengali": 0, "Tamil": 0, "Telugu": 0,
        "Kannada": 0, "Malayalam": 0, "Gujarati": 0, "Gurmukhi": 0,
        "Odia": 0, "Arabic": 0, "Sinhala": 0, "Thai": 0,
        "Burmese": 0, "Khmer": 0, "CJK": 0, "Cyrillic": 0,
        "Greek": 0, "Hebrew": 0,
    }
    for ch in text:
        cp = ord(ch)
        if 0x0900 <= cp <= 0x097F:
            counts["Devanagari"] += 1
        elif 0x0980 <= cp <= 0x09FF:
            counts["Bengali"] += 1
        elif 0x0B80 <= cp <= 0x0BFF:
            counts["Tamil"] += 1
        elif 0x0C00 <= cp <= 0x0C7F:
            counts["Telugu"] += 1
        elif 0x0C80 <= cp <= 0x0CFF:
            counts["Kannada"] += 1
        elif 0x0D00 <= cp <= 0x0D7F:
            counts["Malayalam"] += 1
        elif 0x0A80 <= cp <= 0x0AFF:
            counts["Gujarati"] += 1
        elif 0x0A00 <= cp <= 0x0A7F:
            counts["Gurmukhi"] += 1
        elif 0x0B00 <= cp <= 0x0B7F:
            counts["Odia"] += 1
        elif 0x0600 <= cp <= 0x06FF:
            counts["Arabic"] += 1
        elif 0x0D80 <= cp <= 0x0DFF:
            counts["Sinhala"] += 1
        elif 0x0E00 <= cp <= 0x0E7F:
            counts["Thai"] += 1
        elif 0x1000 <= cp <= 0x109F:
            counts["Burmese"] += 1
        elif 0x1780 <= cp <= 0x17FF:
            counts["Khmer"] += 1
        elif (0x4E00 <= cp <= 0x9FFF) or (0x3040 <= cp <= 0x30FF) or (0xAC00 <= cp <= 0xD7AF):
            counts["CJK"] += 1
        elif 0x0400 <= cp <= 0x04FF:
            counts["Cyrillic"] += 1
        elif 0x0370 <= cp <= 0x03FF:
            counts["Greek"] += 1
        elif 0x0590 <= cp <= 0x05FF:
            counts["Hebrew"] += 1

    dominant = max(counts, key=counts.get)
    if counts[dominant] == 0:
        return "Unknown"

    script_to_lang = {
        "Devanagari": "Hindi",
        "Bengali": "Bengali",
        "Tamil": "Tamil",
        "Telugu": "Telugu",
        "Kannada": "Kannada",
        "Malayalam": "Malayalam",
        "Gujarati": "Gujarati",
        "Gurmukhi": "Punjabi",
        "Odia": "Odia",
        "Arabic": "Arabic",
        "Sinhala": "Sinhala",
        "Thai": "Thai",
        "Burmese": "Burmese",
        "Khmer": "Khmer",
        "CJK": "Chinese (Simplified)",
        "Cyrillic": "Russian",
        "Greek": "Greek",
        "Hebrew": "Hebrew",
    }
    return script_to_lang.get(dominant, "Unknown")

def _ensure_collection_loaded(timeout: int = 30) -> bool:
    """
    Load mirae_chunks and wait until its load state is LOADED.
    Returns True if loaded successfully, False on timeout/error.
    """
    import time
    try:
        milvus.load_collection(COLLECTION)
    except Exception as e:
        logger.warning(f"load_collection call: {e}")

    # Poll until the collection is actually in LOADED state
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            state = milvus.get_load_state(collection_name=COLLECTION)
            # state is a dict like {"state": <LoadState.Loaded: 3>}
            state_val = str(state.get("state", "")).lower()
            if "loaded" in state_val and "not" not in state_val:
                logger.info(f"Collection '{COLLECTION}' is now LOADED.")
                return True
        except Exception as e:
            logger.warning(f"get_load_state error: {e}")
        time.sleep(0.5)

    logger.error(f"Collection '{COLLECTION}' did not load within {timeout}s.")
    return False

FAQ_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "faq_docs", "faq.json")
try:
    with open(FAQ_PATH, "r", encoding="utf-8") as _faq_file:
        FAQ_DATA = json.load(_faq_file)
except Exception:
    FAQ_DATA = []


def get_timestamp():
    from datetime import datetime
    return datetime.now().isoformat()


def _plain_context_text(text) -> str:
    if text is None:
        return ""
    return " ".join(str(text).replace("\r", " ").replace("\n", " ").split())


def _feedback_text(item: dict) -> str:
    feedback = item.get("feedback", {}) if isinstance(item, dict) else {}
    parts = [
        _plain_context_text(item.get("question", "")),
        _plain_context_text(item.get("bot_response", "")),
        _plain_context_text(item.get("agent_response", "")),
        _plain_context_text(item.get("manual_feedback", "")),
        _plain_context_text(feedback.get("manual_feedback", "")),
        _plain_context_text(" ".join(feedback.get("tags", [])) if isinstance(feedback, dict) else ""),
    ]
    return " ".join(p for p in parts if p).strip()


def _token_set(text: str) -> set[str]:
    import re
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 2}


def search_faq(query: str, top_k: int = 3) -> list:
    query_tokens = _token_set(query)
    if not query_tokens:
        return []

    scored = []
    for item in FAQ_DATA:
        if not isinstance(item, list) or len(item) < 2:
            continue
        title, answer = item[0] or "", item[1] or ""
        if not answer:
            continue
        title_tokens = _token_set(title)
        answer_tokens = _token_set(answer)
        overlap = len(query_tokens & (title_tokens | answer_tokens))
        title_bonus = 3 if query.lower() in title.lower() else 0
        score = overlap + title_bonus
        if score > 0:
            scored.append((score, {"title": title, "text": answer, "source": "faq"}))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def _fallback_response_from_context(query: str, verified_answers: list, semantic_good: list, chunks: list) -> str:
    """Return a safe retrieval-only response when the LLM is unavailable."""
    candidate = ""
    if verified_answers:
        candidate = _plain_context_text(verified_answers[0].get("text", ""))
    elif semantic_good:
        candidate = _plain_context_text(semantic_good[0].get("answer", ""))
    elif chunks:
        candidate = _plain_context_text(chunks[0].get("text", ""))

    if candidate:
        return (
            "Dear Customer,\n\n"
            "Hello, Greetings from m.Stock by Mirae Asset! We are writing to you with reference to your query.\n\n"
            f"Based on our available support knowledge, here is the closest verified guidance for your query about `{query}`:\n\n"
            f"{candidate}\n\n"
            "If this does not fully match your case, please share the exact screen, error message, or step where you are stuck so we can assist more precisely.\n\n"
            "For any further queries or clarification, please call on 1800-2100-818 or write to us at help@mstock.com and we would be glad to assist you.\n\n"
            "Thanks,\nTeam Mirae Asset"
        )

    return (
        "Dear Customer,\n\n"
        "Hello, Greetings from m.Stock by Mirae Asset! We are writing to you with reference to your query.\n\n"
        "We could not generate a complete AI response at the moment. Please share the exact issue, screen name, or error message, and our team will help with a precise m.Stock-specific resolution.\n\n"
        "For any further queries or clarification, please call on 1800-2100-818 or write to us at help@mstock.com and we would be glad to assist you.\n\n"
        "Thanks,\nTeam Mirae Asset"
    )


def _primary_sources_text(faq_hits: list, chunks: list) -> str:
    faq_text = "\n".join(_plain_context_text(x.get("text", "")) for x in (faq_hits or []) if x.get("text"))
    scraped_text = "\n".join(_plain_context_text(x.get("text", "")) for x in (chunks or [])[:3] if x.get("text"))
    return f"FAQ:\n{faq_text}\n\nSCRAPED:\n{scraped_text}".strip()


def _safe_review_response(query: str) -> str:
    return (
        "Dear Customer,\n\n"
        "Hello, Greetings from m.Stock by Mirae Asset! We are writing to you with reference to your query.\n\n"
        "We want to avoid giving you an incomplete or unsupported answer.\n\n"
        f"For your query about `{query}`, please share the exact screen name, error message, account action, or supporting details so we can respond with a precise m.Stock-specific resolution.\n\n"
        "If the issue needs manual review, our support team can assist further at 1800-2100-818 or help@mstock.com.\n\n"
        "Thanks,\nTeam Mirae Asset"
    )


def _faq_supports_answer(query: str, faq_hits: list) -> bool:
    if not faq_hits:
        return False
    query_tokens = _token_set(query)
    top_text = _plain_context_text(faq_hits[0].get("text", ""))
    faq_tokens = _token_set(top_text)
    if not query_tokens or not faq_tokens:
        return False
    overlap_ratio = len(query_tokens & faq_tokens) / len(query_tokens)
    return overlap_ratio >= 0.3


def _faq_needs_scraped_support(query: str, faq_hits: list) -> bool:
    """
    FAQ is trusted first, but may be incomplete.
    If the query implies steps/details and the FAQ answer is too thin, enrich with scraped docs.
    """
    if not faq_hits:
        return True
    top_text = _plain_context_text(faq_hits[0].get("text", ""))
    if not top_text:
        return True

    query_lower = (query or "").lower()
    wants_steps = any(
        token in query_lower
        for token in ("how", "steps", "process", "track", "check", "where", "keep track")
    )
    has_numbered_steps = any(
        line.strip().startswith(tuple(f"{n}." for n in range(1, 10)))
        for line in str(faq_hits[0].get("text", "")).splitlines()
    )
    word_count = len(top_text.split())

    if wants_steps and not has_numbered_steps:
        return True
    if wants_steps and word_count < 45:
        return True
    return False


def _scraped_supports_answer(query: str, chunks: list) -> bool:
    """Heuristic: does scraped context contain enough query tokens to safely answer?"""
    if not chunks:
        return False
    query_tokens = _token_set(query)
    if not query_tokens:
        return False
    top_text = " ".join(_plain_context_text(chunk.get("text", "")) for chunk in chunks[:3])
    ctx_tokens = _token_set(top_text)
    if not ctx_tokens:
        return False
    overlap_ratio = len(query_tokens & ctx_tokens) / len(query_tokens)
    return overlap_ratio >= 0.25


def _primary_sources_support(query: str, faq_hits: list, chunks: list) -> bool:
    """Primary truth sources: FAQ first, then scraped docs."""
    return _faq_supports_answer(query, faq_hits) or _scraped_supports_answer(query, chunks)


def _build_source_packet(query: str, faq_hits: list, chunks: list, verified_answers: list, semantic_good: list) -> dict:
    """
    Priority:
    1. FAQ and scraped docs are both primary truth sources
    2. Approved/edited human answers for phrasing/completeness
    """
    faq_incomplete = _faq_needs_scraped_support(query, faq_hits)

    primary_sections = []
    if faq_hits:
        primary_sections.append(
            "FAQ ANSWERS:\n" + "\n".join(_plain_context_text(x.get("text", "")) for x in faq_hits if x.get("text"))
        )
    if chunks:
        primary_sections.append(
            "SCRAPED MSTOCK CONTEXT:\n" + "\n".join(
                _plain_context_text(x.get("text", "")) for x in chunks[:5] if x.get("text")
            )
        )
    if verified_answers:
        primary_sections.append(
            "HUMAN VERIFIED ANSWERS:\n" + "\n".join(
                _plain_context_text(x.get("text", "")) for x in verified_answers[:2] if x.get("text")
            )
        )
    if semantic_good:
        primary_sections.append(
            "APPROVED/EDITED MEMORY:\n" + "\n".join(
                _plain_context_text(x.get("answer", "")) for x in semantic_good[:2] if x.get("answer")
            )
        )

    return {
        "faq_incomplete": faq_incomplete,
        "primary_text": "\n\n".join(primary_sections).strip(),
    }


def _detect_category(text: str, categories: dict) -> str:
    if not text:
        return "General"
    lowered = text.lower()
    scores = {}
    for category, cfg in categories.items():
        if category == "General":
            continue
        score = sum(1 for kw in cfg["keywords"] if kw in lowered)
        if score > 0:
            scores[category] = score
    if not scores:
        return "General"
    return max(scores, key=lambda k: scores[k])


def _enrich_query(query: str, category: str, categories: dict) -> str:
    boost = categories.get(category, {}).get("search_boost", "")
    return f"{query} {boost}" if boost else query


def _is_generic_query(text: str) -> bool:
    lowered = (text or "").lower().strip()
    if not lowered:
        return True
    tokens = [t for t in lowered.split() if len(t) > 2]
    vague_markers = [
        "help", "issue", "problem", "support", "assist", "please",
        "something", "anything", "query", "question", "error",
        "unable", "need", "please help", "help me",
    ]
    clear_intent_words = [
        "update", "change", "open", "close", "reset", "download",
        "upload", "kyc", "login", "otp", "mobile", "bank", "profile",
        "password", "account", "demat", "order", "fund", "sip",
        "pan", "aadhaar", "nominee", "transfer", "withdraw", "mutual",
        "broker", "charges", "margin", "holding", "statement", "contract",
    ]
    vague_hits = sum(1 for marker in vague_markers if marker in lowered)
    has_clear_intent = any(word in lowered for word in clear_intent_words)
    return ((len(tokens) < 6 and vague_hits >= 1) or vague_hits >= 2) and not has_clear_intent


def search_milvus(query: str, top_k: int = 5) -> list:
    embedding = get_embed_model().encode([query]).tolist()
    try:
        results = milvus.search(
            collection_name=COLLECTION,
            data=embedding,
            limit=top_k,
            output_fields=["url", "title", "text"],
        )
    except Exception as e:
        if "not loaded" in str(e).lower():
            logger.warning("mirae_chunks not loaded - loading now and retrying...")
            _ensure_collection_loaded()
            try:
                results = milvus.search(
                    collection_name=COLLECTION,
                    data=embedding,
                    limit=top_k,
                    output_fields=["url", "title", "text"],
                )
            except Exception as retry_exc:
                logger.exception(f"Milvus search retry failed: {retry_exc}")
                return []
        else:
            logger.exception(f"Milvus search failed: {e}")
            return []
    seen = set()
    chunks = []
    for hit in results[0]:
        text = hit["entity"]["text"]
        if text not in seen:
            seen.add(text)
            chunks.append(hit["entity"])
    return chunks


def search_human_verified_answers(query: str, top_k: int = 3) -> list:
    embedding = get_embed_model().encode([query]).tolist()
    try:
        results = milvus.search(
            collection_name=COLLECTION,
            data=embedding,
            limit=top_k,
            filter='url like "internal://rlhf/%"',
            output_fields=["url", "title", "text"],
        )
    except Exception as e:
        if "not loaded" in str(e).lower():
            logger.warning("mirae_chunks not loaded - loading now and retrying...")
            _ensure_collection_loaded()
            try:
                results = milvus.search(
                    collection_name=COLLECTION,
                    data=embedding,
                    limit=top_k,
                    filter='url like "internal://rlhf/%"',
                    output_fields=["url", "title", "text"],
                )
            except Exception as retry_exc:
                logger.exception(f"Human-verified Milvus search retry failed: {retry_exc}")
                return []
        else:
            logger.exception(f"Human-verified Milvus search failed: {e}")
            return []
    verified = []
    seen = set()
    for hit in results[0]:
        entity = hit["entity"]
        text = entity.get("text", "")
        if text not in seen:
            seen.add(text)
            verified.append(entity)
    return verified


def build_answer(
    email_content=None,
    subject=None,
    remark=None,
    image_text=None,
    voice_text=None,
    pdf_text=None,
    user_preferences=None,
    global_insights=None,
    conversation_history=None,
    negative_feedback_patterns=None,
    positive_feedback_patterns=None,
    categories=None,
):
    start_time = get_timestamp()

    # --- Redis cache check -------------------------------------------------
    # Only cache pure-text queries (no files). Skip cache if multimodal input.
    _cache_key = email_content or ""
    _is_cacheable = (
        bool(_cache_key.strip())
        and not any([image_text, voice_text, pdf_text])
        and not any(ord(char) > 127 for char in _cache_key)
    )
    if _is_cacheable:
        cached_answer = qa_cache.retrieve_answer(_cache_key)
        if cached_answer:
            logger.info("Serving answer from Redis cache for query: {!r:.80}", _cache_key)
            return {
                "status": "success",
                "email_content": email_content,
                "multi_intent": "—",
                "multi_lingual": "—",
                "detected_language": None,
                "detected_category": "cached",
                "deep_link": None,
                "sentiment_analysis": "—",
                "context": [],
                "output": cached_answer,
                "reward_score": {"score": 100, "reasons": ["served from cache"], "needs_rewrite": False},
                "prompt": None,
                "system_content": None,
                "Cost_analysis": [],
                "rate_limit_info": {"message": "ok", "remaining_emails": None},
                "timestamps": {
                    "email_generation_start": start_time,
                    "email_generation_end": get_timestamp(),
                    "total_start": start_time,
                    "total_end": get_timestamp(),
                },
                "user_id": None,
                "timestamp": get_timestamp(),
                "wait_time": None,
                "used_fallback": False,
                "fallback_reason": None,
                "cache_hit": True,
            }
    # -----------------------------------------------------------------------

    multi_intent, multi_lingual, sentiment_analysis, prompt_sentiment, deep_link = analyze_email_content(
        email_content=email_content,
        image_text=image_text,
        voice_text=voice_text,
        pdf_text=pdf_text,
        subject=subject,
    )

    combined_text = " ".join(filter(None, [email_content, image_text, voice_text, pdf_text]))
    detected_language = None
    translated_email = email_content
    has_non_ascii = any(ord(c) > 127 for c in (combined_text or ""))
    # Always attempt detection for non-ASCII text regardless of analyze_email_content result
    should_translate = has_non_ascii or (multi_lingual == "Yes")
    logger.info(f"[LANG] has_non_ascii={has_non_ascii}, multi_lingual={multi_lingual}, should_translate={should_translate}")

    if should_translate and combined_text.strip():
        try:
            detected_language, translated_combined = add_lang_support(combined_text)
            logger.info(f"[LANG] Detected language: {detected_language}")
            if detected_language and detected_language.lower() not in ("english",):
                translated_email = translated_combined
                logger.info(f"[LANG] Translated from {detected_language} -> English for search.")
                multi_lingual = "Yes"  # Force Yes for any non-English language
                logger.info(f"[LANG] multi_lingual forced to Yes — bilingual response will be generated.")
            else:
                detected_language = "English"
                logger.info("[LANG] English query detected — single-language response.")
        except Exception as e:
            import traceback
            logger.warning(f"[LANG] Translation/detection failed: {e}")
            logger.warning(f"[LANG] Traceback: {traceback.format_exc()}")
            # Fallback: if non-ASCII was detected, still mark as multilingual using a script-based guess
            if has_non_ascii:
                detected_language = _guess_language_from_script(combined_text)
                multi_lingual = "Yes"
                logger.info(f"[LANG] Fallback script detection: {detected_language}")


    raw_query = " ".join(filter(None, [translated_email, image_text, voice_text, pdf_text]))
    detected_category = _detect_category(raw_query, categories or {})
    query = _enrich_query(raw_query, detected_category, categories or {})
    logger.info(f"Query category: {detected_category}")

    if _is_generic_query(raw_query):
        clarification = (
            "Dear Customer,\n\n"
            "Hello, Greetings from m.Stock by Mirae Asset! We are writing to you with reference to your query.\n\n"
            "We need a little more detail to answer this accurately.\n\n"
            "Please share the exact issue, screen name, error message, or action you were trying to complete.\n\n"
            "Once you send the details, we will give you a precise m.Stock-specific response.\n\n"
            "Thanks,\nTeam Mirae Asset"
        )
        if multi_lingual == "Yes" and detected_language and detected_language.lower() not in ("english", ""):
            try:
                translated_clarification = translate_support_response(clarification, detected_language)
                if translated_clarification:
                    clarification = f"{translated_clarification}\n\n---\n\n{clarification}"
            except Exception as exc:
                logger.warning("[LANG] Clarification translation failed; returning English response: {}", exc)
        return {
            "status": "success",
            "email_content": email_content,
            "multi_intent": multi_intent,
            "multi_lingual": multi_lingual,
            "detected_language": detected_language,
            "detected_category": detected_category,
            "deep_link": deep_link,
            "sentiment_analysis": sentiment_analysis,
            "context": [],
            "output": clarification,
            "reward_score": {
                "score": 100,
                "grounding": 0,
                "specificity": 0,
                "avoidance": 0,
                "completeness": 10,
                "policy": 12,
                "tone": 10,
                "query_overlap": 0.0,
                "reasons": ["generic query routed to clarification"],
                "needs_rewrite": False,
            },
            "prompt": None,
            "system_content": None,
            "Cost_analysis": [],
            "rate_limit_info": {"message": "ok", "remaining_emails": None},
            "timestamps": {
                "email_generation_start": start_time,
                "email_generation_end": get_timestamp(),
                "total_start": start_time,
                "total_end": get_timestamp(),
            },
            "user_id": None,
            "timestamp": get_timestamp(),
            "wait_time": None,
        }

    faq_hits = search_faq(raw_query, top_k=2)
    verified_answers = search_human_verified_answers(query, top_k=3)
    chunks = search_milvus(query, top_k=5)
    semantic_good = search_semantic_memory(query, top_k=3, quality="approved")
    semantic_avoid = search_semantic_memory(query, top_k=3, quality="avoid")

    if positive_feedback_patterns is None or negative_feedback_patterns is None:
        from app.core.feedback_service import get_feedback_patterns, search_similar_corrections
        patterns = get_feedback_patterns(limit=10)
        if positive_feedback_patterns is None:
            positive_feedback_patterns = patterns["positive"]
        if negative_feedback_patterns is None:
            negative_feedback_patterns = patterns["negative"]
    else:
        from app.core.feedback_service import search_similar_corrections

    negative_feedback_items = negative_feedback_patterns or []
    similar_corrections = search_similar_corrections(raw_query, top_k=3)
    source_packet = _build_source_packet(raw_query, faq_hits, chunks, verified_answers, semantic_good)
    faq_context = " ".join([_plain_context_text(c["text"]) for c in faq_hits])
    verified_context = " ".join([_plain_context_text(c["text"]) for c in verified_answers])
    scraped_context = " ".join([
        _plain_context_text(c["text"]) for c in chunks
        if not str(c.get("url", "")).startswith("internal://rlhf/")
    ])
    semantic_good_context = "\n".join([
        f"- Q: {_plain_context_text(item.get('question', ''))}\n  A: {_plain_context_text(item.get('answer', ''))}\n  Tags: {', '.join(item.get('tags', []))}"
        for item in semantic_good
    ])
    semantic_avoid_context = "\n".join([
        f"- Q: {_plain_context_text(item.get('question', ''))}\n  Avoid: {_plain_context_text(item.get('manual_feedback', ''))}\n  Tags: {', '.join(item.get('tags', []))}"
        for item in semantic_avoid
    ])
    corrections_context = "\n".join([
        f"- Q: {_plain_context_text(item.get('query', ''))}\n"
        f"  Bad (avoid): {_plain_context_text(item.get('bad_response', ''))[:400]}\n"
        f"  Good (prefer): {_plain_context_text(item.get('good_response', ''))[:600]}"
        for item in similar_corrections
    ])
    context = (
        "SOURCE PRIORITY:\n"
        "1. FAQ answers and scraped m.Stock context are both primary truth sources.\n"
        "2. Use FAQ first when it directly answers the query, but always allow scraped m.Stock context to add missing steps/details.\n"
        "3. Use approved/edited human answers only to improve phrasing or completeness, never to invent unsupported facts.\n"
        "4. If FAQ and scraped sources do not support the answer, ask for more details instead of guessing.\n\n"
        f"FAQ COMPLETENESS CHECK: {'FAQ may be incomplete; use scraped support too' if source_packet['faq_incomplete'] else 'FAQ is good, but scraped context remains equally primary'}\n\n"
        f"FAQ ANSWERS:\n{faq_context}\n\n"
        f"HUMAN VERIFIED ANSWERS:\n{verified_context}\n\n"
        f"SEMANTIC GOOD MEMORY:\n{semantic_good_context}\n\n"
        f"SEMANTIC AVOID MEMORY:\n{semantic_avoid_context}\n\n"
        f"AGENT CORRECTIONS (similar past queries — prefer the Good pattern):\n{corrections_context}\n\n"
        f"SCRAPED MSTOCK CONTEXT:\n{scraped_context}\n"
        f"APPROVED FEEDBACK:\n" + "\n".join(_feedback_text(item) for item in (positive_feedback_patterns or [])[:5]) + "\n\n"
        f"REJECTED FEEDBACK:\n" + "\n".join(_feedback_text(item) for item in negative_feedback_items[:5]) + "\n"
    )
    formatted_results = (
        [{"text": _plain_context_text(c["text"]), "source": "faq"} for c in faq_hits]
        + [{"text": _plain_context_text(c["text"]), "source": "human_verified"} for c in verified_answers]
        + [{"text": item.get("answer", ""), "source": "semantic_good"} for item in semantic_good]
        + [{"text": item.get("manual_feedback", ""), "source": "semantic_avoid"} for item in semantic_avoid]
        + [{"text": _plain_context_text(c["text"]), "source": "scraped"} for c in chunks]
    )

    used_fallback = False
    fallback_reason = None
    email_gen_start = get_timestamp()
    try:
        response, prompt, system_content = generate_dynamic_response(
            email_content=email_content,
            multi_intent=multi_intent,
            sentiment_analysis=sentiment_analysis,
            multi_lingual=multi_lingual,
            detected_language=detected_language,
            context=context,
            subject=subject,
            image_text=image_text,
            voice_text=voice_text,
            user_preferences=user_preferences,
            global_insights=global_insights,
            conversation_history=conversation_history,
            negative_feedback_patterns=negative_feedback_patterns,
            pdf_text=pdf_text,
            remark=remark or "No remark provided",
        )
    except Exception as exc:
        fallback_reason = str(exc)
        logger.exception("LLM generation failed, using retrieval-only fallback")
        response = _fallback_response_from_context(raw_query, verified_answers or faq_hits, semantic_good, chunks)
        prompt = None
        system_content = None
        used_fallback = True
    email_gen_end = get_timestamp()

    scorecard = score_answer(
        query=raw_query,
        context=context,
        answer=response,
        semantic_good=semantic_good,
        semantic_avoid=semantic_avoid,
        verified_answers=verified_answers,
        negative_feedback_patterns=negative_feedback_items,
        positive_feedback_patterns=positive_feedback_patterns,
    )
    heuristic_score = scorecard.get("score", 0)
    logger.info("--- EVALUATION TRACE ---")
    logger.info("[Step 1] Heuristic Reward Scorer computed score: {}/100", heuristic_score)

    judgecard = None
    if not used_fallback:
        if heuristic_score >= 95:
            logger.info("[Step 2] Heuristic score is high ({}/100), skipping LLM Judge.", heuristic_score)
            judgecard = {
                "score": heuristic_score,
                "grounded": True,
                "hallucination_risk": "low",
                "missing_information": False,
                "needs_rewrite": False,
                "reasons": ["Heuristic score >= 95; skipped LLM Judge to optimize cost & latency."]
            }
        else:
            try:
                logger.info("[Step 2] Running strict LLM Judge...")
                judgecard = judge_response(raw_query, context, response)
                logger.info("[Step 2] LLM Judge completed. Score: {}/100, Grounded: {}, Hallucination Risk: {}", 
                            judgecard.get("score"), judgecard.get("grounded"), judgecard.get("hallucination_risk"))
            except Exception as exc:
                logger.exception("[Step 2] LLM Judge failed, continuing with heuristic score only")
                fallback_reason = fallback_reason or str(exc)
    else:
        logger.info("[Step 2] Using fallback response; skipped LLM Judge evaluation.")

    scorecard = merge_judge_result(scorecard, judgecard)
    logger.info("[Step 3] Final Combined Reward Score: {}/100 (Needs Rewrite: {})", 
                scorecard.get("score"), scorecard.get("needs_rewrite"))
    logger.info("------------------------")

    if scorecard["needs_rewrite"] and not used_fallback:
        reward_feedback = build_reward_feedback(scorecard)
        judge_feedback = ""
        if judgecard and judgecard.get("reasons"):
            judge_feedback = "\n".join(f"- {reason}" for reason in judgecard["reasons"])
        rewrite_context = (
            f"{context}\n\n{reward_feedback}\n"
            "STRICT REVIEWER FEEDBACK:\n"
            f"{judge_feedback}\n"
            "- Prefer edited answers and human-verified answers over generic support phrasing.\n"
            "- If support context is missing, clearly ask for more details instead of guessing.\n"
        )
        try:
            response, prompt, system_content = generate_dynamic_response(
                email_content=email_content,
                multi_intent=multi_intent,
                sentiment_analysis=sentiment_analysis,
                multi_lingual=multi_lingual,
                detected_language=detected_language,
                context=rewrite_context,
                subject=subject,
                image_text=image_text,
                voice_text=voice_text,
                user_preferences=user_preferences,
                global_insights=global_insights,
                conversation_history=conversation_history,
                negative_feedback_patterns=negative_feedback_patterns,
                pdf_text=pdf_text,
                remark=(remark or "No remark provided") + " | STRICT RLHF rewrite requested",
            )
        except Exception as exc:
            fallback_reason = str(exc)
            logger.exception("LLM rewrite failed, keeping first-pass response")
        email_gen_end = get_timestamp()
        rewrite_scorecard = score_answer(
            query=raw_query,
            context=rewrite_context,
            answer=response,
            semantic_good=semantic_good,
            semantic_avoid=semantic_avoid,
            verified_answers=verified_answers,
            negative_feedback_patterns=negative_feedback_items,
            positive_feedback_patterns=positive_feedback_patterns,
        )
        rewrite_judgecard = None
        try:
            rewrite_judgecard = judge_response(raw_query, rewrite_context, response)
        except Exception as exc:
            logger.exception("Rewrite judge pass failed, using heuristic rewrite score")
            fallback_reason = fallback_reason or str(exc)
        rewrite_scorecard = merge_judge_result(rewrite_scorecard, rewrite_judgecard)
        if rewrite_scorecard["score"] >= scorecard["score"]:
            scorecard = rewrite_scorecard

    faq_backed = _faq_supports_answer(raw_query, faq_hits)
    primary_backed = _primary_sources_support(raw_query, faq_hits, chunks)
    if needs_safe_fallback(scorecard):
        # For relevant but incomplete user queries, give the best supported answer first.
        # Ask for missing details only after sharing what the retrieved sources safely support.
        has_any_primary_text = bool((source_packet.get("primary_text") or _primary_sources_text(faq_hits, chunks)).strip())
        if primary_backed or has_any_primary_text:
            primary_text = source_packet["primary_text"] or _primary_sources_text(faq_hits, chunks)
            try:
                response = format_grounded_answer(raw_query, primary_text)
                scorecard["final_gate"] = "formatted_primary_backed" if primary_backed else "formatted_partial_primary_sources"
            except Exception:
                response = _fallback_response_from_context(raw_query, faq_hits or verified_answers, semantic_good, chunks)
                scorecard["final_gate"] = "retrieval_only_primary_backed" if primary_backed else "retrieval_only_partial_primary_sources"
        else:
            response = _safe_review_response(raw_query)
            scorecard["final_gate"] = "safe_fallback"
    else:
        scorecard["final_gate"] = "passed"

    # Translate only after all quality checks and fallback logic. The original English
    # reply is appended unchanged, so both sections always carry the same information.
    if multi_lingual == "Yes" and detected_language and detected_language.lower() not in ("english", ""):
        try:
            translated_response = translate_support_response(response, detected_language)
            if translated_response:
                response = f"{translated_response}\n\n---\n\n{response}"
        except Exception as exc:
            logger.warning("[LANG] Final response translation failed; returning English response: {}", exc)

    result = {
        "status": "success",
        "email_content": email_content,
        "multi_intent": multi_intent,
        "multi_lingual": multi_lingual,
        "detected_language": detected_language,
        "detected_category": detected_category,
        "deep_link": deep_link,
        "sentiment_analysis": sentiment_analysis,
        "context": formatted_results,
        "output": response,
        "reward_score": scorecard,
        "prompt": prompt,
        "system_content": system_content,
        "Cost_analysis": [],
        "rate_limit_info": {"message": "ok", "remaining_emails": None},
        "timestamps": {
            "email_generation_start": email_gen_start,
            "email_generation_end": email_gen_end,
            "total_start": start_time,
            "total_end": get_timestamp(),
        },
        "user_id": None,
        "timestamp": get_timestamp(),
        "wait_time": None,
        "used_fallback": used_fallback,
        "fallback_reason": fallback_reason,
        "cache_hit": False,
    }

    # --- Store successful answer in Redis cache ----------------------------
    if _is_cacheable and response and not used_fallback and scorecard.get("score", 0) >= 70:
        qa_cache.store_answer(_cache_key, response)
    # -----------------------------------------------------------------------

    return result
