import json
import os
import uuid
from typing import Dict, List, Optional
from datetime import datetime

from dotenv import load_dotenv
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.documents import Document

load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

FEEDBACK_FILE = "data/feedback.json"
DB_PATH = "./chroma_db"

def _load_feedback() -> List[Dict]:
    if not os.path.exists(FEEDBACK_FILE):
        return []
    try:
        with open(FEEDBACK_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def _save_feedback_data(data: List[Dict]):
    os.makedirs(os.path.dirname(FEEDBACK_FILE), exist_ok=True)
    with open(FEEDBACK_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

def save_feedback(data: Dict) -> str:
    feedbacks = _load_feedback()
    feedback_id = str(uuid.uuid4())
    data["id"] = feedback_id
    data["status"] = "pending"
    data["created_at"] = datetime.now().isoformat()
    feedbacks.append(data)
    _save_feedback_data(feedbacks)
    return feedback_id

def get_pending_feedback() -> List[Dict]:
    feedbacks = _load_feedback()
    return [fb for fb in feedbacks if fb.get("status") == "pending"]

def approve_feedback(feedback_id: str) -> Optional[Dict]:
    feedbacks = _load_feedback()
    for fb in feedbacks:
        if fb.get("id") == feedback_id:
            fb["status"] = "approved"
            _save_feedback_data(feedbacks)
            return fb
    return None

def ingest_feedback(data: Dict):
    embeddings = GoogleGenerativeAIEmbeddings(
        model="models/gemini-embedding-001",
        google_api_key=GOOGLE_API_KEY
    )
    vectorstore = Chroma(
        persist_directory=DB_PATH,
        embedding_function=embeddings,
        collection_name="incidents"
    )
    
    symptoms = data.get("original_symptoms", "")
    metadata = {
        "id": data.get("id", ""),
        "root_cause": data.get("corrected_root_cause") or data.get("ai_diagnosis", ""),
        "fix": data.get("corrected_fix") or "No fix provided.",
        "symptoms": symptoms,
        "source": "feedback"
    }
    
    doc = Document(page_content=symptoms, metadata=metadata)
    vectorstore.add_documents([doc])

def get_dataset_stats() -> Dict:
    try:
        embeddings = GoogleGenerativeAIEmbeddings(
            model="models/gemini-embedding-001",
            google_api_key=GOOGLE_API_KEY
        )
        vectorstore = Chroma(
            persist_directory=DB_PATH,
            embedding_function=embeddings,
            collection_name="incidents"
        )
        count = vectorstore._collection.count()
        return {"total_incidents": count}
    except Exception as e:
        return {"total_incidents": 0, "error": str(e)}

def get_feedback_stats() -> Dict:
    feedbacks = _load_feedback()
    pending = sum(1 for fb in feedbacks if fb.get("status") == "pending")
    approved = sum(1 for fb in feedbacks if fb.get("status") == "approved")
    return {"pending": pending, "approved": approved, "total": len(feedbacks)}
