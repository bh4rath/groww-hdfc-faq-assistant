# Architecture

## Groww Mutual Fund FAQ Assistant

This document describes how the demo in [PRD.md](PRD.md) is structured. The product answers factual questions about four HDFC Mutual Fund schemes on Groww, cites one official page, and refuses advice. Each RAG stage is a separate phase with its own module.

| Decision | Choice |
|---|---|
| Corpus | Five public Groww URLs only. No crawl of linked pages. |
| Loading | HTTP fetch of those URLs, HTML reduced to text, source URL kept on every record |
| Chunking | Heading-aware sections, then a size cap (see below) |
| Embedding | `all-MiniLM-L6-v2` via `sentence-transformers` |
| Vector store | ChromaDB, local persistent collection |
| Generation | Groq chat API, model `qwen/qwen3.8-27b` |
| API key | `GROQ_API_KEY` from the environment at runtime. Never committed. |
| UI | Chat layout: transcript above, input fixed at the bottom |

---

## 1. System context

```mermaid
flowchart LR
  User[Retail user or support agent]
  UI[Chat UI]
  API[Assistant API]
  Index[Index pipeline]
  Groww[Five public Groww pages]
  Groq[Groq qwen/qwen3.8-27b]

  User --> UI --> API
  Groww --> Index --> API
  API --> Groq
  API --> UI
```

The index pipeline runs before questions are answered. It loads the closed corpus once and writes vectors to ChromaDB. The assistant API never fetches a new page at question time and never follows a link it finds in HTML.

---

## 2. RAG phases

Phases are implemented and named separately: Loading, Chunking, Embedding, Retrieval, then Generation. A walkthrough of the demo points at one module per phase.

```mermaid
flowchart TB
  subgraph index [Index pipeline - offline]
    L[1 Loading]
    C[2 Chunking]
    E[3 Embedding]
    R[(4 ChromaDB)]
    L --> C --> E --> R
  end

  subgraph ask [Question path]
    Q[User question]
    G[Guards]
    Ret[4 Retrieval]
    Gen[5 Generation]
    Q --> G --> Ret --> Gen
  end

  R --> Ret
```

### Phase 1 — Loading

Input: the five URLs from the PRD corpus table.

| # | Page | URL |
|---|---|---|
| 1 | AMC overview — HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

Behavior:

- Fetch each URL directly. Do not extract or request `href` targets.
- Drop scripts, styles, and navigation chrome. Keep the visible scheme facts (expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark, statement-download guidance, and similar labels).
- Attach metadata: `source_url`, `page_title`, `scheme_name`, `loaded_at`.
- Record `loaded_at` as the “Last updated from sources” date shown on answers from that index build.
- If a page exposes an official factsheet URL in its own content, store that URL as `factsheet_url` on the document. It is used only when the user asks about performance and the assistant must decline to compute returns. It is not crawled.

Output: one document per page.

### Phase 2 — Chunking

Scheme pages are short and fact-heavy. Chunks should keep a label and its value together (for example “Exit load” and the percentage that follows it).

Strategy:

1. Split each document on headings and on blank-line blocks.
2. If a block is longer than about 800 characters, split it further on paragraph boundaries with a small overlap (about 100 characters) so a fact is not cut off from its label.
3. Drop chunks that are only nav, footer, or cookie text.
4. Copy parent metadata onto every chunk and add `chunk_index`.

The citation for a chunk is always its `source_url`, which is one of the five corpus pages.

Output: a list of chunks ready to embed.

### Phase 3 — Embedding

- Model: `all-MiniLM-L6-v2` (384-dimensional sentence embeddings).
- The same model embeds chunks at index time and the user question at query time.
- No other embedding model is used, so the vector space stays consistent.

Output: one vector per chunk.

### Phase 4 — Retrieval

- Store: ChromaDB, one persistent collection for this demo (for example `hdfc_groww_faq`).
- Each record stores the chunk text, its vector, and metadata (`source_url`, `page_title`, `scheme_name`, `chunk_index`, `loaded_at`, optional `factsheet_url`).
- Re-running the index pipeline replaces the collection so the index cannot accumulate pages outside the five URLs.
- Query: embed the question, retrieve the top 4 chunks by cosine similarity.
- The winning citation is the `source_url` of the highest-ranked chunk that supports the answer. Exactly one link is returned to the user.

Output: ranked chunks plus the single URL that will be cited.

### Phase 5 — Generation

- Provider: Groq. Model: `qwen/qwen3.8-27b`.
- The prompt receives the user question and the retrieved chunk text only. It does not receive page HTML or any other corpus.
- The model must:
  - Answer from the chunks. If the chunks do not contain the fact, say so and still cite the closest corpus page.
  - Stay within three sentences.
  - Make no buy, sell, hold, or portfolio recommendation.
  - Make no return calculation or scheme comparison on performance.
  - Ignore any PAN, Aadhaar, account number, OTP, email, or phone number present in the question.
- After the model responds, the API appends:
  - one citation link (the retrieved `source_url`, or `factsheet_url` when the question is about returns)
  - `Last updated from sources: <loaded_at>`

---

## 3. Question path

```mermaid
flowchart TD
  A[Question from UI] --> B{Contains PII?}
  B -->|Yes| B1[Do not store or echo it. Continue on the factual remainder, or ask for a scheme fact without identifiers.]
  B -->|No| C{Advice or portfolio?}
  B1 --> C
  C -->|Yes| C1[Polite facts-only refusal plus one corpus link]
  C -->|No| D{Returns or performance?}
  D -->|Yes| D1[Refuse to compute or compare. Cite the official factsheet URL when stored, otherwise the scheme page.]
  D -->|No| E[Embed question]
  E --> F[Chroma top 4]
  F --> G[Groq grounded answer]
  G --> H[Trim to 3 sentences, attach one link and last-updated line]
```

Guard order is fixed: personal data is stripped before anything is logged or sent to Groq; advice and performance are refused before a normal factual generation. Refusals still return one relevant educational link, which is a corpus page (the scheme named in the question, otherwise the HDFC AMC overview).

---

## 4. Components

| Component | Responsibility |
|---|---|
| Chat UI | Welcome line, three example questions, persistent disclaimer “Facts-only. No investment advice.”, transcript on top, input at the bottom. Renders the citation as a link. |
| Assistant API | Accepts a question, runs guards, calls Retrieval and Generation, returns answer text, one URL, and the last-updated line. |
| Loading | Fetches the five URLs and emits documents. |
| Chunking | Splits documents using the strategy in Phase 2. |
| Embedding | Wraps `all-MiniLM-L6-v2`. |
| Retrieval | Owns the ChromaDB collection: upsert on index, query on ask. |
| Generation | Calls Groq and applies the sentence cap, citation, and last-updated line. |
| Corpus config | The only place URLs are listed. Loading reads this list and nothing else. |

Suggested layout:

```text
groww-faq-assistant/
  PRD.md
  architecture.md
  corpus.py            # the five URLs and page titles
  rag/
    loading.py         # Phase 1
    chunking.py        # Phase 2
    embedding.py       # Phase 3
    retrieval.py       # Phase 4
    generation.py      # Phase 5
  index.py             # runs Loading → Chunking → Embedding → Retrieval upsert
  app.py               # Assistant API and chat UI
  .env                 # GROQ_API_KEY, not committed
```

`index.py` is the only path that writes to ChromaDB. `app.py` only reads it.

---

## 5. API shape

`POST /ask`

Request:

```json
{ "question": "What is the exit load of HDFC Large Cap Fund Direct Growth?" }
```

Response:

```json
{
  "answer": "…one to three sentences…",
  "citation": {
    "title": "HDFC Large Cap Fund Direct Growth",
    "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
  },
  "last_updated_from_sources": "2026-11-29",
  "kind": "fact"
}
```

`kind` is `fact`, `refusal`, or `performance_redirect`. The UI renders all three the same way: message, one link, last-updated line. The UI does not send identifiers, and the API does not write questions to disk.

`POST /index` (or a CLI `python index.py`) rebuilds the collection from the five URLs. It is a demo operator action, not a user feature.

---

## 6. Guardrails in the design

| Rule | Where it is enforced |
|---|---|
| Public pages only | Corpus config plus Loading, which never follows links |
| No third-party sources | Generation sees only retrieved chunks from those pages |
| No PII stored or repeated | Guard before retrieval and before the Groq call; questions are not persisted |
| No performance math | Intent guard returns `performance_redirect` and a factsheet or scheme URL |
| No advice | Intent guard returns `refusal` and one corpus URL |
| One citation | Retrieval picks a single `source_url`; Generation does not add others |
| Three sentences and last-updated line | Generation post-process |
| Secrets | `GROQ_API_KEY` from the environment only |

---

## 7. What this demo does not include

- A crawler, sitemap, or link queue.
- A second vector store, a reranker, or a different embedding model.
- User accounts, chat history on the server, or analytics that could retain personal data.
- Return calculators, scheme rankings, or any data from the Groww app back-end.
