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
