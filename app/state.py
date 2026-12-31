from pydantic import BaseModel


class CounsellorState(BaseModel):

    # User input
    question: str = ""
    # Earlier turns of this chat, oldest first: [{"role": "user"|"bot", "text": "..."}]
    history: list = []
    # The question as the student typed it (question may be rewritten to stand alone)
    original_question: str = ""

    # Routing
    route: str = ""

    # Retrieved information
    facts: str = ""
    answer: str = ""

    # Evidence
    evidence_found: bool = False

    # Handoff
    handoff_required: bool = False
    handoff_reason: str = ""

    # Cache
    cache_type: str = ""
    cache_hit: bool = False

    # College context
    college_id: str = ""
    data_category: str = ""
    needs_clarification: bool = False

    # Source information
    source: str = ""