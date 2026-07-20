from __future__ import annotations

import re
from typing import Any, Dict, List


_GENERIC_PHRASES = [
    "please note",
    "we are here to help",
    "for further assistance",
    "kindly",
    "as per your query",
    "we would like to inform you",
]


_HALLUCINATION_MARKERS = [
    "i think",
    "maybe",
    "usually",
    "typically",
    "in general",
    "it should",
    "it may",
]


def _count_matches(text: str, phrases: List[str]) -> int:
    lowered = (text or "").lower()
    return sum(1 for phrase in phrases if phrase in lowered)


def _token_overlap(query: str, answer: str) -> float:
    q_tokens = {t for t in re.findall(r"[a-z0-9]+", (query or "").lower()) if len(t) > 2}
    a_tokens = {t for t in re.findall(r"[a-z0-9]+", (answer or "").lower()) if len(t) > 2}
    if not q_tokens:
        return 0.0
    return len(q_tokens & a_tokens) / len(q_tokens)


def _context_overlap(context: str, answer: str) -> float:
    c_tokens = {t for t in re.findall(r"[a-z0-9]+", (context or "").lower()) if len(t) > 3}
    a_tokens = {t for t in re.findall(r"[a-z0-9]+", (answer or "").lower()) if len(t) > 3}
    if not c_tokens:
        return 0.0
    return len(c_tokens & a_tokens) / len(c_tokens)


def _extract_step_count(answer: str) -> int:
    lines = (answer or "").splitlines()
    return sum(1 for line in lines if re.match(r"^\s*\d+\.\s+", line.strip()))


def score_answer(
    query: str,
    context: str,
    answer: str,
    semantic_good: List[Dict[str, Any]] | None = None,
    semantic_avoid: List[Dict[str, Any]] | None = None,
    verified_answers: List[Dict[str, Any]] | None = None,
    negative_feedback_patterns: List[Dict[str, Any]] | None = None,
    positive_feedback_patterns: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    semantic_good = semantic_good or []
    semantic_avoid = semantic_avoid or []
    verified_answers = verified_answers or []
    negative_feedback_patterns = negative_feedback_patterns or []
    positive_feedback_patterns = positive_feedback_patterns or []

    context_text = (context or "").lower()
    answer_text = answer or ""
    answer_lower = answer_text.lower()

    grounded_hits = sum(
        1 for phrase in ["m.stock", "demat", "kyc", "otp", "profile", "help@mstock.com", "1800-2100-818"]
        if phrase in answer_lower and phrase in context_text
    )
    query_overlap = _token_overlap(query, answer_text)
    context_overlap = _context_overlap(context, answer_text)
    step_count = _extract_step_count(answer_text)
    generic_count = _count_matches(answer_text, _GENERIC_PHRASES)
    hedge_count = _count_matches(answer_text, _HALLUCINATION_MARKERS)
    avoid_overlap = 0
    for item in semantic_avoid:
        avoid_text = " ".join(str(v) for v in item.values()).lower()
        if avoid_text and any(token in answer_lower for token in avoid_text.split()[:6]):
            avoid_overlap += 1

    positive_overlap = 0
    for item in positive_feedback_patterns:
        positive_text = " ".join(str(v) for v in item.values()).lower()
        if positive_text and any(token in answer_lower for token in positive_text.split()[:8]):
            positive_overlap += 1

    negative_overlap = 0
    for item in negative_feedback_patterns:
        negative_text = " ".join(str(v) for v in item.values()).lower()
        if negative_text and any(token in answer_lower for token in negative_text.split()[:8]):
            negative_overlap += 1

    verified_boost = min(len(verified_answers), 2) * 3
    semantic_boost = min(len(semantic_good), 2) * 2
    positive_boost = min(positive_overlap, 2) * 3
    negative_penalty = min(negative_overlap, 2) * 5
    context_boost = int(context_overlap * 15)
    step_boost = 3 if step_count >= 1 else 0

    grounding = min(
        35,
        grounded_hits * 5
        + int(query_overlap * 15)
        + context_boost
        + step_boost
        + verified_boost
        + semantic_boost
        + positive_boost
        - negative_penalty,
    )
    template_phrases = ["greetings from", "hope you are doing well", "glad to assist you", "because your smile is our reward", "assuring you of our best services"]
    template_count = _count_matches(answer_text, template_phrases)
    template_penalty = min(5, template_count * 2)

    generic_penalty = 0
    if generic_count:
        generic_penalty = min(5, generic_count * 2)

    specificity = max(0, 15 - generic_penalty - template_penalty - hedge_count * 3 - (3 if query_overlap < 0.25 else 0))
    avoidance = max(0, 15 - avoid_overlap * 5)
    completeness = 15 if len(answer_text.split()) >= 90 else 10 if len(answer_text.split()) >= 50 else 4
    policy = 10 if "financial advice" not in answer_lower else 0
    tone = 10 if "dear customer" in answer_lower and "thanks" in answer_lower else 5

    if context_overlap < 0.08 and query_overlap >= 0.25:
        grounding = max(0, grounding - 8)
        specificity = max(0, specificity - 4)
        reasons_extra = "low context overlap"
    else:
        reasons_extra = None

    total = grounding + specificity + avoidance + completeness + policy + tone
    total = max(0, min(100, total))

    reasons = []
    if query_overlap < 0.2:
        reasons.append("low query overlap")
    if generic_penalty:
        reasons.append("generic phrasing detected")
    if hedge_count:
        reasons.append("hedging language detected")
    if avoid_overlap:
        reasons.append("matches avoid-memory patterns")
    if positive_overlap:
        reasons.append("matches approved feedback pattern")
    if negative_overlap:
        reasons.append("matches rejected feedback pattern")
    if not verified_answers:
        reasons.append("no human verified answer used")
    if context_overlap < 0.08 and query_overlap >= 0.25:
        reasons.append("low context overlap")
    if reasons_extra:
        reasons.append(reasons_extra)

    return {
        "score": total,
        "grounding": grounding,
        "specificity": specificity,
        "avoidance": avoidance,
        "completeness": completeness,
        "policy": policy,
        "tone": tone,
        "query_overlap": round(query_overlap, 3),
        "reasons": reasons,
        "needs_rewrite": total < 75 or grounding < 20 or query_overlap < 0.2 or context_overlap < 0.08 or avoid_overlap > 0 or negative_overlap > 0,
    }


def build_reward_feedback(scorecard: Dict[str, Any]) -> str:
    reasons = scorecard.get("reasons") or []
    reason_text = ", ".join(reasons) if reasons else "answer needs tighter grounding"
    return (
        "STRICT RLHF FEEDBACK:\n"
        f"- Reward score: {scorecard.get('score', 0)}/100\n"
        f"- Weaknesses: {reason_text}\n"
        "- Rewrite the answer using only retrieved m.Stock context.\n"
        "- Prefer human-verified answers if available.\n"
        "- Remove generic filler, speculation, and unsupported claims.\n"
        "- If the context does not contain the answer, ask for support review or more details."
    )


def merge_judge_result(scorecard: Dict[str, Any], judgecard: Dict[str, Any] | None) -> Dict[str, Any]:
    if not judgecard:
        scorecard["review_gate_failed"] = False
        return scorecard

    merged = dict(scorecard)
    judge_score = int(judgecard.get("score", 0) or 0)
    judge_reasons = judgecard.get("reasons") or []
    hallucination_risk = str(judgecard.get("hallucination_risk", "high")).lower()
    judge_fail = (
        not judgecard.get("grounded", False)
        or judgecard.get("missing_information", False)
        or judgecard.get("needs_rewrite", True)
        or hallucination_risk == "high"
        or judge_score < 70
    )

    merged["judge_score"] = judge_score
    merged["judge_grounded"] = bool(judgecard.get("grounded", False))
    merged["hallucination_risk"] = hallucination_risk
    merged["judge_reasons"] = judge_reasons
    merged["review_gate_failed"] = judge_fail
    merged["score"] = max(0, min(100, int((merged.get("score", 0) * 0.6) + (judge_score * 0.4))))
    if judge_fail:
        merged["needs_rewrite"] = True
        merged["reasons"] = list(dict.fromkeys((merged.get("reasons") or []) + judge_reasons))
    return merged


def needs_safe_fallback(scorecard: Dict[str, Any]) -> bool:
    if scorecard.get("review_gate_failed"):
        return True
    if scorecard.get("score", 0) < 65:
        return True
    if scorecard.get("grounding", 0) < 18:
        return True
    if scorecard.get("hallucination_risk") == "high":
        return True
    return False
