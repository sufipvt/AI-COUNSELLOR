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


def test_staff_page_needs_key(client):
    assert client.get("/admin/conversations").status_code == 404
    assert client.get("/admin/conversations?key=wrong").status_code == 404
    r = client.get("/admin/conversations?key=secret")
    assert r.status_code == 200
    assert "&lt;b&gt;hi&lt;/b&gt;" in r.text and "sent to counsellor" in r.text


def test_mask_personal():
    from app.chat_log import mask_personal
    assert mask_personal("call +91 98765 43210 or 9876543210, mail a.b@x.com") == "call [phone] or [phone], mail [email]"
    assert mask_personal("my rank is 45210 and score 585") == "my rank is 45210 and score 585"
