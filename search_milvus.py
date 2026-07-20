from pymilvus import MilvusClient
from sentence_transformers import SentenceTransformer

client = MilvusClient(uri="http://localhost:19530")
model = SentenceTransformer("all-MiniLM-L6-v2")

COLLECTION = "mirae_chunks"

def search(question, top_k=5):
    embedding = model.encode([question]).tolist()
    results = client.search(
        collection_name=COLLECTION,
        data=embedding,
        limit=top_k,
        output_fields=["url", "title", "text"]
    )
    return [hit["entity"] for hit in results[0]]

# Test
question = "What mutual funds does Mirae Asset offer?"
hits = search(question)
for h in hits:
    print(f"Title: {h['title']}")
    print(f"URL:   {h['url']}")
    print(f"Text:  {h['text'][:300]}")
    print("---")