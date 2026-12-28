# SPDX-License-Identifier: Apache-2.0
# Adapted from the household Viomi implementation; upstream MIT notice in LICENSE.
"""Serialized local polling and basic vacuum controls, without map mutation."""
import asyncio
from pathlib import Path
from .operations import pending
from datetime import timedelta
import logging
import math
import time

from homeassistant.const import CONF_HOST, CONF_TOKEN, CONF_MAC
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from miio import DeviceException
from miio.integrations.vacuum.viomi.viomivacuum import ViomiVacuum

from .const import DOMAIN
from .telemetry import PoseFilter, CORE, EXTRA, decode, consumables, read_props

_LOGGER = logging.getLogger(__name__)
READ_ERRORS = (DeviceException, OSError, ValueError, TypeError, IndexError, KeyError, AttributeError)
# These were never reliable on stock 0017; do not probe arbitrary map methods.
OPTIONAL = tuple(k for k in EXTRA if k not in ("map_num", "cur_mapid"))
FAST_KEYS = frozenset(("activity", "error_code", "error_message", "error_hint",
                      "battery_level", "cleaning_time", "cleaned_area", "fan_speed"))


class ViomiCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, config_entry=entry, name=entry.title,
                         update_interval=timedelta(seconds=30), always_update=False)
        self.uid = entry.unique_id or entry.entry_id
        self.mac = entry.data[CONF_MAC].lower()
        self.device = ViomiVacuum(entry.data[CONF_HOST], entry.data[CONF_TOKEN])
        self.device.retry_count = 1
        self.io_lock = asyncio.Lock()
        self.ops_host = entry.data[CONF_HOST]
        self.ops_root = Path(hass.config.path("viomi-ops", self.mac.replace(":", "")))
        self.operating = False
        self.slow_at = -1e20
        self.slow = {}
        self.pose_filter = PoseFilter()
        self.device_info = DeviceInfo(identifiers={(DOMAIN, self.uid)},
                                      name=entry.title, manufacturer="Viomi",
                                      model="viomi.vacuum.v8")

    def _poll(self):
        data = decode(read_props(self.device, CORE))
        core_sampled_at = time.time()
        if (data["activity"] is None or data["battery_level"] is None
                or data["error_code"] is None):
            raise ValueError("Invalid core vacuum status")
        now = time.monotonic()
        if now-self.slow_at >= 300:
            extra = {}
            for key in OPTIONAL:
                try:
                    extra.update(read_props(self.device, (key,)))
                except READ_ERRORS:
                    continue
            slow = {k: v for k, v in decode(extra).items() if k not in FAST_KEYS}
            # Replace, rather than silently retain, missing optional data.
            slow.update(firmware=None, map_support="unverified",
                        map_id=None, map_count=None, saved_maps=None)
            try:
                fw = read_props(self.device, ("sw_info",)).get("sw_info")
                if isinstance(fw, str) and 0 < len(fw) <= 64:
                    slow["firmware"] = fw
                    if fw == "3.5.3_0017":
                        slow["map_support"] = "legacy_single_map"
            except READ_ERRORS:
                pass
            try:
                slow.update(consumables(self.device.send("get_consumables", [], retry_count=1)))
            except READ_ERRORS:
                pass
            try:
                dnd = self.device.dnd_status()
                slow.update(do_not_disturb="on" if dnd.enabled else "off",
                            do_not_disturb_start=str(dnd.start), do_not_disturb_end=str(dnd.end))
            except READ_ERRORS:
                pass
            self.slow = slow
            self.slow_at = now
        # These values are essential for capture eligibility; do not expose cached
        # five-minute values as current. Errors deliberately become unknown.
        current = {}
        for key in ("has_map", "is_charge"):
            try:
                current.update(read_props(self.device, (key,)))
            except READ_ERRORS:
                pass
        fresh = decode(current)
        data.update(self.slow)
        data.update(has_map=fresh["has_map"], charging=fresh["charging"],
                    position_x=None, position_y=None, position_heading=None,
                    position_sampled_at=None, position_source=None,
                    position_poll_interval=15 if data["activity"] in ("cleaning", "returning") else 30)
        if data["activity"] not in ("cleaning", "returning"):
            self.pose_filter.reset()
        else:
            try:
                point = self.device.get_current_position()
                if point is not None:
                    x, y = float(point.pos_x), float(point.pos_y)
                    if self.pose_filter.accept(x, y):
                        data.update(position_x=x, position_y=y, position_sampled_at=time.time(),
                                    position_source="get_curpos")
                        try:
                            angle = float(point.phi)
                            if math.isfinite(angle):
                                data["position_heading"] = angle
                        except (ValueError, TypeError, AttributeError):
                            pass
            except READ_ERRORS:
                pass
        data.update(poll_mode="single", sampled_at=core_sampled_at)
        return data

    async def _async_update_data(self):
        async with self.io_lock:
            try:
                data = await self.hass.async_add_executor_job(self._poll)
            except READ_ERRORS as err:
                raise UpdateFailed("Viomi local status unavailable") from err
            self.update_interval = timedelta(
                seconds=15 if data.get("activity") in ("cleaning", "returning") else 30)
            return data

    async def command(self, method, *args):
        safety = method in (self.device.stop, self.device.pause)
        if not safety and (self.operating or not self.last_update_success):
            raise HomeAssistantError("Viomi status unavailable")
        async with self.io_lock:
            if not safety and (self.operating or await self.hass.async_add_executor_job(pending, self.ops_root)):
                raise HomeAssistantError("Check Viomi operation or pending recovery")
            try:
                await self.hass.async_add_executor_job(method, *args)
            except READ_ERRORS as err:
                raise HomeAssistantError("Viomi local command failed") from err
            self.slow_at = -1e20
        await self.async_request_refresh()
