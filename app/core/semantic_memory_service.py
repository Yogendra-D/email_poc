import json
import os
from datetime import datetime, timezone
from loguru import logger
from pymilvus import MilvusClient, DataType
from app.core.model_singleton import get_embed_model

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
MEMORY_FILE = os.path.join(BASE_DIR, "feedback", "semantic_memory.json")

MILVUS_URI = os.getenv("MILVUS_URI", "http://localhost:19530")
COLLECTION = "semantic_memory"
_collection_initialized = False


def get_milvus_client():
    return MilvusClient(uri=MILVUS_URI)


def ensure_milvus_collection() -> None:
    global _collection_initialized
    if _collection_initialized:
        return

    client = get_milvus_client()
    try:
        if not client.has_collection(COLLECTION):
            # Create Schema
            schema = client.create_schema(auto_id=True, enable_dynamic_field=False)
            schema.add_field("id", DataType.INT64, is_primary=True)
            schema.add_field("quality", DataType.VARCHAR, max_length=50)
            schema.add_field("question", DataType.VARCHAR, max_length=1000)
            schema.add_field("answer", DataType.VARCHAR, max_length=5000)
            schema.add_field("tags", DataType.VARCHAR, max_length=1000)
            schema.add_field("manual_feedback", DataType.VARCHAR, max_length=2000)
            schema.add_field("rating", DataType.INT64)
            schema.add_field("created_at", DataType.VARCHAR, max_length=50)
            schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=384)

            # Cosine index metrics
            index_params = client.prepare_index_params()
            index_params.add_index(
                field_name="embedding",
                index_type="IVF_FLAT",
                metric_type="COSINE",
                params={"nlist": 128}
            )
            client.create_collection(COLLECTION, schema=schema, index_params=index_params)

            # Migrate existing memory json if it exists
            if os.path.exists(MEMORY_FILE):
                try:
                    with open(MEMORY_FILE, "r", encoding="utf-8") as fh:
                        items = json.load(fh)
                    if items:
                        rows = []
                        for item in items:
                            rows.append({
                                "quality": item.get("quality", "approved"),
                                "question": (item.get("question") or "")[:999],
                                "answer": (item.get("answer") or "")[:4999],
                                "tags": json.dumps(item.get("tags", [])),
                                "manual_feedback": (item.get("manual_feedback") or "")[:1999],
                                "rating": int(item.get("rating", 3)),
                                "created_at": item.get("created_at", datetime.now(timezone.utc).isoformat()),
                                "embedding": item.get("embedding")
                            })
                        client.insert(COLLECTION, rows)
                except Exception as e:
                    from loguru import logger
                    logger.exception(f"Failed to migrate existing memory file: {e}")

        # Load the collection to ensure it is in memory for searching
        client.load_collection(COLLECTION)
        _collection_initialized = True
    except Exception as e:
        from loguru import logger
        logger.error(f"Failed to initialize Milvus semantic memory collection: {e}")


def _build_text(question: str, answer: str, tags: list, manual_feedback: str) -> str:
    parts = [question or "", answer or "", " ".join(tags or []), manual_feedback or ""]
    return " ".join(p.strip() for p in parts if p and p.strip())


def add_memory_from_feedback(record: dict) -> dict:
    ensure_milvus_collection()
    client = get_milvus_client()

    action = record.get("action", "unknown")
    rating = record.get("rating", 3)
    feedback = record.get("feedback", {}) or {}
    quality = "avoid" if action == "rejected" or rating <= 2 else "approved"
    answer = record.get("agent_response") or record.get("bot_response") or ""
    text = _build_text(
        record.get("question", ""),
        answer,
        feedback.get("tags", []),
        feedback.get("manual_feedback", ""),
    )
    embedding = get_embed_model().encode([text]).tolist()[0]

    created_at = datetime.now(timezone.utc).isoformat()
    row = {
        "quality": quality,
        "question": (record.get("question", "") or "")[:999],
        "answer": (answer or "")[:4999],
        "tags": json.dumps(feedback.get("tags", [])),
        "manual_feedback": (feedback.get("manual_feedback", "") or "")[:1999],
        "rating": int(rating),
        "created_at": created_at,
        "embedding": embedding
    }
    
    result = client.insert(COLLECTION, [row])
    inserted_id = result.get("insert_ids", [None])[0]

    return {
        "id": inserted_id,
        "quality": quality,
        "question": record.get("question", ""),
        "answer": answer,
        "tags": feedback.get("tags", []),
        "manual_feedback": feedback.get("manual_feedback", ""),
        "rating": rating,
        "created_at": created_at,
    }


def search_semantic_memory(query: str, top_k: int = 5, quality: str = None) -> list:
    ensure_milvus_collection()
    client = get_milvus_client()

    query_embedding = get_embed_model().encode([query]).tolist()
    expr = f"quality == '{quality}'" if quality else None

    try:
        results = client.search(
            collection_name=COLLECTION,
            data=query_embedding,
            limit=top_k,
            filter=expr,
            output_fields=["id", "quality", "question", "answer", "tags", "manual_feedback", "rating", "created_at"]
        )

        hits = []
        if results and results[0]:
            for hit in results[0]:
                score = hit.get("distance", 0.0)
                if score > 0.2:
                    entity = hit["entity"]
                    try:
                        tags_list = json.loads(entity.get("tags", "[]"))
                    except Exception:
                        tags_list = []
                    entity["tags"] = tags_list
                    hits.append(entity)
        return hits
    except Exception as e:
        from loguru import logger
        logger.error(f"Failed to search semantic memory in Milvus: {e}")
        return []


def backfill_semantic_memory_from_feedback() -> int:
    """Check and ensure Milvus collection is loaded and populated."""
    ensure_milvus_collection()
    return 0
