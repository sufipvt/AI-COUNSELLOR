# connects the boxes into a flowchart

from langgraph.graph import StateGraph, START, END


from app.state import CounsellorState
from app.nodes import (
    clean_question,
    route,
    faq_cache,
    fetch_tools,
    fetch_docs,
    check_evidence,
    write_answer,
    counsellor_handoff,
    off_topic,
    choose_route
)


graph = StateGraph(CounsellorState)

graph.add_node("clean_question", clean_question)
graph.add_node("route", route)
graph.add_node("fetch_tools", fetch_tools)
graph.add_node("fetch_docs", fetch_docs)
graph.add_node("write_answer", write_answer)
graph.add_node("check_evidence", check_evidence)
graph.add_node("counsellor_handoff", counsellor_handoff)
graph.add_node("off_topic", off_topic)
graph.add_node("faq_cache", faq_cache)

graph.add_edge(START, "clean_question")
graph.add_edge("clean_question", "route")

graph.add_conditional_edges(
    "route",
    choose_route,
    {
        "general": "faq_cache",
        "data": "fetch_tools",
        "rules": "fetch_docs",
        "handoff": "counsellor_handoff",
        "off_topic": "off_topic"
    }
)
graph.add_conditional_edges(
    "faq_cache",
    lambda state: (
        "write_answer" if state.cache_hit
        else "fetch_docs"
    ),
    {
        "write_answer": "write_answer",
        "fetch_docs": "fetch_docs"
    }
)
graph.add_edge("fetch_tools", "check_evidence")
graph.add_edge("fetch_docs", "check_evidence")

graph.add_conditional_edges(
    "check_evidence",
    lambda state: (
        "write_answer" if state.evidence_found
        else "counsellor_handoff"
    ),
    {
        "write_answer": "write_answer",
        "counsellor_handoff": "counsellor_handoff"
    }
)

graph.add_edge("write_answer", END)
graph.add_edge("counsellor_handoff", END)
graph.add_edge("off_topic", END)

counsellor = graph.compile()