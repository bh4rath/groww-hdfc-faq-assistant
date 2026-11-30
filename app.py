"""Phase 6: API and chat UI.

FastAPI app serving POST /ask and a single-page chat UI at GET /.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from rag.generation import generate_fact
from rag.guards import classify, performance_redirect_response, refusal_response, strip_pii
from rag.retrieval import retrieve

app = FastAPI(title="HDFC Mutual Fund facts")


class AskRequest(BaseModel):
    question: str


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return HTML_PAGE


@app.post("/ask")
def ask(body: AskRequest) -> dict[str, Any]:
    question = body.question or ""
    if not question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    # Strip PII first; do not store or log the raw question.
    redacted = strip_pii(question)
    kind = classify(redacted)

    if kind == "refusal":
        return refusal_response(redacted)
    if kind == "performance_redirect":
        return performance_redirect_response(redacted)

    try:
        retrieved = retrieve(redacted)
    except Exception as exc:
        msg = str(exc).lower()
        if "not found" in msg or "does not exist" in msg or "no collection" in msg:
            raise HTTPException(
                status_code=503,
                detail="Index has not been built. Run `python index.py` first.",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail="Retrieval failed. Check the server logs.",
        ) from exc

    try:
        return generate_fact(redacted, retrieved)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Answer generation failed. Check the server logs.",
        ) from exc


HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>HDFC Mutual Fund facts | Groww Assistant</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
  <style>
    :root {
      --g-500: #00d09c;
      --g-600: #00b386;
      --g-700: #66e3c4;
      --g-soft: rgba(0,208,156,.12);
      --g-soft-2: rgba(0,208,156,.18);
      --bg: #0b0f14;
      --bg-elev: #12181f;
      --surface: #171f28;
      --surface-alt: #1b2530;
      --surface-hover: #202b38;
      --text: #e6edf3;
      --text-strong: #f7fbff;
      --muted: #a7b3c2;
      --muted-2: #8292a5;
      --border: #273445;
      --border-soft: #314155;
      --shadow-sm: 0 1px 2px rgba(0,0,0,.35);
      --shadow: 0 10px 30px rgba(0,0,0,.35);
      --shadow-lg: 0 20px 50px rgba(0,0,0,.45);
      --radius-lg: 20px;
      --radius-md: 14px;
      --danger: #ff8f8f;
    }
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; }
    body {
      margin: 0;
      font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      background: radial-gradient(1200px 500px at 50% -100px, rgba(0,208,156,.08), transparent 60%), linear-gradient(180deg, #0d131a 0%, var(--bg) 220px);
      color: var(--text);
      -webkit-font-smoothing: antialiased;
      -moz-osx-font-smoothing: grayscale;
    }
    .app { min-height: 100vh; display: flex; flex-direction: column; }

    .topbar {
      position: sticky; top: 0; z-index: 40;
      background: rgba(11,15,20,.78);
      backdrop-filter: saturate(150%) blur(14px);
      border-bottom: 1px solid rgba(39,52,69,.8);
    }
    .topbar-inner {
      max-width: 1040px; margin: 0 auto; padding: 14px 24px;
      display: flex; align-items: center; justify-content: space-between; gap: 16px;
    }
    .brand { display: flex; align-items: center; gap: 12px; min-width: 0; }
    .logo {
      width: 42px; height: 42px; border-radius: 13px; flex: 0 0 auto;
      background: linear-gradient(135deg, var(--g-500), #00a67e);
      color: #062019; display: grid; place-items: center;
      box-shadow: 0 8px 20px rgba(0,208,156,.22);
    }
    .logo svg { width: 22px; height: 22px; stroke: #062019; }
    .brand-text h1 {
      margin: 0; font-size: 1.2rem; font-weight: 700; color: var(--text-strong);
      letter-spacing: -0.02em; line-height: 1.2;
    }
    .brand-text p { margin: 2px 0 0; font-size: 0.82rem; color: var(--muted); }
    .topbar-right { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
    .status-pill {
      display: inline-flex; align-items: center; gap: 6px;
      padding: 7px 12px; border-radius: 999px;
      background: var(--g-soft); color: var(--g-700);
      border: 1px solid rgba(0,208,156,.2);
      font-size: 0.76rem; font-weight: 600; white-space: nowrap;
    }
    .status-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--g-500); box-shadow: 0 0 0 3px rgba(0,208,156,.14); }

    .content {
      width: 100%; max-width: 1040px; margin: 0 auto;
      padding: 28px 24px calc(280px + env(safe-area-inset-bottom, 0px)); flex: 1;
    }

    .hero {
      background: linear-gradient(180deg, rgba(23,31,40,.96), rgba(23,31,40,.92));
      border: 1px solid var(--border);
      border-radius: 24px;
      padding: 28px;
      margin-bottom: 24px;
      box-shadow: var(--shadow-sm);
      position: relative;
      overflow: hidden;
    }
    .hero::before {
      content: ''; position: absolute; top: -80px; right: -60px;
      width: 220px; height: 220px; border-radius: 50%;
      background: radial-gradient(circle, rgba(0,208,156,.12), transparent 70%);
      pointer-events: none;
    }
    .hero-badge {
      display: inline-flex; align-items: center; gap: 6px;
      padding: 5px 10px; border-radius: 999px;
      background: var(--g-soft); color: var(--g-700);
      border: 1px solid rgba(0,208,156,.18);
      font-size: 0.72rem; font-weight: 600; margin-bottom: 14px;
    }
    .hero-badge svg { width: 13px; height: 13px; }
    .hero h2 {
      margin: 0 0 8px; font-size: 1.55rem; font-weight: 700;
      color: var(--text-strong); letter-spacing: -0.025em; line-height: 1.25;
    }
    .hero > p {
      margin: 0 0 20px; color: var(--muted); font-size: 0.94rem;
      line-height: 1.65; max-width: 640px;
    }
    .examples { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
    .example {
      appearance: none; width: 100%; text-align: left;
      background: var(--surface-alt); border: 1px solid var(--border);
      color: var(--text); padding: 16px; border-radius: 16px;
      font: inherit; font-size: 0.88rem; line-height: 1.5; cursor: pointer;
      transition: all .2s ease; display: flex; flex-direction: column; gap: 10px;
      position: relative;
    }
    .example:hover {
      border-color: rgba(0,208,156,.45); background: var(--surface-hover);
      box-shadow: 0 8px 24px rgba(0,0,0,.25);
      transform: translateY(-2px);
    }
    .example:active { transform: translateY(0); }
    .example:focus-visible, #question:focus-visible, #send:focus-visible {
      outline: 2px solid rgba(0,208,156,.5); outline-offset: 2px;
    }
    .ex-icon {
      width: 34px; height: 34px; border-radius: 10px;
      background: var(--g-soft); color: var(--g-500);
      display: grid; place-items: center; flex: 0 0 auto;
    }
    .ex-icon svg { width: 17px; height: 17px; }
    .ex-text { color: var(--text); font-weight: 500; }
    .ex-arrow {
      position: absolute; top: 16px; right: 14px;
      color: var(--muted-2); transition: transform .2s, color .2s;
    }
    .example:hover .ex-arrow { color: var(--g-500); transform: translateX(2px); }

    .transcript { display: flex; flex-direction: column; gap: 20px; }
    .empty-state {
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      padding: 40px 20px; color: var(--muted-2); font-size: 0.88rem; gap: 10px;
    }
    .empty-state svg { width: 40px; height: 40px; color: #5f7185; }

    .msg-row {
      display: flex; gap: 12px; align-items: flex-end;
      scroll-margin-bottom: 240px;
      animation: msgIn .25s ease-out;
    }
    @keyframes msgIn { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }
    .msg-row.user { justify-content: flex-end; }
    .msg-row.assistant { justify-content: flex-start; }

    .avatar {
      width: 36px; height: 36px; border-radius: 12px;
      display: grid; place-items: center; flex: 0 0 auto;
    }
    .avatar svg { width: 19px; height: 19px; }
    .assistant .avatar {
      background: linear-gradient(135deg, var(--g-500), #00a67e);
      color: #062019; box-shadow: 0 4px 12px rgba(0,208,156,.2);
    }
    .assistant .avatar svg { stroke: #062019; }
    .user .avatar {
      background: #263445; color: #dbe7f3; border: 1px solid var(--border-soft);
    }

    .msg-content {
      max-width: min(680px, calc(100% - 60px));
      display: flex; flex-direction: column; gap: 5px;
    }
    .user .msg-content { align-items: flex-end; }
    .assistant .msg-content { align-items: flex-start; }

    .sender-row { display: flex; align-items: center; gap: 8px; padding: 0 2px; }
    .sender { font-size: 0.73rem; font-weight: 600; color: var(--muted); letter-spacing: 0.01em; }
    .sender-badge {
      font-size: 0.65rem; font-weight: 600; padding: 2px 7px; border-radius: 999px;
      background: var(--g-soft); color: var(--g-700); border: 1px solid rgba(0,208,156,.18);
    }

    .bubble {
      padding: 14px 18px; border-radius: 18px;
      line-height: 1.7; font-size: 0.93rem;
      white-space: pre-wrap; word-wrap: break-word;
      position: relative;
    }
    .assistant .bubble {
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--text);
      border-bottom-left-radius: 6px;
      box-shadow: var(--shadow-sm);
    }
    .user .bubble {
      background: linear-gradient(135deg, #00b386, #009e77);
      color: #ffffff;
      border: 1px solid rgba(0,208,156,.25);
      border-bottom-right-radius: 6px;
      box-shadow: 0 6px 18px rgba(0,179,134,.22);
    }

    .meta {
      display: flex; flex-wrap: wrap; gap: 6px 14px;
      align-items: center; padding: 4px 2px 0;
      font-size: 0.75rem; color: var(--muted);
    }
    .meta-item { display: inline-flex; align-items: center; gap: 5px; }
    .meta-item svg { width: 13px; height: 13px; flex: 0 0 auto; color: var(--muted-2); }
    .meta a {
      color: var(--g-500); text-decoration: none; font-weight: 600;
      transition: color .15s;
    }
    .meta a:hover { color: #8ef0d8; text-decoration: underline; }

    .typing-bubble {
      display: inline-flex; align-items: center; gap: 10px;
      padding: 14px 18px; background: var(--surface);
      border: 1px solid var(--border); border-radius: 18px;
      border-bottom-left-radius: 6px; box-shadow: var(--shadow-sm);
      color: var(--muted); font-size: 0.85rem;
    }
    .typing-dots { display: inline-flex; gap: 4px; align-items: center; }
    .typing-dots span {
      width: 6px; height: 6px; border-radius: 50%; background: #5ecfb0;
      animation: dotPulse 1.3s infinite ease-in-out;
    }
    .typing-dots span:nth-child(2) { animation-delay: .16s; }
    .typing-dots span:nth-child(3) { animation-delay: .32s; }
    @keyframes dotPulse {
      0%, 60%, 100% { transform: translateY(0); opacity: .4; }
      30% { transform: translateY(-4px); opacity: 1; }
    }

    .composer {
      position: fixed; left: 0; right: 0; bottom: 0; z-index: 50;
      padding: 12px 24px calc(28px + env(safe-area-inset-bottom, 0px));
      background: linear-gradient(180deg, rgba(11,15,20,0) 0%, rgba(11,15,20,.88) 28%, rgba(11,15,20,.98) 100%);
    }
    .composer-inner { max-width: 1040px; margin: 0 auto; }
    .composer-box {
      display: flex; gap: 8px; align-items: flex-end;
      background: rgba(23,31,40,.96); border: 1px solid var(--border-soft);
      border-radius: 22px; padding: 6px 6px 6px 18px;
      box-shadow: var(--shadow);
      transition: border-color .2s, box-shadow .2s;
      backdrop-filter: blur(8px);
    }
    .composer-box:focus-within {
      border-color: rgba(0,208,156,.55);
      box-shadow: var(--shadow), 0 0 0 4px rgba(0,208,156,.1);
    }
    #question {
      flex: 1; border: 0; outline: 0; resize: none;
      font: inherit; font-size: 0.94rem; line-height: 1.55;
      padding: 11px 0; min-height: 24px; max-height: 140px;
      background: transparent; color: var(--text);
    }
    #question::placeholder { color: #8495a8; }
    #send {
      appearance: none; border: 0;
      width: 44px; height: 44px; border-radius: 14px;
      background: var(--g-500); color: #062019;
      cursor: pointer; display: grid; place-items: center;
      flex: 0 0 auto; transition: all .18s ease;
      box-shadow: 0 4px 14px rgba(0,208,156,.2);
    }
    #send svg { width: 20px; height: 20px; stroke: #062019; }
    #send:hover:not(:disabled) { background: #1adbaa; transform: translateY(-1px); }
    #send:active:not(:disabled) { transform: translateY(0); }
    #send:disabled { opacity: .45; cursor: default; box-shadow: none; }
    .composer-note {
      text-align: center; font-size: 0.72rem; color: var(--muted-2);
      margin-top: 10px; letter-spacing: 0.005em;
    }

    @media (max-width: 768px) {
      .topbar-inner { padding: 12px 16px; }
      .brand-text p { display: none; }
      .status-pill span:not(.status-dot) { display: none; }
      .status-pill { padding: 8px; }
      .content { padding: 20px 16px calc(260px + env(safe-area-inset-bottom, 0px)); }
      .hero { padding: 22px 18px; border-radius: 20px; }
      .hero h2 { font-size: 1.3rem; }
      .examples { grid-template-columns: 1fr; gap: 10px; }
      .example { flex-direction: row; align-items: center; padding: 14px; }
      .ex-arrow { display: none; }
      .msg-content { max-width: calc(100% - 48px); }
      .avatar { width: 32px; height: 32px; border-radius: 10px; }
      .avatar svg { width: 16px; height: 16px; }
      .bubble { padding: 12px 14px; font-size: 0.91rem; }
      .composer { padding: 10px 14px calc(20px + env(safe-area-inset-bottom, 0px)); }
    }
    @media (max-width: 400px) {
      .msg-content { max-width: calc(100% - 42px); }
    }
  </style>
</head>
<body>
  <div class="app">
    <header class="topbar">
      <div class="topbar-inner">
        <div class="brand">
          <div class="logo" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 17l6-6 4 4 8-8"/><path d="M17 7h4v4"/></svg>
          </div>
          <div class="brand-text">
            <h1>HDFC Mutual Fund facts</h1>
            <p>Factual answers from indexed Groww pages</p>
          </div>
        </div>
        <div class="topbar-right">
          <div class="status-pill">
            <span class="status-dot"></span>
            <span>Facts-only. No investment advice.</span>
          </div>
        </div>
      </div>
    </header>

    <main class="content">
      <section class="hero" id="hero" aria-label="Welcome">
        <div class="hero-badge">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
          <span>Trusted source-backed answers</span>
        </div>
        <h2>Ask about HDFC schemes</h2>
        <p>Get clear, factual answers about HDFC Large Cap, Flexi Cap, ELSS, and Mid Cap funds. Every response is grounded in indexed Groww pages with a source citation.</p>
        <div class="examples" aria-label="Example questions">
          <button class="example" type="button" data-q="What is the expense ratio of HDFC Large Cap Fund Direct Growth?">
            <span class="ex-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M16 8h-6a2 2 0 1 0 0 4h4a2 2 0 1 1 0 4H8"/><path d="M12 18V6"/></svg></span>
            <span class="ex-text">What is the expense ratio of HDFC Large Cap Fund Direct Growth?</span>
            <svg class="ex-arrow" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M12 5l7 7-7 7"/></svg>
          </button>
          <button class="example" type="button" data-q="What is the lock-in period of HDFC ELSS Tax Saver Fund?">
            <span class="ex-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg></span>
            <span class="ex-text">What is the lock-in period of HDFC ELSS Tax Saver Fund?</span>
            <svg class="ex-arrow" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M12 5l7 7-7 7"/></svg>
          </button>
          <button class="example" type="button" data-q="What is the minimum SIP for HDFC Mid Cap Fund Direct Growth?">
            <span class="ex-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M23 6l-9.5 9.5-5-5L1 18"/><path d="M17 6h6v6"/></svg></span>
            <span class="ex-text">What is the minimum SIP for HDFC Mid Cap Fund Direct Growth?</span>
            <svg class="ex-arrow" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M12 5l7 7-7 7"/></svg>
          </button>
        </div>
      </section>

      <div id="transcript" class="transcript" aria-live="polite">
        <div id="empty" class="empty-state">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
          <span>Your conversation will appear here</span>
        </div>
      </div>
      <div id="bottom-anchor" aria-hidden="true" style="height:1px;"></div>
    </main>
  </div>

  <div class="composer">
    <div class="composer-inner">
      <form id="composer-form" class="composer-box">
        <textarea id="question" name="question" rows="1" placeholder="Ask about expense ratio, exit load, SIP, lock-in..." aria-label="Ask a question"></textarea>
        <button id="send" type="submit" aria-label="Send message">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 2L11 13"/><path d="M22 2l-7 20-4-9-9-4 20-7z"/></svg>
        </button>
      </form>
      <div class="composer-note">Answers are based on indexed Groww scheme pages only. Always verify with the source link.</div>
    </div>
  </div>

  <script>
    const transcript = document.getElementById('transcript');
    const empty = document.getElementById('empty');
    const form = document.getElementById('composer-form');
    const input = document.getElementById('question');
    const sendBtn = document.getElementById('send');
    const bottomAnchor = document.getElementById('bottom-anchor');

    const ICONS = {
      bot: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 8V4H8"/><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M2 14h2M20 14h2M9 13v2M15 13v2"/></svg>',
      user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
      source: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><path d="M15 3h6v6"/><path d="M10 14L21 3"/></svg>',
      clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg>'
    };

    function removeEmpty() { if (empty && empty.parentNode) empty.remove(); }

    function scrollToBottom() {
      const doScroll = () => {
        const composer = document.querySelector('.composer');
        const offset = (composer ? composer.offsetHeight : 180) + 24;
        bottomAnchor.style.height = offset + 'px';
        bottomAnchor.scrollIntoView({ behavior: 'smooth', block: 'end' });
        setTimeout(() => {
          const last = transcript.lastElementChild;
          if (!last) return;
          const rect = last.getBoundingClientRect();
          const composerTop = composer ? composer.getBoundingClientRect().top : window.innerHeight;
          if (rect.bottom > composerTop - 16) {
            window.scrollBy({ top: rect.bottom - composerTop + 24, behavior: 'smooth' });
          }
        }, 180);
      };
      requestAnimationFrame(doScroll);
      setTimeout(doScroll, 60);
    }

    function makeRow(role, text, data) {
      const row = document.createElement('div');
      row.className = 'msg-row ' + role;

      const avatar = document.createElement('div');
      avatar.className = 'avatar';
      avatar.setAttribute('aria-hidden', 'true');
      avatar.innerHTML = role === 'assistant' ? ICONS.bot : ICONS.user;

      const content = document.createElement('div');
      content.className = 'msg-content';

      const senderRow = document.createElement('div');
      senderRow.className = 'sender-row';
      const sender = document.createElement('span');
      sender.className = 'sender';
      sender.textContent = role === 'assistant' ? 'Groww Assistant' : 'You';
      senderRow.appendChild(sender);
      if (role === 'assistant') {
        const badge = document.createElement('span');
        badge.className = 'sender-badge';
        badge.textContent = 'Facts only';
        senderRow.appendChild(badge);
      }
      content.appendChild(senderRow);

      const bubble = document.createElement('div');
      bubble.className = 'bubble';
      bubble.textContent = text || '';
      content.appendChild(bubble);

      if (role === 'assistant' && data) {
        const meta = document.createElement('div');
        meta.className = 'meta';

        const srcItem = document.createElement('span');
        srcItem.className = 'meta-item';
        srcItem.innerHTML = ICONS.source;
        const link = document.createElement('a');
        link.href = (data.citation && data.citation.url) || '#';
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = (data.citation && data.citation.title) || 'Source';
        srcItem.appendChild(link);
        meta.appendChild(srcItem);

        const timeItem = document.createElement('span');
        timeItem.className = 'meta-item';
        timeItem.innerHTML = ICONS.clock;
        const timeText = document.createElement('span');
        timeText.textContent = 'Last updated from sources: ' + (data.last_updated_from_sources || '');
        timeItem.appendChild(timeText);
        meta.appendChild(timeItem);

        content.appendChild(meta);
      }

      if (role === 'assistant') { row.appendChild(avatar); row.appendChild(content); }
      else { row.appendChild(content); row.appendChild(avatar); }
      return row;
    }

    function addUser(text) {
      removeEmpty();
      const row = makeRow('user', text);
      transcript.appendChild(row);
      scrollToBottom();
    }

    function addAssistant(data) {
      removeEmpty();
      const row = makeRow('assistant', data.answer || '', data);
      transcript.appendChild(row);
      scrollToBottom();
    }

    function addPending() {
      removeEmpty();
      const row = document.createElement('div');
      row.className = 'msg-row assistant';
      row.id = 'pending-msg';
      row.innerHTML = `
        <div class="avatar" aria-hidden="true">${ICONS.bot}</div>
        <div class="msg-content">
          <div class="sender-row"><span class="sender">Groww Assistant</span><span class="sender-badge">Facts only</span></div>
          <div class="typing-bubble">
            <span class="typing-dots" aria-hidden="true"><span></span><span></span><span></span></span>
            <span>Checking indexed Groww pages...</span>
          </div>
        </div>`;
      transcript.appendChild(row);
      scrollToBottom();
      return row;
    }

    async function askQuestion(text) {
      const q = text.trim();
      if (!q || sendBtn.disabled) return;
      addUser(q);
      input.value = '';
      input.style.height = 'auto';
      sendBtn.disabled = true;
      const pending = addPending();
      try {
        const resp = await fetch('/ask', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question: q })
        });
        const raw = await resp.text();
        let data = {};
        try { data = raw ? JSON.parse(raw) : {}; } catch (parseError) { data = {}; }
        pending.remove();
        if (!resp.ok) {
          let detail = data && data.detail;
          if (Array.isArray(detail)) {
            detail = detail.map(d => d.msg || d.message || d.type || '').filter(Boolean).join('; ');
          }
          if (detail && typeof detail !== 'string') detail = JSON.stringify(detail);
          addAssistant({
            answer: String(detail || raw || 'The request could not be completed.').slice(0, 300),
            citation: { title: 'HDFC Mutual Fund', url: 'https://groww.in/mutual-funds/amc/hdfc-mutual-funds' },
            last_updated_from_sources: new Date().toISOString().slice(0, 10)
          });
          return;
        }
        addAssistant(data);
      } catch (err) {
        pending.remove();
        addAssistant({
          answer: 'The request could not be completed. Please try again.',
          citation: { title: 'HDFC Mutual Fund', url: 'https://groww.in/mutual-funds/amc/hdfc-mutual-funds' },
          last_updated_from_sources: new Date().toISOString().slice(0, 10)
        });
      } finally {
        sendBtn.disabled = false;
        input.focus();
      }
    }

    form.addEventListener('submit', (e) => { e.preventDefault(); askQuestion(input.value); });
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); askQuestion(input.value); }
    });
    input.addEventListener('input', () => {
      input.style.height = 'auto';
      input.style.height = Math.min(input.scrollHeight, 140) + 'px';
    });
    document.querySelectorAll('.example').forEach(btn => {
      btn.addEventListener('click', () => {
        askQuestion(btn.dataset.q || '');
      });
    });
  </script>
</body>
</html>"""
