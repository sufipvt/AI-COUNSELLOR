from pydantic import BaseModel


class CounsellorState(BaseModel):

    # User input
    question: str = ""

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