"""Tests for the read-only FreeScout API client (mocked session)."""

import asyncio

import pytest

from freescout.api import (
    FreeScoutApiError,
    FreeScoutAuthError,
    FreeScoutClient,
    FreeScoutConnectionError,
    normalize_base_url,
    parse_conversations,
    parse_mailboxes,
)


class FakeResponse:
    def __init__(self, status=200, payload=None):
        self.status = status
        self._payload = payload or {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        return self._payload


class FakeSession:
    """Records requests and replays queued responses/exceptions."""

    def __init__(self, *results):
        self._results = list(results)
        self.requests = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.requests.append({"url": url, "params": params, "headers": headers})
        result = self._results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def run(coro):
    return asyncio.run(coro)


MAILBOXES_PAYLOAD = {
    "_embedded": {
        "mailboxes": [
            {"id": 1, "name": "Support", "email": "support@example.org"},
            {"id": 2, "name": "Sales", "email": "sales@example.org"},
        ]
    },
    "page": {"size": 50, "totalElements": 2, "totalPages": 1, "number": 1},
}

CONVERSATIONS_PAYLOAD = {
    "_embedded": {
        "conversations": [
            {
                "id": 42,
                "number": 7,
                "mailboxId": 1,
                "status": "active",
                "priority": {"id": 4, "name": "Urgent"},
                "subject": "Secret subject",
                "preview": "Secret preview",
                "customer": {"email": "customer@example.org"},
            }
        ]
    },
    "page": {"size": 50, "totalElements": 1, "totalPages": 1, "number": 1},
}


def test_normalize_base_url():
    assert normalize_base_url(" https://support.example.org/ ") == (
        "https://support.example.org"
    )
    with pytest.raises(ValueError):
        normalize_base_url("support.example.org")


def test_parse_mailboxes_keeps_id_and_name_only():
    mailboxes = parse_mailboxes(MAILBOXES_PAYLOAD)
    assert [(m.id, m.name) for m in mailboxes] == [(1, "Support"), (2, "Sales")]


def test_parse_conversations_discards_personal_fields():
    (conversation,) = parse_conversations(CONVERSATIONS_PAYLOAD)
    assert conversation.id == 42
    assert conversation.number == 7
    assert conversation.mailbox_id == 1
    assert conversation.priority_name == "Urgent"
    assert not hasattr(conversation, "subject")
    assert not hasattr(conversation, "customer")


def test_get_mailboxes_sends_api_key_header_not_query():
    session = FakeSession(FakeResponse(payload=MAILBOXES_PAYLOAD))
    client = FreeScoutClient(session, "https://support.example.org", "test-key")
    mailboxes = run(client.async_get_mailboxes())
    assert len(mailboxes) == 2
    request = session.requests[0]
    assert request["url"] == "https://support.example.org/api/mailboxes"
    assert request["headers"]["X-FreeScout-API-Key"] == "test-key"
    assert "test-key" not in str(request["params"])


def test_count_conversations_uses_total_elements():
    session = FakeSession(
        FakeResponse(payload={"page": {"totalElements": 5}})
    )
    client = FreeScoutClient(session, "https://support.example.org", "k")
    count = run(
        client.async_count_conversations(1, status="active,pending", assignedTo="")
    )
    assert count == 5
    params = session.requests[0]["params"]
    assert params["mailboxId"] == "1"
    assert params["assignedTo"] == ""
    assert params["pageSize"] == "1"


def test_recent_conversations_request_shape():
    session = FakeSession(FakeResponse(payload=CONVERSATIONS_PAYLOAD))
    client = FreeScoutClient(session, "https://support.example.org", "k")
    conversations = run(client.async_get_recent_conversations())
    assert [c.id for c in conversations] == [42]
    params = session.requests[0]["params"]
    assert params["status"] == "active,pending"
    assert params["sortField"] == "createdAt"
    assert params["sortOrder"] == "desc"


def test_auth_error_on_401():
    session = FakeSession(FakeResponse(status=401))
    client = FreeScoutClient(session, "https://support.example.org", "bad")
    with pytest.raises(FreeScoutAuthError):
        run(client.async_get_mailboxes())


def test_api_error_on_500():
    session = FakeSession(FakeResponse(status=500))
    client = FreeScoutClient(session, "https://support.example.org", "k")
    with pytest.raises(FreeScoutApiError):
        run(client.async_get_mailboxes())


def test_connection_error_on_timeout():
    session = FakeSession(asyncio.TimeoutError())
    client = FreeScoutClient(session, "https://support.example.org", "k")
    with pytest.raises(FreeScoutConnectionError):
        run(client.async_get_mailboxes())
