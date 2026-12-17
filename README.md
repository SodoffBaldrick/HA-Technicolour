# Technicolor Presence for Home Assistant

A Home Assistant custom integration that logs in to a Technicolor router (including the DGA0122), polls its connected-device table, and creates a `device_tracker` entity for every device it knows about.

It is based on the purpose of [`shaiu/technicolor`](https://github.com/shaiu/technicolor) but updated for current Home Assistant releases and adds new-device announcements.

This is a personal project. The code is public on GitHub, but it is not submitted to the default Home Assistant Marketplace / HACS catalogue; install it manually or as a custom repository.

## Features

- Polls the router every 30 seconds using a `DataUpdateCoordinator`.
- Creates an **enabled by default** `device_tracker` entity for every device the router reports, with stable MAC-based unique IDs.
- Device trackers are `home` while the router reports an IP address and `not_home` otherwise.
- Remembers known MAC addresses across Home Assistant restarts so a restarted integration does not treat existing devices as new.
- Fires the `technicolor_new_device` event when a previously unseen device joins the network.
- Works with existing `technicolor` config entries created by the original integration.
- Uses the router's own hostnames initially; you can rename any entity in Home Assistant to give it a friendly name.

## Installation

### HACS / Marketplace custom repository

1. In Home Assistant open **Settings → Devices & services → Marketplace**.
2. Add this repository as a custom repository: `SodoffBaldrick/HA-Technicolour`
3. Install **Technicolor Presence**.
4. Restart Home Assistant.

If you already have the original `shaiu/technicolor` HACS repository installed, replace it with this repository. Both use the `technicolor` domain so your existing config entry and credentials continue to work.

### Manual

Copy `custom_components/technicolor` into your Home Assistant `config/custom_components/` directory and restart Home Assistant.

## Configuration

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **Technicolor**.
3. Enter the router address (for a DGA0122 usually `192.168.1.1`), port `80`, and the router web-interface username and password.

An existing entry from the original integration needs no reconfiguration.

## Friendly names

New entities are named from the router's hostname (for example `device_tracker.unknown_aa_bb_cc_dd_ee_ff`). To give a device a readable name:

1. Go to **Settings → Devices & services → Entities**.
2. Find the `device_tracker` entity for the device (search for its hostname or MAC in the entity attributes).
3. Open it, change **Name** (and optionally the entity ID), and save.

Home Assistant keeps this rename because the entity is identified by its MAC address. The new-device notification uses the friendly name when one is set.

## Notify your phone about new devices

The integration fires `technicolor_new_device` with this event data:

| Field | Description |
| --- | --- |
| `entry_id` | Config entry ID |
| `entity_id` | Newly created device tracker entity |
| `mac` | Device MAC address |
| `ip` | Device IP address at discovery |
| `hostname` | Hostname reported by the router |
| `friendly_name` | Home Assistant friendly name |

Example automation using the Home Assistant companion app notification entity:

```yaml
alias: Notify when a new device joins the network
description: Notify the Pixel when Technicolor discovers a device not seen before.
triggers:
  - trigger: event
    event_type: technicolor_new_device
conditions: []
actions:
  - action: notify.send_message
    target:
      entity_id: notify.pixel_9a
    data:
      title: New device on the network
      message: >-
        {{ trigger.event.data.friendly_name }}
        ({{ trigger.event.data.hostname or "no hostname" }},
        {{ trigger.event.data.mac }}, {{ trigger.event.data.ip or "no IP" }})
mode: queued
```

The first successful poll records a baseline of devices already on the network without sending notifications.

## Development notes

The integration depends on [`pytechnicolor==1.1.12`](https://pypi.org/project/pytechnicolor/), the same library the original integration uses. It scrapes the router's device modal and performs Technicolor's SRP6 login (with the library's simple-login fallback).

The minimum Home Assistant version is 2026.12, which removed the deprecated `async_forward_entry_setup` API that caused the original integration's setup error.

## Versioning

The version in `custom_components/technicolor/manifest.json` matches the GitHub release tag (`v1.0.1`). Pushing a new `v*` tag runs the release workflow and creates a full GitHub release, which lets the Home Assistant Marketplace show version numbers instead of a commit hash.

## Licence

MIT. This project is not affiliated with Technicolor or the original integration's author.
