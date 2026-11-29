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


def generate_fact(question: str, retrieved: dict) -> dict:
    """Ground a factual answer in retrieved chunks.

    Return the ask-response shape with kind='fact'.
    """
    load_dotenv()
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is missing. Set it in the environment or in a local .env file."
        )

    chunks = retrieved.get("chunks", []) or []
    citation = retrieved.get("citation") or {"title": "", "url": ""}
    loaded_at = str(retrieved.get("loaded_at", ""))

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

    answer = _post_process_answer(raw)
    return {
        "answer": answer,
        "citation": {
            "title": str(citation.get("title", "")),
            "url": str(citation.get("url", "")),
        },
        "last_updated_from_sources": loaded_at,
        "kind": "fact",
    }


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
