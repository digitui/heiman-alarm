# DISCLAIMER: NOT A SAFETY DEVICE. FOR EDUCATIONAL PURPOSES ONLY. USE AT YOUR OWN RISK.
# Do not rely on this code to protect life or property. It is not a substitute for
# certified, interlinked smoke/CO alarms. Provided "as is" without warranty of any kind.
"""Constants for the Heiman Linked Alarm integration."""

from __future__ import annotations

DOMAIN = "heiman_alarm"
VERSION = "1.0.2"

PLATFORMS = ["binary_sensor", "button", "switch"]

# Config keys
CONF_TRIGGERS = "trigger_entities"
CONF_SIRENS = "siren_entities"
CONF_Z2M_DEVICES = "z2m_devices"
CONF_Z2M_BASE_TOPIC = "z2m_base_topic"
CONF_Z2M_MODE = "z2m_mode"
CONF_DURATION = "duration"
CONF_TEST_DURATION = "test_duration"
CONF_AUTO_SILENCE = "auto_silence"
CONF_SKIP_SOURCE = "skip_source"

DEFAULT_Z2M_BASE_TOPIC = "zigbee2mqtt"
DEFAULT_Z2M_MODE = "emergency"
DEFAULT_DURATION = 300
DEFAULT_TEST_DURATION = 5
DEFAULT_AUTO_SILENCE = True
DEFAULT_SKIP_SOURCE = True

Z2M_MODES = [
    "emergency",
    "fire",
    "burglar",
    "police_panic",
    "fire_panic",
    "emergency_panic",
]

# Device classes that make sense as alarm triggers
TRIGGER_DEVICE_CLASSES = [
    "smoke",
    "carbon_monoxide",
    "gas",
    "heat",
    "moisture",
    "safety",
    "problem",
]

# Events fired on the HA bus (use these in your own automations, e.g. phone notifications)
EVENT_TRIGGERED = f"{DOMAIN}_triggered"
EVENT_SILENCED = f"{DOMAIN}_silenced"
EVENT_CLEARED = f"{DOMAIN}_cleared"

# Services
SERVICE_SILENCE = "silence"
SERVICE_TEST = "test"
SERVICE_TRIGGER = "trigger"
ATTR_ENTRY_ID = "entry_id"

# Frontend card
CARD_FILENAME = "heiman-alarm-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILENAME}"

# Siren feature flag (homeassistant.components.siren.SirenEntityFeature.DURATION)
SIREN_FEATURE_DURATION = 16
