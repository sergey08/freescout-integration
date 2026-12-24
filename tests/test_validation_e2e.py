"""End-to-end validation against a mock FreeScout over real HTTP.

The real coordinator code runs here; only the Home Assistant plumbing
it imports (config entry, event bus, storage, coordinator base class)
is stubbed, with storage backed by a shared dict so a "restart" is a
new coordinator reading the same persisted seen IDs.

No external network: the mock listens on 127.0.0.1, ephemeral port.
See docs/VALIDATION.md for what this does and does not prove.
"""

from __future__ import annotations

import asyncio
import sys
import types
from typing import Any, Generic, TypeVar

import aiohttp
import pytest

# --- Minimal Home Assistant stubs, installed before importing the
# --- coordinator module (which imports homeassistant.* at top level).


class _ConfigEntryAuthFailed(Exception):
    pass


class _UpdateFailed(Exception):
    pass


class _Store:
    """In-memory stand-in for HA storage, shared across 'restarts'."""

    _data: dict[str, Any] = {}

    def __init__(self, hass: Any, version: int, key: str) -> None:
        self._key = key

    async def async_load(self) -> Any:
        return self._data.get(self._key)

    async def async_save(self, data: Any) -> None:
        self._data[self._key] = data


_T = TypeVar("_T")


class _DataUpdateCoordinator(Generic[_T]):
    def __init__(
        self,
        hass: Any,
        logger: Any,
        *,
        name: str,
        update_interval: Any,
        config_entry: Any,
    ) -> None:
        self.hass = hass
        self.name = name
        self.update_interval = update_interval
        self.config_entry = config_entry


def _install_ha_stubs() -> None:
    if "homeassistant" in sys.modules:
        return
    ha = types.ModuleType("homeassistant")
    config_entries = types.ModuleType("homeassistant.config_entries")
    config_entries.ConfigEntry = object  # type: ignore[attr-defined]
    core = types.ModuleType("homeassistant.core")
    core.HomeAssistant = object  # type: ignore[attr-defined]
    exceptions = types.ModuleType("homeassistant.exceptions")
    exceptions.ConfigEntryAuthFailed = _ConfigEntryAuthFailed  # type: ignore[attr-defined]
    helpers = types.ModuleType("homeassistant.helpers")
    storage = types.ModuleType("homeassistant.helpers.storage")
    storage.Store = _Store  # type: ignore[attr-defined]
    update_coordinator = types.ModuleType(
        "homeassistant.helpers.update_coordinator"
    )
    update_coordinator.DataUpdateCoordinator = _DataUpdateCoordinator  # type: ignore[attr-defined]
    update_coordinator.UpdateFailed = _UpdateFailed  # type: ignore[attr-defined]
    sys.modules.update(
        {
            "homeassistant": ha,
            "homeassistant.config_entries": config_entries,
            "homeassistant.core": core,
            "homeassistant.exceptions": exceptions,
            "homeassistant.helpers": helpers,
            "homeassistant.helpers.storage": storage,
            "homeassistant.helpers.update_coordinator": update_coordinator,
        }
    )


_install_ha_stubs()

from freescout import api as api_module  # noqa: E402
from freescout.api import FreeScoutAuthError, FreeScoutClient  # noqa: E402
from freescout.coordinator import FreeScoutCoordinator  # noqa: E402

from mock_freescout import API_KEY, MockFreeScout, RunningMock  # noqa: E402


class FakeBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def async_fire(self, event_type: str, data: dict[str, Any]) -> None:
        self.events.append((event_type, data))


class FakeHass:
    def __init__(self) -> None:
        self.bus = FakeBus()


class FakeEntry:
    def __init__(self, entry_id: str) -> None:
        self.entry_id = entry_id


def make_coordinator(
    hass: FakeHass,
    session: aiohttp.ClientSession,
    base_url: str,
    entry_id: str,
    api_key: str = API_KEY,
    selected: list[int] | None = None,
) -> FreeScoutCoordinator:
    client = FreeScoutClient(session, base_url, api_key)
    return FreeScoutCoordinator(
        hass,  # type: ignore[arg-type]
        FakeEntry(entry_id),  # type: ignore[arg-type]
        client,
        scan_interval=60,
        selected_mailboxes=selected,
    )


def run(coro: Any) -> Any:
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def _clean_storage() -> None:
    _Store._data.clear()


def test_client_validates_mailboxes_and_rejects_bad_key() -> None:
    async def scenario() -> None:
        mock = MockFreeScout()
        mock.seed_default()
        async with RunningMock(mock) as server, aiohttp.ClientSession() as s:
            client = FreeScoutClient(s, server.base_url, API_KEY)
            mailboxes = await client.async_get_mailboxes()
            assert [(m.id, m.name) for m in mailboxes] == [
                (1, "Support"),
                (2, "Sales"),
            ]

            bad = FreeScoutClient(s, server.base_url, "wrong-key")
            with pytest.raises(FreeScoutAuthError):
                await bad.async_get_mailboxes()

            # Folders endpoint shape (documented totalCount/activeCount).
            async with s.get(
                f"{server.base_url}/api/mailboxes/1/folders",
                headers={"X-FreeScout-API-Key": API_KEY},
            ) as response:
                assert response.status == 200
                payload = await response.json()
            folders = {
                f["name"]: f for f in payload["_embedded"]["folders"]
            }
            assert folders["Unassigned"]["totalCount"] == 3
            assert folders["Closed"]["totalCount"] == 1
            assert payload["page"]["totalElements"] == len(folders)

    run(scenario())


def test_counts_baseline_new_ticket_and_no_duplicates() -> None:
    async def scenario() -> None:
        mock = MockFreeScout()
        mock.seed_default()
        async with RunningMock(mock) as server, aiohttp.ClientSession() as s:
            hass = FakeHass()
            coordinator = make_coordinator(hass, s, server.base_url, "e1")

            # First cycle: baseline only, no events for existing tickets.
            data = await coordinator._async_update_data()
            assert hass.bus.events == []
            assert data.mailboxes[1].counts == {
                "active": 3,
                "pending": 2,
                "unassigned": 3,
                "urgent": 3,
            }
            assert data.mailboxes[2].counts == {
                "active": 1,
                "pending": 0,
                "unassigned": 0,
                "urgent": 0,
            }

            # Inject one new urgent ticket: exactly one minimal event.
            new = mock.add_conversation(
                mailbox_id=1, status="active", priority_id=4
            )
            data = await coordinator._async_update_data()
            assert len(hass.bus.events) == 1
            event_type, event = hass.bus.events[0]
            assert event_type == "freescout_new_conversation"
            assert event == {
                "config_entry_id": "e1",
                "conversation_id": new.id,
                "number": new.number,
                "mailbox_id": 1,
                "mailbox_name": "Support",
                "status": "active",
                "priority": "Urgent",
                "priority_id": 4,
                "count_in_cycle": 1,
            }
            # Subject/customer data from the API never reach the event.
            assert "Confidential" not in repr(event)
            assert "customer@example.org" not in repr(event)
            assert data.mailboxes[1].counts["active"] == 4

            # Next cycle without changes: no duplicate event.
            await coordinator._async_update_data()
            assert len(hass.bus.events) == 1

    run(scenario())


def test_restart_with_persisted_storage_does_not_realert() -> None:
    async def scenario() -> None:
        mock = MockFreeScout()
        mock.seed_default()
        async with RunningMock(mock) as server, aiohttp.ClientSession() as s:
            hass = FakeHass()
            first = make_coordinator(hass, s, server.base_url, "e2")
            await first._async_update_data()
            mock.add_conversation(mailbox_id=2, status="active")
            await first._async_update_data()
            assert len(hass.bus.events) == 1

            # Simulated HA restart: new coordinator, same entry/storage.
            hass_after = FakeHass()
            restarted = make_coordinator(hass_after, s, server.base_url, "e2")
            await restarted._async_update_data()
            assert hass_after.bus.events == []

            # And genuinely new tickets still alert after the restart.
            mock.add_conversation(mailbox_id=2, status="active")
            await restarted._async_update_data()
            assert len(hass_after.bus.events) == 1

    run(scenario())


def test_several_new_tickets_report_count_in_cycle() -> None:
    async def scenario() -> None:
        mock = MockFreeScout()
        mock.seed_default()
        async with RunningMock(mock) as server, aiohttp.ClientSession() as s:
            hass = FakeHass()
            coordinator = make_coordinator(hass, s, server.base_url, "e3")
            await coordinator._async_update_data()

            injected = [
                mock.add_conversation(mailbox_id=1, status="active")
                for _ in range(3)
            ]
            await coordinator._async_update_data()
            assert len(hass.bus.events) == 3
            assert {e["conversation_id"] for _, e in hass.bus.events} == {
                c.id for c in injected
            }
            assert all(
                e["count_in_cycle"] == 3 for _, e in hass.bus.events
            )

    run(scenario())


def test_selected_mailboxes_filter_counts_and_events() -> None:
    async def scenario() -> None:
        mock = MockFreeScout()
        mock.seed_default()
        async with RunningMock(mock) as server, aiohttp.ClientSession() as s:
            hass = FakeHass()
            coordinator = make_coordinator(
                hass, s, server.base_url, "e4", selected=[2]
            )
            data = await coordinator._async_update_data()
            assert set(data.mailboxes) == {2}

            mock.add_conversation(mailbox_id=1, status="active")
            await coordinator._async_update_data()
            assert hass.bus.events == []

    run(scenario())


def test_server_error_and_timeout_fail_cycle_without_events() -> None:
    async def scenario() -> None:
        mock = MockFreeScout()
        mock.seed_default()
        async with RunningMock(mock) as server, aiohttp.ClientSession() as s:
            hass = FakeHass()
            coordinator = make_coordinator(hass, s, server.base_url, "e5")
            await coordinator._async_update_data()

            # HTTP 500: the cycle fails as UpdateFailed (HA then marks
            # the sensors unavailable until the next successful poll;
            # no event fires and the seen set is untouched).
            mock.add_conversation(mailbox_id=1, status="active")
            mock.fail_status = 500
            with pytest.raises(_UpdateFailed):
                await coordinator._async_update_data()
            assert hass.bus.events == []

            # Recovery: the ticket created during the outage alerts once.
            mock.fail_status = None
            await coordinator._async_update_data()
            assert len(hass.bus.events) == 1
            await coordinator._async_update_data()
            assert len(hass.bus.events) == 1

            # Timeout: same UpdateFailed path, no crash, no event.
            mock.delay_seconds = 2.0
            original = api_module.REQUEST_TIMEOUT
            api_module.REQUEST_TIMEOUT = 0.2
            try:
                with pytest.raises(_UpdateFailed):
                    await coordinator._async_update_data()
            finally:
                api_module.REQUEST_TIMEOUT = original
                mock.delay_seconds = 0.0
            assert len(hass.bus.events) == 1

    run(scenario())


def test_auth_failure_during_polling_requests_reauth() -> None:
    async def scenario() -> None:
        mock = MockFreeScout()
        mock.seed_default()
        async with RunningMock(mock) as server, aiohttp.ClientSession() as s:
            hass = FakeHass()
            coordinator = make_coordinator(
                hass, s, server.base_url, "e6", api_key="revoked-key"
            )
            with pytest.raises(_ConfigEntryAuthFailed):
                await coordinator._async_update_data()
            assert hass.bus.events == []

    run(scenario())
