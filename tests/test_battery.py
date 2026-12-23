"""Receiver battery readings."""

import pytest
from bleak.exc import BleakError

from custom_components.cookperfect.const import STATUS_UUID

from .helpers import CONNECTED, advertise, battery, readings, setup, status_payload


async def test_battery_follows_status(hass, stack, establish, client):
    await setup(hass)
    assert battery(hass) == ("unavailable", "unavailable")
    await advertise(hass, stack)
    assert battery(hass) == ("2.9", "off")

    client.notify(status_payload(2201), STATUS_UUID)
    assert battery(hass) == ("2.201", "off")
    client.notify(status_payload(2200), STATUS_UUID)
    assert battery(hass) == ("2.2", "on")


async def test_malformed_status_is_ignored(hass, stack, establish, client):
    await setup(hass)
    await advertise(hass, stack)
    client.notify(bytes(15), STATUS_UUID)
    assert battery(hass) == ("2.9", "off")


@pytest.mark.parametrize("error", [BleakError("no status"), TimeoutError()])
async def test_temperatures_work_without_status(hass, stack, establish, client, error):
    client.values[STATUS_UUID] = error
    await setup(hass)
    await advertise(hass, stack)
    assert readings(hass) == CONNECTED
    assert battery(hass) == ("unknown", "unknown")
    client.disconnect.assert_not_awaited()
