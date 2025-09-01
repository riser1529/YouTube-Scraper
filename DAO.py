# data_access_layer.py
"""
Handles all direct interactions with external data sources:
- YouTube Data API v3
- YouTube Transcript API
- Configuration Files (config.ini)
- CSV File Saving
"""
import os
import sys
import re
import configparser
import pandas as pd
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from youtube_transcript_api import YouTubeTranscriptApi, NoTranscriptFound, TranscriptsDisabled
import traceback
import datetime

import config # Import constants from config.py

# --- Helper: Get Script Directory ---
def get_script_directory():
    """Gets the directory containing the script or frozen executable."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    else:
        # Fallback for running as script (might need adjustment based on structure)
        # Assuming data_access_layer.py is in the same root as main.py
        return os.path.dirname(os.path.abspath(__file__))

# --- Configuration File Handling ---
def load_api_key_from_config():
    """Loads the API key from config.ini in the script's directory."""
    config_path = os.path.join(get_script_directory(), config.CONFIG_FILENAME)
    parser = configparser.ConfigParser()

    if not os.path.exists(config_path):
        print(f"# INFO: Configuration file '{config.CONFIG_FILENAME}' not found.")
        return None, f"Configuration file '{config.CONFIG_FILENAME}' not found.\nPlease create it in the application directory with:\n[{config.API_CONFIG_SECTION}]\n{config.API_CONFIG_KEY} = YOUR_YOUTUBE_API_KEY"

    try:
        parser.read(config_path)
        api_key = parser.get(config.API_CONFIG_SECTION, config.API_CONFIG_KEY, fallback=None)
        if not api_key or api_key == config.PLACEHOLDER_API_KEY:
            print(f"# WARNING: API Key not found or not set in '{config_path}'")
            return None, f"API Key not set in '{config.CONFIG_FILENAME}'.\nPlease add your key under [{config.API_CONFIG_SECTION}].\n{config.API_CONFIG_KEY} = YOUR_YOUTUBE_API_KEY"
        print(f"# DEBUG: DAL: Successfully loaded API Key from {config_path}")
        return api_key, None # Return key and no error message
    except configparser.Error as e:
        error_msg = f"Error parsing '{config.CONFIG_FILENAME}': {e}"
        print(f"# ERROR: DAL: {error_msg}")
        return None, error_msg
    except Exception as e:
        error_msg = f"Unexpected error loading API key: {e}"
        print(f"# ERROR: DAL: {error_msg}")
        return None, error_msg

def create_default_config_file():
    """Creates a default config.ini if it doesn't exist."""
    config_path = os.path.join(get_script_directory(), config.CONFIG_FILENAME)
    if os.path.exists(config_path):
        return True, None # Already exists

    parser = configparser.ConfigParser()
    parser[config.API_CONFIG_SECTION] = {config.API_CONFIG_KEY: config.PLACEHOLDER_API_KEY}
    try:
        with open(config_path, 'w') as configfile:
            parser.write(configfile)
        msg = f"Created default config file: {config_path}. Please edit it with your API key."
        print(f"# INFO: DAL: {msg}")
        return True, msg
    except Exception as e:
        error_msg = f"Could not create default config file {config_path}: {e}"
        print(f"# ERROR: DAL: {error_msg}")
        return False, error_msg


# --- YouTube API Service ---
def build_youtube_service(api_key):
    """Builds and returns the YouTube Data API service object."""
    if not api_key:
        return None, "API Key is missing."
    try:
        service = build('youtube', 'v3', developerKey=api_key)
        print("# DEBUG: DAL: YouTube service built successfully.")
        return service, None
    except HttpError as e:
        error_msg = f"HTTP error building YouTube service: {e}. Check API Key & Quota."
        print(f"# ERROR: DAL: {error_msg}\nContent: {e.content}")
        return None, error_msg
    except Exception as e:
        error_msg = f"Failed to build YouTube service: {e}. Check internet connection."
        print(f"# ERROR: DAL: {error_msg}\n{traceback.format_exc()}")
        return None, error_msg

# --- YouTube API Calls ---
def fetch_channel_id_from_url(youtube_service, channel_url):
    """Attempts to resolve a channel URL to a Channel ID using various methods."""
    if not youtube_service:
        return None, "YouTube service not available."

    # 1. Handle (@handle)
    match_handle = re.search(r'youtube\.com/@([\w.-]+)', channel_url)
    if match_handle:
        handle = match_handle.group(1)
        print(f"# DEBUG: DAL: Found handle: @{handle}. Trying search API...")
        try:
            search_response = youtube_service.search().list(q=handle, type='channel', part='id', maxResults=1).execute()
            if search_response.get('items'):
                channel_id = search_response['items'][0]['id']['channelId']
                print(f"# DEBUG: DAL: Resolved handle @{handle} to Channel ID: {channel_id}")
                return channel_id, None
            else:
                print(f"# DEBUG: DAL: Search API returned no items for handle: @{handle}")
                # Continue trying other methods
        except HttpError as e:
            error_msg = f"API Search Error for handle '@{handle}': {e}"
            print(f"# ERROR: DAL: {error_msg}\nStatus: {e.resp.status}, Content: {e.content}")
            return None, error_msg
        except Exception as e:
            error_msg = f"Error searching for handle '@{handle}': {e}"
            print(f"# ERROR: DAL: {error_msg}\n{traceback.format_exc()}")
            return None, error_msg # Stop if a non-HTTP error occurs during search

    # 2. Direct Channel ID
    match_id = re.search(r'youtube\.com/channel/([\w-]+)', channel_url)
    if match_id:
        channel_id = match_id.group(1)
        print(f"# DEBUG: DAL: Found Channel ID directly in URL: {channel_id}")
        return channel_id, None

    # 3. Custom URL (Legacy - /c/ or /user/)
    match_custom_user = re.search(r'youtube\.com/(?:c|user)/([\w-]+)', channel_url)
    if match_custom_user:
        name = match_custom_user.group(1)
        print(f"# DEBUG: DAL: Found custom/user name: {name}. Trying channels.list(forUsername=)...")
        try:
            # Try forUsername first (less common now)
            channel_response = youtube_service.channels().list(forUsername=name, part='id', maxResults=1).execute()
            if channel_response.get('items'):
                channel_id = channel_response['items'][0]['id']
                print(f"# DEBUG: DAL: Resolved username {name} to Channel ID: {channel_id}")
                return channel_id, None
            else:
                 # Fallback to search if forUsername fails
                 print(f"# DEBUG: DAL: channels.list(forUsername={name}) failed, trying search(q={name})...")
                 search_response = youtube_service.search().list(q=name, type='channel', part='id', maxResults=1).execute()
                 if search_response.get('items'):
                     channel_id = search_response['items'][0]['id']['channelId']
                     print(f"# DEBUG: DAL: Resolved name {name} via search to Channel ID: {channel_id}")
                     return channel_id, None
                 else:
                     print(f"# DEBUG: DAL: Could not resolve custom/user name: {name} via any method.")
                     # Continue (although unlikely to succeed now)

        except HttpError as e:
             error_msg = f"API Resolution Error for name '{name}': {e}"
             print(f"# ERROR: DAL: {error_msg}\nStatus: {e.resp.status}, Content: {e.content}")
             return None, error_msg
        except Exception as e:
             error_msg = f"Error resolving name '{name}': {e}"
             print(f"# ERROR: DAL: {error_msg}\n{traceback.format_exc()}")
             return None, error_msg # Stop if a non-HTTP error occurs

    # If none of the above worked
    print("# DEBUG: DAL: Could not determine Channel ID from URL using any method.")
    return None, "Could not determine Channel ID from the provided URL. Check the URL format."


def fetch_channel_details(youtube_service, channel_id):
    """Fetches channel title and uploads playlist ID."""
    if not youtube_service or not channel_id:
        return None, None, "YouTube service or Channel ID missing."
    try:
        print(f"# DEBUG: DAL: Getting details for Channel ID: {channel_id}")
        channel_response = youtube_service.channels().list(
            id=channel_id,
            part='snippet,contentDetails'
        ).execute()

        if not channel_response.get('items'):
            print("# DEBUG: DAL: Channel not found by ID.")
            return None, None, f"Channel with ID '{channel_id}' not found."

        channel_item = channel_response['items'][0]
        channel_title = channel_item['snippet']['title']
        uploads_playlist_id = channel_item['contentDetails']['relatedPlaylists']['uploads']
        print(f"# DEBUG: DAL: Found Title: '{channel_title}', Uploads Playlist ID: {uploads_playlist_id}")
        return channel_title, uploads_playlist_id, None
    except HttpError as e:
        error_msg = f"API Error getting channel details: {e}"
        print(f"# ERROR: DAL: {error_msg}\nStatus: {e.resp.status}, Content: {e.content}")
        return None, None, error_msg
    except Exception as e:
        error_msg = f"Unexpected error getting channel details: {e}"
        print(f"# ERROR: DAL: {error_msg}\n{traceback.format_exc()}")
        return None, None, error_msg

def fetch_playlist_video_ids(youtube_service, playlist_id):
    """Fetches all video IDs from a given playlist ID."""
    if not youtube_service or not playlist_id:
        return None, "YouTube service or Playlist ID missing."

    video_ids = []
    next_page_token = None
    page_count = 0
    print(f"# DEBUG: DAL: Getting video IDs from Playlist ID: {playlist_id}")
    try:
        while True:
            page_count += 1
            print(f"# DEBUG: DAL: Fetching page {page_count} of playlist items (token: {next_page_token})...")
            playlist_response = youtube_service.playlistItems().list(
                playlistId=playlist_id,
                part='snippet', # Only need snippet for videoId
                maxResults=50,
                pageToken=next_page_token
            ).execute()

            items = playlist_response.get('items', [])
            print(f"# DEBUG: DAL: Found {len(items)} items on page {page_count}.")
            for item in items:
                snippet = item.get('snippet')
                if snippet and 'resourceId' in snippet and snippet['resourceId'].get('kind') == 'youtube#video':
                    video_id = snippet['resourceId'].get('videoId')
                    if video_id:
                        video_ids.append(video_id)
                    else:
                         print(f"# DEBUG: DAL: Skipping playlist item with missing videoId: {item.get('id')}")
                else:
                     print(f"# DEBUG: DAL: Skipping item (not a video or missing resourceId): {item.get('id')}, Snippet: {snippet}")


            next_page_token = playlist_response.get('nextPageToken')
            if not next_page_token:
                print(f"# DEBUG: DAL: No more pages. Total video IDs found: {len(video_ids)}")
                break
        return video_ids, None
    except HttpError as e:
        error_msg = f"API Error getting playlist items (page {page_count}): {e}"
        print(f"# ERROR: DAL: {error_msg}\nStatus: {e.resp.status}, Content: {e.content}")
        return None, error_msg
    except Exception as e:
        error_msg = f"Unexpected error getting playlist items (page {page_count}): {e}"
        print(f"# ERROR: DAL: {error_msg}\n{traceback.format_exc()}")
        return None, error_msg

def fetch_video_details_batch(youtube_service, video_ids):
    """Fetches details (id, title, views, date, duration_iso) for a batch of video IDs."""
    if not youtube_service or not video_ids:
        return [], "YouTube service or video IDs list missing."

    all_video_data = []
    print(f"# DEBUG: DAL: Fetching details for {len(video_ids)} video IDs...")
    try:
        # Process in batches of 50 (API limit)
        for i in range(0, len(video_ids), 50):
            batch_ids = video_ids[i:i + 50]
            print(f"# DEBUG: DAL: Processing batch {i//50 + 1} for details, IDs: {batch_ids}")
            video_response = youtube_service.videos().list(
                id=','.join(batch_ids),
                part='snippet,statistics,contentDetails' # Fetch all needed parts
            ).execute()

            for item in video_response.get('items', []):
                video_id = item['id']
                snippet = item.get('snippet', {})
                stats = item.get('statistics', {})
                content_details = item.get('contentDetails', {})

                published_at_raw = snippet.get('publishedAt', 'N/A')
                formatted_date = published_at_raw # Default
                try:
                    # Parse ISO 8601 date and format
                    dt_obj = datetime.datetime.fromisoformat(published_at_raw.replace('Z', '+00:00'))
                    formatted_date = dt_obj.strftime('%Y-%m-%d')
                except ValueError:
                    print(f"# WARNING: DAL: Could not parse date '{published_at_raw}' for video {video_id}")

                data = {
                    "video_id": video_id,
                    "title": snippet.get('title', 'N/A'),
                    "views": int(stats.get('viewCount', 0)), # Ensure integer
                    "date": formatted_date,
                    "duration_iso": content_details.get('duration', '') # ISO 8601 duration
                }
                all_video_data.append(data)

        print(f"# DEBUG: DAL: Finished fetching details. Found data for {len(all_video_data)} videos.")
        return all_video_data, None
    except HttpError as e:
        error_msg = f"API Error getting video details: {e}"
        print(f"# ERROR: DAL: {error_msg}\nStatus: {e.resp.status}, Content: {e.content}")
        return [], error_msg # Return empty list on error
    except Exception as e:
        error_msg = f"Unexpected error getting video details: {e}"
        print(f"# ERROR: DAL: {error_msg}\n{traceback.format_exc()}")
        return [], error_msg # Return empty list on error


# --- Transcript API Handling ---
def fetch_transcript(video_id):
    """
    Fetches the transcript for a single video ID.
    Handles transcript availability, disabled transcripts, and potential errors during fetch/processing.
    Returns a tuple: (transcript_text_or_status_message, error_object_or_None).
    """
    print(f"# DEBUG: DAL: Attempting to fetch transcript for {video_id}...")
    try:
        # 1. List available transcripts for the video
        transcript_list_api = YouTubeTranscriptApi.list_transcripts(video_id)
        target_transcript = None

        # 2. Find the most suitable transcript based on preferences
        try:
            # Try finding preferred generated transcripts first
            target_transcript = transcript_list_api.find_generated_transcript(config.PREFERRED_TRANSCRIPT_LANGS)
            print(f"# DEBUG: DAL: Found generated transcript ({target_transcript.language}) for {video_id}.")
        except NoTranscriptFound:
            print(f"# DEBUG: DAL: No generated transcript in {config.PREFERRED_TRANSCRIPT_LANGS} for {video_id}. Trying manual...")
            # Try finding preferred manual transcripts if generated failed
            try:
                target_transcript = transcript_list_api.find_manually_created_transcript(config.PREFERRED_TRANSCRIPT_LANGS)
                print(f"# DEBUG: DAL: Found manual transcript ({target_transcript.language}) for {video_id}.")
            except NoTranscriptFound:
                print(f"# DEBUG: DAL: No manual transcript in {config.PREFERRED_TRANSCRIPT_LANGS} for {video_id}. Trying any available...")
                # Fallback: Get the first available transcript regardless of language or type
                try:
                    # Directly iterate over the list_transcripts object
                    for transcript in transcript_list_api:
                        target_transcript = transcript
                        print(f"# DEBUG: DAL: Falling back to first available transcript ({target_transcript.language}, generated={target_transcript.is_generated}) for {video_id}")
                        break # Use the first one found
                except Exception as list_iter_err:
                     # Highly unlikely, but catch errors iterating the transcript list
                     print(f"# WARNING: DAL: Error iterating available transcripts for {video_id}: {list_iter_err}")


        # 3. Fetch and process the chosen transcript segments if one was found
        if target_transcript:
            try:
                print(f"# DEBUG: DAL: Fetching segments for transcript ({target_transcript.language})...")
                transcript_segments = target_transcript.fetch()
                segment_texts = []

                # --- MODIFIED SEGMENT PROCESSING ---
                for i, segment in enumerate(transcript_segments):
                    try:
                        # Correctly access the text using attribute notation
                        text = segment.text
                        # Optional: Basic cleaning (e.g., remove extra whitespace within segment)
                        cleaned_text = ' '.join(text.split())
                        if cleaned_text: # Avoid adding empty strings if a segment was just whitespace
                           segment_texts.append(cleaned_text)
                    except AttributeError:
                        # Handle cases where a segment object might unexpectedly lack the .text attribute
                        print(f"# WARNING: DAL: Segment {i} for video {video_id} lacks 'text' attribute. Segment type: {type(segment)}, Content: {segment}")
                    except Exception as seg_err:
                         # Catch any other unexpected error processing a single segment
                         print(f"# WARNING: DAL: Error processing segment {i} for video {video_id}: {seg_err}")
                # --- END MODIFIED SEGMENT PROCESSING ---

                if segment_texts:
                    # Join the cleaned segments into a single string
                    full_transcript = " ".join(segment_texts) # Already replaced \n implicitly above
                    print(f"# DEBUG: DAL: Transcript processed successfully ({target_transcript.language}) for {video_id}.")
                    # Return the transcript text and None for the error object
                    return full_transcript, None
                else:
                    # Transcript object existed and fetch maybe worked, but no usable text extracted
                    msg = "Transcript fetched but no text segments could be extracted."
                    print(f"# WARNING: DAL: {msg} for {video_id}.")
                    # Return the status message and None for the error object
                    return msg, None

            except Exception as fetch_err:
                # Catch errors during the .fetch() call or during segment joining
                error_msg = f"Error processing transcript segments: {fetch_err}"
                print(f"# ERROR: DAL: {error_msg} for {video_id}\n{traceback.format_exc()}")
                # Return an error status message and None for the error object
                return f"Error processing transcript: {type(fetch_err).__name__}", None
        else:
            # No suitable transcript object was found after all checks
            print(f"# DEBUG: DAL: No usable transcript track found for {video_id}.")
            # Return the status message and None for the error object
            return "Transcript not available", None

    except TranscriptsDisabled:
        # Specifically catch when transcripts are disabled for the video
        print(f"# DEBUG: DAL: Transcripts disabled for {video_id}.")
        # Return the status message and None for the error object
        return "Transcripts disabled", None
    except HttpError as http_err:
        # Catch potential HTTP errors during the initial list_transcripts call (e.g., 404 Not Found)
        error_msg = f"HTTP Error ({http_err.resp.status}) listing transcripts for {video_id}: {http_err}"
        print(f"# ERROR: DAL: {error_msg}")
        # Return an error status message and the original exception object
        return f"API Error listing transcripts: Status {http_err.resp.status}", http_err
    except Exception as e:
        # Catch any other unexpected errors during the listing or finding process
        error_msg = f"Unexpected error fetching/listing transcript: {e}"
        print(f"# ERROR: DAL: {error_msg} for {video_id}\n{traceback.format_exc()}")
        # Return an error status message and the original exception object
        return f"Error fetching transcript: {type(e).__name__}", e

# --- CSV Saving ---
def save_data_to_csv(dataframe, filepath):
    """Saves a Pandas DataFrame to a CSV file."""
    if dataframe is None or dataframe.empty:
        return False, "No data available to save."
    if not filepath:
        return False, "No save filepath specified."

    try:
        # Ensure columns are in the desired order, fill missing with N/A
        final_df = dataframe.reindex(columns=config.CSV_COLUMNS, fill_value="N/A")
        final_df.to_csv(filepath, index=False, encoding='utf-8-sig') # utf-8-sig for Excel compatibility
        print(f"# DEBUG: DAL: CSV saved successfully to {filepath}.")
        return True, None # Success
    except Exception as e:
        error_msg = f"Failed to save CSV file to {filepath}: {e}"
        print(f"# ERROR: DAL: {error_msg}\n{traceback.format_exc()}")
        return False, error_msg