# Frigate Session Manager

A Home Assistant custom integration project for recognizing continuous **camera-level activity sessions** and advising existing notification automations whether a Frigate review alert is redundant.

**Status:** Design and implementation in progress. Not installed in production.

## Purpose

Reduce duplicate camera notifications without becoming a dependency for receiving security alerts. A notification is suppressed only when the manager has sufficiently reliable evidence of redundancy; errors, uncertainty, or manager unavailability must result in **allowing** notifications.

## Boundaries

- **Frigate:** object detections, MQTT `frigate/events` and `frigate/reviews`, and alert classification.
- **Session manager:** per-camera activity sessions, lightweight object registry, occupancy/inactivity handling, persistence, advisory decision, and health.
- **Existing Home Assistant notification workflow:** review trigger, snapshot/LLM enrichment, delivery, failures and retries.
- **Optional future observability:** no dependency on Loki, Alloy or Prometheus.

The integration does **not** identify people, assess intent, send notifications, manage delivery retries, or implement cross-camera correlation in v1.

## Safety and release process

Production notifications remain unchanged during development. Implement the pure Python engine with behavioral tests, adapt to Home Assistant, run in shadow mode, compare decisions, validate a fail-open advisory action and rollback, then migrate only after explicit approval. Remove legacy helpers and automations **after** proving the replacement.

See [SPEC.md](SPEC.md) for requirements and milestones, and [AGENTS.md](AGENTS.md) for engineering and change-control rules.

## Development

Changes should be tested, committed, and pushed to GitHub in coherent increments. Never commit credentials, access tokens, private network details, images, raw camera footage or personally sensitive event histories.

Run the initial pure-engine tests from the repository root: `python -m unittest discover -s tests -v`. This is not yet an installable HA integration.
