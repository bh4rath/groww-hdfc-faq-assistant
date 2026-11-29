"""Phase 5: Guards.

PII redaction and question classification. No Groq calls.
"""

from __future__ import annotations

import re
from datetime import date

from corpus import AMC_OVERVIEW_URL, CORPUS

REFUSAL_PHRASES = (
    "should i",
    "buy",
    "sell",
    "hold",
    "which is better",
    "recommend",
    "recommendation",
    "portfolio",
    "allocate",
    "allocation",
    "worth investing",
    "good investment",
    "bad investment",
)

PERFORMANCE_PHRASES = (
    "return",
    "returns",
    "cagr",
    "performance",
    "how much would i have made",
    "compare returns",
    "ranking by performance",
    "xirr",
    "profit",
    "gain",
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{8,}\d)")
PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE)
AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
OTP_RE = re.compile(r"\b(?:otp|one[- ]time password)\s*[:=-]?\s*\d{4,8}\b", re.IGNORECASE)
LONG_DIGIT_RE = re.compile(r"\b\d{9,18}\b")


def strip_pii(question: str) -> str:
    """Remove PAN, Aadhaar, account-number-like digit runs, OTPs, emails, and phone numbers.

    Return the redacted question. Never log the original.
    """
    redacted = str(question)
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", redacted)
    redacted = PAN_RE.sub("[REDACTED_PAN]", redacted)
    redacted = AADHAAR_RE.sub("[REDACTED_AADHAAR]", redacted)
    redacted = OTP_RE.sub("[REDACTED_OTP]", redacted)
    redacted = PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    redacted = LONG_DIGIT_RE.sub("[REDACTED_NUMBER]", redacted)
    redacted = re.sub(r"\s+", " ", redacted).strip()
    return redacted


def classify(question: str) -> str:
    """Return 'refusal', 'performance_redirect', or 'fact' on the redacted question."""
    text = question.lower()
    is_refusal = any(phrase in text for phrase in REFUSAL_PHRASES)
    is_performance = any(phrase in text for phrase in PERFORMANCE_PHRASES)
    if is_refusal:
        return "refusal"
    if is_performance:
        return "performance_redirect"
    return "fact"


def _normalize_name(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def find_corpus_entry(question: str) -> dict | None:
    """Find the best-matching corpus scheme named in the question, else None."""
    normalized_q = _normalize_name(question)
    if not normalized_q:
        return None

    q_tokens = set(normalized_q.split())
    best: dict | None = None
    best_score = 0
    for entry in CORPUS:
        candidates = [entry.get("scheme_name", ""), entry.get("page_title", "")]
        score = 0
        for candidate in candidates:
            norm_c = _normalize_name(candidate)
            if not norm_c:
                continue
            if norm_c in normalized_q:
                score = max(score, 100 + len(norm_c))
                continue
            tokens = [t for t in norm_c.split() if len(t) > 2]
            if not tokens:
                continue
            overlap = sum(1 for t in tokens if t in q_tokens)
            # Handle partial mentions like "HDFC Large Cap" or "HDFC ELSS".
            if overlap >= 2 and overlap >= max(2, len(tokens) - 2):
                score = max(score, overlap * 10)
            # Strong scheme keyword match.
            keywords = {"large", "flexi", "elss", "mid", "amc"}
            keyword_hits = sum(1 for t in tokens if t in keywords and t in q_tokens)
            if keyword_hits and "hdfc" in q_tokens:
                score = max(score, 50 + keyword_hits * 10)
        if score > best_score:
            best = entry
            best_score = score
    return best if best_score >= 20 else None


def citation_for_kind(question: str, kind: str) -> dict:
    """Return citation dict for refusal/performance_redirect responses."""
    entry = find_corpus_entry(question)
    if entry is None:
        return {
            "title": "AMC overview — HDFC Mutual Fund",
            "url": AMC_OVERVIEW_URL,
        }

    url = entry["source_url"]
    title = entry["page_title"]
    if kind == "performance_redirect":
        factsheet_url = _factsheet_url_for_scheme(entry.get("scheme_name", ""))
        if factsheet_url:
            return {"title": title, "url": factsheet_url}
    return {"title": title, "url": url}


def _factsheet_url_for_scheme(scheme_name: str) -> str | None:
    """Query Chroma metadata by scheme_name; do not send question to Groq."""
    if not scheme_name:
        return None
    try:
        import chromadb

        client = chromadb.PersistentClient(path="data/chroma")
        collection = client.get_collection(name="hdfc_groww_faq")
        result = collection.get(
            where={"scheme_name": scheme_name},
            include=["metadatas"],
            limit=10,
        )
    except Exception:
        return None
    for meta in result.get("metadatas", []) or []:
        url = (meta or {}).get("factsheet_url")
        if isinstance(url, str) and url.strip():
            return url.strip()
    return None


def collection_loaded_at() -> str:
    """Get loaded_at from collection metadata; fall back to today's date."""
    try:
        import chromadb

        client = chromadb.PersistentClient(path="data/chroma")
        collection = client.get_collection(name="hdfc_groww_faq")
        result = collection.get(limit=1, include=["metadatas"])
        metadatas = result.get("metadatas", []) or []
        if metadatas:
            loaded_at = (metadatas[0] or {}).get("loaded_at")
            if isinstance(loaded_at, str) and loaded_at.strip():
                return loaded_at.strip()
    except Exception:
        pass
    return date.today().isoformat()


def refusal_response(question: str) -> dict:
    return {
        "answer": (
            "I can only share published scheme facts, not a buy, sell, or portfolio recommendation. "
            "The official page below lists the facts for this scheme."
        ),
        "citation": citation_for_kind(question, "refusal"),
        "last_updated_from_sources": collection_loaded_at(),
        "kind": "refusal",
    }


def performance_redirect_response(question: str) -> dict:
    return {
        "answer": (
            "I don\u2019t calculate or compare returns. "
            "The official factsheet or scheme page below is the source for performance figures."
        ),
        "citation": citation_for_kind(question, "performance_redirect"),
        "last_updated_from_sources": collection_loaded_at(),
        "kind": "performance_redirect",
    }
