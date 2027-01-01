"""Constants for Coin Catalog."""

from __future__ import annotations

DOMAIN = "coin_catalog"
STORAGE_KEY = "coin_catalog.catalog"
# The app's version. Keep it the same as "version" in manifest.json.
VERSION = "0.8.3"
STORAGE_VERSION = 1

# PCGS's logo (Exhibit A of its End User Agreement) isn't shipped with the app.
# An owner who gets the file from PCGS puts it in config/coin_catalog/ under
# one of these names, and the PCGS credit shows it.
PCGS_LOGO_FILES = ("pcgs_logo.png", "pcgs_logo.svg", "pcgs_logo.jpg", "pcgs_logo.webp")
PCGS_LOGO_URL = "/api/coin_catalog/pcgs_logo"

CONF_PCGS_TOKEN = "pcgs_token"
CONF_NUMISTA_KEY = "numista_key"
CONF_METALS_KEY = "metals_key"
CONF_PCGS_DAILY_BUDGET = "pcgs_daily_budget"
CONF_MANUAL_GOLD = "manual_gold_spot"
CONF_MANUAL_SILVER = "manual_silver_spot"
CONF_MANUAL_PLATINUM = "manual_platinum_spot"
CONF_REFRESH_HOUR = "refresh_hour"
CONF_UPC_LOOKUP = "upc_lookup"
# The AI Task entity the app asks (Settings > Devices & services). Empty means
# the one picked as preferred in Home Assistant, or the only one there is.
CONF_AI_TASK = "ai_task_entity"
# Copies of photos sent to the AI live here only while it reads them.
AI_TMP_DIR = "ai_photos"
# A local model on a laptop can take a while to read a photo.
AI_TIMEOUT = 300

DEFAULT_PCGS_DAILY_BUDGET = 80
PCGS_DAILY_LIMIT = 100  # per PCGS Public API documentation
# Numista API terms: free plan 2,000 requests a calendar month; at most 15
# type detail requests per successful search (month to date, and since the
# start of the previous calendar day); at most 10 requests at once.
NUMISTA_MONTHLY_LIMIT = 2000
NUMISTA_DETAILS_PER_SEARCH = 15
NUMISTA_MAX_CONCURRENT = 4
DEFAULT_REFRESH_HOUR = 3
# UPCitemdb free plan (no key): 100 requests a day, 6 lookups a minute,
# per its plan comparison page.
UPC_DAILY_LIMIT = 100
# A barcode UPCitemdb didn't know is asked about again after this many days.
UPC_MISS_DAYS = 30
UPC_CACHE_MAX = 1000

PANEL_URL = "coin-catalog"
PANEL_COMPONENT = "coin-catalog-panel"
STATIC_URL = "/coin_catalog_static"

TROY_OUNCE_GRAMS = 31.1034768

SIGNAL_UPDATED = f"{DOMAIN}_updated"

# Statuses whose coins count toward the collection's value.
HELD_STATUSES = ("owned", "for_trade", "duplicate")
