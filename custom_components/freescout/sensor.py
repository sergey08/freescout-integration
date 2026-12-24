"""Sensor platform for the FreeScout integration."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import FreeScoutConfigEntry
from .const import DOMAIN
from .coordinator import FreeScoutCoordinator


@dataclass(frozen=True, kw_only=True)
class FreeScoutSensorDescription(SensorEntityDescription):
    """Describes a FreeScout counter sensor."""

    count_key: str


SENSOR_DESCRIPTIONS: tuple[FreeScoutSensorDescription, ...] = (
    FreeScoutSensorDescription(
        key="active",
        count_key="active",
        translation_key="active",
        icon="mdi:ticket-outline",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    FreeScoutSensorDescription(
        key="pending",
        count_key="pending",
        translation_key="pending",
        icon="mdi:ticket-confirmation-outline",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    FreeScoutSensorDescription(
        key="unassigned",
        count_key="unassigned",
        translation_key="unassigned",
        icon="mdi:ticket-account",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    FreeScoutSensorDescription(
        key="urgent",
        count_key="urgent",
        translation_key="urgent",
        icon="mdi:ticket-alert-outline",
        state_class=SensorStateClass.MEASUREMENT,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeScoutConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up FreeScout sensors from a config entry."""
    coordinator = entry.runtime_data
    entities: list[FreeScoutSensor] = []
    for mailbox_id, mailbox_data in coordinator.data.mailboxes.items():
        for description in SENSOR_DESCRIPTIONS:
            entities.append(
                FreeScoutSensor(
                    coordinator,
                    entry,
                    mailbox_id,
                    mailbox_data.mailbox.name,
                    description,
                )
            )
    async_add_entities(entities)


class FreeScoutSensor(CoordinatorEntity[FreeScoutCoordinator], SensorEntity):
    """A ticket counter for one FreeScout mailbox."""

    entity_description: FreeScoutSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: FreeScoutCoordinator,
        entry: FreeScoutConfigEntry,
        mailbox_id: int,
        mailbox_name: str,
        description: FreeScoutSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._mailbox_id = mailbox_id
        self._attr_unique_id = f"{entry.entry_id}_{mailbox_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{mailbox_id}")},
            name=f"FreeScout {mailbox_name}",
            manufacturer="FreeScout",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> int | None:
        """Return the current count, or None if the mailbox vanished."""
        mailbox_data = self.coordinator.data.mailboxes.get(self._mailbox_id)
        if mailbox_data is None:
            return None
        return mailbox_data.counts.get(self.entity_description.count_key)
