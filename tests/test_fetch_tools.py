"""fetch_tools with the live-college client, with the model, caches and document search stubbed out."""

import sys
import types


def _stub(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module


_stub("app.llm", llm=None)
_stub("cache.faq.faq_cache", get_faq_answer=lambda q: {"cache_hit": False})
_stub("cache.dynamic.dynamic_cache",
      get_dynamic_answer=lambda **k: {"cache_hit": False, "answer": None},
      store_dynamic_data=lambda **k: None)
_stub("rag.generate_answers", generate_answer=lambda q, f: "ANSWER")
_stub("rag.hybrid_retriever", retrieve_and_rerank=lambda q: [])
_stub("rag.reranker", check_relevance=lambda r: False)

import app.college_api as api  # noqa: E402
import app.nodes as nodes  # noqa: E402
from app.state import CounsellorState  # noqa: E402

DIRECTORY = [
    {"slug": "aiims-new-delhi", "name": "All India Institute of Medical Sciences, New Delhi", "shortName": "AIIMS New Delhi", "city": "New Delhi", "kind": "INDIA"},
    {"slug": "aiims-jodhpur", "name": "All India Institute of Medical Sciences, Jodhpur", "shortName": "AIIMS Jodhpur", "city": "Jodhpur", "kind": "INDIA"},
]


def setup_function():
    api._directory["items"] = DIRECTORY
    api._directory["loaded_at"] = 9e12


def test_found_college_gives_facts(monkeypatch):
    monkeypatch.setattr(nodes, "fetch_college_data", lambda college_id, data_category: {
        "college_id": college_id, "college_name": "AIIMS", "data_category": data_category,
        "data": {"fee": {"whole_course_fee": "INR 5,856"}}, "source": api.SOURCE_NAME, "page_url": "https://x/colleges/aiims-new-delhi",
    })
    state = nodes.fetch_tools(CounsellorState(question="What is the fee at AIIMS Delhi?"))
    assert state.college_id == "aiims-new-delhi"
    assert state.data_category == "FEES"
    assert "INR 5,856" in state.facts and "https://x/colleges/aiims-new-delhi" in state.facts
    state = nodes.check_evidence(state)
    assert state.evidence_found


def test_ambiguous_college_asks_back():
    state = nodes.fetch_tools(CounsellorState(question="AIIMS cutoff?"))
    assert state.needs_clarification
    state = nodes.write_answer(nodes.check_evidence(state))
    assert "Which one do you mean" in state.answer


def test_unknown_college_hands_off():
    state = nodes.check_evidence(nodes.fetch_tools(CounsellorState(question="fees at Hogwarts")))
    assert state.handoff_required
    state = nodes.counsellor_handoff(state)
    assert "could not find that college" in state.answer


def test_api_down_hands_off(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(nodes, "fetch_college_data", boom)
    state = nodes.check_evidence(nodes.fetch_tools(CounsellorState(question="AIIMS Jodhpur seats")))
    assert state.handoff_required and not state.evidence_found


def test_foreign_college_never_nmc_approved():
    out = nodes.fix_foreign_wording("Kazan State Medical University is not NMC-approved. It is listed in WDOMS.")
    assert "approved" not in out.lower().replace("nmc does not approve", "")
    assert out.startswith("NMC does not approve")
    assert nodes.fix_foreign_wording("It is listed in WDOMS.") == "It is listed in WDOMS."


def test_follow_up_is_rewritten(monkeypatch):
    class LLM:
        def invoke(self, prompt):
            assert "Student: KGMU seats" in prompt and "Latest message: and its fees?" in prompt
            return types.SimpleNamespace(content="What are the fees at KGMU?\n")
    monkeypatch.setattr(nodes, "llm", LLM())
    state = nodes.clean_question(CounsellorState(
        question=" and its fees? ",
        history=[{"role": "user", "text": "KGMU seats"}, {"role": "bot", "text": "250 seats"}],
    ))
    assert state.question == "What are the fees at KGMU?"
    assert state.original_question == "and its fees?"


def test_no_history_no_rewrite(monkeypatch):
    monkeypatch.setattr(nodes, "llm", None)
    assert nodes.clean_question(CounsellorState(question="KGMU fees")).question == "KGMU fees"


def test_write_answer_fixes_foreign_wording(monkeypatch):
    import json
    monkeypatch.setattr(nodes, "generate_answer", lambda q, f: "Kazan is NMC approved. It is listed in WDOMS.")
    facts = "Retrieved data:\n" + json.dumps(api.readable({"type": "Foreign college"}))
    state = nodes.write_answer(CounsellorState(question="q", facts=facts))
    assert state.answer.startswith("NMC does not approve")
    assert "NMC approved" not in state.answer
