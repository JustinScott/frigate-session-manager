"""Read-only shadow observation of Frigate MQTT activity.

No notification services, suppression action or MQTT publishing.
"""
import logging
from math import isfinite
from time import monotonic, time
from datetime import timedelta
from uuid import uuid4

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from .journal import Journal, session_transition

from .const import DOMAIN
from .shadow_capture import ShadowCollector
from .receipt_shadow import ReceiptShadow, confirm_session
from .comparison import Comparison

_LOGGER = logging.getLogger(__name__)
TOPICS = ("frigate/events", "frigate/reviews")
RESET_TIMEOUT_ENTITY = "input_number.frigate_activity_reset_timeout"
OCCUPANCY_ENTITIES = {
    "driveway": "binary_sensor.driveway_person_occupancy",
    "garage": "binary_sensor.garage_person_occupancy",
    "front_door": "binary_sensor.front_door_person_occupancy",
    "living_room": "binary_sensor.living_room_person_occupancy",
    "office": "binary_sensor.office_person_occupancy",
    "backyard": "binary_sensor.backyard_person_occupancy",
    "mom_s_room": "binary_sensor.mom_person_occupancy",
}


def reset_timeout_value(state):
    """Read the same positive seconds setting as the live HA lock reset."""
    if state is None:
        return None
    try:
        value = float(state.state)
    except (TypeError, ValueError):
        return None
    return value if isfinite(value) and value > 0 else None


def occupancy_value(state):
    if state is None or state.state not in ("on", "off"):
        return None
    return state.state == "on"



def resolve_receipt_device(registry, selected_id):
    """Translate a device selector registry ID into the mobile app event ID."""
    if not selected_id:
        return None
    device = registry.async_get(selected_id)
    identifiers = {value for domain, value in device.identifiers
                   if domain == "mobile_app" and value} if device else set()
    # Empty string rejects every receipt if a configured device cannot resolve.
    return next(iter(identifiers)) if len(identifiers) == 1 else ""


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    collector = ShadowCollector()
    reset_timeout = reset_timeout_value(hass.states.get(RESET_TIMEOUT_ENTITY))
    if reset_timeout is None:
        _LOGGER.warning("Frigate reset timeout helper unavailable; retaining shadow default until valid")
    else:
        collector.manager.timeout = reset_timeout
    unsubscribers = []
    store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.journal")
    journal = Journal()
    try:
        journal.restore(await store.async_load(), time())
    except Exception:
        _LOGGER.exception("Could not restore shadow journal")
    runtime = {"collector": collector, "journal": journal, "availability": "unknown", "store": store,
               "receipt_shadow": ReceiptShadow(), "comparison": Comparison()}
    comparison_store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.comparison")
    try:
        runtime["comparison"].restore(await comparison_store.async_load())
    except Exception:
        _LOGGER.exception("Could not restore shadow comparison history")
    runtime["comparison_store"] = comparison_store
    receipt_store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.receipts")
    receipts = runtime["receipt_shadow"]
    receipts.expected_device = resolve_receipt_device(dr.async_get(hass), entry.options.get("receipt_device_id"))
    try:
        receipts.restore(await receipt_store.async_load(), time())
    except Exception:
        _LOGGER.exception("Could not restore receipt history; observation coverage incomplete")
        receipts.gaps.append({"from": None, "to": time(), "reason": "restore_failed"})
    runtime["receipt_store"] = receipt_store
    previous = {}
    session_epoch = uuid4().hex
    connected = False

    def save_comparison():
        comparison_store.async_delay_save(lambda: runtime["comparison"].export(), 10)

    def save_receipts():
        receipts.last_seen = time()
        receipt_store.async_delay_save(lambda: receipts.export(time()), 10)

    def session_token(camera):
        state = collector.manager.cameras.get(camera)
        if state is None:
            return ""
        state.session.tick(monotonic())
        return f"{session_epoch}:{state.session.started}" if state.session.started is not None else ""

    last_heartbeat = time()

    def record(camera, source, now, **details):
        row = session_transition(collector.manager.camera(camera), previous, camera, source, now, time(), **details)
        if row is None:
            return
        if journal.append(row):
            store.async_delay_save(lambda: journal.export(time()), 10)
        _LOGGER.debug("Frigate classification camera=%s source=%s classification=%s",
                      camera, source, row['classification'])

    @callback
    def tick(_):
        nonlocal last_heartbeat
        if time() - last_heartbeat >= 60:
            last_heartbeat = time()
            save_receipts()
        now = monotonic()
        for camera in list(collector.manager.cameras):
            record(camera, "tick", now)

    def refresh_health():
        now = monotonic()
        ready = connected and runtime["availability"] == "online"
        for camera, entity_id in OCCUPANCY_ENTITIES.items():
            state = collector.manager.camera(camera)
            if not ready:
                state.session.set_health(False, now)
            elif not state.session.healthy:
                # Start fresh, including any adapter fault/history from the outage.
                collector.manager.cameras.pop(camera)
                state = collector.manager.camera(camera)
                state.session.set_health(True, now)
                state.occupancy(occupancy_value(hass.states.get(entity_id)), now)
            record(camera, "availability", now)

    @callback
    def on_connection(value):
        nonlocal connected
        if connected != value:
            connected = value
            runtime["availability"] = "unknown"
            refresh_health()

    async def on_availability(message):
        value = message.payload
        runtime["availability"] = value if connected and value in ("online", "offline") else "unknown"
        refresh_health()
        journal.append({"at": time(), "source": "availability", "status": runtime["availability"]})
        store.async_delay_save(lambda: journal.export(time()), 10)


    for camera, entity_id in OCCUPANCY_ENTITIES.items():
        collector.observe_occupancy(camera, occupancy_value(hass.states.get(entity_id)), monotonic())
        record(camera, "startup", monotonic())

    @callback
    def on_timeout_change(event):
        new_timeout = reset_timeout_value(event.data.get("new_state"))
        if new_timeout is None:
            _LOGGER.warning("Ignoring invalid Frigate reset timeout helper state")
            return
        collector.manager.timeout = new_timeout
        for camera_state in collector.manager.cameras.values():
            camera_state.session.timeout = new_timeout

    unsubscribers.append(async_track_state_change_event(
        hass, [RESET_TIMEOUT_ENTITY], on_timeout_change
    ))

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

    @callback
    def on_notification_attempt(event):
        # An explicit, uniquely tagged attempt from a notification script.
        # Associate the attempt with the current shadow session.
        data = dict(event.data)
        camera = data.get("camera")
        if isinstance(camera, str) and camera in OCCUPANCY_ENTITIES:
            data["session_id"] = session_token(camera)
        receipts.observe_attempt(data)
        runtime["comparison"].attempt(data)
        save_comparison()
        save_receipts()

    @callback
    def on_notification_submitted(event):
        receipts.observe_submission(event.data)
        save_receipts()

    @callback
    def on_notification_receipt(event):
        # Android Companion App event; unmatched receipts are counted.
        if receipts.observe_receipt(event.data):
            attempt = receipts.attempts[event.data["receipt_attempt_id"]]
            if isinstance(attempt.camera, str) and attempt.camera in OCCUPANCY_ENTITIES and attempt.session_id:
                token = session_token(attempt.camera)
                attempt.receipt_session = ("same" if token == attempt.session_id
                                           else "different_or_expired")
                now = monotonic()
                state = collector.manager.camera(attempt.camera)
                if confirm_session(attempt, state, token, now):
                    record(attempt.camera, "verified_initial_receipt", now)
            else:
                attempt.receipt_session = "unknown"
        save_receipts()

    @callback
    def on_comparison_candidate(event):
        # Fired by the production automation immediately before its lock check.
        # Reading the lock asynchronously from MQTT would introduce a race.
        data = event.data
        camera = data.get("camera")
        if camera not in OCCUPANCY_ENTITIES:
            return
        now = monotonic()
        state = collector.manager.camera(camera)
        advice = state.advise(now).value
        if runtime["comparison"].capture(data, advice, session_token(camera)):
            save_comparison()

    unsubscribers.append(hass.bus.async_listen(
        "frigate_session_comparison_candidate", on_comparison_candidate))
    unsubscribers.append(hass.bus.async_listen(
        "phone_notification_attempt", on_notification_attempt))
    unsubscribers.append(hass.bus.async_listen(
        "phone_notification_submitted", on_notification_submitted))
    unsubscribers.append(hass.bus.async_listen(
        "mobile_app_notification_received", on_notification_receipt))

    try:
        unsubscribers.append(mqtt.async_subscribe_connection_status(hass, on_connection))
        on_connection(mqtt.is_connected(hass))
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
    save_receipts()

    def unload_subscriptions():
        collector.mark_unhealthy(monotonic())
        for unsubscribe in unsubscribers:
            unsubscribe()

    async def update_options(hass, updated_entry):
        receipts.expected_device = resolve_receipt_device(dr.async_get(hass), updated_entry.options.get("receipt_device_id"))

    entry.async_on_unload(entry.add_update_listener(update_options))
    entry.async_on_unload(unload_subscriptions)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    entry.async_unload_callbacks()
    runtime = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if runtime:
        await runtime["store"].async_save(runtime["journal"].export(time()))
        await runtime["comparison_store"].async_save(runtime["comparison"].export())
        runtime["receipt_shadow"].last_seen = time()
        await runtime["receipt_store"].async_save(runtime["receipt_shadow"].export(time()))
    return True
