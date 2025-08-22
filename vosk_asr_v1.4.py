# -*- coding: utf-8 -*-
"""
VOSK ASR Manager Pro (v3.6 - Theming System)

This version implements a full theming system, allowing users to select
different color themes for the application.
"""
import sys
import os
import json
import threading
import wave
import zipfile
from pathlib import Path
from typing import Optional, Dict, List, Any, Tuple

# --- Library Imports ---
try:
    from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout,
                                QWidget, QPushButton, QLabel, QTextEdit, QComboBox,
                                QGroupBox, QFileDialog, QProgressBar, QCheckBox,
                                QTabWidget, QSplitter, QStatusBar, QMessageBox, QDialog,
                                QTableWidget, QTableWidgetItem, QHeaderView, QDialogButtonBox,
                                QSystemTrayIcon, QMenu)
    from PyQt5.QtCore import pyqtSignal, QSettings, QSize, Qt, QEvent, QObject
    from PyQt5.QtGui import QIcon, QCloseEvent
except ImportError:
    print("FATAL ERROR: PyQt5 not found. Please install with: pip install PyQt5")
    sys.exit(1)

try:
    from pynput.keyboard import Controller, Key, Listener
except ImportError:
    print("WARNING: pynput not found. Hotkey and Outsource features will be disabled.")
    Controller = Key = Listener = None

try:
    from vosk_extensions import VoskExtensionIntegrator
except ImportError:
    print("WARNING: vosk-extensions.py not found or has errors. Extension features will be unavailable.")
    VoskExtensionIntegrator = None

try:
    from asr_mngr import ASRManager, logger, ApplicationStateManager, AppState
    from themes import ThemeManager
except ImportError:
    print("FATAL ERROR: asr_mngr.py or themes.py not found. The application cannot run without its backend.")
    sys.exit(1)


# --- UI Components ---

class ModelDownloaderDialog(QDialog):
    # This class is UI, but its download logic should ideally be in the backend.
    # For now, it remains as is.
    model_downloaded = pyqtSignal()
    MODEL_LIST = {
        "Vosk Model en-us (small)": "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
        "Vosk Model fr (small)": "https://alphacephei.com/vosk/models/vosk-model-small-fr-0.22.zip",
        "Vosk Model de (small)": "https://alphacephei.com/vosk/models/vosk-model-small-de-0.15.zip",
        "Speaker ID Model": "https://alphacephei.com/vosk/models/vosk-model-spk-0.4.zip",
    }
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        # ... (rest of the class is unchanged)
        self.setWindowTitle("Download VOSK Model"); self.setMinimumWidth(400)
        layout = QVBoxLayout(self)
        self.model_combo = QComboBox(); self.model_combo.addItems(self.MODEL_LIST.keys())
        layout.addWidget(QLabel("Select a model to download:")); layout.addWidget(self.model_combo)
        self.progress_bar = QProgressBar(); self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        self.status_label = QLabel(""); layout.addWidget(self.status_label)
        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.start_download); self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        self.download_thread = None; self.extraction_thread = None
        self._extraction_error: Optional[str] = None; self._timer_id: Optional[int] = None
    def start_download(self):
        from asr_mngr import DownloadThread
        self.button_box.setEnabled(False); self.progress_bar.setVisible(True); self.progress_bar.setValue(0)
        model_name = self.model_combo.currentText(); url = self.MODEL_LIST[model_name]
        filename = url.split('/')[-1]; self.save_path = str(Path.home() / ".cache/vosk" / filename)
        Path(self.save_path).parent.mkdir(parents=True, exist_ok=True)
        self.status_label.setText(f"Downloading {model_name}...")
        self.download_thread = DownloadThread(url, self.save_path)
        self.download_thread.progress.connect(self.progress_bar.setValue)
        self.download_thread.finished.connect(self.on_download_finished)
        self.download_thread.start()
    def on_download_finished(self, final_path: str, error_msg: str):
        if not final_path or error_msg:
            QMessageBox.critical(self, "Download Error", f"Failed to download model: {error_msg}"); self.reset_ui(); return
        self.status_label.setText("Download complete. Extracting..."); self.progress_bar.setRange(0, 0)
        self.extraction_thread = threading.Thread(target=self.extract_model, args=(final_path,))
        self.extraction_thread.start(); self._timer_id = self.startTimer(100)
    def timerEvent(self, a0: QEvent):
        if self.extraction_thread and not self.extraction_thread.is_alive():
            if self._timer_id: self.killTimer(self._timer_id); self._timer_id = None
            self.on_extraction_finished()
    def extract_model(self, zip_path: str):
        try:
            logger.log(f"Extracting model from {zip_path}", "INFO")
            with zipfile.ZipFile(zip_path, 'r') as zip_ref: zip_ref.extractall(Path(zip_path).parent)
            os.remove(zip_path); self._extraction_error = None
            logger.log(f"Extraction successful, removed {zip_path}", "SUCCESS")
        except Exception as e:
            self._extraction_error = str(e); logger.log(f"Extraction failed: {e}", "ERROR")
    def on_extraction_finished(self):
        if self._extraction_error: QMessageBox.critical(self, "Extraction Error", f"Failed to extract model: {self._extraction_error}")
        else: QMessageBox.information(self, "Success", "Model successfully downloaded and extracted."); self.model_downloaded.emit(); self.accept()
        self.reset_ui()
    def reset_ui(self): self.button_box.setEnabled(True); self.progress_bar.setVisible(False); self.status_label.setText("")
    def closeEvent(self, a0: QCloseEvent):
        if self.download_thread and self.download_thread.isRunning(): self.download_thread.stop(); self.download_thread.wait()
        super().closeEvent(a0)

def get_themed_icon(name: str, fallback: Optional[str] = None) -> QIcon:
    icon = QIcon.fromTheme(name); return icon if not icon.isNull() or not fallback else QIcon.fromTheme(fallback)

class TrayIconManager(QObject):
    # ... (code is unchanged)
    def __init__(self, parent: 'VoskManagerGUI'):
        super().__init__(parent)
        self.parent_window = parent
        self.icons = {"IDLE": get_themed_icon("audio-input-microphone"), "LISTENING": get_themed_icon("media-record", "audio-input-microphone-muted"), "ERROR": get_themed_icon("dialog-error"), "LOADING": get_themed_icon("view-refresh")}
        self.tray_icon = QSystemTrayIcon(self.icons["IDLE"], parent); self.tray_icon.setToolTip("VOSK ASR Manager Pro")
        self.menu = QMenu(parent)
        self.toggle_recognition_action = self.menu.addAction("Start Recognition")
        self.menu.addSeparator()
        show_action = self.menu.addAction("Show/Hide Window"); show_action.triggered.connect(self.toggle_window)
        self.menu.addSeparator()
        quit_action = self.menu.addAction("Quit"); quit_action.triggered.connect(QApplication.instance().quit)
        self.tray_icon.setContextMenu(self.menu)
        self.tray_icon.activated.connect(self.handle_activation)
        self.tray_icon.show()
    def handle_activation(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick): self.toggle_window()
    def toggle_window(self):
        if self.parent_window.isVisible() and self.parent_window.isActiveWindow(): self.parent_window.hide()
        else: self.parent_window.show(); self.parent_window.raise_(); self.parent_window.activateWindow()
    def update_state(self, state: AppState, asr_manager: 'ASRManager'):
        icon = self.icons.get(state.name, self.icons["IDLE"])
        self.tray_icon.setIcon(icon)
        tooltip = f"Vosk ASR - {state.name.replace('_', ' ').title()}"
        self.tray_icon.setToolTip(tooltip)
        try: self.toggle_recognition_action.triggered.disconnect()
        except TypeError: pass
        if state == AppState.LISTENING:
            self.toggle_recognition_action.setText("Stop Recognition")
            self.toggle_recognition_action.triggered.connect(asr_manager.stop_live_recognition)
        else:
            self.toggle_recognition_action.setText("Start Recognition")
            self.toggle_recognition_action.triggered.connect(lambda: asr_manager.start_live_recognition(self.parent_window.settings_widget.get_settings()))
        if state not in (AppState.IDLE, AppState.LOADING_MODEL): self.show_message("Status Update", tooltip)
    def show_message(self, title: str, message: str): self.tray_icon.showMessage(title, message, self.tray_icon.icon(), 2000)

class HotkeyManager(QObject):
    """Manages global hotkey listening and execution."""
    hotkey_triggered = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        if not Listener:
            logger.log("pynput not found, HotkeyManager disabled.", "WARN")
            return

        self.hotkeys = {}
        self.actions = {}
        self.listener_thread = threading.Thread(target=self._run_listener, daemon=True)
        self.listener_thread.start()

    def _run_listener(self):
        with Listener(on_press=self.on_press) as listener:
            listener.join()

    def on_press(self, key):
        # This is a simplified placeholder for the state machine logic.
        # A full implementation would go here.
        # For now, we'll just log the key press.
        logger.log(f"Key pressed: {key}", "DEBUG")

    def load_hotkeys(self, config: Dict[str, Any]):
        """Loads and parses hotkey configurations from a dictionary."""
        self.hotkeys = config
        logger.log("Hotkey configuration loaded.", "INFO")

    def register_actions(self, actions: Dict[str, Callable]):
        """Registers the callable functions for hotkey actions."""
        self.actions = actions
        logger.log("Hotkey actions registered.", "INFO")

    def is_caps_lock_on(self) -> bool:
        """Platform-specific check for Caps Lock state."""
        # This needs to be implemented with platform-specific code (e.g., ctypes).
        return False

class ModelManagerWidget(QWidget):
    model_selection_changed = pyqtSignal(str, str)
    def __init__(self, settings: QSettings):
        super().__init__(); self.settings = settings; self.init_ui(); self.refresh_models()
    def init_ui(self):
        layout = QVBoxLayout(self); model_group = QGroupBox("Model Selection"); model_layout = QVBoxLayout()
        self.model_combo = QComboBox(); self.model_combo.currentIndexChanged.connect(self._emit_selection_change)
        self.spk_model_combo = QComboBox(); self.spk_model_combo.currentIndexChanged.connect(self._emit_selection_change)
        button_layout = QHBoxLayout()
        self.refresh_btn = QPushButton(get_themed_icon("view-refresh"), "Refresh"); self.download_btn = QPushButton(get_themed_icon("download"), "Download"); self.browse_btn = QPushButton(get_themed_icon("folder-open"), "Browse")
        self.refresh_btn.clicked.connect(self.refresh_models); self.download_btn.clicked.connect(self.show_download_dialog); self.browse_btn.clicked.connect(self.browse_model_folder)
        button_layout.addWidget(self.refresh_btn); button_layout.addWidget(self.download_btn); button_layout.addWidget(self.browse_btn)
        model_layout.addWidget(QLabel("Speech Recognition Model:")); model_layout.addWidget(self.model_combo)
        model_layout.addWidget(QLabel("Speaker ID Model (Optional):")); model_layout.addWidget(self.spk_model_combo)
        model_layout.addLayout(button_layout); model_group.setLayout(model_layout); layout.addWidget(model_group); layout.addStretch()
    def _is_vosk_model(self, path: str, model_type: str) -> bool:
        if not os.path.isdir(path): return False
        return os.path.exists(os.path.join(path, 'spk.m')) if model_type == 'spk' else os.path.exists(os.path.join(path, 'am/final.mdl'))
    def _scan_for_models(self, root_path: str) -> Dict[str, List[str]]:
        models: Dict[str, List[str]] = {'asr': [], 'spk': []}
        try:
            for root, dirs, _ in os.walk(root_path):
                if self._is_vosk_model(root, 'asr'): models['asr'].append(root); dirs.clear(); continue
                if self._is_vosk_model(root, 'spk'): models['spk'].append(root); dirs.clear()
        except PermissionError as e: logger.log(f"Permission error scanning {root_path}: {e}", "WARN")
        return models
    def refresh_models(self):
        logger.log("Refreshing model list.", "INFO")
        self.model_combo.clear(); self.spk_model_combo.clear()
        self.spk_model_combo.addItem("None (disabled)", "None")
        model_dirs = ["/usr/share/vosk", str(Path.home() / ".cache/vosk")] + self.settings.value("custom_model_dirs", [], type=list)
        all_models: Dict[str, List[str]] = {'asr': [], 'spk': []}
        for model_dir in set(model_dirs):
            if os.path.exists(model_dir):
                logger.log(f"Scanning for models in: {model_dir}", "DEBUG")
                found = self._scan_for_models(model_dir)
                all_models['asr'].extend(found['asr']); all_models['spk'].extend(found['spk'])
        for path in sorted(list(set(all_models['asr']))): self.model_combo.addItem(f"{Path(path).name} ({Path(path).parent.name})", path)
        for path in sorted(list(set(all_models['spk']))): self.spk_model_combo.addItem(f"{Path(path).name} ({Path(path).parent.name})", path)
        if (idx := self.model_combo.findData(self.settings.value("last_model_path", ""))) >= 0: self.model_combo.setCurrentIndex(idx)
        if (idx := self.spk_model_combo.findData(self.settings.value("last_spk_model_path", ""))) >= 0: self.spk_model_combo.setCurrentIndex(idx)
        logger.log(f"Found {self.model_combo.count()} ASR models and {self.spk_model_combo.count()-1} SPK models.", "INFO")
    def show_download_dialog(self):
        dialog = ModelDownloaderDialog(self); dialog.model_downloaded.connect(self.refresh_models); dialog.exec_()
    def browse_model_folder(self):
        if folder := QFileDialog.getExistingDirectory(self, "Scan Folder for Models"):
            dirs = self.settings.value("custom_model_dirs", [], type=list)
            if folder not in dirs: dirs.append(folder); self.settings.setValue("custom_model_dirs", dirs); logger.log(f"Added custom model directory: {folder}", "INFO")
            self.refresh_models()
    def get_selected_model_paths(self) -> Tuple[Optional[str], Optional[str]]:
        spk = self.spk_model_combo.currentData(); return self.model_combo.currentData(), spk if spk != "None" else None
    def _emit_selection_change(self):
        if self.model_combo.count() > 0: self.model_selection_changed.emit(*self.get_selected_model_paths())
    def save_settings(self): self.settings.setValue("last_model_path", self.model_combo.currentData()); self.settings.setValue("last_spk_model_path", self.spk_model_combo.currentData())

class RecognitionSettingsWidget(QWidget):
    theme_changed = pyqtSignal(str)
    hotkey_changed = pyqtSignal(str, list)

    def __init__(self, settings: QSettings, theme_manager: 'ThemeManager', hotkey_manager: 'HotkeyManager'):
        super().__init__()
        self.settings = settings
        self.theme_manager = theme_manager
        self.hotkey_manager = hotkey_manager
        self.init_ui()
        self.load_settings()

    def init_ui(self):
        layout = QVBoxLayout(self)

        # Appearance Settings
        appearance_group = QGroupBox("Appearance"); appearance_layout = QHBoxLayout()
        appearance_layout.addWidget(QLabel("Theme:"))
        self.theme_combo = QComboBox(); self.theme_combo.addItems(self.theme_manager.get_theme_names())
        self.theme_combo.currentTextChanged.connect(self.theme_changed)
        appearance_layout.addWidget(self.theme_combo); appearance_group.setLayout(appearance_layout)

        # Hotkey Settings
        hotkey_group = QGroupBox("Hotkeys")
        hotkey_layout = QVBoxLayout()
        # Placeholder for the dynamic hotkey UI
        hotkey_layout.addWidget(QLabel("Hotkey configuration UI will be built here."))
        hotkey_group.setLayout(hotkey_layout)

        # Audio Settings
        audio_group = QGroupBox("Audio Settings"); audio_layout = QVBoxLayout()
        self.sample_rate_combo = QComboBox(); self.sample_rate_combo.addItems(["8000", "16000", "44100", "48000"])
        self.mic_combo = QComboBox(); self.refresh_mic_list()
        audio_layout.addWidget(QLabel("Microphone:")); audio_layout.addWidget(self.mic_combo)
        audio_layout.addWidget(QLabel("Sample Rate:")); audio_layout.addWidget(self.sample_rate_combo)
        audio_group.setLayout(audio_layout)
        rec_group = QGroupBox("Recognition"); rec_layout = QVBoxLayout(); rec_layout.addWidget(QLabel("Custom Grammar (JSON):"))
        self.grammar_edit = QTextEdit(); self.grammar_edit.setPlaceholderText('e.g., ["hello world", "[unk]"]'); self.grammar_edit.setFixedHeight(100)
        rec_layout.addWidget(self.grammar_edit)
        general_group = QGroupBox("General"); general_layout = QVBoxLayout()
        self.outsource_checkbox = QCheckBox("Outsource to cursor (system-wide)")
        self.outsource_checkbox.setToolTip("When checked, transcribed text is typed at the current cursor position in any application.")
        if Controller is None: self.outsource_checkbox.setEnabled(False); self.outsource_checkbox.setText("Outsource to cursor (pynput not installed)")
        general_layout.addWidget(self.outsource_checkbox)
        self.debug_checkbox = QCheckBox("Enable Debug Logging")
        self.debug_checkbox.setToolTip("Show detailed logs in the 'Log' tab and console. May affect performance.")
        self.debug_checkbox.stateChanged.connect(self.on_debug_toggle)
        general_layout.addWidget(self.debug_checkbox)
        general_group.setLayout(general_layout)
        layout.addWidget(appearance_group); layout.addWidget(audio_group); layout.addWidget(rec_group); layout.addWidget(general_group); layout.addStretch()
    def on_debug_toggle(self, state):
        logger.enabled = (state == Qt.Checked); logger.log(f"Debug logging {'enabled' if logger.enabled else 'disabled'}.", "INFO")
    def refresh_mic_list(self):
        import pyaudio
        self.mic_combo.clear()
        try:
            pa = pyaudio.PyAudio()
            for i in range(pa.get_device_count()):
                if int(pa.get_device_info_by_index(i).get('maxInputChannels', 0)) > 0: self.mic_combo.addItem(str(pa.get_device_info_by_index(i).get('name')), i)
            pa.terminate()
        except Exception as e: logger.log(f"Could not enumerate audio devices: {e}", "ERROR")
    def get_settings(self) -> Dict[str, Any]: return {'sample_rate': int(self.sample_rate_combo.currentText()), 'device_index': self.mic_combo.currentData(), 'grammar': self.grammar_edit.toPlainText().strip(), 'outsource': self.outsource_checkbox.isChecked(), 'debug': self.debug_checkbox.isChecked()}
    def load_settings(self):
        self.sample_rate_combo.setCurrentText(self.settings.value("sample_rate", "16000"))
        if (mic_idx := self.settings.value("mic_index", type=int)) is not None and (idx := self.mic_combo.findData(mic_idx)) >= 0: self.mic_combo.setCurrentIndex(idx)
        self.grammar_edit.setPlainText(self.settings.value("grammar", ""))
        self.outsource_checkbox.setChecked(self.settings.value("outsource", False, type=bool))
        self.debug_checkbox.setChecked(self.settings.value("debug_enabled", False, type=bool))
        logger.enabled = self.debug_checkbox.isChecked()
    def save_settings(self):
        self.settings.setValue("sample_rate", self.sample_rate_combo.currentText()); self.settings.setValue("mic_index", self.mic_combo.currentData())
        self.settings.setValue("grammar", self.grammar_edit.toPlainText()); self.settings.setValue("outsource", self.outsource_checkbox.isChecked())
        self.settings.setValue("debug_enabled", self.debug_checkbox.isChecked())

class ExtensionsWidget(QWidget):
    def __init__(self, parent_window: 'VoskManagerGUI'):
        super().__init__(parent_window)
        self.parent_window = parent_window
        self.theme_manager = parent_window.theme_manager
        self.integrator = VoskExtensionIntegrator() if VoskExtensionIntegrator else None
        self.controls = {}; self.indicators = {}; self.live_settings = {}; self.pending_settings = {}
        self.init_ui(); self.load_settings(); self.commit_pending_changes(); self.update_command_list()
    def init_ui(self):
        main_layout = QVBoxLayout(self); checkbox_group = QGroupBox("Extension Features"); self.checkbox_layout = QVBoxLayout()
        if self.integrator:
            controls_data = self.integrator.get_feature_controls()
            for key, control_data in controls_data.items():
                control_widget = QWidget(); h_layout = QHBoxLayout(control_widget); h_layout.setContentsMargins(0, 0, 0, 0)
                indicator = QLabel("●"); indicator.setFixedWidth(15); h_layout.addWidget(indicator); self.indicators[key] = indicator
                if control_data['type'] == 'checkbox':
                    control = QCheckBox(control_data['label']); control.setChecked(control_data['enabled']); control.toggled.connect(self._on_setting_changed)
                elif control_data['type'] == 'select':
                    label = QLabel(control_data['label'] + ":"); h_layout.addWidget(label)
                    control = QComboBox(); control.addItems(control_data['options']); control.setCurrentText(control_data.get('value', '')); control.currentIndexChanged.connect(self._on_setting_changed)
                control.setProperty("feature_key", key); control.setProperty("description", control_data['description']); control.installEventFilter(self)
                h_layout.addWidget(control); h_layout.addStretch(); self.controls[key] = control; self.checkbox_layout.addWidget(control_widget)
        else: self.checkbox_layout.addWidget(QLabel("Vosk Extensions module not loaded."))
        checkbox_group.setLayout(self.checkbox_layout); info_group = QGroupBox("Feature Information"); info_layout = QVBoxLayout()
        self.feature_info_label = QLabel("Hover over a feature to see its description.")
        self.feature_info_label.setWordWrap(True); self.feature_info_label.setMinimumHeight(40)
        info_layout.addWidget(self.feature_info_label); info_group.setLayout(info_layout)
        commands_group = QGroupBox("Registered Commands"); commands_layout = QVBoxLayout()
        self.command_list_display = QTextEdit(); self.command_list_display.setReadOnly(True); self.command_list_display.setFontFamily("monospace"); self.command_list_display.setFixedHeight(80)
        commands_layout.addWidget(self.command_list_display); commands_group.setLayout(commands_layout)
        self.restart_notice_label = QLabel("Restart recognition to apply changes."); self.restart_notice_label.setObjectName("RestartNoticeLabel")
        self.checkbox_layout.addWidget(self.restart_notice_label)
        main_layout.addWidget(checkbox_group); main_layout.addStretch(); main_layout.addWidget(info_group); main_layout.addWidget(commands_group)
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Enter: self.feature_info_label.setText(obj.property("description") or "No description available.")
        elif event.type() == QEvent.Leave: self.feature_info_label.setText("Hover over a feature to see its description.")
        return super().eventFilter(obj, event)
    def _on_setting_changed(self):
        if not self.integrator: return
        self.read_pending_settings_from_ui(); self.update_all_indicators()
    def read_pending_settings_from_ui(self):
        for key, control in self.controls.items():
            if isinstance(control, QCheckBox): self.pending_settings[key] = control.isChecked()
            elif isinstance(control, QComboBox): self.pending_settings[key] = control.currentText()
        logger.log(f"UI settings changed. Pending: {self.pending_settings}", "DEBUG")
    def update_all_indicators(self):
        restart_needed = False
        palette = self.theme_manager.get_theme_palette(self.parent_window.current_theme_name)
        if not palette: return
        controls_data = self.integrator.get_feature_controls()
        for key, indicator in self.indicators.items():
            control_data = controls_data.get(key, {}); status = control_data.get('status', 'ok')
            is_pending_enabled = self.pending_settings.get(key, False); tooltip = f"Status: {status}"
            color = palette.get("text_secondary", "#808080")
            if is_pending_enabled:
                if status != 'ok': color = palette.get("accent_negative", "#FF0000"); tooltip += "\nThis feature failed to load."
                elif self.pending_settings.get(key) != self.live_settings.get(key): color = palette.get("accent_warning", "#FFA500"); tooltip += "\nChange is pending recognition restart."; restart_needed = True
                else: color = palette.get("accent_positive", "#00FF00"); tooltip += "\nThis feature is active."
            indicator.setStyleSheet(f"color: {color};"); indicator.setToolTip(tooltip)
        self.restart_notice_label.setVisible(restart_needed)
    def commit_pending_changes(self):
        if not self.integrator: return
        logger.log("Committing pending extension settings.", "INFO"); self.read_pending_settings_from_ui()
        self.integrator.apply_feature_settings(self.pending_settings); self.live_settings = self.pending_settings.copy()
        self.update_all_indicators(); self.save_settings()
    def load_settings(self):
        if not self.integrator: return
        settings = QSettings("VoskPro", "ASRManager")
        for key, control in self.controls.items():
            if isinstance(control, QCheckBox): control.setChecked(settings.value(f"extension_{key}_enabled", control.isChecked(), type=bool))
            elif isinstance(control, QComboBox): control.setCurrentText(settings.value(f"extension_{key}_value", control.currentText()))
        self.read_pending_settings_from_ui()
    def save_settings(self):
        if not self.integrator: return
        settings = QSettings("VoskPro", "ASRManager")
        for key, value in self.pending_settings.items():
             if isinstance(self.controls[key], QCheckBox): settings.setValue(f"extension_{key}_enabled", value)
             elif isinstance(self.controls[key], QComboBox): settings.setValue(f"extension_{key}_value", value)
        logger.log("Extension settings saved.", "DEBUG")
    def update_command_list(self):
        if not self.integrator: self.command_list_display.setText("Extensions not loaded."); return
        commands = self.integrator.get_registered_commands()
        if commands: self.command_list_display.setText("\n".join(sorted(commands)))
        else: self.command_list_display.setText("No voice commands registered.")

class PerformanceWidget(QWidget):
    # ... (code is unchanged)
    def __init__(self, integrator: Optional[VoskExtensionIntegrator], parent=None):
        super().__init__(parent); self.integrator = integrator; self.init_ui()
    def init_ui(self):
        layout = QVBoxLayout(self); group = QGroupBox("Extension Performance Monitor"); group_layout = QVBoxLayout(); self.report_display = QTextEdit()
        self.report_display.setReadOnly(True); self.report_display.setFontFamily("monospace"); group_layout.addWidget(self.report_display)
        refresh_btn = QPushButton(get_themed_icon("view-refresh"), "Refresh Report"); refresh_btn.clicked.connect(self.update_report)
        group_layout.addWidget(refresh_btn); group.setLayout(group_layout); layout.addWidget(group)
        if not self.integrator: self.report_display.setText("Performance monitoring unavailable."); refresh_btn.setEnabled(False)
        else: self.update_report()
    def update_report(self):
        if not self.integrator: return
        logger.log("Refreshing performance report.", "DEBUG"); report_data = self.integrator.performance_monitor.get_performance_report()
        report_text = "VOSK Extensions Performance Report\n" + "="*33 + "\n\n"
        if report_data.get('status') == 'No data available': report_text += "No processing calls have been made yet.\n"
        else:
            grade_color = {"A+": "darkgreen", "A": "green", "B": "darkorange", "C": "orange", "D": "red", "F": "darkred"}.get(report_data.get('performance_grade', ''), 'black')
            report_text += f"Overall Grade: <b style='color:{grade_color};'>{report_data.get('performance_grade', 'N/A')}</b>\n"
            report_text += f"Total Calls:   {report_data.get('total_calls', 0)}\n\n"; report_text += "Processing Time (ms):\n"
            avg_time = report_data.get('avg_processing_time', 0) * 1000; max_time = report_data.get('max_processing_time', 0) * 1000; min_time = report_data.get('min_processing_time', 0) * 1000
            report_text += f"  - Average: {avg_time:.2f} ms\n"; report_text += f"  - Maximum: {max_time:.2f} ms\n"; report_text += f"  - Minimum: {min_time:.2f} ms\n\n"
            if recommendations := report_data.get('recommendations', []):
                report_text += "Recommendations:\n"
                for rec in recommendations: report_text += f"  - {rec}\n"
        self.report_display.setHtml(f"<pre>{report_text}</pre>")

class TranscriptionWidget(QWidget):
    recognition_started = pyqtSignal()
    def __init__(self, state_manager: 'ApplicationStateManager', asr_manager: 'ASRManager', settings_widget: RecognitionSettingsWidget, extensions_widget: ExtensionsWidget):
        super().__init__(); self.state_manager = state_manager; self.asr_manager = asr_manager
        self.settings_widget = settings_widget; self.extensions_widget = extensions_widget
        self.integrator = extensions_widget.integrator if extensions_widget else None
        self.speaker_map: Dict[float, int] = {}; self.init_ui()
    def init_ui(self):
        layout = QVBoxLayout(self); control_bar = QHBoxLayout(); self.start_btn = QPushButton(get_themed_icon("media-record", "media-playback-start"), "Start"); self.stop_btn = QPushButton(get_themed_icon("media-playback-stop"), "Stop"); self.transcribe_file_btn = QPushButton(get_themed_icon("document-open"), "File..."); self.start_btn.clicked.connect(self.start_recording); self.stop_btn.clicked.connect(self.stop_recording); self.transcribe_file_btn.clicked.connect(self.start_file_transcription); control_bar.addWidget(self.start_btn); control_bar.addWidget(self.stop_btn); control_bar.addWidget(self.transcribe_file_btn); control_bar.addStretch(); self.volume_meter = QProgressBar(); self.volume_meter.setRange(0, 100); self.volume_meter.setTextVisible(False); self.volume_meter.setFixedSize(150, 15); control_bar.addWidget(QLabel("Mic Level:")); control_bar.addWidget(self.volume_meter)
        self.results_tabs = QTabWidget(); self.plain_text_display = QTextEdit(); self.plain_text_display.setReadOnly(True); self.detailed_table = QTableWidget(); self.detailed_table.setColumnCount(5); self.detailed_table.setHorizontalHeaderLabels(["Speaker", "Start", "End", "Confidence", "Word"]); header = self.detailed_table.horizontalHeader();
        if header: header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch); header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.detailed_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.log_display = QTextEdit(); self.log_display.setReadOnly(True); self.log_display.setFontFamily("monospace")
        self.results_tabs.addTab(self.plain_text_display, "Plain Text"); self.results_tabs.addTab(self.detailed_table, "Detailed View"); self.results_tabs.addTab(self.log_display, "Log")
        self.partial_display = QLabel("Partial: "); self.partial_display.setObjectName("PartialDisplay")
        self.file_progress_bar = QProgressBar(); self.file_progress_bar.setVisible(False)
        bottom_bar = QHBoxLayout(); self.clear_btn = QPushButton(get_themed_icon("edit-clear"), "Clear"); self.save_btn = QPushButton(get_themed_icon("document-save"), "Save"); self.clear_btn.clicked.connect(self.clear_transcript); self.save_btn.clicked.connect(self.save_transcript); bottom_bar.addStretch(); bottom_bar.addWidget(self.clear_btn); bottom_bar.addWidget(self.save_btn)
        layout.addLayout(control_bar); layout.addWidget(self.results_tabs); layout.addWidget(self.partial_display); layout.addWidget(self.file_progress_bar); layout.addLayout(bottom_bar)
    def start_recording(self):
        self.extensions_widget.commit_pending_changes(); self.asr_manager.start_live_recognition(self.settings_widget.get_settings()); self.recognition_started.emit()
    def stop_recording(self): self.asr_manager.stop_live_recognition()
    def start_file_transcription(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Audio File", "", "WAV Files (*.wav)")
        if not path: return
        self.extensions_widget.commit_pending_changes(); self.clear_transcript()
        self.asr_manager.transcribe_file(path, self.settings_widget.get_settings()); self.recognition_started.emit()
    def add_result(self, result: dict):
        original_text = result.get('text')
        if not original_text: return
        processed_data = self.integrator._post_recognition_hook(text=original_text) if self.integrator else {'formatted_text': original_text}
        if processed_data.get('command_executed'):
            logger.log(f"Voice command executed: '{original_text}'", "SUCCESS"); self.partial_display.setText("Partial: "); return
        final_text = processed_data.get('formatted_text', original_text)
        logger.log(f"Final: '{final_text}' (Original: '{original_text}')", "DEBUG"); self.plain_text_display.append(final_text)
        if self.settings_widget.get_settings().get('outsource') and Controller:
            try: Controller().type(final_text + ' ')
            except Exception as e:
                QMessageBox.warning(self, "Outsource Error", f"Failed to type: {e}\n\nFeature disabled."); self.settings_widget.outsource_checkbox.setChecked(False)
                logger.log(f"Outsource error: {e}", "ERROR")
        self.partial_display.setText("Partial: ")
        if 'result' in result:
            for word_info in result['result']:
                row = self.detailed_table.rowCount(); self.detailed_table.insertRow(row)
                spk = f"SPK {self.speaker_map.setdefault(word_info.get('spk', -1.0), len(self.speaker_map))}" if 'spk' in word_info else "N/A"
                self.detailed_table.setItem(row, 0, QTableWidgetItem(spk)); self.detailed_table.setItem(row, 1, QTableWidgetItem(f"{word_info['start']:.2f}")); self.detailed_table.setItem(row, 2, QTableWidgetItem(f"{word_info['end']:.2f}")); self.detailed_table.setItem(row, 3, QTableWidgetItem(f"{word_info['conf']:.2f}")); self.detailed_table.setItem(row, 4, QTableWidgetItem(word_info['word']))
            self.detailed_table.scrollToBottom()
    def handle_error(self, msg: str): QMessageBox.warning(self, "Recognition Error", msg)
    def clear_transcript(self): self.plain_text_display.clear(); self.detailed_table.setRowCount(0); self.speaker_map.clear()
    def save_transcript(self):
        if not self.plain_text_display.toPlainText(): return
        path, flt = QFileDialog.getSaveFileName(self, "Save Transcript", "", "Text (*.txt);;SRT (*.srt);;JSON (*.json)")
        if not path: return
        try:
            with open(path, 'w', encoding='utf-8') as f:
                if flt.endswith("*.txt)"): f.write(self.plain_text_display.toPlainText())
                elif flt.endswith("*.json)"): self._export_json(f)
                elif flt.endswith("*.srt)"): self._export_srt(f)
            QMessageBox.information(self, "Success", f"Transcript saved to {path}"); logger.log(f"Transcript saved to {path}", "SUCCESS")
        except Exception as e: QMessageBox.critical(self, "Save Error", f"Could not save: {e}"); logger.log(f"Failed to save transcript: {e}", "ERROR")
    def _export_json(self, f):
        data = [{'speaker': self.detailed_table.item(row, 0).text(), 'start': float(self.detailed_table.item(row, 1).text()), 'end': float(self.detailed_table.item(row, 2).text()), 'confidence': float(self.detailed_table.item(row, 3).text()), 'word': self.detailed_table.item(row, 4).text()} for row in range(self.detailed_table.rowCount()) if all(self.detailed_table.item(row, c) for c in range(5))]
        json.dump(data, f, indent=2)
    def _export_srt(self, f):
        def fmt(s: float) -> str: h, r = divmod(s, 3600); m, r = divmod(r, 60); return f"{int(h):02}:{int(m):02}:{r:06.3f}".replace('.', ',')
        idx, line, start_t, end_t = 1, "", -1.0, 0.0
        for row in range(self.detailed_table.rowCount()):
            s_item, e_item, w_item = self.detailed_table.item(row, 1), self.detailed_table.item(row, 2), self.detailed_table.item(row, 4)
            if all((s_item, e_item, w_item)):
                s, e, w = float(s_item.text()), float(e_item.text()), w_item.text()
                if start_t < 0: start_t = s
                if (s - end_t > 1.0 or len(line) + len(w) > 40) and line:
                    f.write(f"{idx}\n{fmt(start_t)} --> {fmt(end_t)}\n{line.strip()}\n\n"); idx += 1; line, start_t = "", s
                line += w + " "; end_t = e
        if line: f.write(f"{idx}\n{fmt(start_t)} --> {fmt(end_t)}\n{line.strip()}\n\n")

# --- Main Application Window ---
class VoskManagerGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("VoskPro", "ASRManager")
        self.state_manager = ApplicationStateManager(self)
        self.theme_manager = ThemeManager(Path("conf"))
        self.extensions_widget = ExtensionsWidget(self)
        self.asr_manager = ASRManager(self.extensions_widget.integrator, self.state_manager)
        self.tray_manager = TrayIconManager(self)
        self.performance_widget = PerformanceWidget(self.extensions_widget.integrator)
        self.hotkey_manager = HotkeyManager(self)
        self.current_theme_name = ""
        self.init_ui()
        self.load_app_settings()
        self.connect_signals()
        self.model_manager._emit_selection_change()
        self.load_hotkey_config()
        self.state_manager.set_state(AppState.IDLE)
        self.register_hotkey_actions()

    def register_hotkey_actions(self):
        """Creates the mapping between action names and functions."""
        self.hotkey_actions = {
            "Start / Stop Live Recognition": self.toggle_recognition,
            "Toggle \"Outsource to Cursor\"": self.toggle_outsource,
            "Toggle Voice Commands": self.toggle_voice_commands,
            "Transcribe Audio File": self.transcription_widget.start_file_transcription,
            "Clear Transcript": self.transcription_widget.clear_transcript
        }
        self.hotkey_manager.register_actions(self.hotkey_actions)

    def toggle_recognition(self):
        """Toggles the recognition state based on the current state."""
        if self.state_manager.state == AppState.LISTENING:
            self.asr_manager.stop_live_recognition()
        elif self.state_manager.state in (AppState.IDLE, AppState.ERROR):
            self.transcription_widget.start_recording()

    def toggle_outsource(self):
        """Toggles the 'Outsource to Cursor' checkbox."""
        cb = self.settings_widget.outsource_checkbox
        cb.setChecked(not cb.isChecked())

    def toggle_voice_commands(self):
        """Toggles the 'Voice Commands' extension checkbox."""
        cb = self.extensions_widget.controls.get("voice_commands")
        if cb:
            cb.setChecked(not cb.isChecked())

    def init_ui(self):
        self.setWindowTitle("VOSK ASR Manager Pro"); self.setWindowIcon(get_themed_icon("audio-input-microphone"))
        central = QWidget(); self.setCentralWidget(central); main_layout = QHBoxLayout(central); splitter = QSplitter(Qt.Orientation.Horizontal)
        left_pane = QWidget(); left_layout = QVBoxLayout(left_pane); left_layout.setContentsMargins(0,0,0,0)
        self.settings_tabs = QTabWidget(); self.model_manager = ModelManagerWidget(self.settings); self.settings_widget = RecognitionSettingsWidget(self.settings, self.theme_manager, self.hotkey_manager)
        self.settings_tabs.addTab(self.model_manager, "Models"); self.settings_tabs.addTab(self.settings_widget, "Settings")
        self.settings_tabs.addTab(self.extensions_widget, "Extensions"); self.settings_tabs.addTab(self.performance_widget, "Performance")
        left_layout.addWidget(self.settings_tabs)
        self.transcription_widget = TranscriptionWidget(self.state_manager, self.asr_manager, self.settings_widget, self.extensions_widget)
        logger.log_display_widget = self.transcription_widget.log_display
        splitter.addWidget(left_pane); splitter.addWidget(self.transcription_widget); splitter.setStretchFactor(0, 35); splitter.setStretchFactor(1, 65); main_layout.addWidget(splitter)
        self.status_bar = QStatusBar(); self.setStatusBar(self.status_bar)
        logger.log("Application GUI Initialized.", "SUCCESS")

    def on_state_changed(self, state: AppState):
        self.status_bar.showMessage(f"Status: {state.name.replace('_', ' ').title()}")
        is_idle = state == AppState.IDLE
        is_ready = state in (AppState.IDLE, AppState.ERROR)
        is_recognizing = state in (AppState.LISTENING, AppState.PROCESSING_FILE)
        self.transcription_widget.start_btn.setEnabled(is_ready)
        self.transcription_widget.transcribe_file_btn.setEnabled(is_ready)
        self.transcription_widget.stop_btn.setEnabled(is_recognizing)
        self.transcription_widget.file_progress_bar.setVisible(state == AppState.PROCESSING_FILE)
        if is_idle:
            self.transcription_widget.volume_meter.setValue(0)
            self.transcription_widget.partial_display.setText("Partial: ")

    def connect_signals(self):
        self.model_manager.model_selection_changed.connect(self.asr_manager.load_model)
        self.transcription_widget.recognition_started.connect(self.extensions_widget.commit_pending_changes)
        self.settings_widget.theme_changed.connect(self.apply_theme)
        self.asr_manager.recognizer_ready.connect(lambda ready: self.state_manager.set_state(AppState.IDLE if ready else AppState.ERROR))
        self.asr_manager.status_update.connect(self.status_bar.showMessage)
        self.asr_manager.new_final_result.connect(self.transcription_widget.add_result)
        self.asr_manager.new_partial_result.connect(self.transcription_widget.update_partial)
        self.asr_manager.volume_level.connect(self.transcription_widget.volume_meter.setValue)
        self.asr_manager.file_progress.connect(self.transcription_widget.file_progress_bar.setValue)
        self.asr_manager.recognition_error.connect(self.transcription_widget.handle_error)
        self.asr_manager.recognition_finished.connect(lambda: self.state_manager.set_state(AppState.IDLE))
        self.state_manager.stateChanged.connect(self.on_state_changed)
        self.state_manager.stateChanged.connect(lambda state: self.tray_manager.update_state(state, self.asr_manager))
        self.hotkey_manager.hotkey_triggered.connect(self.on_hotkey_triggered)

    def on_hotkey_triggered(self, action_name: str):
        """Slot to execute an action when a hotkey is triggered."""
        action_func = self.hotkey_actions.get(action_name)
        if action_func:
            logger.log(f"Hotkey triggered for action: {action_name}", "INFO")
            action_func()
        else:
            logger.log(f"No action registered for hotkey action: {action_name}", "WARN")

    def load_hotkey_config(self):
        """Loads hotkeys from the JSON config file."""
        config_path = Path("conf") / "hotkeys.json"
        if not config_path.exists():
            logger.log(f"Hotkey configuration not found at {config_path}", "WARN")
            return
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            self.hotkey_manager.load_hotkeys(config)
        except (json.JSONDecodeError, IOError) as e:
            logger.log(f"Failed to load or parse hotkeys.json: {e}", "ERROR")

    def apply_theme(self, theme_name: str):
        self.current_theme_name = theme_name
        stylesheet = self.theme_manager.get_stylesheet(theme_name)
        q_app = QApplication.instance()
        if q_app: q_app.setStyleSheet(stylesheet)
        logger.log(f"Applied theme: {theme_name}", "INFO")

    def load_app_settings(self):
        self.resize(self.settings.value("window_size", QSize(1200, 800)))
        self.move(self.settings.value("window_pos", self.pos()))
        logger.enabled = self.settings.value("debug_enabled", False, type=bool)
        default_theme = self.theme_manager.default_theme_name
        theme_name = self.settings.value("theme", default_theme)
        self.settings_widget.theme_combo.setCurrentText(theme_name)
        if theme_name not in self.theme_manager.get_theme_names(): theme_name = default_theme
        self.apply_theme(theme_name)

    def save_app_settings(self):
        self.settings.setValue("window_size", self.size())
        self.settings.setValue("window_pos", self.pos())
        self.model_manager.save_settings(); self.settings_widget.save_settings()
        self.settings.setValue("theme", self.current_theme_name)
        if hasattr(self, 'extensions_widget') and self.extensions_widget: self.extensions_widget.save_settings()
        logger.log("Application settings saved.", "INFO")

    def closeEvent(self, a0: QCloseEvent):
        self.asr_manager.stop_live_recognition(); self.save_app_settings(); a0.accept()

def main():
    app = QApplication(sys.argv); app.setApplicationName("VoskManagerPro"); app.setOrganizationName("VoskPro")
    app.setQuitOnLastWindowClosed(False)
    window = VoskManagerGUI(); window.show(); sys.exit(app.exec())

if __name__ == "__main__":
    main()
