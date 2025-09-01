# main.py
"""
Main entry point for the YouTube Scraper application.
Initializes the Tkinter root and the Presentation Layer.
"""

import tkinter as tk
from PL import YoutubeScraperApp
from DAO import create_default_config_file # Import config helper
import config # For placeholder check if needed

if __name__ == "__main__":
    # Optional: Create a default config file on first run if it doesn't exist
    # This helps the user get started.
    created, msg = create_default_config_file()
    # We don't necessarily need to show a messagebox here,
    # the presentation layer will handle warnings if the key isn't set.

    # --- Main Execution ---
    root = tk.Tk()
    app = YoutubeScraperApp(root)
    root.mainloop()