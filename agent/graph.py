"""
agent/graph.py — LangGraph StateGraph for multi-step RCA.

Graph topology:
  START
    └─► retrieve
          └─► grade
                ├─► [irrelevant] retrieve  (one re-retrieval with expanded query)
                └─► [relevant]   analyze
                                   └─► verify
                                         └─► finalize
                                               └─► END
"""

from langgraph.graph import StateGraph, END

from agent.state import AgentState
from agent.nodes import (
    node_retrieve,
    node_grade,
    node_analyze,
    node_verify,
    node_finalize,
)

# ── Build the graph ──────────────────────────────────────────────────────────

def _route_after_grade(state: AgentState) -> str:
    """
    Conditional edge after the grade node.
    - If docs are irrelevant AND we haven't already done a retry → go back to retrieve
    - Otherwise → proceed to analyze
    """
    already_retried = bool(state.get("expanded_query")) and len(
        [n for n in state.get("node_trace", []) if n == "retrieve"]
    ) > 1

    if not state.get("retrieval_relevant", True) and not already_retried:
        return "retrieve"
    return "analyze"


def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    # Add nodes
    graph.add_node("retrieve", node_retrieve)
    graph.add_node("grade", node_grade)
    graph.add_node("analyze", node_analyze)
    graph.add_node("verify", node_verify)
    graph.add_node("finalize", node_finalize)

    # Set entry point
    graph.set_entry_point("retrieve")

    # Linear edges
    graph.add_edge("retrieve", "grade")
    graph.add_edge("analyze", "verify")
    graph.add_edge("verify", "finalize")
    graph.add_edge("finalize", END)

    # Conditional edge: grade → retrieve (retry) OR analyze
    graph.add_conditional_edges(
        "grade",
        _route_after_grade,
        {
            "retrieve": "retrieve",
            "analyze": "analyze",
        },
    )

    return graph.compile()


# ── Singleton compiled graph ─────────────────────────────────────────────────
rca_graph = build_graph()


def run_rca(
    symptoms: str,
    provider: str = "google",
    api_key: str | None = None,
    model: str | None = None,
) -> dict:
    """
    Run the full agentic RCA loop.

    Returns:
        dict with keys: final_answer, analysis_id, node_trace, confidence, is_grounded
    """
    initial_state: AgentState = {
        "symptoms": symptoms,
        "provider": provider,
        "api_key": api_key,
        "model": model,
        "retrieved_docs": [],
        "formatted_context": "",
        "retrieval_relevant": True,
        "expanded_query": None,
        "grade_reasoning": "",
        "raw_analysis": "",
        "is_grounded": True,
        "verification_note": "",
        "final_answer": "",
        "node_trace": [],
        "confidence": "medium",
        "analysis_id": "",
    }

    result = rca_graph.invoke(initial_state)

    return {
        "final_answer": result["final_answer"],
        "analysis_id": result["analysis_id"],
        "node_trace": result["node_trace"],
        "confidence": result["confidence"],
        "is_grounded": result["is_grounded"],
        "retrieved_docs": result["retrieved_docs"],
        "formatted_context": result["formatted_context"],
    }
