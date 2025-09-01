# presentation_layer.py
"""
Handles the User Interface (Tkinter) and user interactions.
Communicates with the Business Logic Layer for operations.
Updates the UI based on results received via a queue.
Manages video list pagination and selection state.
Includes custom date range selection. # Added
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, Toplevel # Added Toplevel
import tkinter.font as tkFont
import queue
import os
import traceback
import sys
import math
from datetime import date, timedelta # To suggest default dates

# --- Import tkcalendar ---
try:
    from tkcalendar import DateEntry
    TKCALENDAR_AVAILABLE = True
except ImportError:
    TKCALENDAR_AVAILABLE = False
    print("# WARNING: UI: tkcalendar library not found. Install using 'pip install tkcalendar'. Custom Date Range disabled.")

# Import layers and config
import config
from BLL import ScraperLogic
from DAO import create_default_config_file, load_api_key_from_config

class YoutubeScraperApp:
    def __init__(self, root):
        self.root = root
        self.result_queue = queue.Queue()
        self.logic = ScraperLogic(self.result_queue)

        # --- Font Setup (Unchanged) ---
        self.font_family = self._get_available_font()
        self.default_font = (self.font_family, 11)
        self.button_font = (self.font_family, 11, "bold")
        self.entry_font = (self.font_family, 12)
        self.video_item_font = (self.font_family, 12)
        self.pagination_font = (self.font_family, 10)

        self.root.title("YouTube Channel Scraper (v3-Layer)")
        self.root.geometry("750x700")
        self.root.config(bg=config.BG_COLOR)
        self.root.columnconfigure(0, weight=1)

        # --- UI State ---
        self.select_all_var = tk.BooleanVar()

        # --- Data & Pagination State ---
        self.all_filtered_videos = []
        self.selected_video_ids = set()
        self.current_page = 1
        self.total_pages = 1
        self.videos_per_page = config.VIDEOS_PER_PAGE

        # --- Custom Date State ---
        self.custom_start_date = None
        self.custom_end_date = None

        # --- Styles (Unchanged from previous step) ---
        self._configure_styles()

        # --- Widgets ---
        self._create_widgets()

        # --- Initial State ---
        self.scrape_button.config(state=tk.DISABLED)
        self.select_all_checkbox.config(state=tk.DISABLED)
        self.fetch_button.config(state=tk.DISABLED)
        self._update_pagination_controls()

        # --- Start background task checker and API initialization ---
        self.check_queue()
        self.logic.initialize_api()

    # --- _get_available_font (Unchanged) ---
    def _get_available_font(self):
        try:
            if self.root:
                 _test_font = tkFont.Font(root=self.root, family=config.DESIRED_FONT_FAMILY, size=10)
                 actual_family = _test_font.actual("family")
                 if actual_family.lower() == config.DESIRED_FONT_FAMILY.lower():
                     return config.DESIRED_FONT_FAMILY
                 else:
                     return config.FALLBACK_FONT_FAMILY
            else: return config.FALLBACK_FONT_FAMILY
        except tk.TclError: return config.FALLBACK_FONT_FAMILY
        except Exception: return config.FALLBACK_FONT_FAMILY

    # --- _configure_styles (Unchanged from previous step) ---
    def _configure_styles(self):
        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.style.configure("Accent.TButton", background=config.BTN_COLOR, foreground=config.BTN_TEXT_COLOR, font=self.button_font, padding=(10, 5), borderwidth=0, relief=tk.FLAT)
        self.style.map("Accent.TButton", background=[('active', '#D05147'), ('disabled', '#aaaaaa')])
        self.style.configure("Video.TCheckbutton", background=config.ITEM_BG, foreground=config.ITEM_FG, font=self.video_item_font, padding=(15, 10), indicatorrelief=tk.FLAT, indicatormargin=-1, borderwidth=0, relief=tk.GROOVE, anchor='w')
        self.style.map("Video.TCheckbutton", background=[('active', config.ITEM_SELECT_BG), ('selected', config.ITEM_SELECT_BG)])
        self.style.configure("SelectAll.TCheckbutton", background=config.BG_COLOR, foreground='white', font=self.default_font, indicatorrelief=tk.FLAT)
        self.style.map("SelectAll.TCheckbutton", background=[('active', config.BG_COLOR)])
        self.style.configure("Filter.TLabel", background=config.BG_COLOR, foreground='white', font=self.default_font)
        self.style.configure("Filter.TEntry", fieldbackground='white', foreground=config.ENTRY_FG_PLACEHOLDER, font=self.default_font, insertcolor=config.ENTRY_FG)
        self.style.configure("Filter.TCombobox", fieldbackground='white', foreground=config.ENTRY_FG, font=self.default_font, arrowcolor=config.BTN_COLOR)
        self.style.map("Filter.TCombobox", fieldbackground=[('readonly', 'white')])
        self.style.configure("TEntry", fieldbackground='white', foreground=config.ENTRY_FG, font=self.default_font, insertcolor=config.ENTRY_FG)
        self.style.configure("Pagination.TButton", background=config.BTN_COLOR, foreground=config.BTN_TEXT_COLOR, font=self.pagination_font, padding=(5, 2), borderwidth=0, relief=tk.FLAT)
        self.style.map("Pagination.TButton", background=[('active', '#D05147'), ('disabled', '#aaaaaa')])
        self.style.configure("Pagination.TLabel", background=config.BG_COLOR, foreground=config.PAGINATION_FG, font=self.pagination_font)
        # Style for DateEntry calendar button (optional, can be themed)
        self.style.configure('DateEntry.TButton', font=('Arial', 9))


    # --- Modified _create_widgets to bind event to date combo ---
    def _create_widgets(self):
        """Creates and packs all the GUI widgets."""
        # --- Top Frame (URL Input & Fetch Button) --- (Unchanged)
        self.top_frame = tk.Frame(self.root, bg=config.BG_COLOR)
        self.top_frame.pack(pady=(20, 5), padx=20, fill=tk.X)
        self.top_frame.columnconfigure(0, weight=1)
        self.url_entry = ttk.Entry(self.top_frame, font=self.entry_font, style="Filter.TEntry")
        self.url_entry.grid(row=0, column=0, sticky="ew", ipady=4, padx=(0, 10))
        self.url_entry.insert(0, config.PLACEHOLDER_URL)
        self.url_entry.bind("<FocusIn>", lambda e: self.on_entry_focus_in(e, self.url_entry, config.PLACEHOLDER_URL))
        self.url_entry.bind("<FocusOut>", lambda e: self.on_entry_focus_out(e, self.url_entry, config.PLACEHOLDER_URL))
        self.fetch_button = ttk.Button(self.top_frame, text="Fetch Videos", style="Accent.TButton", command=self.handle_fetch_button)
        self.fetch_button.grid(row=0, column=1, sticky="e")

        # --- API Status Label --- (Unchanged)
        self.api_status_label = tk.Label(self.top_frame, text="Initializing API...", fg="yellow", bg=config.BG_COLOR, font=self.default_font)
        self.api_status_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(5,0))

        # --- Filter Frame --- (Unchanged structure)
        self.filter_frame = tk.Frame(self.root, bg=config.BG_COLOR)
        self.filter_frame.pack(pady=(0, 10), padx=20, fill=tk.X)
        self.filter_frame.columnconfigure(1, weight=1)
        self.filter_frame.columnconfigure(3, weight=1)

        # Views Filter (Unchanged placement)
        views_label = ttk.Label(self.filter_frame, text="Min Views:", style="Filter.TLabel")
        views_label.grid(row=0, column=0, sticky='w', padx=(0, 5))
        self.views_entry = ttk.Entry(self.filter_frame, width=18, style="Filter.TEntry")
        self.views_entry.grid(row=0, column=1, sticky='ew', ipady=1, padx=(0, 15))
        self.views_entry.insert(0, config.PLACEHOLDER_VIEWS)
        self.views_entry.bind("<FocusIn>", lambda e: self.on_entry_focus_in(e, self.views_entry, config.PLACEHOLDER_VIEWS))
        self.views_entry.bind("<FocusOut>", lambda e: self.on_entry_focus_out(e, self.views_entry, config.PLACEHOLDER_VIEWS))

        # Date Filter (Added event binding)
        date_label = ttk.Label(self.filter_frame, text="Date Range:", style="Filter.TLabel")
        date_label.grid(row=0, column=2, sticky='w', padx=(10, 5))
        self.date_filter_var = tk.StringVar(value=config.DEFAULT_DATE_FILTER)
        self.date_filter_combo = ttk.Combobox(self.filter_frame, textvariable=self.date_filter_var,
                                                values=config.DATE_FILTER_OPTIONS, state='readonly',
                                                width=18, style="Filter.TCombobox", font=self.default_font)
        self.date_filter_combo.grid(row=0, column=3, sticky='ew', ipady=1)
        # Bind selection event
        self.date_filter_combo.bind("<<ComboboxSelected>>", self._handle_date_filter_selection)
        # Disable custom range initially if tkcalendar not found
        if not TKCALENDAR_AVAILABLE:
             self.date_filter_combo['values'] = [opt for opt in config.DATE_FILTER_OPTIONS if opt != "Custom Range"]
             if self.date_filter_var.get() == "Custom Range":
                 self.date_filter_var.set(config.DEFAULT_DATE_FILTER)


        # --- Middle Frame (Scrollable Video List) --- (Unchanged structure)
        self.list_outer_frame = tk.Frame(self.root, bg=config.LIST_AREA_BG, bd=1, relief=tk.SUNKEN)
        self.list_outer_frame.pack(pady=5, padx=20, fill=tk.BOTH, expand=True)
        self.canvas = tk.Canvas(self.list_outer_frame, bg=config.LIST_AREA_BG, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self.list_outer_frame, orient=tk.VERTICAL, command=self.canvas.yview)
        self.video_widgets_frame = tk.Frame(self.canvas, bg=config.LIST_AREA_BG)
        self.canvas_frame_id = self.canvas.create_window((0, 0), window=self.video_widgets_frame, anchor='nw')
        self.canvas.config(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.video_widgets_frame.bind("<Configure>", self.on_frame_configure)
        self.canvas.bind('<Configure>', self.on_canvas_configure)
        self.canvas.bind('<Enter>', self._bind_mousewheel)
        self.canvas.bind('<Leave>', self._unbind_mousewheel)
        self.video_widgets_frame.bind('<Enter>', self._bind_mousewheel)
        self.video_widgets_frame.bind('<Leave>', self._unbind_mousewheel)

        # --- Bottom Frame (Controls) --- (Unchanged structure)
        self.bottom_frame = tk.Frame(self.root, bg=config.BG_COLOR)
        self.bottom_frame.pack(pady=(5, 20), padx=20, fill=tk.X)
        self.bottom_frame.columnconfigure(0, weight=1)
        self.bottom_frame.columnconfigure(1, weight=1)
        self.bottom_frame.columnconfigure(2, weight=1)
        # Row 0: Select All and Pagination
        self.select_all_checkbox = ttk.Checkbutton(self.bottom_frame, text="Select / Deselect All", variable=self.select_all_var, command=self.toggle_select_all, style="SelectAll.TCheckbutton")
        self.select_all_checkbox.grid(row=0, column=0, sticky='w', padx=5, pady=(0, 5))
        self.pagination_frame = tk.Frame(self.bottom_frame, bg=config.BG_COLOR)
        self.pagination_frame.grid(row=0, column=1, sticky='ew')
        self.prev_button = ttk.Button(self.pagination_frame, text="<< Prev", style="Pagination.TButton", command=self.handle_previous_page)
        self.prev_button.pack(side=tk.LEFT, padx=5)
        self.page_label = ttk.Label(self.pagination_frame, text="Page 1 of 1", style="Pagination.TLabel")
        self.page_label.pack(side=tk.LEFT, padx=5)
        self.next_button = ttk.Button(self.pagination_frame, text="Next >>", style="Pagination.TButton", command=self.handle_next_page)
        self.next_button.pack(side=tk.LEFT, padx=5)
        # Row 1: Scrape Button
        self.scrape_button = ttk.Button(self.bottom_frame, text="Scrape Selected Data", style="Accent.TButton", command=self.handle_scrape_button)
        self.scrape_button.grid(row=1, column=0, columnspan=3, pady=(10,0))

    # --- Event Handlers ---

    # Modified handle_fetch_button to get custom dates if needed
    def handle_fetch_button(self):
        """Handles the Fetch button click."""
        print("# DEBUG: UI: Fetch button clicked.")

        # --- CRITICAL CHECK: Ensure API is actually ready ---
        if not self.logic.youtube_service:
             error_msg = self.logic.last_init_error or "API is not ready. Cannot fetch."
             self.show_message("Error", error_msg, is_error=True)
             # Ensure controls remain disabled if API isn't ready
             self.set_controls_enabled(fetch=False, scrape=False, select_all=False)
             return
        # --- End API Check ---

        url = self.url_entry.get().strip()
        if not url or url == config.PLACEHOLDER_URL:
            self.show_message("Error", "Please enter a YouTube channel URL.", is_error=True)
            return

        # ... (rest of filter parsing and BLL call remains the same) ...
        min_views = None
        views_str = self.views_entry.get().strip()
        if views_str and views_str != config.PLACEHOLDER_VIEWS:
            try:
                min_views = int(views_str)
                if min_views < 0: raise ValueError("Views cannot be negative")
            except ValueError:
                self.show_message("Error", "Invalid input for Min Views.", is_error=True)
                return

        date_option = self.date_filter_var.get()
        start_dt = None
        end_dt = None

        if date_option == "Custom Range":
            if self.custom_start_date and self.custom_end_date:
                start_dt = self.custom_start_date
                end_dt = self.custom_end_date
            else:
                self.show_message("Info", "Please select a custom date range first.", is_error=False)
                self._prompt_for_custom_date_range()
                if self.custom_start_date and self.custom_end_date:
                     start_dt = self.custom_start_date
                     end_dt = self.custom_end_date
                else:
                     return # Stop fetch if user cancelled date selection

        self.clear_video_list_and_state()
        self.show_status("Fetching videos...", "yellow") # Show status update
        self.set_controls_enabled(fetch=False, scrape=False, select_all=False) # Disable during fetch
        self._update_pagination_controls()

        self.logic.start_fetch_videos_async(url, min_views, date_option,
                                             custom_start_date=start_dt,
                                             custom_end_date=end_dt)

    # New handler for date filter selection
    def _handle_date_filter_selection(self, event=None):
        """Handles selection changes in the date filter combobox."""
        selected_option = self.date_filter_var.get()
        print(f"# DEBUG: UI: Date filter selection changed to: {selected_option}")
        if selected_option == "Custom Range":
            if TKCALENDAR_AVAILABLE:
                # Reset stored dates before prompting
                self.custom_start_date = None
                self.custom_end_date = None
                self._prompt_for_custom_date_range()
                # If user cancelled, revert selection? Optional, maybe just leave it.
                # if not self.custom_start_date or not self.custom_end_date:
                #     self.date_filter_var.set(config.DEFAULT_DATE_FILTER) # Revert if cancelled
            else:
                self.show_message("Error", "tkcalendar library is required for Custom Range. Please install it.", is_error=True)
                self.date_filter_var.set(config.DEFAULT_DATE_FILTER) # Revert to default
        else:
             # If a fixed range is selected, clear custom dates
             self.custom_start_date = None
             self.custom_end_date = None


    # New method to show custom date range dialog
    def _prompt_for_custom_date_range(self):
        """Opens a Toplevel window to select a custom date range using tkcalendar."""
        if not TKCALENDAR_AVAILABLE: return # Should not happen due to checks, but safety first

        dialog = Toplevel(self.root)
        dialog.title("Select Custom Date Range")
        dialog.config(bg=config.BG_COLOR)
        dialog.transient(self.root) # Keep on top of main window
        dialog.grab_set() # Modal behavior
        dialog.resizable(False, False)

        # Calculate default dates (e.g., start=1 month ago, end=today)
        today = date.today()
        default_start = self.custom_start_date if self.custom_start_date else (today - timedelta(days=30))
        default_end = self.custom_end_date if self.custom_end_date else today

        main_frame = ttk.Frame(dialog, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Start Date
        ttk.Label(main_frame, text="Start Date:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        cal_start = DateEntry(main_frame, width=12, background=config.BTN_COLOR, foreground='white',
                              borderwidth=2, date_pattern='yyyy-mm-dd', year=default_start.year,
                              month=default_start.month, day=default_start.day,
                              style='DateEntry.TButton') # Style the button if needed
        cal_start.grid(row=0, column=1, padx=5, pady=5)

        # End Date
        ttk.Label(main_frame, text="End Date:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        cal_end = DateEntry(main_frame, width=12, background=config.BTN_COLOR, foreground='white',
                            borderwidth=2, date_pattern='yyyy-mm-dd', year=default_end.year,
                            month=default_end.month, day=default_end.day,
                            style='DateEntry.TButton')
        cal_end.grid(row=1, column=1, padx=5, pady=5)

        # --- Button Frame ---
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=2, column=0, columnspan=2, pady=(10, 0))

        temp_storage = {'start': None, 'end': None, 'cancelled': True} # Use dict to pass results back

        def on_ok():
            start = cal_start.get_date()
            end = cal_end.get_date()
            if start > end:
                messagebox.showerror("Invalid Range", "Start date cannot be after end date.", parent=dialog)
                return
            temp_storage['start'] = start
            temp_storage['end'] = end
            temp_storage['cancelled'] = False
            dialog.destroy()

        def on_cancel():
            temp_storage['cancelled'] = True
            dialog.destroy()

        ok_button = ttk.Button(button_frame, text="OK", command=on_ok, style="Accent.TButton")
        ok_button.pack(side=tk.LEFT, padx=10)
        cancel_button = ttk.Button(button_frame, text="Cancel", command=on_cancel, style="Accent.TButton")
        cancel_button.pack(side=tk.LEFT, padx=10)

        # Center the dialog
        dialog.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() // 2) - (dialog.winfo_width() // 2)
        y = self.root.winfo_y() + (self.root.winfo_height() // 2) - (dialog.winfo_height() // 2)
        dialog.geometry(f"+{x}+{y}")

        dialog.wait_window() # Wait here until dialog is closed

        # Process results
        if not temp_storage['cancelled']:
            self.custom_start_date = temp_storage['start']
            self.custom_end_date = temp_storage['end']
            print(f"# DEBUG: UI: Custom dates set: {self.custom_start_date} to {self.custom_end_date}")
        else:
            print("# DEBUG: UI: Custom date selection cancelled.")
            # Optional: Revert combobox if cancel means don't use custom range
            if self.date_filter_var.get() == "Custom Range":
                 self.date_filter_var.set(config.DEFAULT_DATE_FILTER) # Or previous value?
                 self.custom_start_date = None
                 self.custom_end_date = None


    # --- handle_scrape_button (Unchanged from previous step) ---
    def handle_scrape_button(self):
        print("# DEBUG: UI: Scrape button clicked.")
        selected_ids_to_scrape = list(self.selected_video_ids)
        if not selected_ids_to_scrape:
            self.show_message("Info", "No videos selected to scrape.", is_error=False)
            return
        print(f"# DEBUG: UI: Starting scrape for {len(selected_ids_to_scrape)} selected videos.")
        self.show_status(f"Scraping {len(selected_ids_to_scrape)} videos...", "yellow")
        self.set_controls_enabled(fetch=False, scrape=False, select_all=False)
        self._update_pagination_controls()
        self.logic.start_scrape_videos_async(selected_ids_to_scrape)

    # --- toggle_select_all (Unchanged from previous step) ---
    def toggle_select_all(self):
        is_selected = self.select_all_var.get()
        print(f"# DEBUG: UI: Toggle Select All - setting all ({len(self.all_filtered_videos)}) to {is_selected}")
        if is_selected:
            for video_info in self.all_filtered_videos:
                self.selected_video_ids.add(video_info['video_id'])
        else:
            self.selected_video_ids.clear()
        self._display_current_page()

    # --- handle_previous_page (Unchanged from previous step) ---
    def handle_previous_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            print(f"# DEBUG: UI: Navigating to previous page: {self.current_page}")
            self._display_current_page()

    # --- handle_next_page (Unchanged from previous step) ---
    def handle_next_page(self):
        if self.current_page < self.total_pages:
            self.current_page += 1
            print(f"# DEBUG: UI: Navigating to next page: {self.current_page}")
            self._display_current_page()

    # --- UI Update Methods ---

    # --- update_video_list (Unchanged from previous step) ---
    def update_video_list(self, channel_title, filtered_videos_list):
        print(f"# DEBUG: UI: Received {len(filtered_videos_list)} filtered videos for '{channel_title}'. Setting up pagination.")
        self.all_filtered_videos = filtered_videos_list
        self.selected_video_ids.clear()
        self.select_all_var.set(False)
        if not self.all_filtered_videos:
            self.total_pages = 1
            self.current_page = 1
        else:
            self.total_pages = math.ceil(len(self.all_filtered_videos) / self.videos_per_page)
            self.current_page = 1
        print(f"# DEBUG: UI: Total Pages: {self.total_pages}, Videos Per Page: {self.videos_per_page}")
        self._display_current_page()
        can_scrape = bool(self.all_filtered_videos)
        self.set_controls_enabled(fetch=True, scrape=can_scrape, select_all=can_scrape)
        self._update_pagination_controls()

    # --- _display_current_page (Unchanged from previous step) ---
    def _display_current_page(self):
        print(f"# DEBUG: UI: Displaying page {self.current_page} of {self.total_pages}")
        for widget in self.video_widgets_frame.winfo_children():
            widget.destroy()
        start_index = (self.current_page - 1) * self.videos_per_page
        end_index = start_index + self.videos_per_page
        videos_on_page = self.all_filtered_videos[start_index:end_index]
        if not self.all_filtered_videos:
             channel_name = self.logic.channel_title if self.logic.channel_title else "Channel"
             no_results_label = tk.Label(self.video_widgets_frame, text=f"'{channel_name}' found.\nNo videos matched the current filters.", bg=config.LIST_AREA_BG, fg=config.TEXT_COLOR_DARK, font=self.default_font, justify=tk.CENTER, wraplength=400)
             no_results_label.pack(pady=20, padx=10)
        else:
            for video_info in videos_on_page:
                video_id = video_info['video_id']
                title = video_info['title']
                display_text = f"  {title}  "
                is_selected = video_id in self.selected_video_ids
                var = tk.BooleanVar(value=is_selected)
                cb = ttk.Checkbutton(self.video_widgets_frame, text=display_text, variable=var, style="Video.TCheckbutton", takefocus=False, command=lambda v_id=video_id, v_var=var: self._handle_video_selection(v_id, v_var))
                cb.pack(pady=3, padx=(10, 20), fill=tk.X, anchor='w')
        self._update_pagination_controls()
        self.root.update_idletasks()
        self.on_frame_configure()
        self.canvas.yview_moveto(0)

    # --- _handle_video_selection (Unchanged from previous step) ---
    def _handle_video_selection(self, video_id, tk_var):
        if tk_var.get():
            self.selected_video_ids.add(video_id)
            print(f"# DEBUG: UI: Added {video_id} to selection. Total selected: {len(self.selected_video_ids)}")
        else:
            self.selected_video_ids.discard(video_id)
            print(f"# DEBUG: UI: Removed {video_id} from selection. Total selected: {len(self.selected_video_ids)}")
        if len(self.selected_video_ids) == len(self.all_filtered_videos) and self.all_filtered_videos:
             self.select_all_var.set(True)
        else:
             self.select_all_var.set(False)

    # --- _update_pagination_controls (Unchanged from previous step) ---
    def _update_pagination_controls(self):
        if not self.all_filtered_videos:
            self.page_label.config(text="Page 0 of 0")
            self.prev_button.config(state=tk.DISABLED)
            self.next_button.config(state=tk.DISABLED)
        else:
            self.page_label.config(text=f"Page {self.current_page} of {self.total_pages}")
            self.prev_button.config(state=tk.NORMAL if self.current_page > 1 else tk.DISABLED)
            self.next_button.config(state=tk.NORMAL if self.current_page < self.total_pages else tk.DISABLED)

    # --- clear_video_list_and_state (Unchanged from previous step) ---
    def clear_video_list_and_state(self):
         for widget in self.video_widgets_frame.winfo_children():
            widget.destroy()
         self.all_filtered_videos = []
         self.selected_video_ids.clear()
         self.current_page = 1
         self.total_pages = 1
         self.select_all_var.set(False)
         self._update_pagination_controls()
         self.on_frame_configure()
         # Also clear custom dates when clearing list
         self.custom_start_date = None
         self.custom_end_date = None


    # --- set_controls_enabled (Unchanged from previous step) ---
    def set_controls_enabled(self, fetch=True, scrape=True, select_all=True):
        """Sets the enabled/disabled state of the main control buttons and filters."""
        # Determine states based on flags passed AND API readiness
        api_ok = bool(self.logic.youtube_service) # Check if BLL has a valid service

        fetch_state = tk.NORMAL if (fetch and api_ok) else tk.DISABLED
        # Scrape/Select depend on *both* API readiness and videos being loaded
        can_scrape_select = bool(self.all_filtered_videos)
        scrape_state = tk.NORMAL if (scrape and api_ok and can_scrape_select) else tk.DISABLED
        select_all_state = tk.NORMAL if (select_all and api_ok and can_scrape_select) else tk.DISABLED

        self.fetch_button.config(state=fetch_state)
        self.scrape_button.config(state=scrape_state)
        self.select_all_checkbox.config(state=select_all_state)

        # Filters should be enabled only if fetch is possible
        filter_state = fetch_state # Link filter enabling directly to fetch button state
        self.url_entry.config(state=filter_state)
        self.views_entry.config(state=filter_state)

        # Combobox state - slightly more complex
        combo_state = tk.DISABLED # Default to disabled
        if filter_state == tk.NORMAL: # Only enable if filters are generally enabled
             if TKCALENDAR_AVAILABLE or self.date_filter_var.get() != "Custom Range":
                  combo_state = 'readonly'
        self.date_filter_combo.config(state=combo_state)


     # --- show_status (Slight modification for clarity) ---
    def show_status(self, message, color="black"):
        """Updates the status label at the top."""
        # Prepend "API Status: " for consistency? Or keep it cleaner? Let's keep it clean.
        self.api_status_label.config(text=message, fg=color)
        print(f"# STATUS: UI: {message}")


    # --- show_message (Refined status reset logic) ---
    def show_message(self, title, message, is_error=True):
        """Shows a messagebox, logs the message, and resets UI state."""
        print(f"# {'ERROR' if is_error else 'INFO'}: UI: {title} - {message}")
        if is_error:
            messagebox.showerror(title, message)
        else:
            messagebox.showinfo(title, message)

        # --- Reset UI State AFTER message box ---
        api_ok = bool(self.logic.youtube_service)
        self.set_controls_enabled(fetch=api_ok,
                                  scrape=bool(self.all_filtered_videos) and api_ok,
                                  select_all=bool(self.all_filtered_videos) and api_ok)
        self._update_pagination_controls()

        # Reset status label based on *actual* API state
        if api_ok:
             self.show_status("API Ready.", "green")
        else:
             # Display the stored initialization error message, or a default
             error_to_show = self.logic.last_init_error or "API Initialization Failed."
             # Shorten long error messages for the label if needed
             if len(error_to_show) > 100:
                 error_to_show = error_to_show[:97] + "..."
             self.show_status(error_to_show, config.ERROR_FG)


    # --- prompt_and_save_csv (Refined state reset logic) ---
    def prompt_and_save_csv(self, dataframe, suggested_filename):
        """Prompts the user for a save location and asks BLL to save."""
        print(f"# DEBUG: UI: Prompting user to save file: {suggested_filename}")
        filepath = filedialog.asksaveasfilename(initialdir=".", initialfile=suggested_filename, defaultextension=".csv", filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])

        # --- Reset UI State AFTER dialog closes ---
        api_ok = bool(self.logic.youtube_service)
        self.set_controls_enabled(fetch=api_ok,
                                  scrape=bool(self.all_filtered_videos) and api_ok,
                                  select_all=bool(self.all_filtered_videos) and api_ok)
        self._update_pagination_controls()

        # Reset status label based on API state (as save doesn't change API state)
        if api_ok:
             self.show_status("API Ready.", "green")
        else:
             error_to_show = self.logic.last_init_error or "API Initialization Failed."
             if len(error_to_show) > 100: error_to_show = error_to_show[:97] + "..."
             self.show_status(error_to_show, config.ERROR_FG)
        # --- End Reset UI State ---


        if filepath:
            print(f"# DEBUG: UI: User chose filepath: {filepath}")
            self.show_status(f"Saving data to {os.path.basename(filepath)}...", "yellow") # Temp status
            self.logic.save_dataframe_to_csv(dataframe, filepath)
        else:
            print("# DEBUG: UI: User cancelled save operation.")
            # No need to call show_message("Cancelled") as state is already reset above


    # --- Queue Checking (Adjusted init message handling) ---
    def check_queue(self):
        """Checks the queue for messages from the BLL and processes them."""
        try:
            message = self.result_queue.get_nowait()
            msg_type, payload = message[0], message[1]
            print(f"# DEBUG: UI: --- Message received from queue: Type='{msg_type}' ---")

            if msg_type == "initialization_success":
                # BLL confirmed API is valid and ready
                self.show_status(payload, "green")
                # Only enable fetch initially. Scrape/Select depend on results.
                self.set_controls_enabled(fetch=True, scrape=False, select_all=False)

            elif msg_type == "initialization_error":
                 # BLL failed initialization (loading, building, or verification)
                 error_msg = str(payload)
                 # Display persistent error status
                 status_msg = self.logic.last_init_error or "API Init Error" # Use stored msg
                 if len(status_msg) > 100: status_msg = status_msg[:97] + "..."
                 self.show_status(status_msg, config.ERROR_FG)
                 # Ensure all core controls are disabled
                 self.set_controls_enabled(fetch=False, scrape=False, select_all=False)
                 # Show the detailed error in a popup
                 messagebox.showerror("API Initialization Error", error_msg) # Use full error here
                 # Try to help user by creating config if needed
                 created, cfg_msg = create_default_config_file()
                 if created and cfg_msg:
                      messagebox.showinfo("Config File", cfg_msg)

            elif msg_type == "fetch_success":
                # API must be OK if we got here
                channel_title, filtered_list, _ = payload
                status_msg = f"Fetched {len(filtered_list)} videos matching filters."
                if len(status_msg) > 70 : status_msg = status_msg[:67]+"..." # Shorten if needed
                self.show_status(status_msg, "green")
                self.update_video_list(channel_title, filtered_list) # This enables scrape/select if list not empty

            elif msg_type == "request_save_dialog":
                df, filename = payload
                self.prompt_and_save_csv(df, filename) # This handles resetting state/status

            elif msg_type == "save_success":
                self.show_status("Save Complete.", "green")
                self.show_message("Success", payload, is_error=False) # Handles state/status reset

            elif msg_type == "error":
                # General error during fetch/scrape etc. API *might* still be ok.
                error_payload = str(payload)
                self.show_status(f"Error occurred.", config.ERROR_FG) # Generic status
                self.show_message("Operation Error", error_payload, is_error=True) # Handles state/status reset

            else:
                # Unknown message type - try resetting state reasonably
                print(f"# WARNING: UI: Unknown message type in queue: {msg_type}")
                api_ok = bool(self.logic.youtube_service)
                self.set_controls_enabled(fetch=api_ok,
                                          scrape=bool(self.all_filtered_videos) and api_ok,
                                          select_all=bool(self.all_filtered_videos) and api_ok)
                self._update_pagination_controls()
                if api_ok: self.show_status("API Ready.", "green")
                else: self.show_status(self.logic.last_init_error or "API Error", config.ERROR_FG)


        except queue.Empty:
            pass
        except Exception as e:
            # Critical UI error handling (same as before)
            error_msg = f"Critical UI Error processing queue message: {e}"
            print(f"# CRITICAL: UI: {error_msg}\n{traceback.format_exc()}")
            self.show_message("UI Error", error_msg, is_error=True)
            self.set_controls_enabled(fetch=False, scrape=False, select_all=False) # Safest state
            self._update_pagination_controls()
            self.show_status("UI Error Occurred.", config.ERROR_FG)


        self.root.after(100, self.check_queue)

    # --- Placeholder Logic (Unchanged) ---
    def on_entry_focus_in(self, event, entry_widget, placeholder):
        if entry_widget.get() == placeholder:
            entry_widget.delete(0, tk.END)
            entry_widget.config(foreground=config.ENTRY_FG, style="TEntry")
    def on_entry_focus_out(self, event, entry_widget, placeholder):
        if not entry_widget.get():
            entry_widget.insert(0, placeholder)
            entry_widget.config(foreground=config.ENTRY_FG_PLACEHOLDER, style="Filter.TEntry")

    # --- Scrollable Canvas Helpers (Unchanged) ---
    def on_frame_configure(self, event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
    def on_canvas_configure(self, event):
        self.canvas.itemconfig(self.canvas_frame_id, width=event.width)
    def _on_mousewheel(self, event):
        delta = 0
        if sys.platform.startswith('win'): delta = -int(event.delta / 120)
        elif sys.platform.startswith('linux'): delta = -1 if event.num == 4 else 1 if event.num == 5 else 0
        elif sys.platform == 'darwin': delta = event.delta
        if delta: self.canvas.yview_scroll(delta, "units")
    def _bind_mousewheel(self, event):
        if sys.platform.startswith('linux'):
            self.canvas.bind_all("<Button-4>", self._on_mousewheel)
            self.canvas.bind_all("<Button-5>", self._on_mousewheel)
        else: self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
    def _unbind_mousewheel(self, event):
        if sys.platform.startswith('linux'):
            self.canvas.unbind_all("<Button-4>")
            self.canvas.unbind_all("<Button-5>")
        else: self.canvas.unbind_all("<MouseWheel>")