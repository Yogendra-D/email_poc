import json
from pymilvus import MilvusClient
from sentence_transformers import SentenceTransformer

client = MilvusClient(uri="http://localhost:19530")
model = SentenceTransformer("all-MiniLM-L6-v2")
COLLECTION = "mirae_chunks"

with open("faq.json", encoding="utf-8") as f:
    faqs = json.load(f)

# Filter valid entries first, then embed
valid = []
for item in faqs:
    question = item[0].strip()
    answer = item[1].strip() if item[1] else ""
    if answer:
        valid.append((question, answer))

texts = [f"Question: {q}\nAnswer: {a}" for q, a in valid]

print(f"Embedding {len(texts)} FAQ entries...")
embeddings = model.encode(texts, show_progress_bar=True)

rows = []
for i, (question, answer) in enumerate(valid):
    combined = f"Question: {question}\nAnswer: {answer}"
    rows.append({
        "url":       "internal://faq",
        "title":     question[:499],
        "text":      combined[:4999],
        "embedding": embeddings[i].tolist()
    })

client.insert(COLLECTION, rows)
print(f"\nDone. Inserted {len(rows)} FAQ entries into Milvus.")