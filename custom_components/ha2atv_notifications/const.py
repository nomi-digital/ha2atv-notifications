"""Constants for HA2ATV Notifications."""

from typing import Final

DOMAIN: Final = "ha2atv_notifications"

CONF_ADD_TO_HOME: Final = "add_to_home"
CONF_KEEP_COPY: Final = "keep_copy"
CONF_SHOW_NOTIFICATIONS: Final = "show_notifications"
CONF_SHOW_SIGN_INS: Final = "show_sign_ins"
CONF_TEXT_SIZE: Final = "text_size"
CONF_ICON_SIZE: Final = "icon_size"
CONF_ICON_COLOR: Final = "icon_color"
CONF_BACKGROUND: Final = "background"
CONF_TIME: Final = "time"
CONF_DETAILS: Final = "details"
DETAILS_OPENED: Final = "opened"
DETAILS_IN_NOTIFICATION: Final = "notification"
DETAILS_OFF: Final = "off"
CONF_DOOR_NOTE: Final = "door_note"
CONF_DOOR_NOTE_TEXT: Final = "door_note_text"
CONF_QUIET_HOURS: Final = "quiet_hours"
CONF_QUIET_FROM: Final = "quiet_from"
CONF_QUIET_UNTIL: Final = "quiet_until"
CONF_QUIET_AFTER: Final = "quiet_after"
QUIET_AFTER_LIST: Final = "list"
QUIET_AFTER_NONE: Final = "none"
QUIET_TIMES: Final = {CONF_QUIET_FROM: "22:00", CONF_QUIET_UNTIL: "07:00"}
CONF_HOMEKIT_ENTRY_ID: Final = "homekit_entry_id"
# The HomeKit Bridge entry made for each Apple TV that has a doorbell of its own.
CONF_TV_HOMEKIT_ENTRY_IDS: Final = "tv_homekit_entry_ids"
SUBENTRY_APPLE_TV: Final = "apple_tv"
MODEL_APPLE_TV: Final = "Apple TV"

# Apple TV showed the pop-up for 32 seconds when timed on tvOS 27.3. A second ring
# in that time does not change what is on screen, so alerts that arrive while one is
# showing wait a little longer than that, then appear together.
POPUP_SECONDS: Final = 36
# While someone reads an alert full screen, Apple TV shows no other, so the next one
# waits this much longer at most.
READING_SECONDS: Final = 120
# Home Assistant keeps the 12 or 24 hour choice per person, not for the whole home,
# so the clock follows the country set in Home Assistant.
TWELVE_HOUR_COUNTRIES: Final = frozenset(
    {"AU", "BD", "CA", "CO", "EG", "IN", "MY", "NZ", "PH", "PK", "SA", "US"}
)
# Alerts still waiting when Home Assistant stops are shown after it starts again,
# unless they are older than this.
KEEP_WAITING_SECONDS: Final = 3600
# A fault that sends alert after alert must not ring for hours, or fill the memory.
MAX_WAITING: Final = 20
# An urgent alert that repeats shows this often, and for no longer than this.
REPEAT_SECONDS: Final = 60
REPEAT_LIMIT_SECONDS: Final = 1800
MAX_MESSAGE_LENGTH: Final = 2000  # More than fits on screen.
MAX_TITLE_LENGTH: Final = 200
# A camera that answers late must not hold up the notification.
CAMERA_TIMEOUT_SECONDS: Final = 5
HISTORY_TIMEOUT_SECONDS: Final = 5
MAX_COPIES: Final = 100
# Fired for each notification, for Activity.
EVENT_SHOWN: Final = f"{DOMAIN}_shown"
MAX_ACTIVITY_LENGTH: Final = 255
MAX_COPY_LENGTH: Final = 10000
# About as much as fits on the two lines the note may use.
MAX_DOOR_NOTE_LENGTH: Final = 80
CLIP_TIMEOUT_SECONDS: Final = 10
HOMEKIT_FIRST_PORT: Final = 21100
