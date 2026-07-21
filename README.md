# m.Stock AI Email Analyser & RLHF Engine
### Powered by Mirae Asset RAG & Reinforcement Learning from Human Feedback

This project is a state-of-the-art AI-driven email and query analyzer for **m.Stock (by Mirae Asset)** support operators. It uses a **Hybrid Retrieval-Augmented Generation (RAG)** pipeline combined with an automated **RLHF (Reinforcement Learning from Human Feedback) Quality Gate** and **Semantic Vector Caching** to deliver highly accurate, secure, and context-grounded email responses while continuously learning from operator decisions.

---

<<<<<<< HEAD
## Start Backend
uvicorn api:app --host 0.0.0.0 --port 8002 --reload
=======
##  Key Features
>>>>>>> e162d33 (README added)

* **Multi-Intent & Sentiment Analysis**: Automatically detects customer sentiment (Angry, Sad, Frustrated, Normal, Happy) and classifies query categories.
* **Full Multilingual Support**: Detects and translates queries in all 22 official Indian languages (Hindi, Tamil, Marathi, Telugu, etc.) plus major world languages. It translates the query to English for optimal database search and generates a dual-language (Native + English) response.
* **Hybrid RAG Retrieval**: Fetches grounded support context from both official m.Stock FAQ sets and scraped web documents loaded inside a **Milvus Vector Database**.
* **Two-Layer RLHF Quality Gate**:
  1. **Heuristic Reward Scorer**: A fast rule-based validator evaluating grounding, avoidance match, and policy compliance.
  2. **LLM as Judge**: A strict GPT-4o reviewer scoring responses for hallucination risk and missing information.
* **Self-Improving Memory Layer**:
  - **Approved Memory**: Promotes 4-5 star approved answers to semantic memory and vector indexing.
  - **Avoid Memory**: Collects rejected responses to block recurring generation mistakes automatically.
* **Azure OpenAI Fine-Tuning Ready**: Generates exports in SFT (Supervised Fine-Tuning) and DPO (Direct Preference Optimization) JSONL formats to easily fine-tune models later.
* **Semantic Caching**: Integrates Redis for lightning-fast (<50ms) repeat-query serving, with immediate invalidation upon negative human feedback.

---

##  Project Directory Structure

```text
├── api.py                    # Main FastAPI backend server & endpoints
├── docker-compose.yml        # Docker configuration for Milvus, Redis, Etcd, MinIO
├── Dockerfile                # Builds the FastAPI backend container
├── requirements.txt          # Python dependencies
├── .env.example              # Template for environment credentials
│
├── app/
│   └── core/
│       ├── retrieval_service.py     # Main engine orchestrating RAG + scoring + fallback
│       ├── prompt.py                # System & evaluation prompts (LLM generation and judging)
│       ├── reward_service.py        # Heuristic Scorer and Score Merger
│       ├── lang_trans.py            # Multilingual translator (supports Indian + world languages)
│       ├── semantic_memory_service.py # Interacts with Milvus for approved/avoid memories
│       ├── feedback_service.py      # Manages user feedback logs and pattern extraction
│       ├── reddis.py                # Redis cache storage and similarity-based retrieval
│       ├── model_singleton.py       # Singleton utility for SentenceTransformer embeddings
│       └── limit.py                 # API rate limiter implementation
│
├── feedback/                 # Local data storage directory
│   ├── feedback.json         # Raw user feedback & ratings log
│   ├── rlhf_queue.json       # Admin queue tracking items approved/rejected
│   └── reward_dataset.jsonl  # Preference pairs saved in DPO format
│
└── frontend/                 # React (Vite) User Interface code
```

---

## 🛠️ Technology Stack

* **Backend**: FastAPI, Python 3.x, Uvicorn
* **Database**: Milvus Standalone (Vector Database), MinIO (Storage), Etcd (Meta management)
* **Caching**: Redis
* **AI & LLM Services**: Azure OpenAI (GPT-4o, Text-Embedding-3-Large)
* **Frontend**: React.js (Vite, TailwindCSS)

---

## 🏁 Getting Started

### Prerequisites
1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/).
2. Setup a Python environment (Windows/Linux).

### Step 1: Configure Environment Variables
Copy `.env.example` to `.env` in the root folder and fill in your Azure OpenAI keys and endpoints:
```ini
API_Key="your_azure_openai_key"
End_point="https://your-endpoint.openai.azure.com/"
API_version="2024-12-01-preview"
Engine="nexa1-gpt-4o-global-std"
Embed_Engine="nexa1-text-embedding-3-large"
AUTO_APPROVE_RLHF=1
```

### Step 2: Spin Up Infrastructure
Start Milvus standalone and Redis using Docker Compose:
```bash
docker-compose up -d standalone redis
```

### Step 3: Run the Backend
Activate your Python virtual environment and launch FastAPI:
```bash
# Windows
.\scraper-env\Scripts\Activate.ps1

# Start Server
python -m uvicorn api:app --host 0.0.0.0 --port 8002 --reload
```
Interactive API documentation will be available at: **`http://localhost:8002/docs`**

### Step 4: Run the Frontend
Navigate to the frontend folder, install dependencies, and start the development server:
```bash
cd frontend
npm install
npm run dev
```
Open **`http://localhost:5173`** in your browser.

---

## 🔄 Core Pipelines & Workflow

### 1. The Query Loop
```text
User Query -> Redis Cache Lookup -> Found? -> Return Cached Answer (Instant)
                  │
              Miss (Not Found)
                  ▼
         Milvus RAG Retrieval -> Generate GPT-4o Draft Reply
                  │
                  ▼
      Score Answer (Heuristics + LLM Judge Quality Gate)
                  │
          ┌───────┴───────┐
      Pass (Score >= 65)  Fail (Score < 65)
          │               │
          ▼               ▼
    Send Answer     Trigger Safe Retrieval-Only Fallback
          │
     Cache in Redis
```

### 2. The RLHF Flywheel
* Every operator interaction (Approve/Reject/Edit) is captured by `/feedback`.
* **Approvals & Edits** (Rating $\ge$ 4) are auto-injected into the primary knowledge base and cached.
* **Rejections & Negative Feedback** (Rating $\le$ 2) immediately invalidate the Redis cache, update the Milvus `"avoid"` collection to prevent future matches, and save DPO data.
* Dataset exports for training are generated dynamically on demand.

---

## 📊 Exporting RLHF Training Datasets

To export data collected through the operator portal:
* **Supervised Fine-Tuning (SFT) Format**: `GET http://localhost:8002/rlhf/export?format=sft`
* **Direct Preference Optimization (DPO) Format**: `GET http://localhost:8002/rlhf/export?format=dpo`
