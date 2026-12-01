# Frigate Session Manager

A Home Assistant custom integration for recognizing continuous camera-level activity sessions from Frigate MQTT messages and occupancy signals.

**Status:** Experimental; read-only shadow mode. It does not control or suppress notifications.

## Purpose

The integration is designed to help reduce redundant camera notifications while favoring notification delivery whenever session state is uncertain. It does not identify people, assess intent, or deliver notifications itself.

## Requirements

- Home Assistant with MQTT configured.
- Frigate publishing `frigate/events` and `frigate/reviews`.

## Installation

Add this repository as a custom integration repository in Home Assistant Marketplace (HACS), download it, and restart Home Assistant. Configure the integration through Settings > Devices & Services.

The experimental occupancy adapter currently requires installation-specific entity mappings; general-purpose configuration is not yet available. Do not use this version to suppress security notifications.

## Tests

With Home Assistant installed in the Python environment, run `python -m unittest discover -s tests -v` from the repository root.
