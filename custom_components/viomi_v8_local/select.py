# SPDX-License-Identifier: Apache-2.0
"""Select a saved archive for display only. Never command the vacuum."""
from pathlib import Path
from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from . import native_floors as floors

async def async_setup_entry(hass,entry,async_add_entities):
    coordinator=hass.data[DOMAIN][entry.entry_id]
    async_add_entities([ViomiFloorSelect(hass,coordinator)],update_before_add=True)

class ViomiFloorSelect(SelectEntity):
    _attr_has_entity_name=True
    _attr_name="Saved floor to view (archive only)"
    _attr_should_poll=True
    _attr_options=[floors.NONE]
    _attr_available=True

    def __init__(self,hass,coordinator):
        self._attr_unique_id=coordinator.uid+"_floor_view"
        self._attr_device_info=coordinator.device_info
        self._config_dir=Path(hass.config.path())
        self._mac=coordinator.mac
        self._view=floors.view_for(coordinator)
        self._selection_request=0

    @property
    def current_option(self):
        return self._view.selected

    async def async_update(self):
        try:
            names=await self.hass.async_add_executor_job(floors.list_slots,self._config_dir,self._mac)
        except floors.READ_ERRORS:
            self._attr_options=[floors.NONE]
            self._attr_available=False
            self._view.choose(floors.NONE)
            return
        self._attr_options=[floors.NONE,*names]
        self._attr_available=True
        if self._view.selected not in self._attr_options:
            self._view.choose(floors.NONE)

    async def async_select_option(self,option):
        self._selection_request+=1
        request=self._selection_request
        if option==floors.NONE:
            self._view.choose(option)
            self.async_write_ha_state()
            return
        if not self.available or option not in self.options:
            raise HomeAssistantError("Unknown saved floor")
        try:
            await self.hass.async_add_executor_job(floors.read_saved,self._config_dir,self._mac,option)
        except floors.READ_ERRORS as err:
            raise HomeAssistantError("Saved floor archive is unavailable or invalid") from err
        if request!=self._selection_request:
            return  # A newer selection request superseded this one.
        if not self.available or option not in self.options:
            raise HomeAssistantError("Saved floor catalog changed; retry")
        self._view.choose(option)
        self.async_write_ha_state()
