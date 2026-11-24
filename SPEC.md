# Specification — Frigate Session Manager

**Status:** Initial architecture baseline, 2026-11-24. Unverified implementation details are marked for investigation.

## 1. Goal and invariants

Provide one activity session per camera for continuous related activity; suppress repetitive notifications while maintaining **fail-open security notification behavior**.

Invariants:

1. Frigate and the existing notification path must still function if this integration is disabled, unavailable, restarted, or misconfigured.
2. Only a **positive, sufficiently reliable** redundant decision may suppress a notification. Unknown, timeout, error, stale/unreliable state, and missing response mean **allow**.
3. Notification delivery, enrichment, recipient selection, and delivery retries remain outside the integration.
4. Object identities are Frigate tracking IDs, **not** persistent human identities.
5. Production behavior must not be modified without a tested rollback and explicit approval.
6. State and diagnostic history must be bounded; logging failure must not block event handling.

## 2. v1 behavioral model

- Sessions are **camera-level**, not person-level.
- Maintain per-camera active/inactive/uncertain state, start time, last credible activity, occupancy/vacancy timing, relevant review IDs, bounded object tracks, observed zones, and notification-related redundancy marker as strictly needed.
- Consume `frigate/reviews` for alert classification and review context; consume `frigate/events` for individual object lifecycle and zones; use mapped HA person-occupancy entities as an additional signal.
- Repeated review updates, temporary detection ID changes, zone changes, stationary people, or a second person during the same ongoing camera activity must **not** automatically create separate sessions or additional alerts.
- A brief occupancy-off flicker must not end a session. Expire after a configurable confirmed inactivity interval; distinguish actual absence from `unknown`/`unavailable`. Define exact combined vacancy and event timing during implementation and test it.
- New activity after expiration is a new session eligible for notification.
- Out-of-order, duplicate, stale, invalid, and missed MQTT messages must not cause false suppression.
- Individual object data is collected only to support present or future session reasoning; no facial recognition, identity inference, person-by-person notifications, or cross-camera tracking in v1.

## 3. Integration design

1. **Pure Python state engine:** deterministic, dependency-light models, transitions, expiry decisions; replayable from captured/synthetic normalized inputs.
2. **Home Assistant adapter:** subscribe to MQTT events/reviews and occupancy; normalize inputs, reconcile ordering, schedule session expiration without helper automations.
3. **Advisory action:** existing Smart Camera Notification automation independently triggers from Frigate reviews and asks whether the review alert is redundant. Pass the review context in the request to avoid races between independent MQTT subscribers. Make request processing idempotent. Return ALLOW / REDUNDANT / UNKNOWN with diagnostic reason, where only REDUNDANT suppresses; explicit failures default to ALLOW **in the automation**.
4. **Persistence:** use Home Assistant's supported `Store` abstraction, with versioned, bounded operational snapshots, not a historical event database. If storage is unusable, decisions are uncertain and alerts are allowed. Check save/recovery behavior against actual HA APIs.
5. **Configuration and visibility:** HA config/options flows, per-camera session status and health entities, timeout and operating mode controls (shadow, active, bypass). No manually edited `.storage` files.
6. **Diagnostics:** ordinary Python logging of errors and lifecycle warnings; native HA debug logging support; optional local structured diagnostic journal, disabled in normal mature operation, **14 days and 50 MB** defaults with configurable hard bounds. Diagnostics failure cannot break session processing. Audit access method to be verified.

The manager never calls a notification service or manages a delivery queue. Notification failure/retry logic belongs to the existing automation or a dedicated delivery script. Avoid notification acknowledgement or orchestration unless a demonstrated redundancy bug requires a **minimal** interface; document trade-offs before adding it.

## 4. Fail-open reliability

- Existing notification automation stays independently subscribed to Frigate review alerts.
- On action not found, error, timeout, malformed reply, manager unavailable, uncertain state, or persistence degradation: **notify**.
- Time-limited advisory call; no indefinite waits.
- After restart, reload saved state, reconcile with current occupancy where available, discard or mark uncertain untrustworthy data. Favor occasional duplicate notifications over elaborate reconstruction. Frigate API recovery is optional future work, not a v1 dependency.
- During shadow mode all existing notifications continue; record only hypothetical suppression decisions.
- Verify failure behavior by disabling the integration, injecting invalid payloads, simulating storage errors and replaying races.

A returned ALLOW is permission to proceed, **not** proof that the mobile or PC notification arrived. Delivery success and retry semantics are an independent concern.

## 5. Existing-system migration baseline (inspect, do not assume)

Current prototype uses seven camera mappings (driveway, garage, front_door, living_room, office, backyard, mom), review MQTT-triggered automations, helper state JSON, activity timestamps and notification locks, plus a reset timeout helper. Prototype serialized session state has hit the input-text helper's 255-character limit, causing rejected writes; state history and logbook must not be assumed canonical.

Legacy components to inventory and inspect before migration:
- `automation.shadow_frigate_activity_session_decisions` and its expiration/lifecycle diagnostics companion automations
- `automation.smart_camera_notification`, `automation.frigate_activity_lock_reset`
- seven state helpers, seven last-activity helpers, seven activity locks, and `input_number.frigate_activity_reset_timeout`
- notification recipients/scripts and dashboards referencing legacy entities

Inventory is **provisional**. Capture actual entity IDs, configs, compatibility requirements, installed HA/Frigate versions and payload examples before changes.

## 6. Milestones

1. **Baseline and contract:** inspect production read-only; pin notification failure/timeout semantics, event ordering and native HA API availability; document the mapping and test vectors.
2. **Pure engine:** state transitions, bounded tracks, timeouts, stale/reordered event handling, replay fixtures and behavioral tests.
3. **HA adapter:** supported MQTT/occupancy subscriptions, Store persistence, scheduled expiry, options and status entities, advisory action.
4. **Diagnostics:** bounded optional journal, debug controls and accessible health state.
5. **Shadow evaluation:** compare actual session boundaries and hypothetical suppressions to existing outcomes; debug with video where appropriate; test restart and crash/timeout paths.
6. **Controlled cutover:** independently triggered notification automation consults advisor with fail-open error handling, rollback documented and tested; explicit approval before production modifications.
7. **Cleanup:** remove legacy helpers/automations only after evidence-based verification and impact assessment.

## 7. Behavioral acceptance tests

- First qualifying review in new activity: ALLOW.
- Repeated review, new object ID, or new zone in continuing session: REDUNDANT only if state is reliable.
- Stationary person for 30 minutes: active session, no repeated alert due solely to duration.
- Brief occupancy flicker: no premature expiration; confirmed absence beyond configured timeout: expire.
- Subsequent activity after expiry: ALLOW.
- Another person joins existing camera session: no mandatory second notification in v1.
- Replayed identical event and interleaved advisor/MQTT receipt: stable, idempotent decisions.
- Stale or out-of-order event: does not corrupt current session or cause false suppression.
- Missing/unavailable occupancy, storage failure/corruption, restart uncertainty, disconnected MQTT, disabled integration, unknown action outcome: **ALLOW**.
- Debug journal off or storage cap exceeded: core decisions unaffected.
- Notification delivery/LLM failure: remains the responsibility of delivery workflow; fail-open and retry tests belong to that workflow.

Acceptance means meaningful behavioral assertions and real shadow comparisons, not a coverage-percentage target.

## 8. Explicit non-goals

Notification sending/retry orchestration, person identity recognition, threat/intent inference, cross-camera correlation, advanced Frigate API outage reconstruction, cloud LLM fallback, dedicated Loki/Prometheus export and historical raw-MQTT archival are excluded from v1.

## 9. Technical validation needed

Verify HA and Frigate versions; real MQTT object/review message formats and frequency; action-with-response API and error behavior; `Store` write ordering and recovery; occupancy state semantics; existing automation timing; HA native debug support, journal path and query access; UI config-flow/entity capabilities. Design choices must align with current HA developer documentation and supported APIs.

## 10. Initial engine increment

Implemented a pure per-camera session model with monotonic receipt time, continuous vacancy plus last activity timeout, bounded active track count, and conservative advice. The 120-second constructor default is provisional; migration must preserve or explicitly choose the configured timeout. A minimal successful handoff marker is proposed because granting permission alone cannot establish that a notification was sent; no delivery or retry logic is included. Concurrent alerts before handoff may both proceed intentionally. The adapter must validate source ordering, normalize review payloads, bound zone/ID data, reconcile missing tracks and occupancy freshness, and associate handoff with the correct session. None of these adapter contracts or restart persistence is implemented yet. Eight synthetic behavioral tests passed locally with Python unittest; live payload validation remains outstanding.
