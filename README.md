# Heiman Linked Alarms for Home Assistant

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/digitui)

> [!WARNING]
> **Not a safety device. For educational purposes only. Use at your own risk.**
> This project is an experiment in Home Assistant automation. It must **not** be relied on to protect life or property, and it is not a substitute for certified, properly installed and interlinked smoke/CO alarms. Home Assistant, Zigbee, MQTT, Wi-Fi, power or this code can fail at any time, without warning. The software is provided "as is", without warranty of any kind, and the authors accept no liability for any loss, damage, injury or death arising from its use.

Interconnects Heiman Zigbee smoke, CO, gas and heat alarms through Home Assistant. When any detector goes off, every other linked sounder goes off too, the way hard-wired interlinked alarms work. It also includes a dashboard card that shows every alarm at a glance.

Works with **ZHA** (siren entities) and **Zigbee2MQTT** (IAS warning commands over MQTT). You can mix both in one group.

## What you get

**Linking engine**
- When a detector goes into alarm, it sounds every other sounder in the group. By default it skips the detector that went off, because that one is already sounding.
- Sounders keep being re-triggered for as long as any detector still reports smoke, so the alarm never times out while there's still a fire.
- When every detector clears, all sounders are silenced automatically (you can turn this off).
- **Silence** stops everything until a *new* detector goes off.
- **Test** sounds every sounder for a few seconds.
- The **Linking enabled** switch lets you pause linking, e.g. while cooking. The group still *reports* the alarm while linking is paused; it just doesn't set off the other sounders. If you turn linking back on while smoke is still detected, everything sounds.
- On startup, the integration picks up any alarm that is already active.

**Entities per group**

| Entity | Purpose |
|---|---|
| `binary_sensor.<group>` | On while any detector is in alarm. Its attributes list who triggered it, whether it's sounding, etc. |
| `button.<group>_silence` | Silence all sounders |
| `button.<group>_test` | Short test of all sounders |
| `switch.<group>_linking_enabled` | Pause/resume linking (remembered across restarts) |

**Services:** `heiman_alarm.silence`, `heiman_alarm.test` and `heiman_alarm.trigger`. Each one optionally takes an `entry_id`; without it, the action applies to every group.

**Events** you can use for phone notifications:
- `heiman_alarm_triggered` (includes `source`, `source_name`, `triggered_by`)
- `heiman_alarm_silenced`
- `heiman_alarm_cleared`

## Install

### Option A: HACS (recommended)

[![Open your Home Assistant instance and open this repository inside HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=digitui&repository=heiman-alarm&category=integration)

1. Click the button above. Or, by hand: in Home Assistant open **HACS → ⋮ (top right) → Custom repositories**, paste `https://github.com/digitui/heiman-alarm`, choose type **Integration**, and click **Add**.
2. Search HACS for **Heiman Linked Alarms**, open it and click **Download**.
3. Restart Home Assistant.

HACS will tell you when a new version is released.

### Option B: Manual

1. Download the [latest release](https://github.com/digitui/heiman-alarm/releases/latest) and copy `custom_components/heiman_alarm` into your Home Assistant `config/custom_components/` folder.
2. Restart Home Assistant.

### Set up a group

[![Open your Home Assistant instance and start setting up the integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=heiman_alarm)

1. Go to **Settings → Devices & services → Add integration → Heiman Linked Alarms**, or click the button above.
2. Fill in the form:
   - **Detectors:** the smoke/CO/gas binary sensors of your Heiman alarms.
   - **Sounders:** the `siren.*` entities. Most Heiman detectors and the HS2WD sounder expose one under ZHA. Any `switch.*` works too, e.g. a relay driving a bell. You can also use a `script.*`, e.g. to make an Alexa or Google speaker announce; see below.
   - **Zigbee2MQTT sounders:** the Z2M *friendly names* of devices that support the `warning` command. The integration publishes to `zigbee2mqtt/<name>/set`.
3. You can create more than one group, e.g. "Upstairs" and "Garage". Use **Configure** on a group to change its members later.

> **Zigbee2MQTT tip:** Open the device in the Z2M frontend → *Exposes*. If you see a `warning` control, that device can be used as a sounder. Some basic Heiman detectors (e.g. some HS1SA firmwares) can't be made to sound remotely. In that case, add a Heiman HS2WD siren, or any other siren, to the group.

## Using an Alexa or Google speaker as a sounder

Smart speakers can't be sirens in Home Assistant, and a switch such as an Echo's *Do not disturb* switch makes no sound when it's turned on. Instead, make a **script** that makes the speaker announce, and add that script to the group's **Sounders**.

The script gets these variables:
- `kind`: `alarm` or `test`
- `group`
- `source_name`: the detector that went off
- `duration`

While smoke is still detected, the script is run again every *duration* seconds, so the announcement repeats.

**Alexa** (needs the [Alexa Media Player](https://github.com/alandtse/alexa_media_player) integration):

```yaml
script:
  alexa_smoke_announce:
    alias: Alexa smoke announcement
    mode: restart
    sequence:
      - action: notify.alexa_media
        data:
          target:
            - media_player.kitchen_echo     # your Echo(s)
          data:
            type: announce
          message: >-
            {% if kind == 'test' %}
              This is a test of the smoke alarms.
            {% else %}
              Warning! Smoke detected in {{ source_name }}. Please leave the house.
            {% endif %}
```

**Google / Nest speakers:**

```yaml
script:
  google_smoke_announce:
    alias: Google smoke announcement
    mode: restart
    sequence:
      - action: tts.speak
        target:
          entity_id: tts.google_translate_en_com
        data:
          media_player_entity_id: media_player.kitchen_speaker
          message: >-
            {{ 'This is a test of the smoke alarms.' if kind == 'test'
               else 'Warning! Smoke detected in ' ~ source_name ~ '. Please leave the house.' }}
```

## The card

<img src="docs/card-preview.png" alt="Heiman Linked Alarms card" width="420">

The card loads automatically; you don't need to add a resource. Edit a dashboard → **Add card** → search for **Heiman Linked Alarms**, or use YAML:

```yaml
type: custom:heiman-alarm-card
title: Smoke alarms
# all optional:
groups:                     # defaults to every group
  - binary_sensor.house_smoke_alarms
show_battery: true          # battery % from each detector's device
show_sounders: true
confirm_test: true          # ask before sounding a test
```

For each group, the card shows:
- the overall state: all clear / ALARM / silenced / testing / linking off
- every detector, with its area, battery level, whether it's clear or has detected smoke, and whether it's offline
- which sounders are currently sounding
- when the group last triggered, and which detector set it off
- **Silence** and **Test** buttons, and a linking on/off toggle

Tap any row to open that entity's more-info dialog.

If the card doesn't appear, add the resource manually: **Settings → Dashboards → ⋮ → Resources → Add** `/heiman_alarm/heiman-alarm-card.js` as a *JavaScript module*.

## Example: phone notification

```yaml
automation:
  - alias: Smoke alarm notification
    triggers:
      - trigger: event
        event_type: heiman_alarm_triggered
    actions:
      - action: notify.mobile_app_your_phone
        data:
          title: "🔥 Smoke alarm"
          message: "{{ trigger.event.data.source_name or 'Manual trigger' }} has gone off"
          data:
            push:
              sound:
                name: default
                critical: 1
                volume: 1.0
```

## Disclaimer

**This is not a safety system and is for educational purposes only. You use it entirely at your own risk.** Do not rely on it to warn you of fire, smoke, gas or carbon monoxide. Always keep certified smoke and CO alarms installed, interconnected and maintained as required by local regulations and the manufacturer, and test them regularly using their own test buttons. This software comes with no warranty, and the authors are not liable for any outcome of its use.

## Releasing (maintainers)

Releases are made by a GitHub Actions workflow, so the version number is always the same everywhere:

1. Go to **Actions → Release → Run workflow**.
2. Choose **patch**, **minor** or **major**, or type an exact version. You can also add notes and tick *pre-release*.
3. Click **Run workflow**.

The workflow then:
- sets the new version in `manifest.json`, `const.py` and the card
- runs the tests
- commits the change and tags `vX.Y.Z`
- publishes a GitHub release with auto-generated notes, the disclaimer and a `heiman_alarm.zip` download

HACS then offers the new version to everyone who installed it.

## Support

If you find this useful, you can [buy me a coffee](https://buymeacoffee.com/digitui) ☕

<a href="https://buymeacoffee.com/digitui"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="45"></a>
