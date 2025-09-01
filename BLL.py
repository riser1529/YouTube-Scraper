# business_logic_layer.py
"""
Handles the core application logic:
- Orchestrates fetching and scraping processes.
- Manages threading for background tasks.
- Applies filtering rules (views, date).
- Parses data (date parsing added).
- Sanitizes filenames.
- Communicates results back via a queue.
- Verifies API key validity on initialization using a general API call. # Updated
"""

import threading
import queue
import re
import pandas as pd
import traceback
from datetime import datetime, date, timedelta
from dateutil.relativedelta import relativedelta
from googleapiclient.errors import HttpError # Import HttpError

# Import specific functions/classes from other layers
from DAO import (
    build_youtube_service,
    fetch_channel_id_from_url,
    fetch_channel_details,
    fetch_playlist_video_ids,
    fetch_video_details_batch,
    fetch_transcript,
    save_data_to_csv,
    load_api_key_from_config
)
import config # Import constants

# --- Helper Function (Sanitize Filename - Unchanged) ---
# ... (sanitize_filename code remains the same) ...
def sanitize_filename(name):
    """Removes invalid characters for filenames and replaces spaces."""
    if not name:
        return "youtube_channel_data"
    invalid_chars = r'<>:"/\\|?*' # Raw string
    name = "".join(c if c not in invalid_chars else '_' for c in name)
    name = re.sub(r'\s+', '_', name)
    name = name.strip('_ ')
    return name if name else "youtube_channel_data"

# --- Business Logic Class ---
class ScraperLogic:
    def __init__(self, result_queue):
        self.result_queue = result_queue
        self.youtube_service = None
        self.api_key = None
        self.channel_title = None
        self.last_fetched_all_video_details = []
        self.last_init_error = None # Store last initialization error

    # --- Modified Initialization with General API Key Verification ---
    def initialize_api(self):
        """Loads API key, attempts to build the YouTube service, and verifies the key using a general API call."""
        print("# DEBUG: BLL: Initializing API...")
        self.last_init_error = None # Clear previous error
        self.youtube_service = None # Ensure service is None initially

        self.api_key, error = load_api_key_from_config()
        if error:
            self.last_init_error = error
            self.result_queue.put(("initialization_error", error))
            return False
        if not self.api_key or self.api_key == config.PLACEHOLDER_API_KEY:
             # Treat placeholder as invalid key
             error_msg = "API Key not found or not set in config.ini."
             self.last_init_error = error_msg
             self.result_queue.put(("initialization_error", error_msg))
             return False

        # 1. Try building the service object
        temp_service, error = build_youtube_service(self.api_key)
        if error:
            self.last_init_error = f"Failed to build YouTube service object:\n{error}"
            self.result_queue.put(("initialization_error", self.last_init_error))
            return False
        if not temp_service:
            self.last_init_error = "YouTube service object could not be built (unknown reason)."
            self.result_queue.put(("initialization_error", self.last_init_error))
            return False

        # 2. Try a simple, low-quota, general API call to verify the key
        print("# DEBUG: BLL: Verifying API Key with i18nRegions.list call...")
        try:
            # Use i18nRegions.list - requires no specific ID and is low quota.
            test_request = temp_service.i18nRegions().list(
                part="snippet" # Snippet is enough to know it works
            )
            test_response = test_request.execute()
            # We don't strictly need to check the response content.
            # If execute() runs without HttpError, the key is valid for the API.
            print("# DEBUG: BLL: API Key verification successful.")
            # Verification succeeded, assign the service
            self.youtube_service = temp_service # Assign the validated service

        except HttpError as http_err:
            # This is the most common error for an invalid/disabled/restricted key
            print(f"# ERROR: BLL: API Key Verification Failed (HttpError {http_err.resp.status}): {http_err}")
            error_detail = f"API Key validation failed.\nReason: ({http_err.resp.status}) {http_err.reason}."
            try:
                 # Try to extract more specific error from Google's response
                 content = http_err.content.decode('utf-8')
                 import json
                 err_json = json.loads(content)
                 message = err_json.get('error', {}).get('errors', [{}])[0].get('reason', '')
                 if message: error_detail += f"\nDetails: {message}"
                 # Common reasons: 'keyInvalid', 'forbidden', 'keyExpired', 'ipRefererBlocked', etc.
            except Exception:
                 pass # Ignore errors parsing the error content
            error_detail += "\nPlease check your key in config.ini."
            self.last_init_error = error_detail # Store the error
            self.result_queue.put(("initialization_error", error_detail))
            return False
        except Exception as e:
            # Catch other potential errors during the verification call (e.g., network issues)
            print(f"# ERROR: BLL: API Key Verification Failed (Exception): {e}\n{traceback.format_exc()}")
            self.last_init_error = f"Failed during API key verification:\n{e}"
            self.result_queue.put(("initialization_error", self.last_init_error))
            return False

        # If verification passed
        print("# DEBUG: BLL: API Initialized and Verified successfully.")
        self.result_queue.put(("initialization_success", "API Ready."))
        return True

    # --- start_fetch_videos_async (Unchanged from previous step) ---
    def start_fetch_videos_async(self, channel_url, min_views_filter, date_filter_option,
                                 custom_start_date=None, custom_end_date=None):
        if not self.youtube_service:
             # This check becomes even more critical now
             error_msg = self.last_init_error or "API Service not initialized. Cannot fetch videos."
             self.result_queue.put(("error", error_msg))
             return

        log_msg = f"# DEBUG: BLL: Starting async fetch for URL: {channel_url} (Filters: V>={min_views_filter}, Date='{date_filter_option}'"
        if date_filter_option == "Custom Range" and custom_start_date and custom_end_date:
             log_msg += f" [{custom_start_date.strftime('%Y-%m-%d')} to {custom_end_date.strftime('%Y-%m-%d')}]"
        log_msg += ")"
        print(log_msg)

        thread = threading.Thread(
            target=self._fetch_videos_thread_worker,
            args=(channel_url, min_views_filter, date_filter_option, custom_start_date, custom_end_date),
            daemon=True
        )
        thread.start()

    # --- _fetch_videos_thread_worker (Unchanged from previous step) ---
    # ... (rest of BLL code remains the same as in Step 4 of previous response) ...
    def _fetch_videos_thread_worker(self, channel_url, min_views_filter, date_filter_option,
                                     custom_start_date=None, custom_end_date=None):
        print(f"# DEBUG: BLL (Thread): --- Fetch thread started ---")
        self.last_fetched_all_video_details = []
        filtered_videos_for_display = []

        try:
            # 1. Get Channel ID
            channel_id, error = fetch_channel_id_from_url(self.youtube_service, channel_url)
            if error: raise ValueError(f"Could not get Channel ID: {error}")
            if not channel_id: raise ValueError("Could not determine Channel ID from URL.")

            # 2. Get Channel Details
            c_title, uploads_id, error = fetch_channel_details(self.youtube_service, channel_id)
            if error: raise ValueError(f"Could not get channel details for ID {channel_id}: {error}")
            if not c_title or not uploads_id: raise ValueError(f"Missing title or uploads ID for channel {channel_id}.")
            self.channel_title = c_title

            # 3. Get All Video IDs
            all_video_ids, error = fetch_playlist_video_ids(self.youtube_service, uploads_id)
            if error: raise ValueError(f"Could not get video IDs from playlist {uploads_id}: {error}")
            if not all_video_ids:
                 print("# DEBUG: BLL (Thread): No video IDs found in the playlist.")
                 self.result_queue.put(("fetch_success", (c_title, [], [])))
                 return

            print(f"# DEBUG: BLL (Thread): Found {len(all_video_ids)} total video IDs. Fetching details...")

            # 4. Fetch Details for All Videos
            all_details_list_temp, error = fetch_video_details_batch(self.youtube_service, all_video_ids)
            if error: raise ValueError(f"Failed to fetch video details: {error}")

            self.last_fetched_all_video_details = all_details_list_temp
            print(f"# DEBUG: BLL (Thread): Fetched details for {len(self.last_fetched_all_video_details)} videos. Applying filters...")

            # 5. Apply Filters
            passed_filter_count = 0
            today = date.today()
            use_custom_range = (date_filter_option == "Custom Range" and custom_start_date and custom_end_date)
            start_date_filter = None # For fixed ranges

            if not use_custom_range and date_filter_option != config.DEFAULT_DATE_FILTER:
                 try:
                     if date_filter_option == "Past Month": start_date_filter = today - relativedelta(months=1)
                     elif date_filter_option == "Past 3 Months": start_date_filter = today - relativedelta(months=3)
                     elif date_filter_option == "Past 6 Months": start_date_filter = today - relativedelta(months=6)
                     elif date_filter_option == "Past Year": start_date_filter = today - relativedelta(years=1)
                     if start_date_filter: print(f"# DEBUG: BLL (Thread): Fixed date filter active: >= {start_date_filter}")
                 except Exception as date_calc_e:
                      print(f"# WARNING: BLL (Thread): Error calculating date filter: {date_calc_e}. Reverting.")
                      start_date_filter = None
            elif use_custom_range:
                 print(f"# DEBUG: BLL (Thread): Custom date filter active: {custom_start_date} to {custom_end_date}")

            for video_detail in self.last_fetched_all_video_details:
                views = video_detail.get("views", 0)
                date_str = video_detail.get("date", "N/A")
                view_check = views >= min_views_filter if min_views_filter is not None else True
                date_check = True
                video_date_obj = None
                if date_str != "N/A":
                     try: video_date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
                     except ValueError: date_check = False
                if date_check and video_date_obj:
                    if use_custom_range: date_check = (custom_start_date <= video_date_obj <= custom_end_date)
                    elif start_date_filter: date_check = (video_date_obj >= start_date_filter)
                elif date_check and not video_date_obj:
                     if use_custom_range or start_date_filter: date_check = False
                if view_check and date_check:
                    filtered_videos_for_display.append({"video_id": video_detail.get("video_id"), "title": video_detail.get("title", "N/A")})
                    passed_filter_count += 1

            print(f"# DEBUG: BLL (Thread): Filtering complete. {passed_filter_count} videos passed.")
            self.result_queue.put(("fetch_success", (c_title, filtered_videos_for_display, self.last_fetched_all_video_details)))
        except ValueError as ve:
             print(f"# ERROR: BLL (Thread): Fetch failed - {ve}")
             self.result_queue.put(("error", str(ve)))
        except Exception as e:
            print(f"# ERROR: BLL (Thread): UNEXPECTED Error in fetch thread: {e}\n{traceback.format_exc()}")
            self.result_queue.put(("error", f"An unexpected error occurred during fetch: {e}"))
        finally:
            print("# DEBUG: BLL (Thread): --- Fetch thread finished ---")

    # --- start_scrape_videos_async (Unchanged) ---
    def start_scrape_videos_async(self, selected_ids):
        if not selected_ids:
            self.result_queue.put(("error", "No videos were selected for scraping."))
            return
        if not self.last_fetched_all_video_details:
             self.result_queue.put(("error", "Cannot scrape - no video details available from the last fetch."))
             return
        print(f"# DEBUG: BLL: Starting async scrape for {len(selected_ids)} selected videos.")
        thread = threading.Thread(target=self._scrape_videos_thread_worker, args=(selected_ids,), daemon=True)
        thread.start()

    # --- _scrape_videos_thread_worker (Unchanged) ---
    def _scrape_videos_thread_worker(self, selected_ids):
        print("# DEBUG: BLL (Thread): --- Scrape thread started ---")
        all_scraped_data = []
        processed_count = 0
        total_to_process = len(selected_ids)
        details_map = { detail.get('video_id'): detail for detail in self.last_fetched_all_video_details if detail.get('video_id') }
        print(f"# DEBUG: BLL (Thread): Using details_map with {len(details_map)} entries for scraping.")
        try:
            for video_id in selected_ids:
                processed_count += 1
                basic_video_data = details_map.get(video_id)
                if not basic_video_data:
                    all_scraped_data.append({ "Video link": f"https://www.youtube.com/watch?v={video_id}", "Title": "Details Missing", "Views": 0, "Date": "N/A", "Transcript": "N/A (Details Missing)" })
                    continue
                transcript_text, error = fetch_transcript(video_id)
                if error: transcript_text = f"Error State: {error}"
                final_data = { "Video link": f"https://www.youtube.com/watch?v={video_id}", "Title": basic_video_data.get("title", "N/A"), "Views": basic_video_data.get("views", 0), "Date": basic_video_data.get("date", "N/A"), "Transcript": transcript_text }
                all_scraped_data.append(final_data)
            if not all_scraped_data:
                self.result_queue.put(("error", "Scraping completed, but no video data could be fully processed."))
                return
            df = pd.DataFrame(all_scraped_data)
            safe_channel_name = sanitize_filename(self.channel_title)
            filename = f"{safe_channel_name}_transcripts.csv"
            self.result_queue.put(("request_save_dialog", (df, filename)))
        except Exception as e:
            print(f"# ERROR: BLL (Thread): !!! UNEXPECTED Error in scrape thread: {e}\n{traceback.format_exc()}")
            self.result_queue.put(("error", f"An unexpected error occurred during scraping: {e}"))
        finally:
            print("# DEBUG: BLL (Thread): --- Scrape thread finished ---")

    # --- save_dataframe_to_csv (Unchanged) ---
    def save_dataframe_to_csv(self, dataframe, filepath):
        print(f"# DEBUG: BLL: Requesting DAL to save CSV to {filepath}")
        success, error = save_data_to_csv(dataframe, filepath)
        if success:
             self.result_queue.put(("save_success", f"Data successfully saved to:\n{filepath}"))
        else:
             self.result_queue.put(("error", f"Failed to save CSV file:\n{error}"))