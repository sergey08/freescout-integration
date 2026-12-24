"""Data update coordinator for the FreeScout integration."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    FreeScoutApiError,
    FreeScoutAuthError,
    FreeScoutClient,
    FreeScoutConnectionError,
    Mailbox,
)
from .const import DOMAIN, EVENT_NEW_CONVERSATION, RECENT_PAGE_SIZE, STORAGE_VERSION
from .detection import NewConversationDetector

_LOGGER = logging.getLogger(__name__)

# Priority names as shipped by FreeScout (APP_PRIORITIES defaults).
# If an instance renamed its levels, the "urgent" count can read 0;
# this is documented in the README.
URGENT_PRIORITIES = "High,Urgent"
OPEN_STATUSES = "active,pending"


@dataclass
class MailboxData:
    """Counts for one mailbox."""

    mailbox: Mailbox
    counts: dict[str, int] = field(default_factory=dict)


@dataclass
class FreeScoutData:
    """All data fetched in one polling cycle."""

    mailboxes: dict[int, MailboxData] = field(default_factory=dict)


class FreeScoutCoordinator(DataUpdateCoordinator[FreeScoutData]):
    """Poll FreeScout, update counts and fire new-conversation events."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: FreeScoutClient,
        scan_interval: int,
        selected_mailboxes: list[int] | None,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
            config_entry=entry,
        )
        self._entry = entry
        self._client = client
        self._selected = set(selected_mailboxes) if selected_mailboxes else None
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.seen"
        )
        self._detector: NewConversationDetector | None = None

    async def _async_load_detector(self) -> NewConversationDetector:
        if self._detector is None:
            stored = await self._store.async_load()
            if stored and isinstance(stored.get("seen_ids"), list):
                seen = [i for i in stored["seen_ids"] if isinstance(i, int)]
                self._detector = NewConversationDetector(seen)
            else:
                self._detector = NewConversationDetector()
        return self._detector

    async def _async_counts(self, mailbox: Mailbox) -> MailboxData:
        active, pending, unassigned, urgent = await asyncio.gather(
            self._client.async_count_conversations(mailbox.id, status="active"),
            self._client.async_count_conversations(mailbox.id, status="pending"),
            self._client.async_count_conversations(
                mailbox.id, status=OPEN_STATUSES, assignedTo=""
            ),
            self._client.async_count_conversations(
                mailbox.id, status=OPEN_STATUSES, priority=URGENT_PRIORITIES
            ),
        )
        return MailboxData(
            mailbox=mailbox,
            counts={
                "active": active,
                "pending": pending,
                "unassigned": unassigned,
                "urgent": urgent,
            },
        )

    async def _async_update_data(self) -> FreeScoutData:
        try:
            mailboxes = await self._client.async_get_mailboxes()
            if self._selected is not None:
                mailboxes = [m for m in mailboxes if m.id in self._selected]
            recent = await self._client.async_get_recent_conversations(
                RECENT_PAGE_SIZE
            )
            per_mailbox = await asyncio.gather(
                *(self._async_counts(mailbox) for mailbox in mailboxes)
            )
        except FreeScoutAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except (FreeScoutConnectionError, FreeScoutApiError) as err:
            raise UpdateFailed(str(err)) from err

        if self._selected is not None:
            recent = [c for c in recent if c.mailbox_id in self._selected]

        detector = await self._async_load_detector()
        new_ids = detector.process([c.id for c in recent])
        await self._store.async_save({"seen_ids": detector.seen_ids})

        if new_ids:
            by_id = {c.id: c for c in recent}
            names = {m.id: m.name for m in mailboxes}
            for conversation_id in new_ids:
                conversation = by_id[conversation_id]
                self.hass.bus.async_fire(
                    EVENT_NEW_CONVERSATION,
                    {
                        "config_entry_id": self._entry.entry_id,
                        "conversation_id": conversation.id,
                        "number": conversation.number,
                        "mailbox_id": conversation.mailbox_id,
                        "mailbox_name": names.get(conversation.mailbox_id or -1),
                        "status": conversation.status,
                        "priority": conversation.priority_name,
                        "priority_id": conversation.priority_id,
                        "count_in_cycle": len(new_ids),
                    },
                )
            _LOGGER.debug("Fired %d new-conversation event(s)", len(new_ids))

        return FreeScoutData(
            mailboxes={data.mailbox.id: data for data in per_mailbox}
        )
