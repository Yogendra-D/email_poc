import json
from pymilvus import MilvusClient, DataType
from sentence_transformers import SentenceTransformer

# Connect to Docker Milvus
client = MilvusClient(uri="http://localhost:19530")

COLLECTION = "mirae_chunks"
URL_MAX_LENGTH = 500
TITLE_MAX_LENGTH = 500
TEXT_MAX_LENGTH = 10000


def trim_varchar(value, max_bytes):
    text = str(value or "")
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore")

if client.has_collection(COLLECTION):
    client.drop_collection(COLLECTION)

schema = client.create_schema(auto_id=True, enable_dynamic_field=False)
schema.add_field("id",        DataType.INT64,       is_primary=True)
schema.add_field("url",       DataType.VARCHAR,      max_length=URL_MAX_LENGTH)
schema.add_field("title",     DataType.VARCHAR,      max_length=TITLE_MAX_LENGTH)
schema.add_field("text",      DataType.VARCHAR,      max_length=TEXT_MAX_LENGTH)
schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=384)

index_params = client.prepare_index_params()
index_params.add_index(
    field_name="embedding",
    index_type="IVF_FLAT",
    metric_type="L2",
    params={"nlist": 128}
)

client.create_collection(COLLECTION, schema=schema, index_params=index_params)
print(f"Collection '{COLLECTION}' created.")

# Load chunks
with open("chunks.json", encoding="utf-8") as f:
    chunks = json.load(f)

# Embed chunks
model = SentenceTransformer("all-MiniLM-L6-v2")
print(f"Embedding {len(chunks)} chunks...")
texts = [trim_varchar(c.get("text", ""), TEXT_MAX_LENGTH) for c in chunks]
embeddings = model.encode(texts, show_progress_bar=True)

# Insert in batches of 500
BATCH = 500
for i in range(0, len(chunks), BATCH):
    batch = chunks[i:i+BATCH]
    emb_batch = embeddings[i:i+BATCH]
    rows = [
        {
            "url":       trim_varchar(c.get("url", ""), URL_MAX_LENGTH),
            "title":     trim_varchar(c.get("title", ""), TITLE_MAX_LENGTH),
            "text":      texts[i + j],
            "embedding": emb_batch[j].tolist()
        }
        for j, c in enumerate(batch)
    ]
    client.insert(COLLECTION, rows)
    print(f"Inserted {min(i+BATCH, len(chunks))}/{len(chunks)}")

print(f"\nDone. All {len(chunks)} chunks stored in Milvus.")
