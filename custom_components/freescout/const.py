"""Constants for the FreeScout integration."""

DOMAIN = "freescout"

CONF_API_KEY = "api_key"
CONF_MAILBOXES = "mailboxes"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_URL = "url"

DEFAULT_SCAN_INTERVAL = 60
MIN_SCAN_INTERVAL = 15
MAX_SCAN_INTERVAL = 3600

EVENT_NEW_CONVERSATION = "freescout_new_conversation"

STORAGE_VERSION = 1
MAX_SEEN_IDS = 1000
RECENT_PAGE_SIZE = 100
