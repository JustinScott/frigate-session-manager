"""Read-only shadow observation of Frigate MQTT activity.

No notification services, suppression action, persistence, or MQTT publishing.
"""
import logging
from time import monotonic

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN
from .shadow_capture import ShadowCollector

_LOGGER = logging.getLogger(__name__)
TOPICS = ("frigate/events", "frigate/reviews")
OCCUPANCY_ENTITIES = {
    "driveway": "binary_sensor.driveway_person_occupancy",
    "garage": "binary_sensor.garage_person_occupancy",
    "front_door": "binary_sensor.front_door_person_occupancy",
    "living_room": "binary_sensor.living_room_person_occupancy",
    "office": "binary_sensor.office_person_occupancy",
    "backyard": "binary_sensor.backyard_person_occupancy",
    "mom_s_room": "binary_sensor.mom_person_occupancy",
}


def occupancy_value(state):
    if state is None or state.state not in ("on", "off"):
        return None
    return state.state == "on"



async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    collector = ShadowCollector()
    unsubscribers = []

    for camera, entity_id in OCCUPANCY_ENTITIES.items():
        collector.observe_occupancy(camera, occupancy_value(hass.states.get(entity_id)), monotonic())

    @callback
    def on_occupancy(event):
        entity_id = event.data.get("entity_id")
        for camera, configured_entity in OCCUPANCY_ENTITIES.items():
            if entity_id == configured_entity:
                collector.observe_occupancy(
                    camera, occupancy_value(event.data.get("new_state")), monotonic()
                )
                break

    unsubscribers.append(
        async_track_state_change_event(hass, list(OCCUPANCY_ENTITIES.values()), on_occupancy)
    )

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

    def unload_subscriptions():
        collector.mark_unhealthy(monotonic())
        for unsubscribe in unsubscribers:
            unsubscribe()

    entry.async_on_unload(unload_subscriptions)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    entry.async_unload_callbacks()
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return True
