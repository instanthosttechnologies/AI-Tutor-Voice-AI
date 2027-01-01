"""Security & isolation tests for server-issued no-login guest sessions."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.v1.guest_sessions import guest_create_limiter
from app.main import app
from app.services.guest_session_service import guest_session_store


@pytest.fixture(autouse=True)
def _reset_guest_store():
    guest_session_store.clear_for_tests()
    guest_create_limiter.reset()
    yield
    guest_session_store.clear_for_tests()
    guest_create_limiter.reset()


def test_guest_session_creation_sets_httponly_cookie_and_unpredictable_ids():
    client = TestClient(app)
    r1 = client.post("/api/v1/guest/session")
    r2 = client.post("/api/v1/guest/session")
    assert r1.status_code == 200 and r2.status_code == 200
    d1, d2 = r1.json(), r2.json()
    assert d1["session_id"].startswith("guest_") and len(d1["session_id"]) == 38
    assert d1["session_id"] != d2["session_id"]
    assert d1["ws_ticket"] != d2["ws_ticket"]
    sc = r1.headers.get("set-cookie", "").lower()
    assert "httponly" in sc and "samesite=lax" in sc


def test_guest_cross_session_access_and_end_denied():
    client_a = TestClient(app)
    client_b = TestClient(app)
    sa = client_a.post("/api/v1/guest/session").json()["session_id"]
    sb = client_b.post("/api/v1/guest/session").json()["session_id"]

    # Client A cannot mint WS ticket or end Client B's session
    assert client_a.post(f"/api/v1/guest/session/{sb}/ws-ticket").status_code == 403
    assert client_a.post(f"/api/v1/guest/session/{sb}/end").status_code == 403

    # Owner CAN mint a fresh single-use WS ticket
    rt = client_a.post(f"/api/v1/guest/session/{sa}/ws-ticket")
    assert rt.status_code == 200
    tkt = rt.json()["ws_ticket"]
    assert guest_session_store.consume_ws_ticket(tkt, sb) is False  # wrong session rejected
    assert guest_session_store.consume_ws_ticket(tkt, sa) is True   # valid once
    assert guest_session_store.consume_ws_ticket(tkt, sa) is False  # replay rejected

    # Ending Client A revokes A only — Client B stays valid
    assert client_a.post(f"/api/v1/guest/session/{sa}/end").status_code == 200
    assert client_a.post(f"/api/v1/guest/session/{sa}/ws-ticket").status_code == 403
    assert client_b.post(f"/api/v1/guest/session/{sb}/ws-ticket").status_code == 200


def test_guest_session_rate_limiting():
    client = TestClient(app)
    statuses = [client.post("/api/v1/guest/session").status_code for _ in range(25)]
    assert 429 in statuses


def test_guest_missing_token_denied():
    client = TestClient(app)
    assert client.post("/api/v1/guest/session/guest_nonexistent/ws-ticket").status_code == 403
    assert client.post("/api/v1/guest/session/guest_nonexistent/end").status_code == 403


def test_guest_ws_ticket_enforced_even_when_auth_disabled(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "AUTH_ENABLED", False)
    client_a = TestClient(app)
    client_b = TestClient(app)

    sess_a = client_a.post("/api/v1/guest/session").json()
    sess_b = client_b.post("/api/v1/guest/session").json()
    sa, tkt_a = sess_a["session_id"], sess_a["ws_ticket"]
    sb, _tkt_b = sess_b["session_id"], sess_b["ws_ticket"]

    # Missing ticket rejected
    with pytest.raises(Exception):
        with client_a.websocket_connect(f"/api/v1/ws/voice/{sa}"):
            pass

    # Forged / invalid ticket rejected
    with pytest.raises(Exception):
        with client_a.websocket_connect(f"/api/v1/ws/voice/{sa}?ticket=forged_ticket"):
            pass

    # Wrong-session ticket rejected
    with pytest.raises(Exception):
        with client_a.websocket_connect(f"/api/v1/ws/voice/{sb}?ticket={tkt_a}"):
            pass

    # Valid ticket connects ONCE
    with client_a.websocket_connect(f"/api/v1/ws/voice/{sa}?ticket={tkt_a}") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"

    # Replayed ticket rejected
    with pytest.raises(Exception):
        with client_a.websocket_connect(f"/api/v1/ws/voice/{sa}?ticket={tkt_a}"):
            pass

    # Revoked session cannot connect even with a newly minted pre-revocation ticket
    tkt_rev = client_b.post(f"/api/v1/guest/session/{sb}/ws-ticket").json()["ws_ticket"]
    assert client_b.post(f"/api/v1/guest/session/{sb}/end").status_code == 200
    with pytest.raises(Exception):
        with client_b.websocket_connect(f"/api/v1/ws/voice/{sb}?ticket={tkt_rev}"):
            pass


def test_arbitrary_non_guest_session_blocked_on_paid_live_voice_without_ticket(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "AUTH_ENABLED", False)
    monkeypatch.setattr(settings, "USE_MOCK_VOICE", False)
    client = TestClient(app)
    with pytest.raises(Exception):
        with client.websocket_connect("/api/v1/ws/voice/arbitrary_bypass_attempt"):
            pass
