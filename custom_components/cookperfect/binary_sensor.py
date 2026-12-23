"""Low battery indicator for a CookPerfect receiver."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CookPerfectConfigEntry
from .const import LOW_BATTERY_VOLTAGE
from .entity import CookPerfectEntity

LOW_BATTERY = BinarySensorEntityDescription(
    key="battery_low",
    device_class=BinarySensorDeviceClass.BATTERY,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CookPerfectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        [CookPerfectLowBattery(entry.runtime_data, entry.title, LOW_BATTERY)]
    )


class CookPerfectLowBattery(CookPerfectEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool | None:
        if (voltage := self._connection.battery_voltage) is None:
            return None
        return voltage <= LOW_BATTERY_VOLTAGE
