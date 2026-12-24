"""Mock FreeScout API server for offline end-to-end validation.

Implements, over real HTTP on localhost, only the read endpoints the
integration uses, following the documented shapes at
https://api-docs.freescout.net/ :

- ``GET /api/mailboxes``
- ``GET /api/mailboxes/{mailboxId}/folders``
- ``GET /api/conversations`` with the filters the integration sends
  (``mailboxId``, ``status``, ``priority``, ``assignedTo``,
  ``sortField``/``sortOrder``, ``page``/``pageSize``)

Authentication is the ``X-FreeScout-API-Key`` header, as documented.
Conversation payloads deliberately include ``subject``, ``preview``
and ``customer`` fields, like the real API, so tests can prove the
integration discards them.

This mock validates the integration against the *documented* API. It
cannot prove the real instance behaves identically; see
``docs/VALIDATION.md``.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import math
from typing import Any

from aiohttp import web

API_KEY = "test-personal-api-key"

# Priority levels as shipped by FreeScout (APP_PRIORITIES defaults).
PRIORITIES = {1: "Low", 2: "Normal", 3: "High", 4: "Urgent"}


@dataclass
class MockConversation:
    """One conversation as the real API would serialize it."""

    id: int
    number: int
    mailbox_id: int
    status: str = "active"
    priority_id: int = 2
    assignee_id: int | None = None
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    subject: str = "Confidential subject"
    customer_email: str = "customer@example.org"

    def to_api(self) -> dict[str, Any]:
        """Serialize with the documented field names, personal data included."""
        payload: dict[str, Any] = {
            "id": self.id,
            "number": self.number,
            "threads": 1,
            "type": "email",
            "folderId": 11,
            "status": self.status,
            "state": "published",
            "priority": {
                "id": self.priority_id,
                "name": PRIORITIES[self.priority_id],
            },
            "subject": self.subject,
            "preview": "Confidential preview of the customer message...",
            "mailboxId": self.mailbox_id,
            "createdBy": {
                "id": 91,
                "type": "customer",
                "email": self.customer_email,
            },
            "createdAt": self.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "updatedAt": self.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "customer": {
                "id": 91,
                "type": "customer",
                "firstName": "Confidential",
                "lastName": "Customer",
                "email": self.customer_email,
            },
            "customFields": [],
            "_embedded": {"threads": []},
        }
        if self.assignee_id is not None:
            payload["assignee"] = {
                "id": self.assignee_id,
                "type": "user",
                "firstName": "Agent",
                "lastName": "Example",
                "email": "agent@example.org",
            }
        return payload


def _page(items: list[Any], page: int, page_size: int) -> dict[str, Any]:
    total = len(items)
    start = (page - 1) * page_size
    return {
        "items": items[start : start + page_size],
        "page": {
            "size": page_size,
            "totalElements": total,
            "totalPages": max(1, math.ceil(total / page_size)) if total else 1,
            "number": page,
        },
    }


class MockFreeScout:
    """Stateful mock instance; tests inject tickets between cycles."""

    def __init__(self, api_key: str = API_KEY) -> None:
        self.api_key = api_key
        self.mailboxes = [
            {"id": 1, "name": "Support", "email": "support@example.org"},
            {"id": 2, "name": "Sales", "email": "sales@example.org"},
        ]
        self.conversations: list[MockConversation] = []
        # Fault injection: when set, every request fails this way.
        self.fail_status: int | None = None
        self.delay_seconds: float = 0.0
        self.requests: list[str] = []
        self._next_id = 1000
        self._clock = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)

    # -- test helpers -------------------------------------------------

    def add_conversation(self, **kwargs: Any) -> MockConversation:
        """Add a conversation; ids/numbers/timestamps increase monotonically."""
        self._next_id += 1
        self._clock += timedelta(minutes=1)
        conversation = MockConversation(
            id=self._next_id,
            number=self._next_id - 900,
            created_at=self._clock,
            **kwargs,
        )
        self.conversations.append(conversation)
        return conversation

    def seed_default(self) -> None:
        """Seed a known dataset for count assertions.

        Mailbox 1 (Support): 3 active (1 urgent unassigned, 1 high
        assigned, 1 normal unassigned), 2 pending (1 urgent assigned,
        1 normal unassigned), 1 closed.
        Mailbox 2 (Sales): 1 active normal assigned.
        """
        self.add_conversation(mailbox_id=1, status="active", priority_id=4)
        self.add_conversation(
            mailbox_id=1, status="active", priority_id=3, assignee_id=7
        )
        self.add_conversation(mailbox_id=1, status="active", priority_id=2)
        self.add_conversation(
            mailbox_id=1, status="pending", priority_id=4, assignee_id=7
        )
        self.add_conversation(mailbox_id=1, status="pending", priority_id=2)
        self.add_conversation(
            mailbox_id=1, status="closed", priority_id=4, assignee_id=7
        )
        self.add_conversation(
            mailbox_id=2, status="active", priority_id=2, assignee_id=7
        )

    # -- HTTP handlers ------------------------------------------------

    async def _guard(self, request: web.Request) -> web.Response | None:
        self.requests.append(f"{request.method} {request.path}")
        if self.delay_seconds:
            await asyncio.sleep(self.delay_seconds)
        if request.headers.get("X-FreeScout-API-Key") != self.api_key:
            return web.json_response(
                {"message": "Not Authorized", "errorCode": "UNAUTHORIZED"},
                status=401,
            )
        if self.fail_status is not None:
            return web.json_response(
                {"message": "Internal Server Error"}, status=self.fail_status
            )
        return None

    async def handle_mailboxes(self, request: web.Request) -> web.Response:
        if (error := await self._guard(request)) is not None:
            return error
        page = int(request.query.get("page", "1"))
        page_size = int(request.query.get("pageSize", "50"))
        result = _page(self.mailboxes, page, page_size)
        return web.json_response(
            {
                "_embedded": {"mailboxes": result["items"]},
                "page": result["page"],
            }
        )

    async def handle_folders(self, request: web.Request) -> web.Response:
        if (error := await self._guard(request)) is not None:
            return error
        mailbox_id = int(request.match_info["mailbox_id"])
        if mailbox_id not in {m["id"] for m in self.mailboxes}:
            return web.json_response({"message": "Not Found"}, status=404)
        in_mailbox = [
            c for c in self.conversations if c.mailbox_id == mailbox_id
        ]

        def folder(fid: int, name: str, ftype: int, items: list) -> dict:
            return {
                "id": fid,
                "name": name,
                "type": ftype,
                "userId": None,
                "totalCount": len(items),
                "activeCount": sum(1 for c in items if c.status == "active"),
                "meta": None,
            }

        folders = [
            folder(
                1681,
                "Unassigned",
                1,
                [c for c in in_mailbox if c.assignee_id is None],
            ),
            folder(
                1683,
                "Assigned",
                40,
                [c for c in in_mailbox if c.assignee_id is not None],
            ),
            folder(
                1684,
                "Closed",
                60,
                [c for c in in_mailbox if c.status == "closed"],
            ),
            folder(
                1685,
                "Spam",
                80,
                [c for c in in_mailbox if c.status == "spam"],
            ),
        ]
        page_size = int(request.query.get("pageSize", "50"))
        result = _page(folders, 1, page_size)
        return web.json_response(
            {
                "_embedded": {"folders": result["items"]},
                "page": result["page"],
            }
        )

    async def handle_conversations(self, request: web.Request) -> web.Response:
        if (error := await self._guard(request)) is not None:
            return error
        query = request.query
        items = list(self.conversations)

        if "mailboxId" in query:
            wanted = {int(v) for v in query["mailboxId"].split(",") if v}
            items = [c for c in items if c.mailbox_id in wanted]
        # Documented default: status defaults to active.
        statuses = set(query.get("status", "active").split(","))
        items = [c for c in items if c.status in statuses]
        if "priority" in query:
            wanted_priorities = set(query["priority"].split(","))
            items = [
                c
                for c in items
                if str(c.priority_id) in wanted_priorities
                or PRIORITIES[c.priority_id] in wanted_priorities
            ]
        if "assignedTo" in query:
            if query["assignedTo"] == "":
                items = [c for c in items if c.assignee_id is None]
            else:
                items = [
                    c
                    for c in items
                    if c.assignee_id == int(query["assignedTo"])
                ]

        reverse = query.get("sortOrder", "desc") != "asc"
        items.sort(key=lambda c: c.created_at, reverse=reverse)

        page = int(query.get("page", "1"))
        page_size = int(query.get("pageSize", "50"))
        result = _page([c.to_api() for c in items], page, page_size)
        return web.json_response(
            {
                "_embedded": {"conversations": result["items"]},
                "page": result["page"],
            }
        )

    def make_app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/api/mailboxes", self.handle_mailboxes)
        app.router.add_get(
            "/api/mailboxes/{mailbox_id}/folders", self.handle_folders
        )
        app.router.add_get("/api/conversations", self.handle_conversations)
        return app


class RunningMock:
    """Async context manager serving a MockFreeScout on localhost."""

    def __init__(self, mock: MockFreeScout | None = None) -> None:
        self.mock = mock or MockFreeScout()
        self.base_url = ""
        self._runner: web.AppRunner | None = None

    async def __aenter__(self) -> "RunningMock":
        self._runner = web.AppRunner(self.mock.make_app())
        await self._runner.setup()
        site = web.TCPSite(self._runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]  # noqa: SLF001
        self.base_url = f"http://127.0.0.1:{port}"
        return self

    async def __aexit__(self, *exc: Any) -> None:
        if self._runner is not None:
            await self._runner.cleanup()
