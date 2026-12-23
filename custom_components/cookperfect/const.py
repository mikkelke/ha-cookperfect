"""CookPerfect constants."""

DOMAIN = "cookperfect"

LOCAL_NAME_PREFIX = "cookp"
SERVICE_UUID = "0d46ac52-b245-f481-ad48-d3122273ce62"
TEMPERATURE_UUID = "a155110b-276e-65b5-b84f-62557661fd1a"
STATUS_UUID = "fbf11750-222c-2080-5a4d-55668df9e467"

RETRY_DELAY = 30
STALE_AFTER = 30
# The receiver only notifies on changes; a working probe is rarely quiet this long.
SILENT_AFTER = 60

# Millivolts at or below which the CookPerfect app warns about the battery.
LOW_BATTERY_VOLTAGE = 2200
