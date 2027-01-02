# the boxes of the graph. each one does one small job.

import re
from cache.faq.faq_cache import get_faq_answer
from app.llm import llm
from app.state import CounsellorState
from app.prompts import ROUTE_PROMPT, ANSWER_PROMPT, CONDENSE_PROMPT
from rag.generate_answers import generate_answer
from rag.hybrid_retriever import retrieve_and_rerank
from rag.reranker import check_relevance
import json

from cache.dynamic.dynamic_cache import (
    get_dynamic_answer,
    store_dynamic_data
)

from app.college_api import fetch_college_data, resolve_college as find_college

def clean_question(state: CounsellorState):
    """Tidy the question and, in a running chat, make a follow-up stand on its own
    ("and its fees?" after a question about KGMU -> "What are the fees at KGMU?")."""
    state.question = state.question.strip()
    state.original_question = state.question

    turns = [t for t in (state.history or []) if isinstance(t, dict) and t.get("text")][-6:]
    if not turns:
        return state

    history = "\n".join(
        f"{'Student' if t.get('role') == 'user' else 'Counsellor'}: {str(t['text'])[:400]}"
        for t in turns
    )
    try:
        response = llm.invoke(CONDENSE_PROMPT.format(history=history, question=state.question))
        rewritten = response.content.strip().splitlines()[0].strip().strip('"')
        if 3 <= len(rewritten) <= 500:
            state.question = rewritten
    except Exception as error:
        print(f"Could not rewrite the follow-up question: {error}")

    return state


def route(state: CounsellorState):
    prompt = ROUTE_PROMPT.format(
        question=state.question
    )

    response = llm.invoke(prompt)

    label = response.content.strip().lower()

    allowed_routes = [
        "general",
        "data",
        "rules",
        "handoff",
        "off_topic"
    ]

    if label not in allowed_routes:
        label = "handoff"

    state.route = label

    return state

def choose_route(state: CounsellorState):
    return state.route

def resolve_college(question):
    """
    Find the college named in the question, in the live college directory.

    Returns (slug, candidates): a slug when one college matches, otherwise
    the list of equally good matches (empty when nothing matched).
    """
    college, candidates = find_college(question)

    if college:
        return college["slug"], []

    return None, candidates


def identify_data_category(question):
    """Identify the type of college information requested."""

    question_lower = question.lower()

    category_keywords = {
        "FEES": [
            "fee", "fees", "tuition", "cost",
            "expense", "annual fee"
        ],

        "SEATS": [
            "seat", "seats", "intake", "capacity"
        ],

        "RANKING": [
            "closing rank", "cutoff", "cut off", "cut-off",
            "ranking", "rank", "neet score", "marks needed"
        ],

        "RECOGNITION": [
            "recognition", "recognized",
            "recognised", "approval", "nmc status"
        ]
    }

    for category, keywords in category_keywords.items():

        if any(keyword in question_lower for keyword in keywords):
            return category

    return "GENERAL"

def has_usable_data(data):
    """Check whether college data contains at least one usable value."""

    unavailable = {
        "",
        "not available",
        "unavailable",
        "not verified",
        "not recorded",
        "unknown",
        "n/a",
        "na",
        "null",
        "none"
    }

    if isinstance(data, dict):
        return any(has_usable_data(value) for value in data.values())

    if isinstance(data, list):
        return any(has_usable_data(value) for value in data)

    if data is None:
        return False

    if isinstance(data, str):
        return data.strip().lower() not in unavailable

    return True

def fetch_tools(state: CounsellorState):
    """
    Retrieve college-specific information.

    Flow:
    1. Resolve college.
    2. Identify data category.
    3. Search dynamic cache.
    4. Validate cached data.
    5. On cache miss or invalid cache, call college API.
    6. Validate API response.
    7. Store valid data in Redis.
    """

    # 1. Resolve college from the live directory
    try:
        college_id, candidates = resolve_college(state.question)

    except Exception as error:
        print(f"College directory error: {error}")
        state.facts = ""
        state.evidence_found = False
        state.handoff_reason = (
            "The college information service is temporarily unavailable."
        )
        return state

    if candidates:
        # Several colleges fit equally well: ask which one.
        names = "\n".join(
            f"- {c['name']} ({c['city']})" for c in candidates[:6]
        )
        more = len(candidates) - 6
        if more > 0:
            names += f"\n- and {more} more"
        state.needs_clarification = True
        state.facts = names
        state.answer = (
            f"I found {len(candidates)} colleges that match. "
            "Which one do you mean? Please ask again with the full name or the city.\n"
            + names
        )
        return state

    if not college_id:
        state.facts = ""
        state.evidence_found = False
        state.handoff_reason = (
            "I could not find that college in our college list. "
            "Please check the name, or ask a counsellor."
        )
        return state

    state.college_id = college_id

    # 2. Identify requested category
    data_category = identify_data_category(state.question)
    state.data_category = data_category

    # 3. Search Redis dynamic cache
    try:
        cache_result = get_dynamic_answer(
            question=state.question,
            college_id=college_id,
            data_category=data_category
        )
    except Exception as error:
        print(f"Dynamic cache unavailable: {error}")
        cache_result = {"cache_hit": False, "answer": None}

    state.cache_type = "DYNAMIC"
    state.cache_hit = cache_result["cache_hit"]

    # 4. Validate cache hit
    if cache_result["cache_hit"]:

        answer_data = cache_result["answer"]

        try:
            if isinstance(answer_data, bytes):
                answer_data = answer_data.decode("utf-8")

            cached_data = json.loads(answer_data)

        except (json.JSONDecodeError, TypeError, UnicodeDecodeError):
            cached_data = None

        if has_usable_data(cached_data):

            source = cache_result["source"]
            state.source = source

            state.facts = (
                f"College ID: {college_id}\n"
                f"Category: {data_category}\n"
                f"Source: {source}\n"
                f"Information retrieved from dynamic cache:\n"
                f"{answer_data}"
            )

            return state

        # Invalid cache: continue to the API.
        state.cache_hit = False

    # 5. Cache miss or invalid cache: call college API
    try:
        api_result = fetch_college_data(
            college_id=college_id,
            data_category=data_category
        )

    except Exception as error:
        print(f"College API error: {error}")

        state.facts = ""
        state.evidence_found = False
        state.handoff_required = True
        state.handoff_reason = (
            "The college information service is temporarily unavailable. "
            "Please contact a counsellor for assistance."
        )
        return state

    if not api_result:
        state.facts = ""
        state.evidence_found = False
        state.handoff_required = True
        state.handoff_reason = (
            "The requested college information was unavailable."
        )
        return state

    # 6. Validate API response structure
    required_fields = [
        "college_id",
        "college_name",
        "data_category",
        "data",
        "source"
    ]

    if not all(field in api_result for field in required_fields):
        state.facts = ""
        state.evidence_found = False
        state.handoff_reason = (
            "College API returned incomplete information."
        )
        return state

    # 7. Validate API response values
    if (
        api_result["college_id"] != college_id
        or api_result["data_category"] != data_category
        or not isinstance(api_result["data"], dict)
        or not has_usable_data(api_result["data"])
    ):
        state.facts = ""
        state.evidence_found = False
        state.handoff_reason = (
            "The requested information is unavailable or unverified."
        )
        return state

    # 8. Prepare information for Redis
    answer_data = json.dumps(
        api_result["data"],
        ensure_ascii=False
    )

    source = api_result["source"]

    # 9. Store validated response in dynamic cache
    try:
        store_dynamic_data(
            question=state.question,
            answer=answer_data,
            college_id=college_id,
            data_category=data_category,
            source=source
        )
    except Exception as error:
        print(f"Could not cache college data: {error}")

    state.source = source

    # 10. Pass evidence to answer generator
    state.facts = (
        f"College: {api_result['college_name']}\n"
        f"College page: {api_result.get('page_url', '')}\n"
        f"College ID: {college_id}\n"
        f"Category: {data_category}\n"
        f"Source: {source}\n"
        f"Retrieved data:\n"
        f"{answer_data}"
    )

    return state


def fetch_docs(state: CounsellorState):
    """Retrieve, rerank and validate document evidence."""

    # 1. Retrieve documents using hybrid search and reranking
    try:
        results = retrieve_and_rerank(state.question)
    except Exception as error:
        print(f"Document search unavailable: {error}")
        state.facts = ""
        return state

    # 2. Reject irrelevant retrieval results
    if not check_relevance(results):
        state.facts = ""
        return state

    # 3. Extract documents from (document, score) pairs
    retrieved_docs = [
        doc for doc, score in results
    ]

    # 4. Prepare evidence with source metadata
    facts = []

    for doc in retrieved_docs:
        source = doc.metadata.get("source", "Unknown source")
        page = doc.metadata.get("page", "Unknown page")

        facts.append(
            f"Source: {source}\n"
            f"Page: {page}\n"
            f"Content: {doc.page_content}"
        )

    state.facts = "\n\n".join(facts)

    return state

def check_evidence(state: CounsellorState):
    """Check whether usable evidence was retrieved."""

    if state.facts.strip():
        state.evidence_found = True
        state.handoff_required = False
        state.handoff_reason = ""

    else:
        state.evidence_found = False
        state.handoff_required = True

        if not state.handoff_reason:
            state.handoff_reason = (
                "The required information was not found "
                "in the available sources."
            )

    return state

def choose_fetch(state: CounsellorState):
    "choose which fetch node to go to next"
    if state.route == "data":
        return "fetch_tools"
    else:
        return "fetch_docs"

NMC_APPROVED = re.compile(
    r"(?:nmc|mci|who)[\s\u2010-\u2015-]*(?:approved|approval|recogni[sz]ed|recognition)",
    re.IGNORECASE,
)

FOREIGN_NOTE = (
    "NMC does not approve or recognise foreign colleges. What matters is whether "
    "the college is listed in WDOMS and meets the NMC 2021 rules (course length, "
    "English teaching, internship)."
)


def fix_foreign_wording(answer):
    """Drop sentences with 'NMC approved' wording from answers about foreign colleges."""
    if not NMC_APPROVED.search(answer):
        return answer
    lines = []
    for line in answer.split("\n"):
        sentences = re.split(r"(?<=[.!?])\s+", line)
        kept = [x for x in sentences if not NMC_APPROVED.search(x)]
        if kept or not line.strip():
            lines.append(" ".join(kept))
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return FOREIGN_NOTE + "\n\n" + cleaned


def write_answer(state: CounsellorState):
    """Generate an answer using retrieved evidence."""

    # FAQ cache HIT: return the verified cached answer directly.
    if state.cache_type == "FAQ" and state.cache_hit:
        return state

    # Several colleges matched: the question back to the student is the answer.
    if state.needs_clarification:
        return state

    # Generate answer using retrieved evidence.
    answer = generate_answer(
        state.question,
        state.facts
    )

    # A foreign college is never "NMC approved" (NMC does not approve foreign colleges).
    if '"Type": "Foreign college"' in state.facts:
        answer = fix_foreign_wording(answer)

    # Clearly identify simulated API information.
    if state.source == "SIMULATED_API":
        answer = (
            "DEMO DATA NOTICE: The following information comes "
            "from a simulated API and is not verified university data.\n\n"
            + answer
        )

    state.answer = answer

    return state

def counsellor_handoff(state: CounsellorState):
    """Prepare a response for queries requiring human assistance."""
    state.handoff_required = True
    reason = state.handoff_reason.strip()
    state.answer = (
        (reason + " " if reason else "")
        + "Our admissions counsellors can help with this. "
        "Please use the enquiry form or call us, and a counsellor will get back to you."
    )
    return state

def off_topic(state: CounsellorState):
    """Politely redirect unrelated questions."""

    state.answer = (
        "I'm the MBBS Path Finder AI counsellor, an MBBS admissions counselling assistant. "
        "I can help with NEET, medical colleges, admission procedures, "
        "NMC regulations and counselling-related questions."
    )

    state.handoff_required = False

    return state
def faq_cache(state: CounsellorState):
    """Retrieve a verified general FAQ answer from Redis."""

    result = get_faq_answer(state.question)

    state.cache_type = "FAQ"
    state.cache_hit = result["cache_hit"]

    if result["cache_hit"]:
        state.answer = result["answer"]
        state.source = result.get("faq_id", "")
        state.evidence_found = True
    else:
        state.answer = ""
        state.source = ""
        state.evidence_found = False

    return state