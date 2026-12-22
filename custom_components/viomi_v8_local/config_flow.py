# SPDX-License-Identifier: Apache-2.0
# Adapted from the household Viomi implementation; upstream MIT notice in LICENSE.
"""Fresh installation for the standalone domain; no legacy migration."""
import re
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_TOKEN, CONF_NAME, CONF_MODEL, CONF_MAC
from homeassistant.helpers.device_registry import format_mac
from miio import DeviceException
from miio.integrations.vacuum.viomi.viomivacuum import ViomiVacuum
from .const import DOMAIN

SCHEMA=vol.Schema({
    vol.Required(CONF_HOST):vol.All(str, vol.Match(r"^[A-Za-z0-9][A-Za-z0-9.:-]{0,253}$")),
    vol.Required(CONF_TOKEN):vol.All(str, vol.Match(r"^[0-9a-fA-F]{32}$"), lambda s: s.lower()),
    vol.Optional("auto_dashboard", default=True): bool,
    vol.Optional("sidebar", default=False): bool,
    vol.Optional(CONF_NAME,default="Viomi V8 Local"):str,
})

class ViomiFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION=1

    async def async_step_user(self, user_input=None):
        errors={}
        if user_input is not None:
            try:
                def probe():
                    robot=ViomiVacuum(user_input[CONF_HOST],user_input[CONF_TOKEN])
                    robot.retry_count=1
                    return robot.info()
                info=await self.hass.async_add_executor_job(probe)
                if info.model!="viomi.vacuum.v8":
                    errors["base"]="unsupported_model"
                else:
                    uid=format_mac(info.mac_address)
                    if not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}",uid,re.I):
                        raise ValueError("Invalid MAC")
                    await self.async_set_unique_id(uid)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(title=user_input[CONF_NAME],data={
                        **user_input, CONF_MODEL:info.model, CONF_MAC:uid})
            except (DeviceException,OSError,ValueError,TypeError,AttributeError):
                errors["base"]="cannot_connect"
        return self.async_show_form(step_id="user",data_schema=SCHEMA,errors=errors)
