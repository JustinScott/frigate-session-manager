# Agent development rules

Read `SPEC.md` and `README.md` before changing code. The spec defines intended behavior; implementation code is authoritative for actual behavior.

- **Safety invariant:** never suppress security notifications on uncertain, missing, errored or degraded session-manager state. Allow duplicates rather than miss an alert.
- **Scope:** camera-level session intelligence and advisory decisions only. Notification delivery, retries and enrichment are owned by the existing notification workflow. Do not introduce person identification, cloud inference, cross-camera correlation or observability infrastructure without an explicit requirement.
- **Use supported HA APIs:** config entries/options, MQTT subscription helpers, scheduler, entities, and `homeassistant.helpers.storage.Store`. Never hand-edit HA `.storage` data. Check current upstream API docs and installed versions before binding integration code.
- **Structure:** keep the state engine pure Python and independent from HA; isolate MQTT normalization, persistence, HA entity/action adapters and diagnostics. Prefer small, typed functions, clear transitions, bounded memory and minimal dependencies.
- **Tests:** prioritize behavioral tests, replayed transitions, races, timeout boundaries, failure paths and restart uncertainty; avoid mock-heavy implementation-coupled tests and arbitrary coverage targets.
- **Diagnostics:** normal operational warnings/errors always available; detailed local capture opt-in and bounded; no private frames, credentials or unnecessary personal data in committed fixtures or logs.
- **Change control:** read current config and consumers before proposing a migration. Develop in shadow mode; never modify production notifications, delete helpers, or roll out integration without explicit user approval and a verified rollback.
- **Git workflow:** for each coherent tested change, commit and push to GitHub, verify remote head, and report tests and commit. Do not claim tests passed unless executed. Never leave intended changes only in a local working tree. If push fails, report the failure rather than claiming completion.
- **Documentation:** concise README; requirements, milestones and acceptance tests in SPEC; concise guardrails here; minimal redundant comments; code is implementation truth. Update documentation when behavior changes.

## GitHub Actions verification

- For every CI check, post-push verification, or workflow failure, read and follow `.agents/skills/github-ci-verification/SKILL.md`.
- Verify the actual run for the exact commit and event; do not treat an empty specialized lookup as proof of missing CI or missing access.
- Never report CI as passing without a matching completed successful run. Report queued/in-progress status accurately.
