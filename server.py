# TODO: Phase 3 — FastAPI Backend
# REST API with /api/analyze, /api/feedback, /api/stats endpoints
# =========================
# 1. Imports
# =========================
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional
from uuid import uuid4

import rag_chain
import feedback


app=FastAPI()

app.mount("/static", StaticFiles(directory="./static"), name="static")

# 4. Request / Response models
class AnalyzeRequest(BaseModel):
    symptoms: str


class AnalyzeResponse(BaseModel):
    analysis_id: str
    diagnosis: str


class FeedbackRequest(BaseModel):
    analysis_id: str
    original_symptoms: str
    ai_diagnosis: str
    rating: str  # "positive" | "negative"

    corrected_root_cause: Optional[str] = None
    corrected_fix: Optional[str] = None
    user_notes: Optional[str] = None
# 5. Routes

@app.post("/api/analyze", response_model=AnalyzeResponse)
def analyze_incident(request: AnalyzeRequest):
    analysis_id = str(uuid4())

    diagnosis = rag_chain.analyze(request.symptoms)

    return {
        "analysis_id": analysis_id,
        "diagnosis": diagnosis
    }


@app.post("/api/feedback")
def submit_feedback(req: FeedbackRequest):
    feedback_id = feedback.save_feedback(req.dict())

    # Auto-ingest logic (simple version)
    if req.rating == "positive":
        feedback.ingest_feedback(req.dict())

    return {"status": "saved", "feedback_id": feedback_id}
    
# 🔥 GET PENDING FEEDBACK
@app.get("/api/feedback/pending")
def get_pending_feedback():
    return feedback.get_pending_feedback()


# 🔥 APPROVE FEEDBACK
@app.post("/api/feedback/{feedback_id}/approve")
def approve_feedback(feedback_id: str):
    fb = feedback.approve_feedback(feedback_id)

    if fb:
        feedback.ingest_feedback(fb)
        return {"status": "approved"}

    return {"error": "not found"}


# 🔥 STATS
@app.get("/api/stats")
def get_stats():
    return {
        "dataset": feedback.get_dataset_stats(),
        "feedback": feedback.get_feedback_stats()
    }


# =========================
# 6. Serve frontend
# =========================
@app.get("/")
def serve_index():
    return FileResponse("static/index.html")