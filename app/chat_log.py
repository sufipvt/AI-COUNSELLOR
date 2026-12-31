# Conversation log and the site-wide daily question cap, both kept in Redis.
#
# Each question and answer is saved (with phone numbers and email addresses masked) for
# 90 days, so staff can see what students ask and where the bot fails.
# If Redis is down, the bot keeps answering: logging is skipped and the cap falls back
# to a count in memory.

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from threading import Lock

from config.redis_config import get_redis_client

LOG_KEY = "brightpath:chatlog"
LOG_DAYS = int(os.getenv("CHAT_LOG_DAYS", "90"))
LOG_MAX = 50_000
DAILY_LIMIT = int(os.getenv("CHAT_DAILY_LIMIT", "500"))

IST = timezone(timedelta(hours=5, minutes=30))

_PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

_memory_count = {"day": "", "count": 0}
_memory_lock = Lock()
_client = None


def _redis():
    global _client
    if _client is None:
        _client = get_redis_client()
    return _client


def mask_personal(text):
    """Hide phone numbers and email addresses."""
    text = _EMAIL.sub("[email]", text or "")
    return _PHONE.sub("[phone]", text)


def today():
    return datetime.now(IST).strftime("%Y-%m-%d")


def take_daily_slot():
    """Count one question against today's cap (Indian time). False when the cap is reached."""
    day = today()
    try:
        key = f"brightpath:daily:{day}"
        client = _redis()
        count = client.incr(key)
        if count == 1:
            client.expire(key, 2 * 86400)
        return count <= DAILY_LIMIT
    except Exception:
        with _memory_lock:
            if _memory_count["day"] != day:
                _memory_count.update(day=day, count=0)
            _memory_count["count"] += 1
            return _memory_count["count"] <= DAILY_LIMIT


def questions_today():
    try:
        value = _redis().get(f"brightpath:daily:{today()}")
        return int(value or 0)
    except Exception:
        return _memory_count["count"] if _memory_count["day"] == today() else 0


def save(entry):
    """Store one question and answer. Never raises."""
    try:
        record = {
            "at": datetime.now(IST).strftime("%Y-%m-%d %H:%M"),
            "session": entry.get("session", "")[:40],
            "page": (entry.get("page") or "")[:200],
            "question": mask_personal(entry.get("question", ""))[:600],
            "asked_as": mask_personal(entry.get("asked_as", ""))[:600],
            "answer": mask_personal(entry.get("answer", ""))[:3000],
            "route": entry.get("route", ""),
            "college": entry.get("college", ""),
            "handoff": bool(entry.get("handoff")),
            "error": entry.get("error", ""),
            "ts": int(time.time()),
        }
        client = _redis()
        client.lpush(LOG_KEY, json.dumps(record, ensure_ascii=False))
        client.ltrim(LOG_KEY, 0, LOG_MAX - 1)
    except Exception as error:
        print(f"Could not save the conversation: {error}")


def recent(limit=200, only_handoff=False):
    """Newest first, dropping anything older than LOG_DAYS."""
    try:
        raw = _redis().lrange(LOG_KEY, 0, max(limit * 3, limit) - 1)
    except Exception as error:
        print(f"Could not read the conversation log: {error}")
        return None
    cutoff = time.time() - LOG_DAYS * 86400
    rows = []
    for item in raw:
        try:
            row = json.loads(item)
        except (TypeError, ValueError):
            continue
        if row.get("ts", 0) < cutoff:
            continue
        if only_handoff and not row.get("handoff"):
            continue
        rows.append(row)
        if len(rows) >= limit:
            break
    return rows
