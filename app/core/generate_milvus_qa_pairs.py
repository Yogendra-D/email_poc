from __future__ import annotations

import argparse
import json
import os
import random
from datetime import datetime, timezone
from typing import Any, Dict, List

from dotenv import load_dotenv
# pyrefly: ignore [missing-import]
from openai import AzureOpenAI
from pymilvus import MilvusClient
from sentence_transformers import SentenceTransformer


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
DEFAULT_OUTPUT = os.path.join(BASE_DIR, "feedback", "generated_milvus_qa_pairs.json")
COLLECTION = "mirae_chunks"
MODEL_NAME = "nexa1-gpt-4o-global-std"


def _plain(text: Any) -> str:
    return " ".join(str(text or "").replace("\r", " ").replace("\n", " ").split()).strip()


def _answer_text(text: Any) -> str:
    value = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = [" ".join(line.split()) for line in value.split("\n")]
    cleaned = []
    previous_blank = False
    for line in lines:
        is_blank = not line
        if is_blank and previous_blank:
            continue
        cleaned.append(line)
        previous_blank = is_blank
    return "\n".join(cleaned).strip()


def _client() -> AzureOpenAI:
    load_dotenv()
    return AzureOpenAI(
        azure_endpoint=os.getenv("End_point"),
        api_key=os.getenv("API_Key"),
        api_version=os.getenv("API_version"),
    )


def _dedupe_chunks(chunks: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    seen = set()
    cleaned = []
    for chunk in chunks:
        url = _plain(chunk.get("url", ""))
        if url.startswith("internal://rlhf/"):
            continue
        text = _plain(chunk.get("text", ""))
        if len(text.split()) < 25:
            continue
        key = text[:300].lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append({
            "title": _plain(chunk.get("title", "")),
            "url": url,
            "text": text[:2500],
        })
    return cleaned


def load_milvus_chunks(limit: int = 80) -> List[Dict[str, str]]:
    milvus = MilvusClient(uri="http://localhost:19530")
    chunks: List[Dict[str, Any]] = []

    try:
        chunks = milvus.query(
            collection_name=COLLECTION,
            filter='text != ""',
            output_fields=["url", "title", "text"],
            limit=limit,
        )
    except Exception:
        seed_queries = [
            "mobile number update profile OTP",
            "email id change m.Stock profile",
            "kyc update pan aadhaar",
            "fund transfer add funds withdraw",
            "login password otp issue",
            "demat account closure charges",
            "mutual fund sip order status",
            "contract note statement download",
        ]
        model = SentenceTransformer("all-MiniLM-L6-v2")
        for query in seed_queries:
            embedding = model.encode([query]).tolist()
            results = milvus.search(
                collection_name=COLLECTION,
                data=embedding,
                limit=max(3, limit // len(seed_queries)),
                output_fields=["url", "title", "text"],
            )
            chunks.extend([hit["entity"] for hit in results[0]])

    cleaned = _dedupe_chunks(chunks)
    random.shuffle(cleaned)
    return cleaned[:limit]


def _fallback_pairs(chunks: List[Dict[str, str]], count: int) -> List[Dict[str, Any]]:
    pairs = []
    for idx, chunk in enumerate(chunks[:count], start=1):
        title = chunk["title"] or "this m.Stock topic"
        answer = (
            "Dear Customer,\n\n"
            "Hello, Greetings from m.Stock by Mirae Asset! We are writing to you with reference to your query.\n\n"
            f"Thank you for reaching out. Based on the available m.Stock support information, here is the relevant guidance for **{title}**:\n\n"
            f"{chunk['text'][:1000]}\n\n"
            "For any further queries or clarification, please call on **1800-2100-818** or write to us at **help@mstock.com**, and we would be glad to assist you.\n\n"
            "Assuring you of our best services. Because your Smile is our Reward!\n\n"
            "Thanks,\nTeam Mirae Asset"
        )
        pairs.append({
            "id": idx,
            "question": f"What should a customer know about {title}?",
            "answer": answer,
            "source_title": chunk["title"],
            "source_url": chunk["url"],
            "source_excerpt": chunk["text"][:700],
            "status": "needs_manual_review",
            "generated_by": "fallback_from_milvus_text",
        })
    return pairs


def generate_pairs(chunks: List[Dict[str, str]], count: int = 20, batch_size: int = 5) -> List[Dict[str, Any]]:
    if not chunks:
        return []

    client = _client()
    pairs: List[Dict[str, Any]] = []

    for start in range(0, len(chunks), batch_size):
        if len(pairs) >= count:
            break
        batch = chunks[start:start + batch_size]
        context = "\n\n".join(
            f"SOURCE {i + 1}\nTITLE: {c['title']}\nURL: {c['url']}\nTEXT: {c['text']}"
            for i, c in enumerate(batch)
        )
        needed = min(batch_size, count - len(pairs))
        prompt = f"""
Create {needed} customer support question-answer pairs from the m.Stock source context below.

Rules:
- Use only the supplied source context.
- Questions should sound like real m.Stock app user queries.
- Answers must be accurate, concise, and support-ready.
- Answers must use the same email style used in the app/frontend.
- Do not invent steps, policies, charges, timelines, or contact details.
- If source text is incomplete, make the answer ask for missing details instead of guessing.
- Return valid JSON only.

Answer style:
- Start with: Dear Customer,
- Then: Hello, Greetings from m.Stock by Mirae Asset! We are writing to you with reference to your query.
- Add a short sentiment/support line.
- Give the actual answer in short paragraphs.
- Use Markdown numbered steps if the answer explains a process.
- Use Markdown bullet points for notes/conditions.
- Bold important app labels, time limits, OTP, PAN, Aadhaar, amount, and support contact details.
- Close with the same frontend style:
  For any further queries or clarification, please call on **1800-2100-818** or write to us at **help@mstock.com**, and we would be glad to assist you.
  Assuring you of our best services. Because your Smile is our Reward!
  Thanks,
  Team Mirae Asset

JSON schema:
{{
  "pairs": [
    {{
      "question": "...",
      "answer": "...",
      "source_title": "...",
      "source_url": "...",
      "source_excerpt": "short supporting excerpt"
    }}
  ]
}}

SOURCE CONTEXT:
{context}
"""
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": "Return JSON only. Generate grounded m.Stock support QA pairs."},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content or "{}"
            data = json.loads(content)
            for item in data.get("pairs", []):
                question = _plain(item.get("question"))
                answer = _answer_text(item.get("answer"))
                if not question or not answer:
                    continue
                pairs.append({
                    "id": len(pairs) + 1,
                    "question": question,
                    "answer": answer,
                    "source_title": _plain(item.get("source_title")),
                    "source_url": _plain(item.get("source_url")),
                    "source_excerpt": _plain(item.get("source_excerpt"))[:1000],
                    "status": "needs_manual_review",
                    "generated_by": "llm_from_milvus_context",
                })
                if len(pairs) >= count:
                    break
        except Exception:
            pairs.extend(_fallback_pairs(batch, needed))
            pairs = pairs[:count]

    return pairs[:count]


def save_pairs(pairs: List[Dict[str, Any]], output_path: str = DEFAULT_OUTPUT) -> str:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "collection": COLLECTION,
        "total": len(pairs),
        "review_note": "Manually review these before using them as training or feedback data.",
        "pairs": pairs,
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate reviewable QA pairs from Milvus content.")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--chunk-limit", type=int, default=80)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    chunks = load_milvus_chunks(limit=args.chunk_limit)
    pairs = generate_pairs(chunks, count=args.count)
    output = save_pairs(pairs, args.output)
    print(f"Generated {len(pairs)} QA pairs: {output}")


if __name__ == "__main__":
    main()
