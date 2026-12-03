# Frigate Session Manager

A Home Assistant custom integration for recognizing continuous camera-level activity sessions from Frigate MQTT messages and occupancy signals.

**Status:** Experimental; read-only shadow mode. It does not control or suppress notifications.

## Purpose

The integration is designed to help reduce redundant camera notifications while favoring notification delivery whenever session state is uncertain. It does not identify people, assess intent, or deliver notifications itself.

## Development directive: keep it simple

The sole purpose is to reduce redundant Frigate notifications during continuous camera occupancy. Prefer a small, readable, lightweight integration over comprehensive failure handling.

- Keep the core contract: occupancy starts a session; a verified initial notification marks it notified; continuous vacancy for the configured timeout ends it; uncertainty permits notification.
- Reuse Home Assistant and Frigate signals. Do not build parallel monitoring, tracking, notification delivery or recovery systems without a demonstrated need.
- On restart or loss of reliable inputs, discard suppression eligibility. Duplicates are preferable to missed alerts. Do not reconstruct historical sessions.
- Prefer existing state and direct functions over new abstractions, duplicate state, or additional background jobs. Remove unnecessary code before adding more.
- Record only meaningful transitions and enough context to validate decisions. Keep diagnostics bounded and temporary detailed observation separate from normal operation.
- Every PR must address one concrete problem, explain why its complexity is necessary, and include behavioral tests. Defer speculative features and request approval for scope expansion.
- Review this directive before planning or modifying code. If a simpler implementation satisfies the same observable behavior, choose it.

## Deferred roadmap: cross-camera deduplication

Optional correlation of activity across neighboring cameras remains an intended future feature (for example, driveway → front door → driveway). Keep camera sessions independent and notification advice sufficiently decoupled to permit a small correlation layer later. Do not implement speculative abstractions or identity tracking now. Pursue this only if a simple, maintainable approach can reduce duplicates without unjustified suppression of distinct activity; uncertainty must allow notifications. Temporal proximity alone is not proof of object identity. If the feature requires elaborate tracking or substantial architectural complexity, defer it.

## Requirements

- Home Assistant with MQTT configured.
- Frigate publishing `frigate/events` and `frigate/reviews`.

## Installation

Add this repository as a custom integration repository in Home Assistant Marketplace (HACS), download it, and restart Home Assistant. Configure the integration through Settings > Devices & Services.

The experimental occupancy adapter currently requires installation-specific entity mappings; general-purpose configuration is not yet available. Do not use this version to suppress security notifications.

## Tests

With Home Assistant installed in the Python environment, run `python -m unittest discover -s tests -v` from the repository root.
