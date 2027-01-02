"""The /chat endpoint, the daily cap, the conversation log and the staff page, with the graph stubbed."""

import sys
import types

import pytest


class FakeGraph:
    def __init__(self):
        self.calls = []

    def invoke(self, payload):
        self.calls.append(payload)
        return {
            "question": "What are the fees at KGMU?" if payload["history"] else payload["question"],
            "answer": "Fees are INR 54,000. Call 9876543210.", "route": "data",
            "evidence_found": True, "handoff_required": False, "handoff_reason": "",
            "cache_type": "", "cache_hit": False, "college_id": "kgmu", "data_category": "FEES", "source": "db",
        }


@pytest.fixture()
def client(monkeypatch):
    graph = FakeGraph()
    sys.modules["app.graph"] = types.SimpleNamespace(counsellor=graph)
    sys.modules["cache.init_cache"] = types.SimpleNamespace(initialize_caches=lambda: None)
    monkeypatch.setenv("COUNSELLOR_ADMIN_KEY", "secret")
    sys.modules.pop("app.main", None)

    from app import chat_log
    saved = []
    monkeypatch.setattr(chat_log, "save", lambda e: saved.append(e))
    monkeypatch.setattr(chat_log, "recent", lambda limit=200, only_handoff=False: [
        {"at": "2026-12-31 16:00", "question": "<b>hi</b>", "answer": "ok", "route": "general", "session": "abc", "handoff": True}
    ])
    count = {"n": 0}

    def slot():
        count["n"] += 1
        return count["n"] <= 2

    monkeypatch.setattr(chat_log, "take_daily_slot", slot)

    import app.main as main
    monkeypatch.setattr(main, "list_colleges", lambda: [])
    from fastapi.testclient import TestClient
    with TestClient(main.app) as c:
        c.graph, c.saved = graph, saved
        yield c


def test_chat_passes_history_and_logs(client):
    r = client.post("/chat", json={
        "question": "and its fees?", "session_id": "s1", "page": "/colleges/kgmu",
        "history": [{"role": "user", "text": "KGMU seats"}, {"role": "bot", "text": "250 seats"}],
    })
    assert r.status_code == 200
    assert client.graph.calls[0]["history"][0] == {"role": "user", "text": "KGMU seats"}
    assert client.saved[0]["asked_as"] == "What are the fees at KGMU?"
    assert client.saved[0]["session"] == "s1"


def test_daily_cap(client):
    assert client.post("/chat", json={"question": "hello there"}).status_code == 200
    assert client.post("/chat", json={"question": "hello there"}).status_code == 200
    r = client.post("/chat", json={"question": "hello there"})
    assert r.status_code == 429 and "limit" in r.json()["detail"]


def test_staff_page_login(client):
    r = client.get("/admin/conversations?key=secret")
    assert r.status_code == 200 and "Sign in" in r.text and "&lt;b&gt;hi" not in r.text
    r = client.post("/admin/login", data={"password": "wrong"}, follow_redirects=False)
    assert "Wrong password" in r.text
    r = client.post("/admin/login", data={"password": "secret"}, follow_redirects=False)
    assert r.status_code == 303
    cookie = r.cookies.get("bp_counsellor_admin")
    assert cookie and "secret" not in cookie
    r = client.get("/admin/conversations", cookies={"bp_counsellor_admin": cookie})
    assert "&lt;b&gt;hi&lt;/b&gt;" in r.text and "sent to counsellor" in r.text
    r = client.get("/admin/conversations", cookies={"bp_counsellor_admin": "123.forged"})
    assert "Sign in" in r.text


def test_mask_personal():
    from app.chat_log import mask_personal
    assert mask_personal("call +91 98765 43210 or 9876543210, mail a.b@x.com") == "call [phone] or [phone], mail [email]"
    assert mask_personal("my rank is 45210 and score 585") == "my rank is 45210 and score 585"


def test_chat_log_deletes_old_chats(monkeypatch):
    import fakeredis
    from app import chat_log
    fake = fakeredis.FakeRedis()
    monkeypatch.setattr(chat_log, "_client", fake)
    monkeypatch.setattr(chat_log, "LOG_MAX", 3)

    old = {"question": "old", "ts": int(__import__("time").time()) - 100 * 86400}
    fake.lpush(chat_log.OLD_LOG_KEY, __import__("json").dumps(old))
    chat_log.migrate_old_log()
    assert not fake.exists(chat_log.OLD_LOG_KEY)
    assert fake.zcard(chat_log.LOG_KEY) == 0  # older than 90 days: deleted, not hidden

    for i in range(5):
        chat_log.save({"question": f"q{i} call 9876543210"})
    assert fake.zcard(chat_log.LOG_KEY) == 3
    rows = chat_log.recent()
    assert [r["question"] for r in rows] == ["q4 call [phone]", "q3 call [phone]", "q2 call [phone]"]
