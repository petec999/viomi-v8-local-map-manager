# SPDX-License-Identifier: Apache-2.0
# Adapted from the household Viomi implementation; upstream MIT notice in LICENSE.
"""Basic, explicitly supported vacuum controls. No arbitrary raw/map commands."""
from homeassistant.components.vacuum import StateVacuumEntity,VacuumActivity,VacuumEntityFeature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from miio.integrations.vacuum.viomi.viomivacuum import ViomiVacuumSpeed
from .const import DOMAIN
from .telemetry import FANS

async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([ViomiVacuumEntity(hass.data[DOMAIN][entry.entry_id],entry)])

class ViomiVacuumEntity(CoordinatorEntity,StateVacuumEntity):
    _attr_supported_features=(VacuumEntityFeature.STATE|VacuumEntityFeature.START|
        VacuumEntityFeature.PAUSE|VacuumEntityFeature.STOP|VacuumEntityFeature.RETURN_HOME|
        VacuumEntityFeature.FAN_SPEED)
    _attr_fan_speed_list=list(FANS.values())

    def __init__(self,coordinator,entry):
        super().__init__(coordinator)
        self._attr_name=entry.data.get("name",entry.title)
        self._attr_unique_id=coordinator.uid
        self._attr_device_info=coordinator.device_info

    @property
    def activity(self):
        v=self.coordinator.data.get("activity")
        try:
            return VacuumActivity(v) if v else None
        except ValueError:
            return None

    @property
    def fan_speed(self):
        return self.coordinator.data.get("fan_speed")

    @property
    def extra_state_attributes(self):
        # Do not publish registry identifiers, even with cached legacy data.
        data=dict(self.coordinator.data or {})
        data.pop("device_mac", None)
        data["status"]=data.pop("activity",None)
        return data

    async def async_start(self):
        await self.coordinator.command(self.coordinator.device.start)

    async def async_pause(self):
        await self.coordinator.command(self.coordinator.device.pause)

    async def async_stop(self,**kwargs):
        await self.coordinator.command(self.coordinator.device.stop)

    async def async_return_to_base(self,**kwargs):
        await self.coordinator.command(self.coordinator.device.home)

    async def async_set_fan_speed(self,fan_speed,**kwargs):
        speeds={v:k for k,v in FANS.items()}
        if fan_speed not in speeds:
            raise HomeAssistantError("Unsupported Viomi fan speed")
        await self.coordinator.command(self.coordinator.device.set_fan_speed,ViomiVacuumSpeed(speeds[fan_speed]))

