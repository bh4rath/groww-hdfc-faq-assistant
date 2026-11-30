# Groww HDFC Mutual Fund FAQ Assistant

A small, facts-only RAG assistant that answers questions about four HDFC Mutual Fund schemes using **five public Groww pages only**. Every answer is grounded in an indexed page, cites one source, and refuses investment advice.

> **Facts-only. No investment advice.**

## What this project does

Ask questions such as:

- What is the expense ratio of HDFC Large Cap Fund Direct Growth?
- What is the lock-in period of HDFC ELSS Tax Saver Fund?
- What is the minimum SIP for HDFC Mid Cap Fund Direct Growth?
- What is the exit load of HDFC Flexi Cap Direct Plan Growth?
- What is the benchmark of HDFC Large Cap Fund Direct Growth?
- How do I download my statement?

The assistant will **not**:

- Recommend buying, selling, holding, or allocating to a fund.
- Calculate or compare returns/performance. It points to the official factsheet or scheme page instead.
- Use blogs, app screenshots, or any page other than the five listed in [`corpus.py`](corpus.py).
- Ask for or repeat PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.

Answers are limited to three sentences, include exactly one citation link, and end with a `Last updated from sources: <date>` field supplied by the API.

## How it works

The RAG pipeline is split into named stages so each part can be understood and changed independently:

```
Index build (offline)
  corpus.py
    -> Loading        rag/loading.py     fetch the 5 public Groww pages
    -> Chunking       rag/chunking.py    split into citation-ready chunks
    -> Embedding      rag/embedding.py   embed with all-MiniLM-L6-v2 (fastembed)
    -> Retrieval      rag/retrieval.py   save vectors + metadata in index_data/
  index.py runs the stages above and is the only index writer.

Question path (runtime)
  question -> PII redaction + intent guards (rag/guards.py)
           -> Retrieval (rag/retrieval.py)
           -> Generation (rag/generation.py, Groq qwen/qwen3.8-27b)
           -> JSON response -> chat UI (app.py)
```

| File | Responsibility |
|---|---|
| [`corpus.py`](corpus.py) | The **only** place the five source URLs are defined. |
| [`rag/loading.py`](rag/loading.py) | Fetch those pages, strip navigation/scripts, keep visible fact text. No crawling. |
| [`rag/chunking.py`](rag/chunking.py) | Heading-aware chunking with a size cap and overlap. |
| [`rag/embedding.py`](rag/embedding.py) | `all-MiniLM-L6-v2` embeddings via `fastembed`, cached under `models/`. |
| [`rag/retrieval.py`](rag/retrieval.py) | Cosine search over `index_data/chunks.json` + `index_data/vectors.npy`. |
| [`rag/guards.py`](rag/guards.py) | PII redaction and `fact` / `refusal` / `performance_redirect` classification. |
| [`rag/generation.py`](rag/generation.py) | Grounded Groq answer, sentence cap, single citation. |
| [`index.py`](index.py) | Rebuild the local index from the closed corpus. |
| [`app.py`](app.py) | FastAPI `POST /ask` endpoint and single-page chat UI at `GET /`. |
| [`vercel.json`](vercel.json) | Vercel Python build/route configuration. |
| [`Data/`](Data/) | Original PRD, architecture, and phase-by-phase implementation notes. |

> **Note:** the documents in `Data/` describe the original ChromaDB design. This branch currently uses `fastembed` and a local NumPy index (`index_data/`) instead; you do not need to run a database to use the app.

Groq is the primary generation path using `qwen/qwen3.8-27b`. If `GROQ_API_KEY` is missing or the provider call fails, generation falls back to a short, deterministic extract from the retrieved chunks so the demo still returns a cited, facts-only answer. Set the key to use the model.

## Requirements

- Python 3.11 or newer
- A [Groq API key](https://console.groq.com/keys)
- Internet access when rebuilding the index (to fetch the five Groww pages)

## Local setup

```powershell
# 1. Clone and enter the repo
git clone https://github.com/bh4rath/groww-hdfc-faq-assistant.git
cd groww-hdfc-faq-assistant

# 2. Create and activate a virtual environment (Windows PowerShell)
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1

# macOS/Linux instead:
# python3 -m venv .venv
# source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt -r requirements-dev.txt

# 4. Add your Groq key (never commit this file)
copy .env.example .env
# then edit .env and set: GROQ_API_KEY=your_key_here
```

Build the index once before starting the app:

```powershell
python index.py
```

This prints the number of documents, chunks, and indexed vectors. Re-run it whenever you want to refresh the facts from Groww; it replaces the existing `index_data/` files.

Start the server:

```powershell
uvicorn app:app --reload
```

Open <http://127.0.0.1:8000/> in a browser. The chat page shows the disclaimer, three clickable example questions, and the message input fixed at the bottom. The transcript lives only in the browser memory and is cleared on reload.

## API

`POST /ask`

```bash
curl -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"}'
```

Example response:

```json
{
  "answer": "The expense ratio of HDFC Large Cap Fund Direct Growth is 0.99%.",
  "citation": {
    "title": "HDFC Large Cap Fund Direct Growth",
    "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
  },
  "last_updated_from_sources": "2026-11-29",
  "kind": "fact"
}
```

`kind` is one of:

| Kind | Meaning |
|---|---|
| `fact` | Answered from retrieved chunks using Groq. |
| `refusal` | Advice/portfolio question; no model call, one educational corpus link. |
| `performance_redirect` | Returns/performance question; no computed figures, points to the factsheet or scheme page. |

If the index files are missing, `/ask` returns HTTP 503. Run `python index.py` to fix that.

## Deployment

[`vercel.json`](vercel.json) configures Vercel to serve `app.py`. Deploy the repo, then set `GROQ_API_KEY` in the Vercel project's environment variables. The committed `index_data/` and `models/` directories let the runtime read the index without a separate database; if you rebuild the index locally, commit the updated files before deploying.

## Privacy and guardrails

- The raw question is not written to disk or stored in server-side chat history.
- `strip_pii()` redacts emails, phone numbers, PAN, Aadhaar, OTPs, and long digit runs **before** classification, retrieval, or the Groq call.
- The generation prompt receives only the redacted question and retrieved chunk text.
- Exactly one citation is attached by the API; the model is instructed not to invent links.
- No page outside [`corpus.py`](corpus.py) is fetched, and no internal Groww links are crawled.

## More detail

- [Product requirements](Data/PRD.md)
- [Architecture](Data/architecture.md)
- [Phase-by-phase implementation plan](Data/Implementation.md)
- [Original problem statement](Data/Problemstatement.txt)
