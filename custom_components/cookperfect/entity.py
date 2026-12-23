"""Base entity for a CookPerfect receiver."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription

from .connection import CookPerfectConnection
from .const import DOMAIN


class CookPerfectEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        connection: CookPerfectConnection,
        title: str,
        description: EntityDescription,
    ) -> None:
        self.entity_description = description
        self._connection = connection
        self._attr_unique_id = f"{connection.address}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, connection.address)},
            connections={(CONNECTION_BLUETOOTH, connection.address)},
            manufacturer="CookPerfect",
            name=title,
        )

    @property
    def available(self) -> bool:
        return self._connection.temperatures is not None

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self._connection.async_add_listener(self.async_write_ha_state)
        )
