"""Read-only FreeScout API client.

Only GET requests are ever made. Responses are reduced to the minimum
fields the integration needs: subjects, customer data and message
content returned by the API are discarded during parsing and never
reach Home Assistant states, attributes or events.

API reference: https://api-docs.freescout.net/
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

try:  # pragma: no cover - aiohttp is always present inside Home Assistant
    import aiohttp
except ImportError:  # pragma: no cover
    aiohttp = None  # type: ignore[assignment]

REQUEST_TIMEOUT = 30


class FreeScoutError(Exception):
    """Base error for the FreeScout client."""


class FreeScoutConnectionError(FreeScoutError):
    """The FreeScout instance could not be reached."""


class FreeScoutAuthError(FreeScoutError):
    """The API key was rejected (HTTP 401/403)."""


class FreeScoutApiError(FreeScoutError):
    """The API returned an unexpected response."""


@dataclass(frozen=True)
class Mailbox:
    """A FreeScout mailbox (id and name only)."""

    id: int
    name: str


@dataclass(frozen=True)
class ConversationSummary:
    """Minimal, non-personal summary of a conversation."""

    id: int
    number: int | None
    mailbox_id: int | None
    status: str | None
    priority_id: int | None
    priority_name: str | None


def normalize_base_url(url: str) -> str:
    """Normalize and validate a user-supplied FreeScout base URL."""
    url = url.strip().rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://")
    return url


def _embedded_items(payload: Any, key: str) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        raise FreeScoutApiError("Unexpected API response (not an object)")
    embedded = payload.get("_embedded") or {}
    items = embedded.get(key) or []
    if not isinstance(items, list):
        raise FreeScoutApiError(f"Unexpected API response ({key} is not a list)")
    return [item for item in items if isinstance(item, dict)]


def _total_elements(payload: Any) -> int:
    if not isinstance(payload, dict):
        raise FreeScoutApiError("Unexpected API response (not an object)")
    page = payload.get("page") or {}
    total = page.get("totalElements")
    if not isinstance(total, int):
        raise FreeScoutApiError("Unexpected API response (no page.totalElements)")
    return total


def parse_mailboxes(payload: Any) -> list[Mailbox]:
    """Parse GET /api/mailboxes, keeping only id and name."""
    mailboxes = []
    for item in _embedded_items(payload, "mailboxes"):
        if isinstance(item.get("id"), int):
            mailboxes.append(
                Mailbox(id=item["id"], name=str(item.get("name") or item["id"]))
            )
    return mailboxes


def parse_conversations(payload: Any) -> list[ConversationSummary]:
    """Parse GET /api/conversations, discarding personal fields."""
    conversations = []
    for item in _embedded_items(payload, "conversations"):
        if not isinstance(item.get("id"), int):
            continue
        priority = item.get("priority") or {}
        conversations.append(
            ConversationSummary(
                id=item["id"],
                number=item.get("number") if isinstance(item.get("number"), int) else None,
                mailbox_id=(
                    item.get("mailboxId")
                    if isinstance(item.get("mailboxId"), int)
                    else None
                ),
                status=item.get("status") if isinstance(item.get("status"), str) else None,
                priority_id=(
                    priority.get("id") if isinstance(priority.get("id"), int) else None
                ),
                priority_name=(
                    priority.get("name")
                    if isinstance(priority.get("name"), str)
                    else None
                ),
            )
        )
    return conversations


class FreeScoutClient:
    """Minimal read-only client for the FreeScout API."""

    def __init__(self, session: Any, base_url: str, api_key: str) -> None:
        self._session = session
        self._base_url = normalize_base_url(base_url)
        self._api_key = api_key

    @property
    def base_url(self) -> str:
        """Return the normalized base URL."""
        return self._base_url

    async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        headers = {
            "X-FreeScout-API-Key": self._api_key,
            "Accept": "application/json",
        }
        timeout = (
            aiohttp.ClientTimeout(total=REQUEST_TIMEOUT) if aiohttp else REQUEST_TIMEOUT
        )
        try:
            async with self._session.get(
                f"{self._base_url}{path}",
                params=params or {},
                headers=headers,
                timeout=timeout,
            ) as response:
                if response.status in (401, 403):
                    raise FreeScoutAuthError(
                        f"FreeScout rejected the API key (HTTP {response.status})"
                    )
                if response.status != 200:
                    raise FreeScoutApiError(
                        f"FreeScout API returned HTTP {response.status} for {path}"
                    )
                try:
                    return await response.json(content_type=None)
                except ValueError as err:
                    raise FreeScoutApiError(
                        "FreeScout API returned invalid JSON"
                    ) from err
        except FreeScoutError:
            raise
        except (asyncio.TimeoutError, TimeoutError) as err:
            raise FreeScoutConnectionError("Timed out contacting FreeScout") from err
        except Exception as err:  # aiohttp.ClientError and friends
            if aiohttp is not None and isinstance(err, aiohttp.ClientError):
                raise FreeScoutConnectionError(
                    f"Could not connect to FreeScout: {err}"
                ) from err
            raise

    async def async_get_mailboxes(self) -> list[Mailbox]:
        """Return all mailboxes visible to the API key."""
        payload = await self._get(
            "/api/mailboxes", {"page": "1", "pageSize": "100"}
        )
        return parse_mailboxes(payload)

    async def async_count_conversations(
        self, mailbox_id: int, **filters: str
    ) -> int:
        """Count conversations in a mailbox matching the given filters."""
        params = {
            "mailboxId": str(mailbox_id),
            "page": "1",
            "pageSize": "1",
            **filters,
        }
        payload = await self._get("/api/conversations", params)
        return _total_elements(payload)

    async def async_get_recent_conversations(
        self, page_size: int = 100
    ) -> list[ConversationSummary]:
        """Return the most recently created active/pending conversations."""
        payload = await self._get(
            "/api/conversations",
            {
                "status": "active,pending",
                "sortField": "createdAt",
                "sortOrder": "desc",
                "page": "1",
                "pageSize": str(page_size),
            },
        )
        return parse_conversations(payload)
