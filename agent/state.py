"""
agent/state.py — Shared state TypedDict for the LangGraph RCA agent.
"""

from typing import TypedDict, List, Optional, Any


class AgentState(TypedDict):
    """Shared state that flows through every node in the LangGraph."""

    # Input
    symptoms: str

    # LLM config (BYOK)
    provider: str
    api_key: Optional[str]
    model: Optional[str]

    # Retrieval
    retrieved_docs: List[Any]          # List[Document]
    formatted_context: str

    # Grading
    retrieval_relevant: bool
    expanded_query: Optional[str]
    grade_reasoning: str

    # Analysis
    raw_analysis: str

    # Verification
    is_grounded: bool
    verification_note: str

    # Final output
    final_answer: str
    node_trace: List[str]              # Which nodes ran, in order
    confidence: str                    # high / medium / low
    analysis_id: str
