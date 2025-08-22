# -*- coding: utf-8 -*-
"""
Theme Management for VOSK ASR Manager Pro

This module handles loading, parsing, and applying color themes to the application.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional

class ThemeManager:
    """
    Manages loading theme data from JSON and generating Qt Style Sheets.
    """
    def __init__(self, config_dir: Path):
        self.config_path = config_dir / "themes.json"
        self.themes: Dict[str, Dict[str, str]] = {}
        self.default_theme_name = "Default Dark"
        self._load_themes()

    def _load_themes(self):
        """Loads theme definitions from the JSON file."""
        if not self.config_path.exists():
            print(f"WARNING: themes.json not found at {self.config_path}. Using fallback theme.")
            self.themes[self.default_theme_name] = self._get_fallback_theme()
            return

        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self.themes = json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            print(f"ERROR: Failed to load or parse themes.json: {e}. Using fallback theme.")
            self.themes[self.default_theme_name] = self._get_fallback_theme()

    def get_theme_names(self) -> List[str]:
        """Returns a list of available theme names."""
        return list(self.themes.keys())

    def get_theme_palette(self, theme_name: str) -> Optional[Dict[str, str]]:
        """Gets the color palette for a given theme name."""
        return self.themes.get(theme_name)

    def get_stylesheet(self, theme_name: str) -> str:
        """Generates a full Qt Style Sheet (QSS) for the given theme."""
        palette = self.get_theme_palette(theme_name)
        if not palette:
            print(f"WARNING: Theme '{theme_name}' not found. Using fallback.")
            palette = self._get_fallback_theme()

        # A more comprehensive QSS could be built here.
        # This is a starting point.
        qss = f"""
            QWidget {{
                background-color: {palette.get("background_primary", "#2a2a2a")};
                color: {palette.get("text_primary", "#e0e0e0")};
                border: none;
            }}
            QMainWindow, QDialog {{
                background-color: {palette.get("background_primary", "#2a2a2a")};
            }}
            #PartialDisplay {{
                color: {palette.get("text_secondary", "#c0c0c0")};
                font-style: italic;
            }}
            #RestartNoticeLabel {{
                color: {palette.get("accent_warning", "#ffa500")};
            }}
            QGroupBox {{
                background-color: {palette.get("background_secondary", "#3a3a3a")};
                border: 1px solid {palette.get("border_primary", "#555555")};
                border-radius: 5px;
                margin-top: 1ex; /* leave space for the title */
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                subcontrol-position: top center;
                padding: 0 3px;
            }}
            QPushButton {{
                background-color: {palette.get("accent_primary", "#66ccff")};
                color: {palette.get("text_primary", "#000000")};
                border-radius: 3px;
                padding: 5px;
            }}
            QPushButton:hover {{
                background-color: {palette.get("accent_primary_hover", "#88ddff")};
            }}
            QPushButton:disabled {{
                background-color: {palette.get("background_tertiary", "#4a4a4a")};
                color: {palette.get("text_secondary", "#888888")};
            }}
            QTextEdit, QComboBox {{
                background-color: {palette.get("background_tertiary", "#4a4a4a")};
                border: 1px solid {palette.get("border_primary", "#555555")};
                border-radius: 3px;
                padding: 2px;
            }}
            QComboBox::drop-down {{
                border: none;
            }}
            QProgressBar {{
                border: 1px solid {palette.get("border_primary", "#555555")};
                border-radius: 3px;
                text-align: center;
            }}
            QProgressBar::chunk {{
                background-color: {palette.get("accent_positive", "#00cc66")};
            }}
            QStatusBar {{
                color: {palette.get("text_secondary", "#c0c0c0")};
            }}
        """
        return qss

    def _get_fallback_theme(self) -> Dict[str, str]:
        """Returns a hardcoded fallback theme if the JSON is missing or corrupt."""
        return {
            "background_primary": "#2a2a2a",
            "background_secondary": "#3a3a3a",
            "background_tertiary": "#4a4a4a",
            "text_primary": "#e0e0e0",
            "text_secondary": "#c0c0c0",
            "text_highlight": "#ffffff",
            "border_primary": "#555555",
            "accent_primary": "#66ccff",
            "accent_primary_hover": "#88ddff",
            "accent_positive": "#00cc66",
            "accent_negative": "#ff4d4d",
            "accent_warning": "#ffa500"
        }
