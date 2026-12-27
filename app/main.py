from fastapi import FastAPI
from pydantic import BaseModel
from app.graph import counsellor
from cache.init_cache import initialize_caches


app = FastAPI(
    title="Bright Path AI Counsellor",
    description="AI-powered MBBS Abroad Counselling Assistant",
    version="1.0.0"
)

@app.on_event("startup")
def startup_event():
    initialize_caches()

class ChatRequest(BaseModel):
    question: str


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "Bright Path AI Counsellor"
    }


@app.post("/chat")
def chat(request: ChatRequest):
    result = counsellor.invoke({
        "question": request.question
    })

    return {
        "question": result["question"],
        "answer": result["answer"],
        "route": result["route"],
        "evidence_found": result["evidence_found"],
        "handoff_required": result["handoff_required"],
        "handoff_reason": result["handoff_reason"],
        "cache_type": result["cache_type"],
        "cache_hit": result["cache_hit"],
        "college_id": result["college_id"],
        "data_category": result["data_category"],
        "source": result["source"]
    }