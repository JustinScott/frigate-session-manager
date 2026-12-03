"""UI setup for read-only Frigate shadow observation."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import DOMAIN


class FrigateSessionManagerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Frigate Session Manager (Shadow)", data={})
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ReceiptOptionsFlow()


class ReceiptOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        key = "receipt_device_id"
        current = self.config_entry.options.get(key)
        field = vol.Optional(key, description={"suggested_value": current}) if current else vol.Optional(key)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                field: selector.DeviceSelector(
                    selector.DeviceSelectorConfig(integration="mobile_app")
                )
            }),
        )
