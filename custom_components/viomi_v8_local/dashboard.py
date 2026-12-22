# SPDX-License-Identifier: Apache-2.0
"""A read-only, integration-owned Lovelace view per opted-in config entry."""
import logging
from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.const import LOVELACE_DATA, MODE_YAML
from homeassistant.components.lovelace.dashboard import LovelaceConfig
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.json import cached_json_fragment

from . import panel_model as model
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
OWNED = DOMAIN + "_dashboards"
STATIC = "/viomi_v8_local_static"
MODULE = STATIC + "/viomi-native-map-card.js?v=0.2.0-beta.2"


async def register_static(hass):
    """Only serve packaged front-end code. Never expose the config directory."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(STATIC, str(Path(__file__).parent / "www"), False)
    ])


class RobotDashboard(LovelaceConfig):
    """Rebuild from the current registry on load, including renamed entities."""

    def __init__(self, hass, path, entry):
        super().__init__(hass, path, {
            "id": path, "title": entry.title, "mode": MODE_YAML,
            "icon": "mdi:robot-vacuum", "require_admin": True,
            "show_in_sidebar": entry.data.get("sidebar", False),
        })
        self.entry_id = entry.entry_id

    @property
    def mode(self):
        return MODE_YAML

    async def async_load(self, force=False):
        registry = er.async_get(self.hass)
        rows = [item.as_partial_dict for item in
                er.async_entries_for_config_entry(registry, self.entry_id)]
        try:
            return model.dashboard(model.discover(rows))
        except model.Refused:
            return {"title": "Viomi V8", "views": [{
                "title": "Robot", "path": "robot", "cards": [{
                    "type": "markdown",
                    "content": ("### Viomi V8\nCheck the vacuum, battery, saved floor "
                                "selector and both image entities. Enable missing entities "
                                "and reload this page. No commands are available here.")
                }]
            }]}

    async def async_json(self, force=False):
        return cached_json_fragment(await self.async_load(force))

    async def async_get_info(self):
        return {"mode": self.mode, "views": len((await self.async_load())["views"])}


def attach(hass, entry):
    # Older installs may already have their own storage dashboard.
    if not entry.data.get("auto_dashboard", False):
        return
    boards = hass.data.setdefault(OWNED, {})
    if entry.entry_id in boards:
        return
    dashboards = hass.data[LOVELACE_DATA].dashboards
    path = "viomi-v8"
    if path in dashboards or frontend.async_panel_exists(hass, path):
        path += "-" + entry.entry_id.lower()[-10:]
    if path in dashboards or frontend.async_panel_exists(hass, path):
        _LOGGER.warning("Dashboard paths in use. Existing panels were preserved")
        return
    board = RobotDashboard(hass, path, entry)
    if not boards:
        frontend.add_extra_js_url(hass, MODULE)
    dashboards[path] = board
    try:
        frontend.async_register_built_in_panel(
            hass, "lovelace", sidebar_title=entry.title, sidebar_icon="mdi:robot-vacuum",
            frontend_url_path=path, config={"mode": board.mode}, require_admin=True,
            show_in_sidebar=entry.data.get("sidebar", False))
    except ValueError:
        dashboards.pop(path)
        if not boards:
            frontend.remove_extra_js_url(hass, MODULE)
        _LOGGER.warning("Unable to register Viomi dashboard. Existing panels were preserved")
        return
    boards[entry.entry_id] = board
    _LOGGER.info("Viomi dashboard available at /%s/robot", path)


def detach(hass, entry):
    boards = hass.data.get(OWNED, {})
    board = boards.pop(entry.entry_id, None)
    if board is None:
        return
    dashboards = hass.data[LOVELACE_DATA].dashboards
    if dashboards.get(board.url_path) is board:
        dashboards.pop(board.url_path)
        frontend.async_remove_panel(hass, board.url_path)
    if not boards:
        frontend.remove_extra_js_url(hass, MODULE)
