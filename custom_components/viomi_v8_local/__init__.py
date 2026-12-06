# SPDX-License-Identifier: Apache-2.0
# Adapted from the household Viomi implementation; upstream MIT notice in LICENSE.
from homeassistant.const import Platform
from .const import DOMAIN
from .coordinator import ViomiCoordinator

PLATFORMS = [Platform.VACUUM, Platform.SENSOR, Platform.IMAGE, Platform.SELECT]

async def async_setup_entry(hass, entry):
    coordinator = ViomiCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise
    return True

async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id, None)
        return True
    return False
