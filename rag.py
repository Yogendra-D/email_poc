from openai import AzureOpenAI
from pymilvus import MilvusClient
from sentence_transformers import SentenceTransformer

# Azure OpenAI config
client_llm = AzureOpenAI(
    api_key="key",
    api_version="2024-12-01-preview",
    azure_endpoint="https://nexa1.openai.azure.com"
)
DEPLOYMENT = "gpt-5.1"

# Milvus config
milvus = MilvusClient(uri="http://localhost:19530")
model = SentenceTransformer("all-MiniLM-L6-v2")
COLLECTION = "mirae_chunks"

def search_milvus(question, top_k=5):
    embedding = model.encode([question]).tolist()
    results = milvus.search(
        collection_name=COLLECTION,
        data=embedding,
        limit=top_k,
        output_fields=["url", "title", "text"]
    )
    seen = set()
    chunks = []
    for hit in results[0]:
        text = hit["entity"]["text"]
        if text not in seen:
            seen.add(text)
            chunks.append(hit["entity"])
    return chunks

def ask(question):
    chunks = search_milvus(question)
    context = "\n\n".join([
        f"Source: {c['url']}\n{c['text']}" for c in chunks
    ])

    response = client_llm.chat.completions.create(
        model=DEPLOYMENT,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a professional customer service representative for m.Stock by Mirae Asset. "
                    "m.Stock is a stock broking and investment platform. You ONLY handle queries related to: "
                    "trading (equity, F&O, intraday), mutual funds, SIP, IPO, account modifications (email, mobile, address, bank, nominee), "
                    "fund transfers, Pay Later (MTF), Pledge Shares, reports, charges, DDPI, and other m.Stock platform features. "
                    "\n\n"
                    "STRICT RULES: "
                    "1. If the query is NOT related to m.Stock services (e.g. salary, HR, personal finance advice, general knowledge, other companies), "
                    "respond ONLY with: 'Hello, Greetings from m.Stock by Mirae Asset!\n\nThank you for reaching out. "
                    "We regret that your query is outside the scope of m.Stock customer support. "
                    "For assistance with m.Stock trading, investments, or account-related queries, please call 1800-2100-818 or email help@mstock.com.\n\nThanks,\nTeam Mirae Asset' "
                    "Do NOT provide generic advice or suggestions for out-of-scope queries. "
                    "\n\n"
                    "2. If the query IS related to m.Stock, format your response as a professional customer service email with: "
                    "- Greeting: 'Hello, Greetings from m.Stock by Mirae Asset!' "
                    "- A thank you line acknowledging the query. "
                    "- A clear, step-by-step answer using ONLY the context provided. "
                    "- Important notes if applicable. "
                    "- Closing: 'For any further queries or clarification, please call on 1800-2100-818 or write to us at help@mstock.com and we would be glad to assist you. Assuring you of our best services. Because your Smile is our Reward!' "
                    "- Sign off: 'Thanks,\nTeam Mirae Asset' "
                    "\n\n"
                    "3. If the query is in scope but the exact answer is not in the context, say the information is not available and suggest calling support. "
                    "Do NOT make up steps or give generic guidance."
                )
            },
            {
                "role": "user",
                "content": f"Context:\n{context}\n\nQuestion: {question}"
            }
        ],
        temperature=0.3,
        max_completion_tokens=500
    )
    return response.choices[0].message.content

# Interactive terminal loop
print("Mirae Asset RAG — type your question (or 'exit' to quit)\n")
while True:
    question = input("Question: ").strip()
    if question.lower() == "exit":
        break
    if not question:
        continue
    print("\nAnswer:", ask(question))
    print("-" * 60)