"""Temperature sensors for a CookPerfect receiver."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from operator import itemgetter

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CookPerfectConfigEntry
from .entity import CookPerfectEntity
from .parser import AMBIENT_INDEX, NEEDLE_COUNT, core_temperature


@dataclass(frozen=True, kw_only=True)
class CookPerfectSensorDescription(SensorEntityDescription):
    value_fn: Callable[[tuple[float | None, ...]], float | None]


SENSORS = (
    CookPerfectSensorDescription(
        key="core",
        translation_key="core_temperature",
        value_fn=core_temperature,
    ),
    CookPerfectSensorDescription(
        key="ambient",
        translation_key="ambient_temperature",
        value_fn=itemgetter(AMBIENT_INDEX),
    ),
    *(
        CookPerfectSensorDescription(
            key=f"needle_{index + 1}",
            translation_key=f"needle_{index + 1}",
            entity_category=EntityCategory.DIAGNOSTIC,
            value_fn=itemgetter(index),
        )
        for index in range(NEEDLE_COUNT)
    ),
)

BATTERY_VOLTAGE = SensorEntityDescription(
    key="battery_voltage",
    translation_key="battery_voltage",
    device_class=SensorDeviceClass.VOLTAGE,
    entity_category=EntityCategory.DIAGNOSTIC,
    native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
    suggested_unit_of_measurement=UnitOfElectricPotential.VOLT,
    suggested_display_precision=2,
    state_class=SensorStateClass.MEASUREMENT,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CookPerfectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    connection = entry.runtime_data
    async_add_entities(
        [
            *(
                CookPerfectSensor(connection, entry.title, description)
                for description in SENSORS
            ),
            CookPerfectBatteryVoltage(connection, entry.title, BATTERY_VOLTAGE),
        ]
    )


class CookPerfectSensor(CookPerfectEntity, SensorEntity):
    entity_description: CookPerfectSensorDescription
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    @property
    def native_value(self) -> float | None:
        if (temperatures := self._connection.temperatures) is None:
            return None
        return self.entity_description.value_fn(temperatures)


class CookPerfectBatteryVoltage(CookPerfectEntity, SensorEntity):
    @property
    def native_value(self) -> int | None:
        return self._connection.battery_voltage
