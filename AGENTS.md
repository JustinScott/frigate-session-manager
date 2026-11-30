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

- After every push, check the actual GitHub Actions **push** run for the pushed commit before reporting CI as passed or unavailable.
- Prefer the connected GitHub tool's general `fetch` capability with `https://api.github.com/repos/JustinScott/frigate-session-manager/actions/runs?head_sha=<full-commit-sha>&per_page=20` (or the repository's equivalent endpoint). Inspect `workflow_runs[].event`, `head_sha`, `status`, `conclusion`, and run URL; confirm the run matches the intended commit. If no run appears, check the unfiltered `/actions/runs?per_page=20` endpoint and workflow configuration.
- Do **not** use `fetch_commit_workflow_runs` as the sole source: that wrapper currently filters to pull-request-triggered runs and can omit push CI. Do **not** treat an empty combined commit status as evidence that Actions did not run; commit statuses and Actions check runs differ.
- For failures, inspect `/actions/runs/<run_id>/jobs` and available job steps/logs. A completed failure with zero jobs may indicate a workflow startup/configuration problem; report that distinction rather than calling it a test failure.
- If a tool returns no results, try the supported general GitHub fetch endpoint and alternative read methods before concluding CI is inaccessible or asking the user to check manually. Never claim green CI without a matching successful run.
