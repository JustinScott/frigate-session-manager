# Behavioral testing contract

These rules apply to every change to the Frigate Session Manager. They are a release gate, not a coverage-percentage target.

## Derive expected outcomes independently
1. State the externally observable requirement and its source **before** writing the implementation or test. Record the expected input sequence, decision, and deadline in plain language.
2. Do not treat current code, private fields, data structures, or a previous test as the specification. An existing assertion can be wrong.
3. When replacing a Home Assistant automation, treat its **documented intended behavior** as the initial reference. Replay the same inputs against an independent reference model and the integration. Document and approve any intentional difference; do not blindly copy automation bugs.
4. Prefer assertions about observable session boundaries, advice, notification handoff, and event acceptance. Internal state checks are acceptable only for explicitly documented resource/security invariants.

## Test both safety and liveness
For every state transition, test both what must never happen and what must eventually happen. For expiration, prove that a vacant session ends at the inactivity deadline even if stale tracks remain, updates continue, or an end event never arrives. Also prove that qualifying activity and short occupancy flicker preserve the session.

Use monotonic receipt timestamps, test just before/at/after deadlines, and cover stale/out-of-order MQTT messages, multiple IDs, occupancy unknown, health loss, late notification handoff, restart/recovery, and bounded state. Unknown/unhealthy conditions must never authorize suppression.

## Prevent shared-assumption failures
- Write at least one adversarial counterexample for each new rule, including contradictory inputs.
- Each bug found in live shadow diagnostics must become a replayable regression that fails on the old implementation and passes on the fix.
- Review expected outcomes against requirements independently of the code change; specifically ask whether the test would pass if the observed bug remained.
- Compare the shadow automation and integration on complete session lifecycles and report starts, ends, discrepancies, and uncertainty. Do not declare parity from unit tests alone.
- Run all tests and CI before merge. Never claim success without observed test results; do not deploy or change production notification decisions on an unverified branch.

## Session-expiration acceptance examples
- Occupancy off + 120 seconds without qualifying physical activity => session ends, regardless of lingering tracks or routine updates.
- Occupancy returns on before deadline => same session continues.
- New qualifying activity while occupied => activity deadline updates.
- Old/stale object updates and review messages do not independently reopen expired sessions.
- Missing occupancy or unhealthy input => fail open (unknown / no suppression), not a confident redundant decision.

Keep installation-specific entity mappings and private planning documents out of this repository.

## Audit findings (2026-12-02; not all resolved)
- `tests/test_session.py`: original conflicting-vacancy test asserted the wrong contract; repaired. Additional deadline and late-handoff test setup errors repaired. Test assertions still use some internal fields; prefer observable session decisions and journal transitions when possible.
- `tests/test_message_adapter.py`: stale/duplicate rejection and fail-open are tested; replay test added for updates after expiry. No independent end-to-end oracle yet.
- `tests/test_shadow_capture.py`: replay does not mark notifications sent, malformed input fails open, and observation history is bounded. Missing a complete start-to-expire-to-rearm replay with journal transitions.
- `tests/test_frigate_messages.py`: validates payload shape, lifecycle, zones, and rejection. It does **not** test whether non-person detections can influence a person-notification session.
- **Open contract discrepancy:** `normalize_object` does not read or filter the Frigate object `label`; `CameraState.object_update` forwards all valid object classes to the session. The HA shadow automation qualifies person activity only. Add person-vs-vehicle/non-person behavioral tests and agree on the intended eligibility contract before changing the parser.
- **Open liveness issue:** session health defaults false; review whether live integration ever transitions it to true. A permanently unknown advisory decision is safe but not useful.
- **Open CI evidence:** GitHub has not returned a completed workflow result for this branch. Test success is unverified.
- **Inventory limitation:** GitHub code search returned no indexed results and directory enumeration is not supported by the available file fetch. Four test files have been directly fetched; full inventory remains unverified.

## Additional audit actions
- Added shadow replay tests for full occupancy → successful handoff → redundant advice → vacancy → expiration despite lingering object updates → re-occupancy → allow, and for unknown occupancy fail-open. These assert externally observable decisions and diagnostics, not track-map contents.
- Keep implementation defects (such as person-label filtering) as separate findings; do not silently change implementation during this test audit.
- The complete repository test inventory is still not independently verified; CI results for the newest test commit are pending confirmation.

## Existing-test assertion review (2026-12-02)

The four directly retrievable modules have been reviewed against the contract above. This is an assertion audit, not proof of end-to-end automation parity or an independently verified full repository inventory.

- **Session tests (14):** First alert and failed delivery, continuous occupancy, vacancy flicker, stuck-track expiry, new tracks while vacant, qualifying activity while occupied, unknown occupancy, health loss, stale handoff, stale receipt, track overflow, deadline, and conflicting vacancy all correspond to stated notification-safety or session-liveness requirements. Boundary checks of `started` are intentional state-machine boundary assertions; track cleanup checks protect the explicit stale-track cleanup invariant. The deadline test previously claimed to prove exact expiry without observing that deadline; corrected to test before/at the deadline and a separate early-return counterexample. The test named `test_new_person_activity_while_occupied_extends_session` does **not** validate the person label; it only exercises a new track. Its name must not be cited as evidence of person-only eligibility.
- **Message adapter tests (6):** Duplicate/stale message rejection, review non-authority, multiple IDs, delayed updates after expiry, history overflow, and unknown occupancy map to documented adapter or fail-open requirements. The multiple-ID test previously asserted track dictionary length instead of testing ID turnover; corrected to assert redundant advice after track ends and replacement ID. The delayed-update test retains session-boundary and cleanup checks because expiration and release of stale tracks are explicit requirements.
- **Shadow capture tests (5):** Read-only replay, invalid topics, complete vacancy lifecycle, unknown occupancy, and bounded observations map to the public replay/diagnostics and bounded-state contracts. The read-only replay test previously inspected the private notified flag; corrected to assert that replay still returns ALLOW. The exact 512 observation bound is a resource invariant, not a notification-behavior test; retain only as long as 512 is an intentional documented cap.
- **Frigate message normalization tests (3):** Object lifecycle, review lifecycle, and malformed/untrusted payload rejection validate the parser boundary. Parser output fields are the public contract of this module; asserting them is appropriate. These tests do not prove person-only filtering or downstream notification behavior.

**Unresolved release gates:** Independently verify the repository's full test inventory; compare complete automation and integration lifecycles against an independently defined expected-outcome oracle; resolve person-label eligibility and default-health liveness separately from the test-only edits; confirm CI for the latest commit before merge. No merge or deployment authorized.

## Independent Home Assistant automation comparison — 2026-12-02

Read directly from Home Assistant stored configurations (no automation was modified): `automation.smart_camera_notification`, `automation.frigate_activity_lock_reset`, `automation.shadow_frigate_activity_session_decisions`, `automation.shadow_frigate_session_expiration`, and lifecycle diagnostics. These are **three distinct reference behaviors**, not one interchangeable oracle:

1. **Live notification delivery:** `smart_camera_notification` accepts `frigate/reviews` only for new alert or detect→alert escalation, with `person` among objects, camera notification toggle enabled, and at least one detection. It skips when camera activity lock is on; turns the lock on **before** the initial phone/PC notification script, and then performs optional snapshot/AI update. The integration's `record_handoff` must not be assumed to match this lock-before-delivery sequence. A failure after setting the lock could prevent further notifications until reset; explicit safety policy needs deciding.
2. **Live reset:** `frigate_activity_lock_reset` clears each camera's activity lock only after its **person occupancy sensor has continuously remained off for the configurable helper timeout**; it also has a once-per-minute recovery check. The helper `input_number.frigate_activity_reset_timeout` was **65 seconds at inspection**. This is **not** the same as a fixed 120 seconds since qualifying physical activity. In the live reset, continued object updates do not reset the off-duration clock; occupancy returning on resets the clock. The reset automation covers seven camera occupancy sensors and locks.
3. **Shadow session model:** `shadow_frigate_activity_session_decisions` consumes `frigate/reviews`, requires `person` among objects, and computes physical activity from new reviews or qualifying changes while occupied; `shadow_frigate_session_expiration` checks once per minute and ends when occupancy is off and last physical activity is at least 120 seconds old. This is a separate experimental session model, **not** the current live notification lock reset rule. Its periodic evaluation means actual observed end can lag the theoretical 120-second boundary.

### Consequences for existing test expectations

- The `CameraSession(timeout=65)` tests asserting vacancy/last-activity deadlines may approximate the live reset for simple sequences, but they are **not faithful live-reset parity tests** when occupancy-off begins after the last activity or when the two clocks differ. The session engine's `max(vacant_since,last_activity)+timeout` rule matches continuous-off timing in many cases, but the shadow model's `last_activity+120` rule differs. Do not claim one implementation matches both without explicit design choice.
- The `CameraSession(timeout=120)` shadow replay test that expires exactly at t=130 after occupancy off at t=10 matches the **engine's** vacancy clock, not necessarily the shadow automation's independent last-activity clock or its once-per-minute scheduling. Treat as an engine contract, not demonstrated automation parity.
- All existing tests using explicit `record_handoff` cover a proposed advisory handoff contract, not the live automation's lock-before-script behavior. Need failure-path and late-delivery contract decision before calling these equivalent.
- Person-only eligibility is a verified live notification and shadow requirement. Existing object-normalization and adapter tests do not check `label`; the integration currently accepts object classes without checking person. This remains a **verified behavioral gap**; fix separately after deciding event-vs-review evidence boundaries.
- The new exact-deadline unit test establishes pure-engine timing, **not** the real once-per-minute shadow automation's actual evaluation time.

**Release gate:** Establish whether the target is (A) exact parity with current live notification lock/reset, (B) shadow session model semantics, or (C) an explicitly approved hybrid. Build an independent decision matrix for chosen contract and then replay it; do not silently equate the three. No production automation changes, merge, or deployment were made.

### UI-configured timeout alignment

The integration now reads `input_number.frigate_activity_reset_timeout` at startup and listens for state changes. A valid finite positive number updates both the manager's future-session timeout and existing sessions' timeout. Missing/invalid helper values are ignored with a warning (startup retains the shadow default of 120 seconds). This **aligns the timeout value**, not yet the exact live-reset clock semantics: live HA uses uninterrupted occupancy-off duration; the engine still uses its own session activity/vacancy model. A dedicated integration-level test for helper updates and invalid states remains a release gate. No HA helper or automation was modified.
