# SPDX-License-Identifier: Apache-2.0
# Adapted from the household Viomi implementation; upstream MIT notice in LICENSE.
from homeassistant.const import Platform
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN
from . import dashboard as ui
from .coordinator import ViomiCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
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
    ui.attach(hass, entry)
    return True

async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        ui.detach(hass, entry)
        hass.data[DOMAIN].pop(entry.entry_id, None)
        return True
    return False


async def async_setup(hass, config):
    from homeassistant.components import websocket_api
    from homeassistant.helpers import entity_registry
    try:
        import probatio as schema
    except ImportError:
        import voluptuous as schema
    from . import operations
    from .telemetry import read_props

    @websocket_api.websocket_command({
        schema.Required("type"): DOMAIN + "/operate",
        schema.Required("entity_id"): str,
        schema.Required("action"): str,
        schema.Optional("active"): str,
        schema.Optional("floor"): str,
        schema.Optional("ticket"): str,
        schema.Optional("confirmed"): bool,
        schema.Optional("rooms"): list,
    })
    @websocket_api.require_admin
    @websocket_api.async_response
    async def handle(hass, connection, msg):
        row = entity_registry.async_get(hass).async_get(msg["entity_id"])
        coord = row and hass.data.get(DOMAIN, {}).get(row.config_entry_id)
        if (not coord or row.platform != DOMAIN or row.disabled_by is not None
                or not msg["entity_id"].startswith("vacuum.") or row.unique_id != coord.uid
                or coord.operating or not coord.last_update_success):
            connection.send_error(msg["id"], "unavailable", "Vacuum busy or unavailable")
            return
        coord.operating = True
        try:
            async with coord.io_lock:
                request = dict(msg, user=connection.user.id)
                result = await hass.async_add_executor_job(operations.operate, coord, request, read_props)
            connection.send_result(msg["id"], result)
        except operations.Refused as exc:
            connection.send_error(msg["id"], "refused", str(exc))
        except Exception:
            connection.send_error(msg["id"], "unknown", "Check robot and bridge journal before retrying")
        finally:
            coord.operating = False
            if msg["action"] != "inspect":
                coord.slow_at = -1e20
                await coord.async_request_refresh()

    await ui.register_static(hass)
    websocket_api.async_register_command(hass, handle)
    return True
