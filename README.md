## Backend Setup

```powershell
cd "C:\Users\kanwa\Downloads\Playwright"
python -m venv scraper-env
.\scraper-env\Scripts\activate
pip install -r requirements.txt
playwright install

## Start Milvus
docker compose up -d

## Start Backend
uvicorn api:app --host 0.0.0.0 --port 8001 --reload

## Frontend Setup
cd frontend
npm install
npm run dev

## RLHF Flow

1. User enters email/query.
2. Backend retrieves relevant scraped m.Stock/Mirae context from Milvus.
3. AI generates a cleaner email response.
4. Agent approves, edits, or rejects the response.
5. Feedback is saved in feedback/.
6. Edited or high-rated approved answers are injected into Milvus.
7. Future answers improve using user preferences, global insights, and approved knowledge.


