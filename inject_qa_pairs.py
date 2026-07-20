import json, sys

DRY_RUN = "--dry-run" in sys.argv
QA_FILE = "feedback/generated_milvus_qa_pairs.json"
COLLECTION = "mirae_chunks"


def trim(s, n):
    return s.encode("utf-8")[:n].decode("utf-8", errors="ignore")


def main():
    print("Loading QA pairs from", QA_FILE)
    with open(QA_FILE, encoding="utf-8") as f:
        data = json.load(f)
    pairs = data.get("pairs", [])
    print(f"Found {len(pairs)} QA pairs.")

    from pymilvus import MilvusClient
    from sentence_transformers import SentenceTransformer

    client = MilvusClient(uri="http://localhost:19530")
    model  = SentenceTransformer("all-MiniLM-L6-v2")

    print("Checking for existing RLHF entries in Milvus...")
    try:
        existing = client.query(
            collection_name=COLLECTION,
            filter='url like "internal://rlhf/%"',
            output_fields=["text"],
            limit=10000,
        )
        existing_texts = {r["text"][:200] for r in existing}
        print(f"  {len(existing_texts)} existing RLHF entries found.")
    except Exception as e:
        print(f"  Could not query existing entries ({e}). Proceeding.")
        existing_texts = set()

    to_insert = []
    skipped = 0
    for pair in pairs:
        q = pair.get("question", "").strip()
        a = pair.get("answer", "").strip()
        if not q or not a:
            skipped += 1
            continue
        combined = f"Question: {q}\nAnswer: {a}"
        if combined[:200] in existing_texts:
            print(f"  [SKIP] {q[:60]}")
            skipped += 1
            continue
        to_insert.append({"question": q, "answer": a, "combined": combined})

    print(f"To insert: {len(to_insert)} | Skipped: {skipped}")

    if not to_insert:
        print("Nothing new to insert. Done.")
        return

    if DRY_RUN:
        print("\n[DRY RUN] Would insert:")
        for item in to_insert:
            print(f"  - {item['question'][:80]}")
        return

    print(f"Embedding {len(to_insert)} texts...")
    texts = [item["combined"] for item in to_insert]
    embeddings = model.encode(texts, show_progress_bar=True)

    rows = []
    for i, item in enumerate(to_insert):
        rows.append({
            "url":       "internal://rlhf/qa_pair",
            "title":     trim(f"[QA_PAIR] {item['question']}", 499),
            "text":      trim(item["combined"], 4990),
            "embedding": embeddings[i].tolist(),
        })

    BATCH = 100
    total = 0
    for i in range(0, len(rows), BATCH):
        client.insert(COLLECTION, rows[i:i+BATCH])
        total += len(rows[i:i+BATCH])
        print(f"  Inserted {total}/{len(rows)}")

    print(f"\nDone. {total} QA pairs injected into Milvus as internal://rlhf/qa_pair")
    print("These will now appear as human-verified answers in future RAG queries.")


if __name__ == "__main__":
    main()
