# Midea (tank full restored)

A drop-in override of Home Assistant's built-in **Midea** integration that brings
back the **Tank full** binary sensor (and the **Tank level** sensor it is
calculated from) for Midea dehumidifiers.

## Why

Home Assistant 2026.12.2 updated `midea-local` from 15.4.0 to 15.5.0. That
release ([midea-local#1115](https://github.com/midea-lan/midea-local/pull/1115))
adds a per-model exception that deletes the `tank` and `tank_full` attributes for
the A1 dehumidifier model `00000Q1C`, on the basis that one unit always reported
0 %. For units where the sensor does work, the entities just disappear.

The Home Assistant integration code itself did not change between 2026.12.1 and
2026.12.2, so this is the 2026.12.1 integration with one fix: after the device
is created, the library's exception is reversed for that device. The tank
attributes are added back and `tank_full` is recalculated again, as in 15.4.0.
Every change from the core code is marked with a `CUSTOM:` comment in
`custom_components/midea/__init__.py`.

## Requirements

- Home Assistant **2026.12.2 or later**. On older releases the integration
  refuses to load and logs an error. Those releases still have the sensor, so
  use the built-in integration there. Marketplace also enforces this via `hacs.json`.
- `midea-local` 15.5.0 or later. It uses the version Home Assistant already
  ships, so nothing is downgraded.

## Installation

### Marketplace

Add this repository as a custom repository (category **Integration**), install
**Midea (tank full restored)**, then restart Home Assistant.

### Manual

Copy `custom_components/midea` into your Home Assistant `config/custom_components/`
folder and restart.

It uses the same domain (`midea`) and name (**Midea**) as the built-in
integration, so your existing config entries, devices and entity IDs are kept and
nothing needs setting up again. Home Assistant logs a warning that a custom integration is
overriding the built-in one; that is expected.

## Removing it

Delete `custom_components/midea` (or remove it in Marketplace) and restart. Home
Assistant then uses the built-in integration again.

## Keeping it current

This is a fork of the core code at 2026.12.1/2026.12.2. When a later Home
Assistant release changes the core Midea integration, check whether the fix is
still needed and re-sync the other files from core if so. If a future
`midea-local` changes how it hides these attributes, the integration logs
`cannot restore the tank sensors` and otherwise behaves like core.

## Licence

Derived from Home Assistant Core, licensed under the Apache License 2.0
(see `LICENSE.md`).

The Midea name and logo are trademarks of Midea Group. The brand images in
`custom_components/midea/brand/` are the ones Home Assistant uses for its
built-in integration, from
[home-assistant/brands](https://github.com/home-assistant/brands).
