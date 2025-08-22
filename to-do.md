# VOSK ASR Manager Pro - Feature Roadmap

This document outlines the plans for new features for the application.

---

## 1. Advanced Theming System

This feature will add a flexible, multi-theme (light/dark) system to the application.

### 1.1. Core Architecture
-   [x] **Create a `themes.json` file**: This file will store theme definitions as JSON objects.
-   [x] **Create a `themes.py` module**: This will load themes from `themes.json` at startup and manage the active theme.

### 1.2. Implementation
-   [x] **Dynamic Stylesheets**: The `themes.py` module will contain a function to generate a full Qt Style Sheet (QSS) string from a theme palette.
-   [ ] **Refactor UI**: Replace all hardcoded colors and styles in `vosk_asr_v1.4.py` with code that fetches colors from the active theme palette.

### 1.3. UI and User Experience
-   [x] **Theme Selection UI**: Add a `QComboBox` (dropdown menu) to the "Settings" tab to allow users to select their preferred theme.
-   [x] **Live-Switching**: Implement the logic to instantly apply a newly selected theme across the entire application without a restart.
-   [x] **Persist User Choice**: Save the user's selected theme name to `QSettings` and load it on application startup.

---

## 2. Global Hotkey System

This feature will allow users to control the application with configurable, system-wide keyboard hotkeys.

### 2.1. Core Architecture
-   [x] **Create a `HotkeyManager` Class**: This class in `vosk_asr_v1.4.py` will run a `pynput.keyboard.Listener` in a background thread.
-   [ ] **State Machine Implementation**: The `HotkeyManager` needs its state machine logic for chained/multi-press keys to be fully implemented.
-   [x] **Integrate with Main GUI**: The main window will instantiate and manage the `HotkeyManager`, providing it with the necessary callback functions for each action.

### 2.2. Configuration
-   [x] **Use `hotkeys.json` for Storage**: Create a dedicated `hotkeys.json` file to store user-defined hotkey mappings.
-   [ ] **Hotkey Configuration UI**: Add a "Hotkeys" section to the "Settings" tab. This UI needs to be fully implemented to allow setting new keys.

### 2.3. Supported Hotkey Types
-   [ ] **Single Hotkeys**: The state machine needs to be implemented to handle this.
-   [ ] **Chained Hotkeys**: The state machine needs to be implemented to handle this.
-   [ ] **Multi-press Hotkeys**: The state machine needs to be implemented to handle this.
-   [ ] **Caps Lock as a Modifier**: The platform-specific `is_caps_lock_on()` method needs to be implemented.

### 2.4. Initial Assignable Actions
-   [x] Start / Stop Live Recognition
-   [x] Toggle "Outsource to Cursor"
-   [x] Toggle Voice Commands
-   [x] Transcribe Audio File
-   [x] Clear Transcript

---

## 3. System Tray Icon and Notifications

This feature will integrate the application with the desktop environment via a system tray icon, providing status updates and quick access to controls.

### 3.1. Core Architecture
-   [x] **Centralized State Manager**: Create a new `ApplicationStateManager` class.
-   [x] **Refactor Existing Logic**: Modify the main UI and Hotkey manager to interact with the `ApplicationStateManager`.
-   [x] **Create a `TrayIconManager` Class**: This class in `vosk_asr_v1.4.py` will use `QSystemTrayIcon` to manage all aspects of the tray icon.

### 3.2. State Indication
-   [x] **Dynamic Tray Icon**: The `TrayIconManager` will change the tray icon's image based on the application state.
-   [x] **Balloon Notifications**: The `TrayIconManager` will use `QSystemTrayIcon.showMessage()` to display notifications.

### 3.3. Mouse Event Handling
-   [x] **Right-Click**: Show a `QMenu` with essential actions.
-   [x] **Left-Click / Double-Click**: Show/Hide the main application window.
-   [x] **Middle-Click**: Assign to a useful secondary action.
-   [x] **Mouse-Over**: Update the icon's tooltip with the current status.
