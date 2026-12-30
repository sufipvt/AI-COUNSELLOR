import os
import time
from collections import defaultdict, deque
from pathlib import Path
from threading import Lock, Thread

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.college_api import list_colleges
from app.graph import counsellor
from cache.init_cache import initialize_caches

load_dotenv()

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

# Websites allowed to call /chat from a browser (comma-separated).
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "https://mbbspathfinder.com,https://www.mbbspathfinder.com,http://localhost:5173,http://localhost:3000,http://127.0.0.1:8000,http://localhost:8000",
    ).split(",")
    if origin.strip()
]

# Each question costs model calls, so one visitor gets a limited number per window.
RATE_LIMIT = int(os.getenv("CHAT_RATE_LIMIT", "20"))
RATE_WINDOW = int(os.getenv("CHAT_RATE_WINDOW_SECONDS", "600"))


app = FastAPI(
    title="MBBS Path Finder AI Counsellor",
    description="AI-powered MBBS admissions counselling assistant",
    version="1.1.0",
    # Set ROOT_PATH=/counsellor when a proxy serves the app under that folder.
    root_path=os.getenv("ROOT_PATH", ""),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
    max_age=600,
)


@app.on_event("startup")
def startup_event():
    # The bot still answers college and document questions without Redis,
    # so a Redis problem is logged instead of stopping the service.
    try:
        initialize_caches()
    except Exception as error:
        print(f"Cache start-up failed, continuing without Redis: {error}")

    # Load the college list in the background so the first college question is quick.
    def preload():
        try:
            print(f"Loaded {len(list_colleges())} colleges from the website API.")
        except Exception as error:
            print(f"Could not load the college list yet: {error}")

    Thread(target=preload, daemon=True).start()


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)


_hits = defaultdict(deque)
_hits_lock = Lock()


def client_ip(request: Request) -> str:
    # Behind Caddy, the visitor's address is the last entry Caddy appended.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def check_rate_limit(ip: str):
    now = time.time()
    with _hits_lock:
        hits = _hits[ip]
        while hits and now - hits[0] > RATE_WINDOW:
            hits.popleft()
        if len(hits) >= RATE_LIMIT:
            raise HTTPException(
                status_code=429,
                detail="You have asked a lot of questions in a short time. Please wait a few minutes and try again.",
            )
        hits.append(now)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "MBBS Path Finder AI Counsellor"
    }


@app.post("/chat")
def chat(request: ChatRequest, http_request: Request):
    check_rate_limit(client_ip(http_request))

    try:
        result = counsellor.invoke({
            "question": request.question
        })
    except Exception as error:
        print(f"Chat failed: {error}")
        raise HTTPException(
            status_code=503,
            detail="The counsellor could not answer just now. Please try again in a minute.",
        )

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


# The chat window the website loads with one <script> tag, and a page to try it on.
@app.get("/widget.js", include_in_schema=False)
def widget():
    return FileResponse(
        STATIC_DIR / "widget.js",
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.get("/", include_in_schema=False)
def demo_page():
    return FileResponse(STATIC_DIR / "demo.html", media_type="text/html")
