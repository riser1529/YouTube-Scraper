# config.py
"""
Configuration constants for the YouTube Scraper application.
"""

# --- File Names ---
CONFIG_FILENAME = 'config.ini'
API_CONFIG_SECTION = 'API'
API_CONFIG_KEY = 'Key'

# --- UI Colors & Fonts ---
BG_COLOR = "#405466"        # Dark Blue-Grey
BTN_COLOR = "#F07167"       # Salmon/Coral
BTN_TEXT_COLOR = "#000000"  # Black text for buttons
ENTRY_FG_PLACEHOLDER = "#888888"  # Greyer Text for Placeholder
ENTRY_FG = TEXT_COLOR_DARK = "#333333" # Default dark text
LIST_AREA_BG = "#FFFFFF"    # White background for scrollable area
ITEM_BG = "#778899"         # Medium Blue-Grey (for video items) - LightSlateGray
ITEM_FG = "#FFFFFF"         # White text for video items
ITEM_SELECT_BG = "#5A6A7A"  # Darker slate grey when selected/active
ERROR_FG = "red"
PAGINATION_FG = "#FFFFFF"   # White text for pagination controls
PAGINATION_DISABLED_FG = "#AAAAAA" # Grey for disabled pagination buttons

# --- Placeholders ---
PLACEHOLDER_URL = "Enter Channel URL (e.g., https://www.youtube.com/@handle)"
PLACEHOLDER_VIEWS = "Min Views (e.g., 1000)"
# PLACEHOLDER_MINS = "Min Duration (Mins)" # Removed duration placeholder
PLACEHOLDER_API_KEY = "YOUR_API_KEY_HERE"

# --- Font Families ---
DESIRED_FONT_FAMILY = "Copperplate Gothic Light"
FALLBACK_FONT_FAMILY = "Segoe UI"

# --- Transcript ---
PREFERRED_TRANSCRIPT_LANGS = ['en', 'hi']

# --- CSV Columns ---
CSV_COLUMNS = ["Video link", "Title", "Views", "Date", "Transcript"]

# --- Filtering & Pagination ---
DATE_FILTER_OPTIONS = [
    "All Time",
    "Past Month",
    "Past 3 Months",
    "Past 6 Months",
    "Past Year",
    "Custom Range"
]
DEFAULT_DATE_FILTER = "All Time"
VIDEOS_PER_PAGE = 20 # Number of videos to display per page