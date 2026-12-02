# Android receipt confirmation — shadow-mode review

## Safety boundary
This draft observes notification attempts and Android Companion App receipt events. It **does not** change live notifications, call a notification service, set a camera lock, or change session suppression advice. It is not deployed. It does not assume that Home Assistant service completion means phone receipt.

## Implemented
- `ReceiptShadow` correlates a uniquely tagged attempt with `mobile_app_notification_received`.
- Home Assistant event listener `frigate_session_manager_notification_attempt` accepts `tag`, `camera`, `session_id`. Receipt listener reads the matching `tag`.
- Diagnostics report pending, timed-out, confirmed, late-confirmed, unmatched and duplicate receipts, and latency.
- Behavioral tests cover successful receipt, timeout, late receipt, unknown/duplicate receipt, missing correlation, and a receipt from an old session.
- No shadow result feeds `CameraSession.record_handoff` or changes notification advice.

## Required before useful real-world data
The production notification path does **not** yet emit the attempt event or attach a unique tag and `confirmation: true` to each outgoing Pixel notification. Those are deliberately deferred for review. The integration will otherwise observe receipt events as unmatched. The event should be emitted for an actual phone send attempt with the same unique tag and camera/session identifier; ensure errors are represented separately so a failed send is not misreported as successful submission.

Example proposed HA notification payload data:
```yaml
data:
  confirmation: true
  tag: "frigate-<unique-attempt-id>"
```
Example proposed accompanying event:
```yaml
event: frigate_session_manager_notification_attempt
event_data:
  tag: "frigate-<same-unique-attempt-id>"
  camera: driveway
  session_id: "<stable-session-id>"
```
Do not copy the example IDs into production; generate a unique attempt ID and obtain the actual camera/session association.

## Review gates
1. Inspect the actual live script to ensure the tag is preserved through wrappers and that phone and PC sends are independently handled.
2. Add non-suppressing attempt instrumentation and confirmation flag to the phone path only, after review.
3. Validate diagnostics and HA event correlation under normal and offline/reconnect tests; measure coverage and latency for at least a week.
4. Add durable retention or explicit restart semantics for attempts before relying on longitudinal metrics. Current shadow attempts are in-memory and reset on integration restart.
5. Verify test suite and CI on the current commit. Never enable receipt-based suppression based solely on this draft.

## Verified live notification path (read-only inspection, 2026-12-02)
- `script.frigate_notify_phone_and_pc` sends the initial phone alert and BOX1 alert in parallel. It later updates the **same phone notification** with an AI summary.
- The phone payload already has `tag: "{{ notification_id }}"` (a stable Frigate review identifier), `channel: Motion`, and other existing notification data. The update deliberately reuses that tag. **Do not replace the tag with a fresh per-send tag**: doing so would break Android replacement semantics.
- `script.notify_justin_phone` forwards `notification_data` to `notify.mobile_app_pixel_9`. Current live Frigate payloads do not set `confirmation: true`.
- Neither live script was edited. The current integration listener can observe receipts but cannot infer that a notification was sent from an absent receipt.

## Integration-only review decision
- Keep `notification_id` as the notification tag. Correlate multiple stages/attempts to that same tag using separate stage/attempt metadata, never by silently changing the replacement tag.
- Do not modify the live automation or either live script as part of this draft. In the current code, `frigate_session_manager_notification_attempt` is a **proposed explicit event contract**, not an event that the existing scripts emit.
- To measure missing confirmations without editing existing scripts, a future integration-owned notification handoff service could emit attempt observations and forward the exact existing payload (including its unchanged tag), but switching callers to that service would itself require a separately reviewed live-path change. Alternatively, an explicit event from the live script is a small but still production change.
- Passive-only deployment before such a change may count receipt events but **cannot establish a delivery success rate**. Mark metrics as not instrumented rather than treating absent attempt records as success.
- The initial and update stages can share a tag, and receipt events may not distinguish which stage was received. Do not claim per-stage confirmation without a separate supported correlation signal.
