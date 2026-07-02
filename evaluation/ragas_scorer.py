"""
evaluation/ragas_scorer.py — Per-analysis Ragas evaluation.

Scores three metrics per analysis:
  - faithfulness:       Is the answer supported by the retrieved context?
  - answer_relevancy:  Does the answer address the question?
  - context_precision: Is the retrieved context focused on what's needed?

Scores are persisted to data/evaluations.jsonl for dashboard aggregation.
"""

import os
import json
import asyncio
from datetime import datetime, timezone
from typing import Optional
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

EVAL_FILE = Path("data/evaluations.jsonl")
EVAL_FILE.parent.mkdir(parents=True, exist_ok=True)


def score_analysis(
    analysis_id: str,
    question: str,
    answer: str,
    contexts: list[str],
    provider: str = "google",
) -> dict:
    """
    Run Ragas evaluation synchronously and save the result.

    Args:
        analysis_id: UUID from the analysis run
        question:    The incident symptoms (user input)
        answer:      The generated RCA text
        contexts:    List of retrieved document texts
        provider:    Which LLM provider was used (logged for reference)

    Returns:
        dict with scores + metadata, or error dict on failure
    """
    try:
        from ragas import evaluate
        from ragas.metrics import faithfulness, answer_relevancy, context_precision
        from datasets import Dataset
        from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
        from ragas.llms import LangchainLLMWrapper
        from ragas.embeddings import LangchainEmbeddingsWrapper

        # Use Gemini as the judge (always available via server key)
        google_key = os.getenv("GOOGLE_API_KEY")
        judge_llm = LangchainLLMWrapper(
            ChatGoogleGenerativeAI(
                model="gemini-2.0-flash",
                temperature=0,
                google_api_key=google_key,
            )
        )
        judge_embeddings = LangchainEmbeddingsWrapper(
            GoogleGenerativeAIEmbeddings(
                model="models/gemini-embedding-001",
                google_api_key=google_key,
            )
        )

        # Ragas expects a HuggingFace Dataset with specific columns
        data = {
            "question": [question],
            "answer": [answer],
            "contexts": [contexts if contexts else ["No context retrieved."]],
            "ground_truth": [""],  # not available at inference time
        }
        dataset = Dataset.from_dict(data)

        metrics = [faithfulness, answer_relevancy, context_precision]
        for m in metrics:
            m.llm = judge_llm
            if hasattr(m, "embeddings"):
                m.embeddings = judge_embeddings

        result = evaluate(dataset, metrics=metrics)
        scores_df = result.to_pandas()

        scores = {
            "faithfulness": round(float(scores_df["faithfulness"].iloc[0]), 3),
            "answer_relevancy": round(float(scores_df["answer_relevancy"].iloc[0]), 3),
            "context_precision": round(float(scores_df["context_precision"].iloc[0]), 3),
        }

    except Exception as e:
        scores = {
            "faithfulness": None,
            "answer_relevancy": None,
            "context_precision": None,
            "error": str(e),
        }

    record = {
        "analysis_id": analysis_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "provider": provider,
        **scores,
    }

    # Append to JSONL log
    with open(EVAL_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")

    return record


def get_evaluation_summary(last_n: int = 50) -> dict:
    """
    Aggregate Ragas scores from the last N evaluations.

    Returns:
        dict with avg scores, total evaluations, and last_updated timestamp
    """
    if not EVAL_FILE.exists():
        return {
            "total_evaluations": 0,
            "avg_faithfulness": None,
            "avg_answer_relevancy": None,
            "avg_context_precision": None,
            "last_updated": None,
        }

    records = []
    with open(EVAL_FILE, "r", encoding="utf-8") as f:
        for line in f:
            try:
                records.append(json.loads(line.strip()))
            except Exception:
                continue

    recent = records[-last_n:]
    valid = [r for r in recent if r.get("faithfulness") is not None]

    def avg(key):
        vals = [r[key] for r in valid if r.get(key) is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    return {
        "total_evaluations": len(records),
        "evaluated_last_n": len(valid),
        "avg_faithfulness": avg("faithfulness"),
        "avg_answer_relevancy": avg("answer_relevancy"),
        "avg_context_precision": avg("context_precision"),
        "last_updated": recent[-1]["timestamp"] if recent else None,
    }
