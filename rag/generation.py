"""Phase 5: Generation.

Ground factual answers in retrieved chunks using Groq. Only for kind == "fact".
"""

from __future__ import annotations

import os
import re
from typing import Any

from dotenv import load_dotenv
from groq import Groq

GROQ_MODEL = "qwen/qwen3.8-27b"
MAX_SENTENCES = 3

# Used only when Groq is unavailable. The answer still comes from retrieved
# chunks, so the citation and the facts-only boundary stay intact.
FACT_KEYWORDS = (
    "expense",
    "ratio",
    "exit",
    "load",
    "minimum",
    "sip",
    "lock",
    "risk",
    "benchmark",
    "statement",
    "download",
    "tax",
    "charges",
    "investment",
)
FACT_PHRASES = (
    "expense ratio",
    "exit load",
    "minimum sip",
    "lock-in",
    "lock in",
    "riskometer",
    "benchmark",
    "statement",
    "capital gain",
)
DATE_ONLY_RE = re.compile(
    r"^(?:\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})$"
)


def generate_fact(question: str, retrieved: dict) -> dict:
    """Ground a factual answer in retrieved chunks.

    Return the ask-response shape with kind='fact'. Groq is the primary path;
    if it is unavailable, fall back to a deterministic extract from the same
    chunks so the demo still returns a cited answer.
    """
    load_dotenv()
    api_key = os.getenv("GROQ_API_KEY")

    chunks = retrieved.get("chunks", []) or []
    citation = retrieved.get("citation") or {"title": "", "url": ""}
    loaded_at = str(retrieved.get("loaded_at", ""))

    answer = None
    if api_key:
        try:
            answer = _groq_answer(question=question, chunks=chunks, api_key=api_key)
        except Exception:  # noqa: BLE001 - never surface keys or Groq internals
            answer = None
    if not answer:
        answer = _fallback_fact(question=question, chunks=chunks)

    return {
        "answer": answer,
        "citation": {
            "title": str(citation.get("title", "")),
            "url": str(citation.get("url", "")),
        },
        "last_updated_from_sources": loaded_at,
        "kind": "fact",
    }


def _groq_answer(question: str, chunks: list[dict[str, Any]], api_key: str) -> str:
    """Call Groq and post-process the answer. Raises on any provider error."""
    context = _build_context(chunks)
    prompt = _build_prompt(question=question, context=context)

    client = Groq(api_key=api_key)
    completion = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You answer factual mutual fund questions using only the provided context. "
                    "If the fact is absent, say it is not in the indexed pages. "
                    "Use at most three sentences. No advice. No return math. "
                    "Do not repeat personal identifiers. Do not add links."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0,
    )

    raw = ""
    if completion.choices:
        message = completion.choices[0].message
        raw = (message.content or "").strip()
    return _post_process_answer(raw)


def _fallback_fact(question: str, chunks: list[dict[str, Any]]) -> str:
    """Extract the closest short fact from retrieved chunks without calling Groq."""
    if not chunks:
        return "The requested fact is not in the indexed pages."

    q = question.lower()
    wanted = [phrase for phrase in FACT_PHRASES if phrase in q]
    if "riskometer" in q or "risk" in q:
        wanted.append("risk")
    if not wanted:
        wanted = [keyword for keyword in FACT_KEYWORDS if keyword in q]
    if not wanted:
        wanted = list(FACT_KEYWORDS)

    candidates: list[str] = []
    for chunk in chunks:
        scheme = str(chunk.get("scheme_name", "")).lower()
        lines = [
            " ".join(line.split())
            for line in str(chunk.get("text", "")).splitlines()
            if line.strip()
        ]
        for index, line in enumerate(lines):
            if re.search(r"[.!?](?:\s|$)", line):
                parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", line) if p.strip()]
            else:
                parts = [line]
            for part in parts:
                candidate = part
                # Labels such as "Expense ratio" sit immediately above their value.
                if len(part) <= 60 and index + 1 < len(lines) and not part.endswith((".", "!", "?")):
                    next_line = lines[index + 1]
                    if re.search(r"[A-Za-z0-9]", next_line) and (
                        not re.search(r"[a-z]{4,}", next_line.lower()) or len(next_line) <= 40
                    ):
                        candidate = f"{part}: {next_line}"
                if scheme and candidate.lower().startswith(f"{scheme}: "):
                    candidate = candidate.split(": ", 1)[1]
                if ": " in candidate and DATE_ONLY_RE.match(candidate.split(": ", 1)[1].strip()):
                    # A date alone is not the fact the user asked for.
                    continue
                candidates.append(candidate)

    best: str | None = None
    best_score = -1
    for candidate in candidates:
        lower = candidate.lower()
        hits = sum(1 for term in wanted if term in lower)
        if not hits:
            continue
        # Prefer an exact, concise fact over a long paragraph that also mentions it.
        score = hits * 100 - len(candidate) // 10
        if re.search(r"\d", candidate):
            score += 20
        if score > best_score:
            best_score = score
            best = candidate

    if not best:
        return "The requested fact is not in the indexed pages."
    return _post_process_answer(best[:400])


def _build_context(chunks: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for i, chunk in enumerate(chunks, start=1):
        scheme = str(chunk.get("scheme_name", ""))
        source = str(chunk.get("source_url", ""))
        text = str(chunk.get("text", "")).strip()
        lines.append(f"[{i}] scheme_name: {scheme}\nsource_url: {source}\ntext: {text}")
    return "\n\n".join(lines)


def _build_prompt(question: str, context: str) -> str:
    return (
        "Question (redacted):\n"
        f"{question}\n\n"
        "Context chunks:\n"
        f"{context}\n\n"
        "Instructions:\n"
        "- Use only these chunks.\n"
        "- If the fact is absent, say it is not in the indexed pages.\n"
        "- At most three sentences.\n"
        "- No advice. No return math.\n"
        "- Do not repeat personal identifiers.\n"
        "- Do not add links; the API attaches the citation.\n"
    )


def _post_process_answer(text: str) -> str:
    cleaned = re.sub(r"https?://\S+", "", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return "The requested fact is not in the indexed pages."

    # Simple sentence split; keep first three non-empty sentences.
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    sentences = [p.strip() for p in parts if p.strip()]
    if not sentences:
        sentences = [cleaned]
    selected = sentences[:MAX_SENTENCES]
    answer = " ".join(selected).strip()
    # Ensure answer ends with sentence punctuation.
    if answer and answer[-1] not in ".!?":
        answer += "."
    return answer
