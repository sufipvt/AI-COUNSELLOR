# Conversation log and the site-wide daily question cap, both kept in Redis.
#
# Each question and answer is saved (with phone numbers and email addresses masked) for
# 90 days, so staff can see what students ask and where the bot fails. Older chats are
# deleted from Redis, not just hidden.
# If Redis is down, the bot keeps answering: logging is skipped and the cap falls back
# to a count in memory.

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from threading import Lock

from config.redis_config import get_redis_client

LOG_KEY = "brightpath:chatlog:v2"      # sorted set, score = time saved
OLD_LOG_KEY = "brightpath:chatlog"     # the first version's list; emptied on start-up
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


def _prune(client):
    """Delete chats older than LOG_DAYS, and the oldest beyond LOG_MAX."""
    client.zremrangebyscore(LOG_KEY, "-inf", time.time() - LOG_DAYS * 86400)
    client.zremrangebyrank(LOG_KEY, 0, -(LOG_MAX + 1))


def migrate_old_log():
    """Move chats from the first version's list into the sorted set, then delete the list."""
    try:
        client = _redis()
        items = client.lrange(OLD_LOG_KEY, 0, -1)
        for item in items:
            try:
                ts = json.loads(item).get("ts", 0)
            except (TypeError, ValueError):
                continue
            client.zadd(LOG_KEY, {item: ts})
        client.delete(OLD_LOG_KEY)
        _prune(client)
    except Exception as error:
        print(f"Could not migrate the conversation log: {error}")


def save(entry):
    """Store one question and answer. Never raises."""
    try:
        now = time.time()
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
            "ts": int(now),
            "id": f"{now:.6f}",
        }
        client = _redis()
        client.zadd(LOG_KEY, {json.dumps(record, ensure_ascii=False): now})
        _prune(client)
    except Exception as error:
        print(f"Could not save the conversation: {error}")


def recent(limit=200, only_handoff=False):
    """Newest first, from the last LOG_DAYS days."""
    try:
        client = _redis()
        _prune(client)
        raw = client.zrevrange(LOG_KEY, 0, (limit * 5 if only_handoff else limit) - 1)
    except Exception as error:
        print(f"Could not read the conversation log: {error}")
        return None
    rows = []
    for item in raw:
        try:
            row = json.loads(item)
        except (TypeError, ValueError):
            continue
        if only_handoff and not row.get("handoff"):
            continue
        rows.append(row)
        if len(rows) >= limit:
            break
    return rows
