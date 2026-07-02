# NeuroRCA — AI Root Cause Analyzer

> **An agentic SaaS platform that diagnoses infrastructure incidents using multi-step LangGraph reasoning, Qdrant vector search, and multi-provider LLMs — with built-in Ragas evaluation and Stripe billing.**

[![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green?logo=fastapi)](https://fastapi.tiangolo.com)
[![LangGraph](https://img.shields.io/badge/LangGraph-agentic-orange)](https://langchain-ai.github.io/langgraph/)
[![Qdrant](https://img.shields.io/badge/Qdrant-Cloud-red)](https://qdrant.tech)
[![Ragas](https://img.shields.io/badge/Ragas-evaluation-purple)](https://ragas.io)
[![Stripe](https://img.shields.io/badge/Stripe-billing-blueviolet?logo=stripe)](https://stripe.com)
[![Railway](https://img.shields.io/badge/Deploy-Railway-black?logo=railway)](https://railway.app)

---

## What It Does

Paste an incident description → NeuroRCA retrieves semantically similar past incidents from Qdrant Cloud, runs them through a 5-node LangGraph agent that grades relevance, rewrites the query if needed, generates a structured root cause report, verifies it for hallucinations, and returns a confidence-scored analysis — all in under 10 seconds.

Every analysis is scored by **Ragas** (faithfulness, answer relevancy, context precision) in the background so you can track RAG quality over time on the Evaluation dashboard.

---

## Architecture

```
User Input (symptoms)
        │
        ▼
┌───────────────────────────────────────────────────────┐
│                  LangGraph Agent                      │
│                                                       │
│  [retrieve] ──► [grade] ──► [analyze] ──► [verify]   │
│                   │                                   │
│           (irrelevant?)                               │
│                   │                                   │
│            [re-retrieve]  ──► [analyze] ──► [verify]  │
│                                     │                 │
│                              [finalize]               │
└─────────────────────────────────────┼─────────────────┘
                                      │
                              Structured RCA Report
                                      │
                   ┌──────────────────┴──────────────────┐
                   │         Background Task              │
                   │     Ragas Evaluation Scoring         │
                   │  (faithfulness / relevancy /         │
                   │   context precision → JSONL)         │
                   └─────────────────────────────────────┘
```

**Stack:**

| Layer | Technology |
|---|---|
| Agent framework | LangGraph (StateGraph, conditional edges) |
| Vector DB | Qdrant Cloud (free hosted tier) |
| Embeddings | Google Gemini Embeddings |
| LLM | Multi-provider router — Gemini / GPT-4o / Claude 3.5 (BYOK) |
| Evaluation | Ragas (faithfulness, answer relevancy, context precision) |
| Backend | FastAPI + aiosqlite |
| Billing | Stripe Checkout + Webhook + SQLite rate limiting |
| Deployment | Railway (Nixpacks) / Render |
| Frontend | Vanilla HTML/CSS/JS dark-mode dashboard |

---

## Features

- 🧠 **LangGraph agentic loop** — 5-node graph with conditional re-retrieval on low-relevance results
- 🗄️ **Qdrant Cloud vector DB** — hosted, scalable, no local storage needed
- 🔑 **Bring Your Own Key (BYOK)** — use OpenAI, Anthropic, or Google — set via settings panel, stored in `localStorage`
- 📊 **Ragas evaluation dashboard** — per-analysis RAG quality scores, aggregated over time
- 💳 **Stripe free/pro billing** — 10 analyses/day free, unlimited on Pro ($9/mo)
- 🚀 **One-command deploy** — `railway up` or Render via `render.yaml`
- 🌙 **Dark-mode UI** — agent step progress, confidence chips, result citations

---

## Project Structure

```
AI-Root-Cause-Analyzer/
├── agent/
│   ├── state.py            # AgentState TypedDict
│   ├── nodes.py            # 5 node functions (retrieve/grade/analyze/verify/finalize)
│   └── graph.py            # LangGraph StateGraph wiring
├── billing/
│   ├── stripe_client.py    # Checkout session + webhook handler
│   └── middleware.py       # SQLite rate limiting (async, no Redis needed)
├── evaluation/
│   └── ragas_scorer.py     # Ragas scoring + JSONL persistence
├── static/
│   ├── index.html          # 5-tab dark UI (Analyzer/Evaluation/Stats/Pricing/Settings)
│   ├── app.js              # BYOK panel, agent steps, Ragas tab, Stripe flow
│   └── style.css
├── llm_router.py           # Multi-provider LLM factory (BYOK)
├── server.py               # FastAPI — analyze, feedback, billing, evaluation endpoints
├── rag_chain.py            # Qdrant RAG chain (used by feedback module)
├── ingest.py               # Batch ingestion → Qdrant Cloud
├── feedback.py             # Human-in-the-loop thumbs up/down
├── Procfile                # Railway / Render process file
├── railway.json            # Railway deployment config
├── render.yaml             # Render deployment config
├── .env.example            # All env vars documented
└── requirements.txt
```

---

## Local Setup

### 1. Clone & install

```bash
git clone https://github.com/YOUR_USERNAME/neurorca.git
cd neurorca
python -m venv venv
venv\Scripts\activate      # Windows
# source venv/bin/activate  # Mac/Linux
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Fill in your values (see below)
```

**Required env vars:**

```env
# Minimum to run locally (free accounts only needed)
GOOGLE_API_KEY=...       # console.cloud.google.com → Gemini API
QDRANT_URL=...           # cloud.qdrant.io → free cluster URL
QDRANT_API_KEY=...       # cloud.qdrant.io → API key

# For Stripe billing (optional for local testing)
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_PRICE_ID_PRO=price_...
```

### 3. Ingest incident data

```bash
python ingest.py
```

### 4. Start the server

```bash
uvicorn server:app --reload
# → http://localhost:8000
```

---

## Getting Free Credentials

| Service | How | Time |
|---|---|---|
| **Google Gemini API** | [aistudio.google.com](https://aistudio.google.com) → Get API key | 1 min |
| **Qdrant Cloud** | [cloud.qdrant.io](https://cloud.qdrant.io) → Create cluster → Free tier (1GB, forever free) | 2 min |
| **Stripe** | [stripe.com](https://stripe.com) → Test mode keys (no credit card needed to test) | 3 min |

---

## Deploy to Railway

```bash
# Install Railway CLI
npm install -g @railway/cli

# Login
railway login

# Create project and deploy
railway init
railway up
```

Then in the Railway dashboard → **Variables** → add all env vars from `.env.example`.

Railway auto-assigns a URL like `neurorca-production.up.railway.app`.  
You can set a custom domain under **Settings → Domains**.

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/analyze` | Run LangGraph RCA — body: `{symptoms, provider, api_key, user_email}` |
| `POST` | `/api/feedback` | Submit thumbs up/down on an analysis |
| `GET` | `/api/feedback/pending` | List analyses awaiting feedback |
| `GET` | `/api/evaluations/summary` | Ragas score averages over last N analyses |
| `GET` | `/api/billing/status` | Plan + daily usage for a user |
| `POST` | `/api/billing/checkout` | Create Stripe checkout session |
| `POST` | `/api/billing/webhook` | Stripe webhook receiver |

---

## Environment Variables Reference

See [`.env.example`](.env.example) for the full list with comments.

---

## License

MIT