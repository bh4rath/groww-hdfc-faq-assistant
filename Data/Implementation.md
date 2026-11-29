# Implementation plan

## Groww Mutual Fund FAQ Assistant

Build this demo one phase at a time. Do not start a phase until the previous phase’s exit check passes. Each RAG stage stays in its own module, matching [architecture.md](architecture.md).

| Phase | Name | Writes | Depends on |
|---|---|---|---|
| 0 | Project skeleton | `corpus.py`, package layout, dependencies | — |
| 1 | Loading | `rag/loading.py` | Phase 0 |
| 2 | Chunking | `rag/chunking.py` | Phase 1 |
| 3 | Embedding | `rag/embedding.py` | Phase 2 |
| 4 | Retrieval and index | `rag/retrieval.py`, `index.py` | Phase 3 |
| 5 | Guards and generation | `rag/guards.py`, `rag/generation.py` | Phase 4 |
| 6 | API and chat UI | `app.py` | Phase 5 |

Runtime is Python 3.11+. The Groq key is read from the environment as `GROQ_API_KEY` and is never committed. Phases 0–4 do not call Groq.

---

## Shared contracts

These shapes are stable from Phase 1 onward. Later phases consume them; they do not rename fields.

### Corpus entry

```python
{
  "page_title": str,    # display title
  "scheme_name": str,   # short name used for citation matching
  "source_url": str,    # one of the five URLs
}
```

### Document (Loading output)

```python
{
  "page_title": str,
  "scheme_name": str,
  "source_url": str,
  "text": str,              # visible page text, no HTML
  "loaded_at": str,         # ISO date, YYYY-MM-DD, same for the whole run
  "factsheet_url": str | None,  # copied from page text if present; never fetched
}
```

One document per corpus page. Five documents per successful load.

### Chunk (Chunking output)

```python
{
  "chunk_id": str,          # "{scheme_slug}-{chunk_index}"
  "text": str,
  "page_title": str,
  "scheme_name": str,
  "source_url": str,
  "chunk_index": int,       # 0-based within the page
  "loaded_at": str,
  "factsheet_url": str | None,
}
```

### Embedded chunk (Embedding output)

The chunk dict plus:

```python
{
  "embedding": list[float],  # length 384
}
```

### Ask response (API output, Phase 6)

```python
{
  "answer": str,             # at most 3 sentences
  "citation": {"title": str, "url": str},
  "last_updated_from_sources": str,
  "kind": "fact" | "refusal" | "performance_redirect",
}
```

### Collection

- ChromaDB persistent directory: `data/chroma`
- Collection name: `hdfc_groww_faq`
- Distance: cosine
- `index.py` is the only writer. `app.py` only queries.

---

## Phase 0 — Project skeleton

**Goal.** A runnable package, the closed URL list, and ignore rules for secrets and the local index. No fetching yet.

### Create

```text
groww-faq-assistant/
  corpus.py
  rag/__init__.py
  requirements.txt
  .env.example
  .gitignore
  data/.gitkeep
```

`rag/__init__.py` can be empty. `data/` holds the Chroma directory later and stays out of git.

### `corpus.py`

The only place URLs are listed. Export `CORPUS: list[dict]` with these five entries and nothing else.

| page_title | scheme_name | source_url |
|---|---|---|
| AMC overview — HDFC Mutual Fund | HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| HDFC Large Cap Fund Direct Growth | HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Flexi Cap Direct Plan Growth | HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| HDFC ELSS Tax Saver Fund Direct Plan Growth | HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| HDFC Mid Cap Fund Direct Growth | HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

Also export `AMC_OVERVIEW_URL` pointing at the first row. Guards use it when a question names no scheme.

### `requirements.txt`

```text
httpx
beautifulsoup4
sentence-transformers
chromadb
groq
fastapi
uvicorn
python-dotenv
```

### `/.env.example`

```text
GROQ_API_KEY=
```

### `.gitignore`

Ignore `.env`, `data/chroma/`, `__pycache__/`, `.venv/`, and model caches if they appear in the project folder.

### Steps

1. Create a virtual environment and install `requirements.txt`.
2. Confirm `from corpus import CORPUS` returns exactly five URLs.
3. Confirm `.env` is gitignored. Do not create a real `.env` until Phase 5.

### Exit check

- `len(CORPUS) == 5`
- Every `source_url` is a `groww.in` mutual-fund URL from the table above.
- No other module defines a URL list.

---

## Phase 1 — Loading

**Module.** `rag/loading.py`

**Goal.** Fetch the five corpus pages and return five documents. Do not follow links.

### Public function

```python
def load_corpus(corpus: list[dict] | None = None) -> list[dict]:
    """Fetch each corpus URL once. Return one document per page."""
```

Default `corpus` is `CORPUS` from `corpus.py`.

### Behavior

1. Set one `loaded_at = date.today().isoformat()` for the whole run.
2. For each entry, `GET` the `source_url` with a browser-like `User-Agent` and a timeout of about 30 seconds. Use `httpx`. One request per entry.
3. Parse HTML with BeautifulSoup. Remove `script`, `style`, `noscript`, `nav`, `footer`, and `header`.
4. Read visible text from the remaining body. Collapse whitespace. Keep labels and values that sit next to each other (expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark, statement download).
5. Do not collect `href` values for fetching. The only extra URL allowed is `factsheet_url`: if the page text or a single anchor on **this** page clearly points at an official factsheet or PDF, store that absolute URL and stop. Do not request it.
6. Build the document dict from the shared contract. `text` must be non-empty.
7. If a fetch fails, raise with the URL. Do not substitute another page and do not silently skip.

### Explicitly out of this phase

- Chunking, embeddings, Chroma, Groq.
- A link queue, sitemap, or recursive crawl.
- Saving HTML to disk.

### Manual check

```powershell
python -c "from rag.loading import load_corpus; docs = load_corpus(); print(len(docs));
[print(d['scheme_name'], len(d['text']), d['source_url']) for d in docs]"
```

### Exit check

- Exactly five documents.
- Each `source_url` matches the corpus entry it was loaded from.
- Each `text` contains readable scheme or AMC prose, not a raw HTML dump.
- `loaded_at` is the same ISO date on every document.
- A search of `loading.py` shows no loop over anchors that issues another HTTP call.

---

## Phase 2 — Chunking

**Module.** `rag/chunking.py`

**Goal.** Turn documents into citation-ready chunks that keep a fact label with its value.

### Public function

```python
def chunk_documents(documents: list[dict]) -> list[dict]:
    """Split documents into chunks. Copy parent metadata onto each chunk."""
```

### Constants

```python
MAX_CHARS = 800
OVERLAP_CHARS = 100
```

### Behavior

1. Normalize text into blocks:
   - Split on lines that look like headings (short lines, or lines that were headings if the loader kept them on their own line).
   - Also split on blank lines.
2. Merge a heading line with the block that follows it so “Exit load” is not a chunk by itself when the value is the next line.
3. If a block is longer than `MAX_CHARS`, split on paragraph boundaries. Each next piece starts `OVERLAP_CHARS` before the cut so a label at the edge of a window is repeated.
4. Drop a chunk when its text is only navigation, footer, or cookie copy (match obvious phrases such as “cookie”, “download the app”, “follow us”, empty strings, and chunks under about 40 characters with no digits and no fund fact words).
5. Copy `page_title`, `scheme_name`, `source_url`, `loaded_at`, and `factsheet_url` from the parent document.
6. Set `chunk_index` starting at 0 for each page, then `chunk_id`.
7. The citation URL is `source_url`. Do not invent a new URL.

### Explicitly out of this phase

- Calling the embedding model.
- Writing to Chroma.

### Manual check

```powershell
python -c "from rag.loading import load_corpus; from rag.chunking import chunk_documents; chunks = chunk_documents(load_corpus()); print(len(chunks)); print(chunks[0].keys())"
```

### Exit check

- Every chunk has the shared fields and a `source_url` that is one of the five corpus URLs.
- No chunk is longer than `MAX_CHARS + OVERLAP_CHARS` except a single unsplittable token run, which should be rare.
- A spot check of the Large Cap and ELSS pages shows expense ratio, exit load, minimum SIP, and lock-in sitting in the same chunk as their values when the source page presents them that way.
- Chunks from different pages do not share text that was copied from a neighbor page.

---

## Phase 3 — Embedding

**Module.** `rag/embedding.py`

**Goal.** Embed every chunk, and later every question, with the same model.

### Public functions

```python
def get_model():
    """Load sentence-transformers all-MiniLM-L6-v2 once per process."""

def embed_texts(texts: list[str]) -> list[list[float]]:
    """Return one 384-d vector per text. L2-normalized for cosine search."""

def embed_chunks(chunks: list[dict]) -> list[dict]:
    """Return chunks with an 'embedding' field. Do not mutate inputs."""
```

### Behavior

1. Model id is the string `all-MiniLM-L6-v2`. Do not add a second model or a remote embeddings API.
2. Batch `embed_texts` (batch size around 32) so indexing does not embed one string per call.
3. Normalize embeddings so Chroma cosine distance matches the model space.
4. `embed_chunks` copies each chunk and sets `embedding` to a `list[float]` of length 384.
5. Cache the loaded model on the module so the question path does not reload weights per request.

### Explicitly out of this phase

- Chroma writes.
- Groq.

### Manual check

```powershell
python -c "from rag.embedding import embed_texts; v = embed_texts(['exit load']); print(len(v), len(v[0]))"
```

### Exit check

- `len(v[0]) == 384`
- Two identical strings produce the same vector.
- `embed_chunks` preserves `source_url` and `chunk_id` and adds `embedding`.

First run downloads the model. That is expected.

---

## Phase 4 — Retrieval and index

**Modules.** `rag/retrieval.py`, `index.py`

**Goal.** Persist chunk vectors and answer a query with the top 4 chunks plus one citation URL.

### `rag/retrieval.py`

```python
def reset_collection() -> None:
    """Delete hdfc_groww_faq if it exists so a rebuild cannot keep old pages."""

def upsert_chunks(embedded_chunks: list[dict]) -> int:
    """Write chunks into Chroma. Return the count written."""

def retrieve(question: str, k: int = 4) -> dict:
    """Embed the question and return the top-k chunks and one citation."""
```

`retrieve` returns:

```python
{
  "chunks": list[dict],     # text + metadata, no need to return raw vectors
  "citation": {"title": str, "url": str},
  "loaded_at": str,
}
```

### Storage rules

- Client path: `data/chroma`. Create the directory if needed.
- Collection: `hdfc_groww_faq`, metadata `{"hnsw:space": "cosine"}`.
- Chroma id is `chunk_id`.
- Document is the chunk `text`.
- Metadata fields: `page_title`, `scheme_name`, `source_url`, `chunk_index`, `loaded_at`, `factsheet_url`. Store an empty string when `factsheet_url` is missing, because Chroma metadata values must be scalars.
- Pass the precomputed embedding into `upsert`. Do not let Chroma embed with its default model.
- `retrieve` calls `embed_texts([question])` and queries with `query_embeddings`, `n_results=k`, `include=["documents", "metadatas", "distances"]`.
- Citation is the `source_url` and `page_title` of the **first** result (highest similarity). Do not return a second link.
- `loaded_at` on the result is the value stored on that first chunk.

### `index.py`

CLI entry. This is the only write path.

1. `documents = load_corpus()`
2. `chunks = chunk_documents(documents)`
3. `embedded = embed_chunks(chunks)`
4. `reset_collection()`
5. `count = upsert_chunks(embedded)`
6. Print document count, chunk count, and collection count.

Refuse to upsert if any `source_url` is not in `CORPUS`.

### Manual check

```powershell
python index.py
python -c "from rag.retrieval import retrieve; print(retrieve('What is the exit load of HDFC Large Cap Fund Direct Growth?'))"
```

### Exit check

- Re-running `python index.py` does not increase the collection past a single build (reset works).
- Collection count equals the number of chunks from that run.
- A Large Cap exit-load question returns a citation URL of `https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth`.
- An ELSS lock-in question cites the ELSS page.
- No code path in `app.py` exists yet, and nothing in the ask path calls `upsert_chunks`.

---

## Phase 5 — Guards and generation

**Modules.** `rag/guards.py`, `rag/generation.py`

**Goal.** Decide whether a question is a fact, a refusal, or a performance redirect, then produce a grounded answer. Groq is called only for `kind == "fact"`.

Create `.env` locally from `.env.example` and set `GROQ_API_KEY`. Load it with `python-dotenv` inside generation, not at import time of unrelated modules.

### `rag/guards.py`

```python
def strip_pii(question: str) -> str:
    """Remove PAN, Aadhaar, account-number-like digit runs, OTPs, emails, and phone numbers.
    Return the redacted question. Never log the original."""

def classify(question: str) -> str:
    """Return 'refusal', 'performance_redirect', or 'fact' on the redacted question."""
```

Order inside the ask path (implemented in Phase 6, but the functions exist now):

1. `strip_pii` first. Discard the raw string.
2. `classify` on the redacted text.
3. Only `fact` continues to retrieval and Groq.

Classification rules, applied to the redacted question, case-insensitive:

| Kind | When |
|---|---|
| `refusal` | Buy, sell, hold, “should I”, “which is better”, “recommend”, “portfolio”, “allocate”, “worth investing” |
| `performance_redirect` | Returns, CAGR, performance, “how much would I have made”, compare returns, ranking by performance |
| `fact` | Everything else in scope: expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark, statement download, and other scheme facts |

If both advice and performance language appear, `refusal` wins. The assistant still does not compute returns.

Scheme link for refusals and performance redirects:

- If the redacted question mentions a scheme name from `CORPUS`, use that row’s `source_url` and `page_title`.
- Otherwise use the AMC overview URL.
- For `performance_redirect`, if retrieval metadata for that scheme has a non-empty `factsheet_url`, cite that URL instead of the scheme page. Do not fetch it. Getting that URL may query Chroma by `scheme_name` metadata; it must not send the question to Groq.

Refusal copy (no model call), at most three sentences, for example:

> I can only share published scheme facts, not a buy, sell, or portfolio recommendation. The official page below lists the facts for this scheme.

Performance copy (no model call), for example:

> I don’t calculate or compare returns. The official factsheet on the page below is the source for performance figures.

Both still include one citation and `Last updated from sources`. For a refusal that never hits Chroma, `last_updated_from_sources` is the `loaded_at` stored on the collection, or today’s date if the index is empty.

### `rag/generation.py`

```python
GROQ_MODEL = "qwen/qwen3.8-27b"

def generate_fact(question: str, retrieved: dict) -> dict:
    """Ground a factual answer in retrieved chunks. Return the ask-response shape with kind='fact'."""
```

Behavior:

1. Read `GROQ_API_KEY` from the environment. If it is missing, raise a clear error. Do not hardcode a key.
2. Build a prompt that includes:
   - the redacted question
   - the retrieved chunk texts, each labeled with `scheme_name` and `source_url`
   - instructions: use only these chunks; if the fact is absent, say it is not in the indexed pages; at most three sentences; no advice; no return math; do not repeat personal identifiers; do not add links (the API attaches the one citation).
3. Call Groq chat completions with model `qwen/qwen3.8-27b`.
4. Post-process the model text:
   - Split into sentences and keep the first three.
   - Strip any URL the model invented.
5. Set `citation` from `retrieved["citation"]` only.
6. Set `last_updated_from_sources` from `retrieved["loaded_at"]`.
7. Set `kind` to `fact`.

The prompt must not include raw HTML, other pages, or the unredacted question.

### Manual check

```powershell
python -c "from rag.guards import classify, strip_pii; print(classify('Should I buy HDFC ELSS?')); print(classify('What is the 5 year return?')); print(classify('Minimum SIP of HDFC Mid Cap Fund')); print(strip_pii('my pan is ABCDE1234F'))"
```

Then one live fact call through `retrieve` + `generate_fact` for exit load, and confirm the response has no second URL inside `answer`.

### Exit check

- “Should I buy or sell?” → `refusal`, no Groq request, one corpus URL.
- “What is the CAGR?” → `performance_redirect`, no Groq request, factsheet URL or scheme URL, no computed number.
- “Expense ratio of HDFC Flexi Cap Direct Plan Growth?” → `fact`, three sentences or fewer, one citation, last-updated line data present.
- A question containing an email and a PAN does not send those strings to Groq. Compare the outgoing user message in a temporary log of the redacted prompt only, then delete that log.
- Answers are not written to disk.

---

## Phase 6 — API and chat UI

**Module.** `app.py`

**Goal.** A professional chat page and `POST /ask`. The UI matches the PRD: welcome line, three example questions, disclaimer always visible, transcript above, input fixed at the bottom.

### API

`POST /ask` with body `{ "question": "<string>" }`.

Handler:

1. Reject an empty question with HTTP 400.
2. `redacted = strip_pii(question)`. Do not store `question`.
3. `kind = classify(redacted)`.
4. If `refusal` or `performance_redirect`, build the response from Phase 5 templates and return it. Do not call Groq.
5. If `fact`, `retrieved = retrieve(redacted)` and `return generate_fact(redacted, retrieved)`.
6. If the collection is missing, return HTTP 503 with a short message that the index has not been built. Do not fetch Groww from the request path.

Optional operator route `POST /index` may call the same function as `index.py`. It is not shown in the UI. If you skip it, `python index.py` remains the only rebuild command.

Serve the chat page at `GET /`.

### UI

Single page, served by FastAPI. Visual tone: calm, white or off-white surface, a clear type hierarchy, one accent color close to a product green, generous spacing. Chat column centered with a readable max width.

Always visible:

- Product title, for example “HDFC Mutual Fund facts”.
- Welcome line, for example “Ask a factual question about HDFC Large Cap, Flexi Cap, ELSS, or Mid Cap.”
- Disclaimer text exactly: `Facts-only. No investment advice.`
- Three example questions the user can click to fill the input:
  1. What is the expense ratio of HDFC Large Cap Fund Direct Growth?
  2. What is the lock-in period of HDFC ELSS Tax Saver Fund?
  3. What is the minimum SIP for HDFC Mid Cap Fund Direct Growth?
- Transcript region on top, empty state until the first answer.
- Input row fixed at the bottom of the viewport: text field and Send.

Each assistant message shows:

- The answer text.
- One anchor, the citation title, opening `citation.url` in a new tab.
- `Last updated from sources: {last_updated_from_sources}`

Render `fact`, `refusal`, and `performance_redirect` with the same layout. The browser holds the transcript only in memory. Do not write messages to `localStorage` or to the server.

### Run

```powershell
python index.py
uvicorn app:app --reload
```

Open the local URL. Run the exit script below in the browser, not only by eye: send each example, then a buy/sell question, then a returns question.

### Exit check

- Welcome, three examples, and `Facts-only. No investment advice.` are visible before the first question.
- The input stays at the bottom while answers stack above it.
- Each example returns a short factual answer, one Groww link, and a last-updated line.
- “Should I buy HDFC Large Cap?” returns a polite refusal and one link, with no recommendation.
- “Show me the 5 year return” does not state a return figure; it points at the factsheet or the scheme page.
- Network tab shows `POST /ask` only. The page does not request the five Groww URLs itself.
- Reloading the page clears the transcript.

---

## Phase order rules

- Implement the phase, run its exit check, then stop. Do not pre-build later modules “while you are there”.
- If a later phase needs a field that is missing, add the field in the earlier module and re-run that phase’s exit check.
- Keep URL literals inside `corpus.py` only. Other modules import them.
- Do not add a crawler, a second embedder, a reranker, server-side chat history, or a returns calculator. Those are outside [architecture.md](architecture.md).

## Demo walkthrough

When all six phases pass, a reviewer can:

1. Open `corpus.py` and see the five URLs.
2. Open `rag/loading.py`, `rag/chunking.py`, `rag/embedding.py`, and `rag/retrieval.py` as four named stages, then `index.py` as the pipeline that runs them in order.
3. Ask an expense-ratio question in the UI and open the single citation.
4. Ask “Should I sell?” and see a facts-only refusal.
5. Confirm `.env` is the only place the Groq key lives, and that it is not in git.
