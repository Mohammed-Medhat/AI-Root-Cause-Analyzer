"""
server.py — NeuroRCA FastAPI backend (v2 — SaaS Production)

Endpoints:
  POST   /api/analyze              — Run LangGraph agentic RCA
  POST   /api/feedback             — Submit user feedback
  GET    /api/feedback/pending     — Pending review queue
  POST   /api/feedback/{id}/approve — Approve & ingest feedback
  GET    /api/stats                — Operational stats (DB, feedback counts)
  GET    /api/evaluations/summary  — Ragas score averages (Evaluation tab)
  GET    /api/billing/status       — User plan + usage
  POST   /api/billing/checkout     — Stripe checkout session
  POST   /api/billing/webhook      — Stripe webhook handler
  GET    /api/providers            — Available LLM providers + models
  GET    /                         — Serve frontend SPA
"""

import os
import asyncio
from uuid import uuid4
from typing import Optional

from fastapi import FastAPI, Request, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, EmailStr
from dotenv import load_dotenv

import feedback as feedback_module
from agent.graph import run_rca
from evaluation.ragas_scorer import score_analysis, get_evaluation_summary
from billing import stripe_client, middleware as billing_middleware
from llm_router import PROVIDER_DEFAULT_MODELS

load_dotenv()

app = FastAPI(
    title="NeuroRCA API",
    description="AI-powered Root Cause Analyzer — LangGraph + Qdrant + Ragas",
    version="2.0.0",
)

app.mount("/static", StaticFiles(directory="./static"), name="static")


# ── Request / Response Models ────────────────────────────────────────────────

class AnalyzeRequest(BaseModel):
    symptoms: str
    user_email: Optional[str] = "anonymous@demo.app"
    # BYOK fields
    provider: Optional[str] = "google"        # google | openai | anthropic
    api_key: Optional[str] = None             # User-supplied key (BYOK)
    model: Optional[str] = None               # Model name override


class AnalyzeResponse(BaseModel):
    analysis_id: str
    diagnosis: str
    node_trace: list[str]
    confidence: str
    is_grounded: bool
    ragas_scores: Optional[dict] = None       # Populated async after response
    plan: str
    usage_today: int
    remaining: int


class FeedbackRequest(BaseModel):
    analysis_id: str
    original_symptoms: str
    ai_diagnosis: str
    rating: str                               # "positive" | "negative"
    corrected_root_cause: Optional[str] = None
    corrected_fix: Optional[str] = None
    user_notes: Optional[str] = None


class CheckoutRequest(BaseModel):
    user_email: str


# ── Routes ───────────────────────────────────────────────────────────────────

@app.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze_incident(request: AnalyzeRequest):
    """Run the LangGraph agentic RCA pipeline."""
    email = request.user_email or "anonymous@demo.app"

    # Check rate limit / plan (gracefully degrade if billing DB unavailable)
    try:
        usage = await billing_middleware.check_and_increment(email)
        if not usage["allowed"]:
            raise HTTPException(
                status_code=429,
                detail={
                    "error": "daily_limit_exceeded",
                    "message": f"Free tier limit of {usage['limit']} analyses/day reached. Upgrade to Pro for unlimited access.",
                    "plan": "free",
                    "limit": usage["limit"],
                }
            )
    except HTTPException:
        raise
    except Exception:
        # Billing unavailable — allow request with free-tier defaults
        usage = {"plan": "free", "usage_today": 0, "limit": 10, "remaining": 10}

    # Run LangGraph agent
    result = run_rca(
        symptoms=request.symptoms,
        provider=request.provider or "google",
        api_key=request.api_key,
        model=request.model,
    )

    analysis_id = result["analysis_id"]

    # Run Ragas scoring asynchronously (non-blocking)
    context_texts = [
        doc.page_content
        for doc in result.get("retrieved_docs", [])
        if hasattr(doc, "page_content")
    ]

    asyncio.create_task(
        asyncio.to_thread(
            score_analysis,
            analysis_id,
            request.symptoms,
            result["final_answer"],
            context_texts,
            request.provider or "google",
        )
    )

    return AnalyzeResponse(
        analysis_id=analysis_id,
        diagnosis=result["final_answer"],
        node_trace=result["node_trace"],
        confidence=result["confidence"],
        is_grounded=result["is_grounded"],
        ragas_scores=None,  # Populated async — frontend polls /api/evaluations/summary
        plan=usage["plan"],
        usage_today=usage["usage_today"],
        remaining=usage["remaining"],
    )


@app.post("/api/feedback")
def submit_feedback(req: FeedbackRequest):
    feedback_id = feedback_module.save_feedback(req.dict())
    if req.rating == "positive":
        feedback_module.ingest_feedback(req.dict())
    return {"status": "saved", "feedback_id": feedback_id}


@app.get("/api/feedback/pending")
def get_pending_feedback():
    return feedback_module.get_pending_feedback()


@app.post("/api/feedback/{feedback_id}/approve")
def approve_feedback(feedback_id: str):
    fb = feedback_module.approve_feedback(feedback_id)
    if fb:
        feedback_module.ingest_feedback(fb)
        return {"status": "approved"}
    return JSONResponse(status_code=404, content={"error": "not found"})


@app.get("/api/stats")
def get_stats():
    return {
        "dataset": feedback_module.get_dataset_stats(),
        "feedback": feedback_module.get_feedback_stats(),
    }


@app.get("/api/evaluations/summary")
def get_evaluation_summary_endpoint():
    """Return aggregated Ragas scores for the Evaluation dashboard tab."""
    return get_evaluation_summary(last_n=50)


@app.get("/api/billing/status")
async def get_billing_status(user_email: str = "anonymous@demo.app"):
    try:
        return await billing_middleware.get_plan_and_usage(user_email)
    except Exception:
        return {"plan": "free", "usage_today": 0, "limit": 10, "remaining": 10}


@app.post("/api/billing/checkout")
async def create_checkout(req: CheckoutRequest):
    """Create a Stripe Checkout session and return the redirect URL."""
    stripe_key = os.getenv("STRIPE_SECRET_KEY", "")
    if not stripe_key or stripe_key.startswith("sk_test_YOUR"):
        raise HTTPException(
            status_code=503,
            detail="Stripe is not configured on this server. Please contact the administrator."
        )
    try:
        url = stripe_client.create_checkout_session(req.user_email)
        return {"checkout_url": url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/billing/webhook")
async def stripe_webhook(request: Request):
    """Handle Stripe webhook events (subscription lifecycle)."""
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")

    try:
        event = stripe_client.handle_webhook(payload, sig_header)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if event.get("action") == "activate":
        billing_middleware.activate_pro(event["user_email"])
    elif event.get("action") == "deactivate":
        billing_middleware.deactivate_pro(event["user_email"])

    return {"status": "ok"}


@app.get("/api/providers")
def get_providers():
    """Return available LLM providers and their models for the BYOK UI."""
    return PROVIDER_DEFAULT_MODELS


# ── Serve frontend SPA ───────────────────────────────────────────────────────

@app.get("/")
def serve_index():
    return FileResponse("static/index.html")