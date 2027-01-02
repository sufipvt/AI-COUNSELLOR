import os
import time
from collections import defaultdict, deque
from pathlib import Path
from threading import Lock, Thread

from dotenv import load_dotenv
import hashlib
import hmac
import html
import secrets
from urllib.parse import parse_qs
from typing import List, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

from app import chat_log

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

    chat_log.migrate_old_log()

    # Load the college list in the background so the first college question is quick.
    def preload():
        try:
            print(f"Loaded {len(list_colleges())} colleges from the website API.")
        except Exception as error:
            print(f"Could not load the college list yet: {error}")

    Thread(target=preload, daemon=True).start()


class Turn(BaseModel):
    role: Literal["user", "bot"]
    text: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    # Earlier turns of this chat (the window sends the last few), oldest first.
    history: List[Turn] = Field(default_factory=list, max_length=12)
    session_id: str = Field(default="", max_length=64)
    page: str = Field(default="", max_length=300)


ADMIN_KEY = os.getenv("COUNSELLOR_ADMIN_KEY", "")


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

    if not chat_log.take_daily_slot():
        raise HTTPException(
            status_code=429,
            detail="The AI counsellor has answered its limit of questions for today. "
                   "Please try again tomorrow, or talk to a counsellor.",
        )

    entry = {
        "session": request.session_id,
        "page": request.page,
        "question": request.question,
    }

    try:
        result = counsellor.invoke({
            "question": request.question,
            "history": [turn.model_dump() for turn in request.history[-6:]],
        })
    except Exception as error:
        print(f"Chat failed: {error}")
        chat_log.save({**entry, "error": str(error)[:300]})
        raise HTTPException(
            status_code=503,
            detail="The counsellor could not answer just now. Please try again in a minute.",
        )

    chat_log.save({
        **entry,
        "asked_as": result["question"] if result["question"] != request.question else "",
        "answer": result["answer"],
        "route": result["route"],
        "college": result["college_id"],
        "handoff": result["handoff_required"],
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


# Staff page: what students asked and what the bot answered.
# Open /admin/conversations and sign in with COUNSELLOR_ADMIN_KEY (off while it is not set).
# The password is sent once in a form (never in the address) and a signed cookie keeps staff signed in.
ADMIN_COOKIE = "bp_counsellor_admin"
ADMIN_COOKIE_PATH = (os.getenv("ROOT_PATH", "").rstrip("/") + "/admin") or "/admin"
ADMIN_SESSION_SECONDS = 12 * 3600


def _admin_token(issued_at: int) -> str:
    mac = hmac.new(ADMIN_KEY.encode(), f"admin:{issued_at}".encode(), hashlib.sha256).hexdigest()
    return f"{issued_at}.{mac}"


def _is_admin(request: Request) -> bool:
    if not ADMIN_KEY:
        return False
    token = request.cookies.get(ADMIN_COOKIE, "")
    issued, _, _ = token.partition(".")
    if not issued.isdigit() or time.time() - int(issued) > ADMIN_SESSION_SECONDS:
        return False
    return secrets.compare_digest(token, _admin_token(int(issued)))


STAFF_STYLE = """
body{margin:0;font-family:system-ui,sans-serif;background:#eef3ef;color:#14203a}
main{max-width:900px;margin:0 auto;padding:24px 16px}
article{background:#fff;border:1px solid #cddcd4;border-radius:8px;padding:12px 14px;margin:0 0 10px}
.meta{font-size:12px;color:#4f5b70;margin-bottom:4px}
.q{font-weight:650;margin:4px 0}
.a{white-space:pre-wrap;font-size:14px;color:#36435a}
.flag{background:#f6efdc;border:1px solid #e6d9b3;border-radius:4px;padding:0 5px;margin-left:4px}
.err{background:#fde8e6;border-color:#e8b4ae}
a{color:#4a3a8f}
form.login{background:#fff;border:1px solid #cddcd4;border-radius:8px;padding:20px;max-width:360px}
input{font:inherit;padding:10px;border:1px solid #a9bfb5;border-radius:4px;width:100%;box-sizing:border-box;margin:6px 0 12px}
button{font:inherit;font-weight:650;padding:10px 16px;border:0;border-radius:4px;background:#16244a;color:#eef2fa;cursor:pointer}
.bad{color:#b3261e}
"""


def _staff_page(title: str, body: str) -> HTMLResponse:
    page = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">'
        f"<title>{title}</title><style>{STAFF_STYLE}</style></head><body><main>{body}</main></body></html>"
    )
    return HTMLResponse(page, headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


def _login_page(error: str = "") -> HTMLResponse:
    message = f'<p class="bad">{html.escape(error)}</p>' if error else ""
    return _staff_page("Staff sign in", (
        "<h1>AI counsellor: staff sign in</h1>"
        f'{message}<form class="login" method="post" action="login">'
        '<label for="pw">Password</label>'
        '<input id="pw" name="password" type="password" autocomplete="current-password" required autofocus>'
        "<button type=\"submit\">Sign in</button></form>"
    ))


@app.post("/admin/login", include_in_schema=False)
async def admin_login(request: Request):
    if not ADMIN_KEY:
        raise HTTPException(status_code=404, detail="Not found")
    check_rate_limit(client_ip(request))
    form = parse_qs((await request.body()).decode("utf-8", "replace"))
    password = (form.get("password") or [""])[0]
    if not secrets.compare_digest(password.encode(), ADMIN_KEY.encode()):
        return _login_page("Wrong password.")
    response = RedirectResponse("conversations", status_code=303)
    response.set_cookie(
        ADMIN_COOKIE, _admin_token(int(time.time())), max_age=ADMIN_SESSION_SECONDS,
        path=ADMIN_COOKIE_PATH, httponly=True, secure=request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto") == "https", samesite="strict",
    )
    return response


@app.post("/admin/logout", include_in_schema=False)
def admin_logout():
    response = RedirectResponse("conversations", status_code=303)
    response.delete_cookie(ADMIN_COOKIE, path=ADMIN_COOKIE_PATH)
    return response


@app.get("/admin/conversations", include_in_schema=False)
def conversations(
    request: Request,
    limit: int = Query(default=200, ge=1, le=2000),
    handoff: bool = Query(default=False),
):
    if not ADMIN_KEY:
        raise HTTPException(status_code=404, detail="Not found")
    if not _is_admin(request):
        return _login_page()

    rows = chat_log.recent(limit=limit, only_handoff=handoff)
    esc = html.escape
    if rows is None:
        body = "<p>The conversation log is not available (Redis is down).</p>"
    elif not rows:
        body = "<p>No conversations yet.</p>"
    else:
        items = []
        for r in rows:
            flags = []
            if r.get("handoff"):
                flags.append('<span class="flag">sent to counsellor</span>')
            if r.get("error"):
                flags.append('<span class="flag err">error</span>')
            asked_as = f'<div class="meta">Understood as: {esc(r["asked_as"])}</div>' if r.get("asked_as") else ""
            items.append(
                "<article>"
                f'<div class="meta">{esc(r.get("at", ""))} · {esc(r.get("route", "") or "-")}'
                f'{" · " + esc(r["college"]) if r.get("college") else ""}'
                f' · chat {esc(r.get("session", "")[:8])} · {esc(r.get("page", ""))} {" ".join(flags)}</div>'
                f'<div class="q">{esc(r.get("question", ""))}</div>{asked_as}'
                f'<div class="a">{esc(r.get("answer", "") or r.get("error", ""))}</div>'
                "</article>"
            )
        body = "\n".join(items)

    link = f"?limit={limit}"
    return _staff_page("AI counsellor conversations", (
        "<h1>AI counsellor conversations</h1>"
        f"<p>Questions today: {chat_log.questions_today()} of {chat_log.DAILY_LIMIT}. "
        f"Kept for {chat_log.LOG_DAYS} days, then deleted; phone numbers and emails are hidden.</p>"
        f'<p><a href="{link}">All</a> · <a href="{link}&handoff=true">Only sent to a counsellor</a></p>'
        '<form method="post" action="logout"><button type="submit">Sign out</button></form><br>'
        f"{body}"
    ))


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
