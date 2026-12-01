"""Read-only shadow observation of Frigate MQTT activity.

No notification services, suppression action or MQTT publishing.
"""
import logging
from time import monotonic, time
from datetime import timedelta

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from .journal import Journal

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
    store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.journal")
    journal = Journal()
    try:
        journal.restore(await store.async_load(), time())
    except Exception:
        _LOGGER.exception("Could not restore shadow journal")
    runtime = {"collector": collector, "journal": journal, "availability": "unknown", "store": store}
    previous = {}

    def record(camera, source, now, **details):
        session = collector.manager.camera(camera).session
        session.tick(now)
        started = session.started
        old = previous.get(camera)
        classification = ("NEW_SESSION" if started is not None and started != old
                          else "CONTINUE_SESSION" if started is not None
                          else "END_SESSION" if old is not None else "IDLE")
        previous[camera] = started
        if source == "tick" and classification != "END_SESSION":
            return
        journal.append({"at": time(), "camera": camera, "source": source,
                        "classification": classification, "occupancy": session.occupancy,
                        "tracks": len(session.tracks), **details})
        store.async_delay_save(lambda: journal.export(time()), 10)
        _LOGGER.debug("Frigate classification camera=%s source=%s classification=%s",
                      camera, source, classification)

    @callback
    def tick(_):
        now = monotonic()
        for camera in list(collector.manager.cameras):
            record(camera, "tick", now)

    async def on_availability(message):
        value = message.payload
        runtime["availability"] = value if value in ("online", "offline") else "unknown"
        journal.append({"at": time(), "source": "availability", "status": runtime["availability"]})
        store.async_delay_save(lambda: journal.export(time()), 10)


    for camera, entity_id in OCCUPANCY_ENTITIES.items():
        collector.observe_occupancy(camera, occupancy_value(hass.states.get(entity_id)), monotonic())
        record(camera, "startup", monotonic())

    @callback
    def on_occupancy(event):
        entity_id = event.data.get("entity_id")
        for camera, configured_entity in OCCUPANCY_ENTITIES.items():
            if entity_id == configured_entity:
                collector.observe_occupancy(
                    camera, occupancy_value(event.data.get("new_state")), monotonic()
                )
                record(camera, "occupancy", monotonic())
                break

    unsubscribers.append(
        async_track_state_change_event(hass, list(OCCUPANCY_ENTITIES.values()), on_occupancy)
    )

    async def on_message(message):
        observation = collector.ingest(message.topic, message.payload, monotonic())
        if observation.camera is not None:
            record(observation.camera, message.topic, monotonic(),
                   accepted=observation.accepted, advice=observation.decision.value)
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
        unsubscribers.append(await mqtt.async_subscribe(hass, "frigate/available", on_availability, qos=0))
        unsubscribers.append(async_track_time_interval(hass, tick, timedelta(seconds=5)))
    except Exception:
        for unsubscribe in unsubscribers:
            unsubscribe()
        _LOGGER.exception("Could not subscribe to Frigate shadow topics")
        return False

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime

    def unload_subscriptions():
        collector.mark_unhealthy(monotonic())
        for unsubscribe in unsubscribers:
            unsubscribe()

    entry.async_on_unload(unload_subscriptions)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    entry.async_unload_callbacks()
    runtime = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if runtime:
        await runtime["store"].async_save(runtime["journal"].export(time()))
    return True
