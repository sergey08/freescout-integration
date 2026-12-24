"""The FreeScout integration.

Read-only polling of a FreeScout instance: per-mailbox ticket counters
and a ``freescout_new_conversation`` event for every genuinely new
ticket, so automations can announce it (for example by voice on a
phone). Nothing is ever written back to FreeScout.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FreeScoutClient
from .const import (
    CONF_API_KEY,
    CONF_MAILBOXES,
    CONF_SCAN_INTERVAL,
    CONF_URL,
    DEFAULT_SCAN_INTERVAL,
)
from .coordinator import FreeScoutCoordinator

PLATFORMS = [Platform.SENSOR]

type FreeScoutConfigEntry = ConfigEntry[FreeScoutCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: FreeScoutConfigEntry) -> bool:
    """Set up FreeScout from a config entry."""
    client = FreeScoutClient(
        async_get_clientsession(hass),
        entry.data[CONF_URL],
        entry.data[CONF_API_KEY],
    )
    selected = entry.options.get(CONF_MAILBOXES) or None
    coordinator = FreeScoutCoordinator(
        hass,
        entry,
        client,
        scan_interval=int(
            entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        ),
        selected_mailboxes=[int(m) for m in selected] if selected else None,
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_options_updated(
    hass: HomeAssistant, entry: FreeScoutConfigEntry
) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FreeScoutConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
