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
