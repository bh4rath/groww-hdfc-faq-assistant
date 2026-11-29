# Product Requirements Document

## Groww Mutual Fund FAQ Assistant

| | |
|---|---|
| Product | Facts-only FAQ assistant for HDFC Mutual Fund schemes on Groww |
| Platform | [Groww](https://groww.in/) public scheme pages |
| AMC | HDFC Mutual Fund |
| Status | Demo prototype |
| Audience | Retail users comparing schemes; support and content teams answering repetitive mutual-fund questions |

---

## 1. Problem

Retail users and support teams repeatedly ask the same factual questions about mutual fund schemes: expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, and how to download statements. Those facts already live on official public pages, but they are scattered across scheme pages and easy to mix up with opinion, blogs, or return comparisons.

This product is a small FAQ assistant that answers those facts from a fixed set of official Groww pages, cites one source on every answer, and refuses investment advice.

## 2. Goals

1. Answer factual scheme questions from a scoped corpus of official public pages.
2. Show one clear citation link in every answer.
3. Refuse opinionated or portfolio questions with a polite, facts-only message and a relevant educational link.
4. Present a professional chat UI that Groww could plausibly ship, with the disclaimer visible.
5. Make each RAG stage explicit so the demo can be built and explained phase by phase.

## 3. Non-goals

- Investment advice, buy/sell recommendations, or portfolio construction.
- Computing, ranking, or comparing returns or other performance claims.
- Scraping any page other than the five URLs in the corpus.
- Screenshots or data from the Groww app back-end.
- Third-party blogs, news, or unofficial sources.
- Collecting or storing personal data (PAN, Aadhaar, account numbers, OTPs, emails, phone numbers).

## 4. Users

| User | Need |
|---|---|
| Retail investor comparing schemes | A short factual answer and the official page it came from |
| Support / content team | A consistent reply to repetitive mutual-fund questions, with a source they can check |

## 5. Corpus

Scope is one AMC and four schemes under it: one large-cap, one flexi-cap, one ELSS, and one mid-cap, plus the AMC overview page.

Only these pages may be loaded. Do not follow or scrape internal links or any other pages.

| # | Page | URL |
|---|---|---|
| 1 | AMC overview — HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

Sources are public pages only. If a user asks for performance or returns, do not compute or compare them; link to the official factsheet on the relevant page when one is available.

## 6. What the assistant answers

Factual queries only. Examples:

- Expense ratio of a named scheme
- ELSS lock-in
- Minimum SIP
- Exit load
- Riskometer and benchmark
- How to download a capital-gains statement

Every answer must:

- Stay within three sentences.
- Include exactly one clear citation link to a page in the corpus (or the official factsheet linked from it, when the question is about performance and the assistant is declining to compute returns).
- End with: `Last updated from sources: <date>`.

### Refusal behavior

Opinionated or portfolio questions (for example, “Should I buy?” or “Should I sell?”) are out of scope.

Response requirements:

- Polite and facts-only.
- No recommendation, ranking, or implied preference.
- One relevant educational link so the user can read the underlying fact themselves.

### Personal data

Do not accept or store PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers. If a user pastes them, do not echo them back into the answer or persist them.

## 7. User experience

The UI should look like a product Groww could use: clean, professional, and closer to a chat product (Claude / ChatGPT layout) than a form.

| Element | Requirement |
|---|---|
| Layout | Answers above; question input fixed at the bottom |
| Welcome | A short welcome line |
| Examples | Three example questions the user can try |
| Disclaimer | Visible note: “Facts-only. No investment advice.” |
| Answers | Short text plus one citation link and the last-updated line |
| Refusals | Same layout as answers: polite facts-only message and one educational link |

The disclaimer snippet used in the UI is the facts-only, no-advice note above. It stays visible so the product boundary is obvious before the user asks anything.

## 8. Architecture

This is a demo. Each RAG stage is a separate implementation phase and must be named explicitly in the code and in any walkthrough.

| Phase | Stage | Requirement |
|---|---|---|
| 1 | Loading | Load only the five corpus URLs. Do not crawl linked pages. |
| 2 | Chunking | Split loaded pages into chunks. Chunking strategy is chosen during implementation and documented. |
| 3 | Embedding | Embed chunks with `all-MiniLM-L6-v2`. |
| 4 | Retrieval | Store and retrieve vectors in ChromaDB. |
| 5 | Generation | Answer with the Groq-hosted model `qwen/qwen3.8-27b` ([Groq console](https://console.groq.com/keys)). Ground the answer in retrieved chunks. Attach one source link. Enforce the three-sentence cap, the last-updated line, refusal rules, and the no-advice / no-performance / no-PII constraints. |

API keys stay out of source control. The Groq key is supplied at runtime, not committed.

## 9. Constraints

- **Public sources only.** No app back-end screenshots. No third-party blogs as sources.
- **Closed corpus.** No scraping of internal links or pages beyond the five URLs.
- **No PII.** Do not accept or store PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.
- **No performance claims.** Do not compute or compare returns. Link to the official factsheet if asked.
- **Clarity.** Answers are at most three sentences and include `Last updated from sources: `.
- **Transparency.** Every answer has one citation the user can open.

## 10. Acceptance criteria

1. A user can open the UI, see the welcome line, three example questions, and the note “Facts-only. No investment advice.”
2. The input sits at the bottom; answers appear above it.
3. Asking for expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, or how to download a capital-gains statement returns a factual answer of three sentences or fewer, one corpus citation, and a last-updated line.
4. Asking “Should I buy this?” or “Should I sell?” returns a polite refusal with no recommendation and one relevant educational link.
5. Asking for returns does not produce a computed or comparative performance claim; the reply points at the official factsheet.
6. The index contains only the five listed pages.
7. Loading, chunking, embedding, and retrieval are separate, named stages. Embeddings use `all-MiniLM-L6-v2`. Vectors live in ChromaDB. Answers are generated with `qwen/qwen3.8-27b` via Groq.
8. The assistant does not request, store, or repeat PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.

## 11. Success for the demo

A reviewer can ask a factual question about one of the four HDFC schemes, read a short cited answer, ask for advice and see a refusal, and point at the code and see Loading, Chunking, Embedding, and Retrieval as distinct phases.
