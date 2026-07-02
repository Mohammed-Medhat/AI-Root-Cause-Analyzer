"""
agent/nodes.py — Node functions for the LangGraph RCA agent.

Five nodes:
  1. retrieve   — Qdrant similarity search
  2. grade      — LLM judges doc relevance; optionally rewrites query
  3. analyze    — Full structured RCA generation
  4. verify     — LLM self-critique: is the answer grounded in the context?
  5. finalize   — Package result with metadata
"""

import os
import uuid
from typing import Any
from dotenv import load_dotenv

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser

from agent.state import AgentState
from llm_router import get_llm

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = "incidents"

# ── Shared resources (lazy initialization) ──────────────────────────────────

_retriever = None

def _get_retriever():
    """Lazily initialize the Qdrant retriever on first use."""
    global _retriever
    if _retriever is None:
        embeddings = GoogleGenerativeAIEmbeddings(
            model="models/gemini-embedding-001",
            google_api_key=GOOGLE_API_KEY,
        )
        client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
        vectorstore = QdrantVectorStore(
            client=client,
            collection_name=COLLECTION_NAME,
            embedding=embeddings,
        )
        _retriever = vectorstore.as_retriever(search_kwargs={"k": 5})
    return _retriever

_output_parser = StrOutputParser()


def _format_docs(docs: list) -> str:
    parts = []
    for d in docs:
        parts.append(
            f"ID: {d.metadata.get('id')}\n"
            f"Symptoms: {d.page_content}\n"
            f"Root Cause: {d.metadata.get('root_cause')}\n"
            f"Fix: {d.metadata.get('fix')}"
        )
    return "\n\n".join(parts)


# ── Node 1: Retrieve ─────────────────────────────────────────────────────────

def node_retrieve(state: AgentState) -> AgentState:
    """Retrieve similar past incidents from Qdrant."""
    query = state.get("expanded_query") or state["symptoms"]
    docs = _get_retriever().invoke(query)

    state["retrieved_docs"] = docs
    state["formatted_context"] = _format_docs(docs)
    state["node_trace"] = state.get("node_trace", []) + ["retrieve"]
    return state


# ── Node 2: Grade ────────────────────────────────────────────────────────────

_GRADE_PROMPT = PromptTemplate(
    input_variables=["symptoms", "context"],
    template="""You are a grader assessing the relevance of retrieved incident documents.

User's incident symptoms:
{symptoms}

Retrieved documents:
{context}

Task:
1. Are ANY of the retrieved documents relevant to the user's symptoms? Answer YES or NO.
2. If NO, rewrite the search query to be more specific and effective.
3. Estimate confidence: high / medium / low

Respond in this EXACT format (no extra text):
RELEVANT: <YES|NO>
CONFIDENCE: <high|medium|low>
REWRITE: <rewritten query if NO, else "none">
REASONING: <1-2 sentences>
"""
)


def node_grade(state: AgentState) -> AgentState:
    """Grade retrieved docs. If irrelevant, rewrite query for a second retrieval pass."""
    llm = get_llm(state.get("provider"), state.get("api_key"), state.get("model"))
    chain = _GRADE_PROMPT | llm | _output_parser

    result = chain.invoke({
        "symptoms": state["symptoms"],
        "context": state["formatted_context"],
    })

    lines = {line.split(":")[0].strip(): ":".join(line.split(":")[1:]).strip()
             for line in result.strip().splitlines() if ":" in line}

    relevant = lines.get("RELEVANT", "YES").upper() == "YES"
    rewrite = lines.get("REWRITE", "none").strip()
    reasoning = lines.get("REASONING", "")
    confidence = lines.get("CONFIDENCE", "medium")

    state["retrieval_relevant"] = relevant
    state["grade_reasoning"] = reasoning
    state["confidence"] = confidence
    state["node_trace"] = state.get("node_trace", []) + ["grade"]

    if not relevant and rewrite and rewrite.lower() != "none":
        state["expanded_query"] = rewrite

    return state


# ── Node 3: Analyze ──────────────────────────────────────────────────────────

_ANALYZE_PROMPT = PromptTemplate(
    input_variables=["context", "question"],
    template="""You are an expert DevOps/SRE root cause analyst with 10+ years of experience.
Given the incident symptoms and similar past incidents from the knowledge base, provide a rigorous structured analysis.

Past incidents for context:
{context}

Current incident symptoms:
{question}

Provide your analysis in this EXACT structure:

## 1. Root Cause
What is most likely wrong and the causal chain leading to it.

## 2. Confidence
**Level**: high / medium / low
**Reasoning**: Why you chose this confidence level.

## 3. Recommended Fix
Specific, numbered, actionable remediation steps.

## 4. Prevention
Concrete steps to prevent recurrence (monitoring, alerting, architectural changes).

## 5. Similar Incidents
Reference matched past incidents by ID and explain the similarity.
"""
)


def node_analyze(state: AgentState) -> AgentState:
    """Generate the full structured RCA using the LLM + retrieved context."""
    llm = get_llm(state.get("provider"), state.get("api_key"), state.get("model"))
    chain = _ANALYZE_PROMPT | llm | _output_parser

    result = chain.invoke({
        "context": state["formatted_context"],
        "question": state["symptoms"],
    })

    state["raw_analysis"] = result
    state["node_trace"] = state.get("node_trace", []) + ["analyze"]
    return state


# ── Node 4: Verify ───────────────────────────────────────────────────────────

_VERIFY_PROMPT = PromptTemplate(
    input_variables=["context", "analysis"],
    template="""You are a quality checker for AI-generated incident analysis.

Retrieved context used:
{context}

Generated analysis:
{analysis}

Tasks:
1. Is the analysis GROUNDED in the provided context (no hallucinated facts)?
2. Does the analysis make logical sense?

Respond in this EXACT format:
GROUNDED: <YES|NO>
NOTE: <one sentence on any issues found, or "Analysis is well-grounded." if good>
"""
)


def node_verify(state: AgentState) -> AgentState:
    """Self-critique: check if the analysis is grounded in the retrieved context."""
    llm = get_llm(state.get("provider"), state.get("api_key"), state.get("model"))
    chain = _VERIFY_PROMPT | llm | _output_parser

    result = chain.invoke({
        "context": state["formatted_context"],
        "analysis": state["raw_analysis"],
    })

    lines = {line.split(":")[0].strip(): ":".join(line.split(":")[1:]).strip()
             for line in result.strip().splitlines() if ":" in line}

    grounded = lines.get("GROUNDED", "YES").upper() == "YES"
    note = lines.get("NOTE", "")

    state["is_grounded"] = grounded
    state["verification_note"] = note
    state["node_trace"] = state.get("node_trace", []) + ["verify"]
    return state


# ── Node 5: Finalize ─────────────────────────────────────────────────────────

def node_finalize(state: AgentState) -> AgentState:
    """Package the final answer with metadata footer."""
    analysis = state["raw_analysis"]
    note = state.get("verification_note", "")
    grounded = state.get("is_grounded", True)
    confidence = state.get("confidence", "medium")
    trace = state.get("node_trace", [])

    # Append metadata footer to the markdown output
    grounding_tag = "✅ Grounded" if grounded else "⚠️ Partially Grounded"
    footer = (
        f"\n\n---\n"
        f"**Agent Trace**: {' → '.join(trace + ['finalize'])} &nbsp;|&nbsp; "
        f"**Confidence**: {confidence.capitalize()} &nbsp;|&nbsp; "
        f"**Grounding**: {grounding_tag}"
    )

    if note and not grounded:
        footer += f"\n> ⚠️ Verifier note: {note}"

    state["final_answer"] = analysis + footer
    state["node_trace"] = trace + ["finalize"]
    state["analysis_id"] = state.get("analysis_id") or str(uuid.uuid4())
    return state
