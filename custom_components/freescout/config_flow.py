"""Config flow for the FreeScout integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    FreeScoutApiError,
    FreeScoutAuthError,
    FreeScoutClient,
    FreeScoutConnectionError,
    normalize_base_url,
)
from .const import (
    CONF_API_KEY,
    CONF_MAILBOXES,
    CONF_SCAN_INTERVAL,
    CONF_URL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)


async def _async_validate(
    hass: HomeAssistant, url: str, api_key: str
) -> str | None:
    """Validate URL + key against the API; return an error key or None."""
    try:
        base_url = normalize_base_url(url)
    except ValueError:
        return "invalid_url"
    client = FreeScoutClient(async_get_clientsession(hass), base_url, api_key)
    try:
        await client.async_get_mailboxes()
    except FreeScoutAuthError:
        return "invalid_auth"
    except FreeScoutConnectionError:
        return "cannot_connect"
    except FreeScoutApiError:
        return "unknown"
    return None


class FreeScoutConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for FreeScout."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step: instance URL and personal API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await _async_validate(
                self.hass, user_input[CONF_URL], user_input[CONF_API_KEY]
            )
            if error is None:
                base_url = normalize_base_url(user_input[CONF_URL])
                await self.async_set_unique_id(base_url)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"FreeScout ({base_url})",
                    data={
                        CONF_URL: base_url,
                        CONF_API_KEY: user_input[CONF_API_KEY],
                    },
                )
            errors["base"] = error

        schema = vol.Schema(
            {
                vol.Required(CONF_URL): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
                ),
                vol.Required(CONF_API_KEY): selector.TextSelector(
                    selector.TextSelectorConfig(
                        type=selector.TextSelectorType.PASSWORD
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders={"example_url": "https://support.example.org"},
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> FreeScoutOptionsFlow:
        """Return the options flow."""
        return FreeScoutOptionsFlow(config_entry)


class FreeScoutOptionsFlow(config_entries.OptionsFlow):
    """Options: polling interval and which mailboxes to watch."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the options step."""
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data={
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_MAILBOXES: [
                        str(m) for m in user_input.get(CONF_MAILBOXES, [])
                    ],
                },
            )

        mailbox_options: list[selector.SelectOptionDict] = []
        client = FreeScoutClient(
            async_get_clientsession(self.hass),
            self._entry.data[CONF_URL],
            self._entry.data[CONF_API_KEY],
        )
        try:
            mailboxes = await client.async_get_mailboxes()
            mailbox_options = [
                selector.SelectOptionDict(value=str(m.id), label=m.name)
                for m in mailboxes
            ]
        except Exception:  # noqa: BLE001 - options must still open offline
            mailbox_options = []

        current_interval = self._entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        current_mailboxes = [
            str(m) for m in self._entry.options.get(CONF_MAILBOXES, [])
        ]

        schema_dict: dict[Any, Any] = {
            vol.Required(
                CONF_SCAN_INTERVAL, default=current_interval
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_SCAN_INTERVAL,
                    max=MAX_SCAN_INTERVAL,
                    step=5,
                    unit_of_measurement="s",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
        }
        if mailbox_options:
            schema_dict[
                vol.Optional(CONF_MAILBOXES, default=current_mailboxes)
            ] = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=mailbox_options,
                    multiple=True,
                    mode=selector.SelectSelectorMode.LIST,
                )
            )

        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(schema_dict)
        )
