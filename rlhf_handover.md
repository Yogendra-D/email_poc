# RLHF Implementation — Complete Handover Document
## m.Stock AI Email Analyser (Mirae Asset)

---

## 1. Project Context and Milestone Goal

The goal of this milestone was to build an **AI-powered customer support system** for m.Stock (by Mirae Asset) that can automatically respond to customer queries (emails/chat) with high accuracy.

The AI system retrieves answers from two sources:
1. **FAQ database** — manually curated support articles.
2. **Scraped m.Stock website content** — product descriptions, user guides, support pages.

The challenge was that a **RAG (Retrieval-Augmented Generation) system alone is not enough**. Even with good retrieval, the LLM sometimes:
- Generates hallucinated or fabricated steps not present in the scraped data.
- Gives overly generic support responses that don't answer the specific question.
- Repeats previously rejected answer patterns without knowing they were bad.
- Has no way of learning from human operator feedback over time.

**RLHF (Reinforcement Learning from Human Feedback)** was chosen to solve all of these problems.

---

## 2. Why We Chose RLHF — The Problems It Solves

### Problem 1: The LLM Generates Hallucinated Answers
**Example:** When asked *"How do I pledge my shares?"*, the LLM might generate steps like *"Go to Settings > Margin > Apply Pledge"* even though the actual m.Stock app has a different UI flow.

**RLHF Solution:**  
Human operators review each AI response and reject or edit incorrect ones. The corrected answer is stored as a **preference pair** (rejected answer vs. correct edited answer). Over time, this data trains the model to stay strictly within the retrieved context.

---

### Problem 2: No Memory of Past Mistakes
**Example:** If the LLM generated the wrong answer for *"Mandate charge kitna hai?"* last week and it was corrected by a human, the next time the same question was asked, the LLM would generate the same wrong answer again — because it has no persistent memory.

**RLHF Solution:**  
Every rejected or edited answer is stored in **Milvus vector database as "avoid memory"**. When the same or similar query is asked again, the retrieved context sent to the LLM includes a `SEMANTIC AVOID MEMORY` section warning it: *"For queries like this, avoid answering like this."* This creates an active correction loop.

---

### Problem 3: No Quality Gate Before Serving Answers
**Example:** The LLM could confidently return a completely wrong answer with no warning to the operator, and it would be displayed to the customer immediately.

**RLHF Solution:**  
We built a **two-layer quality gate**:
1. **Heuristic Reward Scorer** — fast rule-based evaluation (free, instant).
2. **LLM as Judge** — a strict GPT-based reviewer that checks factual grounding and hallucination risk.

Only answers that pass both gates are served. Others are rewritten or replaced with a safe fallback.

---

### Problem 4: Good Answers Are Not Remembered Either
**Example:** The system generated a perfect 5-step answer for *"How do I update my mobile number?"*. But next time it would generate a fresh answer from scratch, potentially worse.

**RLHF Solution:**  
High-quality approved answers are stored in Milvus as **"approved semantic memory"**. Future similar queries retrieve this proven good answer as a reference and use it to guide the LLM to generate in the same style and accuracy.

---

### Problem 5: No Data for Fine-Tuning
Without a systematic way to collect human preferences, there is no training data to eventually fine-tune the LLM for this domain.

**RLHF Solution:**  
Every human interaction (approval, rejection, or edit) is automatically saved in structured training formats:
- **SFT (Supervised Fine-Tuning)** format: `prompt → correct answer`
- **DPO (Direct Preference Optimization)** format: `prompt + chosen answer + rejected answer`

These files are ready to upload to Azure OpenAI Fine-Tuning or any other GPU training platform.

---

## 3. System Architecture Overview

```
User Query (Frontend Chat)
        │
        ▼
 ┌─────────────────────────────┐
 │      Redis Cache Check      │  ← Returns instantly if same query answered before
 └─────────────────────────────┘
        │ Cache MISS
        ▼
 ┌─────────────────────────────┐
 │   Milvus Vector Search      │  ← Retrieves from 4 sources:
 │  (Semantic Retrieval Layer) │     1. FAQ database
 └─────────────────────────────┘     2. Scraped m.Stock content
        │                            3. Approved semantic memory
        │                            4. Avoid semantic memory (rejected patterns)
        ▼
 ┌─────────────────────────────┐
 │   Azure GPT Draft Response  │  ← Generates answer using all retrieved context
 └─────────────────────────────┘
        │
        ▼
 ┌─────────────────────────────┐
 │  Step 1: Heuristic Scorer   │  ← Fast rule-based scoring (0-100)
 └─────────────────────────────┘
        │
        ├── Score ≥ 95 → Skip LLM Judge (trust heuristic)
        │
        ├── Score < 95 → ▼
 ┌─────────────────────────────┐
 │  Step 2: LLM as Judge       │  ← GPT reviews for hallucination, grounding
 └─────────────────────────────┘
        │
        ▼
 ┌─────────────────────────────┐
 │  Step 3: Merge Scores       │  ← Final = (Heuristic × 0.6) + (Judge × 0.4)
 └─────────────────────────────┘
        │
        ├── Score < 65 OR Hallucination = HIGH → Safe Fallback
        │
        ├── needs_rewrite = True → LLM Rewrites with RLHF Feedback
        │
        └── Score ≥ 65 → Serve Answer to User
                │
                ├── Score ≥ 70 → Cache in Redis (24 hours)
                │
                ▼
        User Rates Answer (1-5 stars)
        User Approves / Rejects / Edits
                │
                ├── Approved → Store in "approved memory" in Milvus
                │             Save to rlhf_queue.json, feedback.json
                │             Save to reward_dataset.jsonl (CHOSEN pair)
                │
                └── Rejected/Edited → Invalidate Redis cache immediately
                                      Store in "avoid memory" in Milvus
                                      Save chosen (edited) vs rejected pair
                                      to reward_dataset.jsonl for DPO training
```

---

## 4. File-by-File Breakdown

### Backend Core Files

#### `api.py`
**Purpose:** The main FastAPI server. All HTTP endpoints are here.

Key RLHF Endpoints:
- `POST /email` — main query endpoint. Calls `build_answer()` which runs the full scoring pipeline.
- `POST /feedback` — receives user rating + action from frontend. Saves to all feedback files and invalidates Redis cache on negative feedback.
- `GET /rlhf/export?format=sft` — exports SFT training data in Azure fine-tuning format.
- `GET /rlhf/export?format=dpo` — exports DPO preference training data.
- `GET /rlhf/queue` — lists pending items for human review.
- `POST /cache/flush` — clears all Redis cached answers.
- `GET /cache/stats` — shows how many answers are cached.

---

#### `app/core/retrieval_service.py`
**Purpose:** The brain of the system. Orchestrates the full pipeline from query to scored answer.

Key functions:
- `build_answer()` — main entry point. Handles cache, retrieval, LLM generation, scoring, rewriting, and caching.
- `_fallback_response_from_context()` — generates a safe retrieval-only answer when the LLM fails or scores too low.
- `needs_safe_fallback()` — gate function that decides whether to serve AI answer or fall back.

**RLHF Logging (added in this milestone):**
```python
logger.info("[Step 1] Heuristic Reward Scorer computed score: {}/100", heuristic_score)
logger.info("[Step 2] Running strict LLM Judge...")
logger.info("[Step 2] LLM Judge completed. Score: {}/100, Grounded: {}", ...)
logger.info("[Step 3] Final Combined Reward Score: {}/100 (Needs Rewrite: {})", ...)
```

---

#### `app/core/reward_service.py`
**Purpose:** The Heuristic Reward Scorer. Pure Python, no LLM calls.

Key functions:
- `score_answer()` — scores the answer on 6 dimensions: grounding, specificity, avoidance, completeness, policy, tone.
- `merge_judge_result()` — merges the heuristic score (60%) with the LLM Judge score (40%).
- `needs_safe_fallback()` — checks final score to determine if a safe fallback is needed.
- `build_reward_feedback()` — generates a text feedback string used to guide the LLM rewrite.

**Thresholds:**
- `needs_rewrite = True` when: total < 75, grounding < 20, query_overlap < 0.2, or any avoid/negative pattern matched.
- Safe fallback triggered when: score < 65, grounding < 18, or hallucination = "high".

---

#### `app/core/prompt.py`
**Purpose:** All LLM interactions. Prompt engineering for generation and judging.

Key functions:
- `generate_dynamic_response()` — generates the initial AI email response using the full context (FAQ + scraped + approved memory + corrections).
- `judge_response()` — the LLM as Judge. Sends the query, context, and draft answer to GPT and asks for a structured JSON verdict.
- `format_grounded_answer()` — used in safe fallback mode to format the best retrieved answer without hallucinating.
- `analyze_email_content()` — classifies the query: multi-intent, sentiment, language, deep links.

---

#### `app/core/semantic_memory_service.py`
**Purpose:** The long-term RLHF memory layer backed by Milvus.

Key functions:
- `store_semantic_memory(question, answer, quality="approved")` — stores an approved answer in Milvus for future retrieval.
- `store_semantic_memory(question, answer, quality="avoid")` — stores a rejected pattern for future avoidance.
- `search_semantic_memory(query, quality="approved")` — retrieves past approved answers similar to current query.
- `search_semantic_memory(query, quality="avoid")` — retrieves patterns to avoid for similar queries.

---

#### `app/core/feedback_service.py`
**Purpose:** Manages feedback persistence and pattern extraction.

Key functions:
- `save_feedback()` — saves every user feedback event to `feedback.json` and `rlhf_queue.json`.
- `get_feedback_patterns()` — returns the most recent positive and negative feedback patterns to inject into the LLM context for active avoidance.
- `search_similar_corrections()` — finds the closest past corrections for a query to guide the LLM rewrite.

---

#### `app/core/reddis.py`
**Purpose:** Redis cache layer for fast repeated query responses.

Key methods:
- `store_answer(query, answer)` — caches a good answer (score ≥ 70) in Redis with 24-hour TTL.
- `retrieve_answer(query)` — retrieves cached answer using semantic similarity (cosine distance with embedding vectors).
- `delete_answer(query)` — **new in this milestone** — invalidates cached answer when user rejects or edits it, preventing bad answers from being served again.

---

#### `app/core/reward_dataset_export.py`
**Purpose:** Generates training-ready export files from collected feedback.

- Reads from `rlhf_queue.json` and `reward_dataset.jsonl`.
- Exports to Azure OpenAI fine-tuning format (SFT) and DPO preference format.

---

### Data Files (Feedback & Training)

#### `feedback/feedback.json`
**What it stores:** Every single feedback submission from the frontend UI.
- Contains: query, bot response, user rating, action (approve/reject/edit), corrected answer, timestamp.
- Currently: **66+ records** collected from human reviewers.
- Used for: Analytics, pattern extraction, and SFT export.

---

#### `feedback/rlhf_queue.json`
**What it stores:** Reviewed and status-marked records from the human review pipeline.
- Each record has a `status` field: `"approved"` or `"rejected"`.
- Used by: The `/rlhf/queue` admin endpoint for batch human review.
- Also used for: Exporting training data.

---

#### `feedback/reward_dataset.jsonl`
**What it stores:** Structured preference pairs in DPO format, one JSON object per line.
- **Chosen** = the approved/edited answer (the good response).
- **Rejected** = the bot's original wrong/poor answer.
- This file is the **direct input** to DPO training or reward model training once you have enough GPU resources.

---

#### `feedback/azure_finetune_train.jsonl`
**What it stores:** SFT training pairs in Azure OpenAI fine-tuning format.
- Format: `{"messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]}`
- Upload directly to Azure OpenAI Fine-Tuning job.

---

### Infrastructure Files

| File | Purpose |
|---|---|
| `docker-compose.yml` | Starts Milvus (vector DB), Redis (cache), MinIO, and the API server in Docker |
| `Dockerfile` | Builds the Python API container |
| `.env` | All secrets: Azure OpenAI API key, endpoint, model deployment names |
| `requirements.txt` | Python dependencies |

---

## 5. How It Improves Over Time (The Flywheel)

```
More Queries → More Human Feedback → Richer Semantic Memory
     ↑                                         │
     │                                         ▼
Better Responses ←── LLM uses Memory ←── Avoidance + Approved Patterns
```

### Iteration 1 (Early Stage — Current State):
- LLM generates from scraped context alone.
- Some answers are generic or hallucinated.
- Human operators correct and reject these.
- Corrections stored in Milvus avoid-memory.

### Iteration 2 (After ~50-100 feedbacks):
- When similar queries come in, the LLM now sees the correction history.
- It avoids the patterns that were rejected.
- It mirrors the style and structure of approved answers.
- Quality improves measurably without any GPU training.

### Iteration 3 (After ~500+ feedbacks, GPU available):
- Run **SFT fine-tuning** on `azure_finetune_train.jsonl` to adapt the model's base behavior.
- Run **DPO training** on `reward_dataset.jsonl` to teach the model to prefer correct answers over wrong ones.
- Deploy the fine-tuned model as a new Azure deployment and update `Engine=` in `.env`.
- The full loop: **collect → evaluate → train → deploy → collect again**.

---

## 6. Key Design Decisions and Trade-Offs

| Decision | Why |
|---|---|
| Use Heuristic Scorer first | Free, instant, catches obvious failures without API cost |
| Skip LLM Judge at score ≥ 95 | Saves API tokens for borderline cases where judgment matters |
| 60/40 merge weight | Heuristic is reliable for structural checks; LLM Judge is better for semantic accuracy |
| Store in Milvus (vector DB) | Enables semantic similarity search so corrections apply to paraphrased versions of the same question |
| Invalidate Redis on rejection | Prevents bad cached answers from being served again after human rejection |
| `AUTO_APPROVE_RLHF=1` in .env | Automatically injects approved/edited answers into Milvus without requiring a separate admin review step |

---

## 7. What's Left Before Fine-Tuning

| Task | Status |
|---|---|
| Collect minimum 100–500 diverse feedback records | 🔄 In progress (66 so far) |
| Ensure variety of topics (SIP, pledge, account closure, funds, KYC, etc.) | 🔄 In progress |
| Validate `reward_dataset.jsonl` has enough chosen/rejected pairs | ✅ Automated |
| Export SFT data via `/rlhf/export?format=sft` | ✅ Ready |
| Export DPO data via `/rlhf/export?format=dpo` | ✅ Ready |
| Upload to Azure OpenAI Fine-Tuning portal | ⏳ Requires GPU / Azure Fine-Tune quota |
| Update `Engine=` in `.env` to point to fine-tuned deployment | ⏳ After training |

---

## 8. Running the Application (For Your Colleague)

### Prerequisites:
1. **Docker Desktop** must be running.
2. Your Azure OpenAI API key must be set in `.env` as `API_Key=`.

### Step 1: Start Databases
```powershell
docker-compose up -d standalone redis
```

### Step 2: Activate Python Environment
```powershell
.\scraper-env\Scripts\Activate.ps1
```

### Step 3: Start Backend Server
```powershell
python -m uvicorn api:app --host 0.0.0.0 --port 8002 --reload
```

### Step 4: Start Frontend
```powershell
cd frontend
npm run dev
```

### Step 5: Open Frontend
Go to: `http://localhost:5173`

### API Docs:
Go to: `http://localhost:8002/docs`

---
### To see a flowchart of the workflow (https://mermaid.live/)
paste this :

flowchart TD
    A([User submits query on Frontend]) --> B{Redis Cache Hit?}

    B -- YES --> C([Serve cached answer instantly\nScore: 100, skip all scoring])
    B -- NO --> D[Step 1: Heuristic Reward Scorer\nCalculates score out of 100]

    D --> E{Heuristic Score ≥ 95?}

    E -- YES --> F([Skip LLM Judge\nTrust heuristic result])
    E -- NO --> G[Step 2: LLM Judge\nStrict AI review of drafted response]

    G --> H{Judge Passes?\nScore ≥ 70, Grounded, No Hallucination}

    H -- FAIL --> I[Mark: needs_rewrite = True\nreview_gate_failed = True]
    H -- PASS --> J[Merge Scores\nFinal = Heuristic×0.6 + Judge×0.4]

    F --> J
    I --> J

    J --> K{Final Score ≥ 65?\nGrounding ≥ 18?\nHallucination = low?}

    K -- NO --> L[Safe Fallback Mode\nServe retrieval-only answer\nfrom FAQ + scraped context]
    K -- YES --> M{needs_rewrite = True?}

    M -- YES --> N[LLM rewrites answer\nusing RLHF feedback + corrections]
    M -- NO --> O([Serve original drafted answer])

    N --> P([Serve rewritten answer])

    O --> Q{Final Score ≥ 70?}
    P --> Q

    Q -- YES --> R[(Store answer in Redis Cache\nTTL: 24 hours)]
    Q -- NO --> S([Skip caching])

    R --> T([User sees answer on Frontend])
    S --> T
    L --> T

    T --> U{User submits Feedback\nRating + Approve/Edit/Reject}

    U -- Rating ≥ 3 & Approved --> V[(Save to feedback.json\nSave to reward_dataset.jsonl\nas CHOSEN example)]
    U -- Rating < 3 or Rejected --> W[(Save to feedback.json\nSave to reward_dataset.jsonl\nas REJECTED example\nInvalidate Redis Cache)]

    V --> X[(Semantic Memory:\nApproved answer stored in Milvus\nfor future similar queries)]
    W --> Y[(Semantic Memory:\nRejected pattern stored in Milvus\nfor avoidance in future)]

*Document prepared: July 21, 2026 | m.Stock AI Email Analyser — RLHF Handover*
