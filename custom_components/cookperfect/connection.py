"""Hold the Bluetooth link to a CookPerfect receiver and publish its readings."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress

from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

from .const import (
    DOMAIN,
    RETRY_DELAY,
    SILENT_AFTER,
    STALE_AFTER,
    STATUS_UUID,
    TEMPERATURE_UUID,
)
from .parser import parse_battery_voltage, parse_temperatures

_LOGGER = logging.getLogger(__name__)


class CookPerfectConnection:
    """Connect to one receiver whenever it advertises and publish its readings."""

    def __init__(self, hass: HomeAssistant, address: str, name: str) -> None:
        self.address = address
        self.temperatures: tuple[float | None, ...] | None = None
        self.battery_voltage: int | None = None
        self._hass = hass
        self._name = name
        self._client: BleakClientWithServiceCache | None = None
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._listeners: set[Callable[[], None]] = set()
        self._cancel_callbacks: list[Callable[[], None]] = []
        self._cancel_stale: CALLBACK_TYPE | None = None
        self._cancel_silence: CALLBACK_TYPE | None = None

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(update)
        return lambda: self._listeners.discard(update)

    @callback
    def async_start(self) -> None:
        # async_register_callback skips advertisements whose data is unchanged, and
        # this receiver always sends the same one, so retries need every advertisement.
        self._cancel_callbacks = [
            bluetooth.async_register_advertisement_callback(
                self._hass, self._async_on_advertisement, self.address
            ),
            bluetooth.async_track_unavailable(
                self._hass, self._async_on_unavailable, self.address, connectable=True
            ),
        ]

    async def async_stop(self) -> None:
        for cancel in self._cancel_callbacks:
            cancel()
        self._cancel_callbacks.clear()
        if self._task is not None:
            self._task.cancel()
            await asyncio.wait([self._task])
        await self._async_disconnect()

    @callback
    def _async_on_advertisement(
        self, service_info: bluetooth.BluetoothServiceInfoBleak
    ) -> None:
        if (
            service_info.connectable
            and self._client is None
            and not self._lock.locked()
        ):
            self._task = self._hass.async_create_background_task(
                self._async_connect(service_info.device),
                f"{DOMAIN} connect {self.address}",
            )

    @callback
    def _async_on_unavailable(
        self, _service_info: bluetooth.BluetoothServiceInfoBleak
    ) -> None:
        # A connected receiver stops advertising, so Home Assistant reports it
        # unavailable while notifications keep arriving.
        if self._client is None and self._cancel_stale is None:
            self._async_publish(None)

    @callback
    def _async_on_disconnect(self, client: BleakClientWithServiceCache) -> None:
        if client is self._client:
            _LOGGER.debug("%s disconnected", self.address)
            self._client = None
            self._async_mark_stale_later()

    @callback
    def _async_mark_stale_later(self) -> None:
        # The link drops for a second or two at a time; readings stay until a reconnect has had time to happen.
        if self._cancel_stale is None:
            self._cancel_stale = async_call_later(
                self._hass, STALE_AFTER, self._async_on_stale
            )

    @callback
    def _async_on_stale(self, _now: object) -> None:
        self._cancel_stale = None
        self._async_publish(None)

    @callback
    def _async_cancel_stale(self) -> None:
        if self._cancel_stale is not None:
            self._cancel_stale()
            self._cancel_stale = None

    @callback
    def _async_watch_for_silence(self) -> None:
        self._async_cancel_silence()
        self._cancel_silence = async_call_later(
            self._hass, SILENT_AFTER, self._async_on_silence
        )

    @callback
    def _async_on_silence(self, _now: object) -> None:
        self._cancel_silence = None
        if self._client is None:
            return
        _LOGGER.debug("%s stopped sending temperatures, reconnecting", self.address)
        self._async_mark_stale_later()
        self._hass.async_create_background_task(
            self._async_drop_silent_client(self._client),
            f"{DOMAIN} drop silent {self.address}",
        )

    async def _async_drop_silent_client(
        self, client: BleakClientWithServiceCache
    ) -> None:
        with suppress(Exception):
            await client.disconnect()
        self._async_on_disconnect(client)

    @callback
    def _async_cancel_silence(self) -> None:
        if self._cancel_silence is not None:
            self._cancel_silence()
            self._cancel_silence = None

    @callback
    def _async_on_notify(
        self, _characteristic: BleakGATTCharacteristic, data: bytearray
    ) -> None:
        if self._client is None:
            return
        try:
            temperatures = parse_temperatures(data)
        except ValueError as err:
            _LOGGER.debug("Ignoring payload from %s: %s", self.address, err)
            return
        self._async_cancel_stale()
        self._async_watch_for_silence()
        self._async_publish(temperatures)

    @callback
    def _async_on_status(
        self, _characteristic: BleakGATTCharacteristic, data: bytearray
    ) -> None:
        self._async_update_status(data)

    @callback
    def _async_update_status(self, data: bytes | bytearray) -> None:
        if self._client is None:
            return
        try:
            voltage = parse_battery_voltage(data)
        except ValueError as err:
            _LOGGER.debug("Ignoring status from %s: %s", self.address, err)
            return
        _LOGGER.debug("%s status %s", self.address, data.hex())
        self.battery_voltage = voltage
        self._async_notify_listeners()

    @callback
    def _async_publish(self, temperatures: tuple[float | None, ...] | None) -> None:
        self.temperatures = temperatures
        if temperatures is None:
            self.battery_voltage = None
        self._async_notify_listeners()

    @callback
    def _async_notify_listeners(self) -> None:
        for update in tuple(self._listeners):
            update()

    async def _async_connect(self, device: BLEDevice) -> None:
        async with self._lock:
            if self._client is not None:
                return
            try:
                client = await establish_connection(
                    BleakClientWithServiceCache,
                    device,
                    self._name,
                    disconnected_callback=self._async_on_disconnect,
                )
                self._client = client
                self._async_watch_for_silence()
                # A read returns the last value from before the connection, however old,
                # so only notifications count as readings.
                await client.read_gatt_char(TEMPERATURE_UUID)
                await client.start_notify(TEMPERATURE_UUID, self._async_on_notify)
                await self._async_start_status(client)
                _LOGGER.debug("%s connected", self.address)
            except Exception:
                _LOGGER.debug("Connecting to %s failed", self.address, exc_info=True)
                await self._async_drop_client()
                self._async_mark_stale_later()
                await asyncio.sleep(RETRY_DELAY)

    async def _async_start_status(self, client: BleakClientWithServiceCache) -> None:
        # The temperatures must keep working on a receiver without a readable status.
        try:
            self._async_update_status(await client.read_gatt_char(STATUS_UUID))
            await client.start_notify(STATUS_UUID, self._async_on_status)
        except (BleakError, TimeoutError):
            _LOGGER.debug("No status from %s", self.address, exc_info=True)

    async def _async_disconnect(self) -> None:
        self._async_cancel_stale()
        self._async_cancel_silence()
        await self._async_drop_client()
        self._async_publish(None)

    async def _async_drop_client(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            for uuid in (TEMPERATURE_UUID, STATUS_UUID):
                with suppress(Exception):
                    await client.stop_notify(uuid)
            with suppress(Exception):
                await client.disconnect()
