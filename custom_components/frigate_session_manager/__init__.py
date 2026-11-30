"""Read-only shadow observation of Frigate MQTT activity.

No notification services, suppression action, persistence, or MQTT publishing.
"""
import logging
from time import monotonic

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .shadow_capture import ShadowCollector

_LOGGER = logging.getLogger(__name__)
TOPICS = ("frigate/events", "frigate/reviews")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    collector = ShadowCollector()
    unsubscribers = []

    async def on_message(message):
        observation = collector.ingest(message.topic, message.payload, monotonic())
        if not observation.accepted and observation.reason == "invalid_payload":
            _LOGGER.warning("Invalid Frigate shadow message on %s", message.topic)
        _LOGGER.debug(
            "Frigate shadow topic=%s camera=%s accepted=%s decision=%s reason=%s",
            observation.topic, observation.camera, observation.accepted,
            observation.decision.value, observation.reason,
        )

    try:
        for topic in TOPICS:
            unsubscribers.append(
                await mqtt.async_subscribe(hass, topic, on_message, qos=0)
            )
    except Exception:
        for unsubscribe in unsubscribers:
            unsubscribe()
        _LOGGER.exception("Could not subscribe to Frigate shadow topics")
        return False

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = collector

    async def async_unload_subscriptions():
        for unsubscribe in unsubscribers:
            unsubscribe()

    entry.async_on_unload(async_unload_subscriptions)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    entry.async_unload_callbacks()
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return True
