Of course. It's frustrating when commands are recognized but not acted upon, and having a clear list of available commands is essential for usability.

You've identified two key issues:
1.  **Lack of Feedback:** There's no UI element to confirm which commands have been successfully registered.
2.  **Execution Bug:** The logic that activates the `VoiceCommandEngine` is incomplete. The main feature is enabled, but the engine's internal "active" state is not being set, preventing it from processing commands.

I have implemented fixes for both issues. Here are the updated files.

---
### 1. Updated File: `vosk_asr_v1.4.py`

I've added a new "Registered Commands" list to the `Extensions` tab. This list will automatically populate with all the command triggers you define in `voice_commands.py`, giving you immediate feedback on what's available.

```python
# -*- coding: utf-8 -*-
"""
VOSK ASR Manager Pro (v3.3 - Command Execution and UI Fixes)

An advanced GUI for VOSK Speech Recognition, fully revised to fix all
Pylance diagnostic errors and enhance stability. Features include:
- Live and file-based transcription.
- Model management with downloading.
- Speaker diarization (identification).
- Detailed, timestamped output and multiple export formats.
- Complete and robust persistent settings.
- NEW: "Outsource" feature to type transcription into any application.
- NEW: Debug logging system with in-app color-coded viewer.
- NEW: Performance monitoring tab for extensions.
- UI: Added activation indicators for all extension components.
- UI: Added a "Registered Commands" list to the Extensions tab.
- FIX: Corrected a critical bug preventing voice commands from being executed.
- INTEGRATION: Fully integrated with vosk-extensions.py for advanced features.
"""
import sys
import os
import json
import threading
import wave
import zipfile
from pathlib import Path
from typing import Optional, Dict, List, Any, Tuple

# --- Library Imports with User-Friendly Error Messages ---
try:
    from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout,
                                QWidget, QPushButton, QLabel, QTextEdit, QComboBox,
                                QGroupBox, QFileDialog, QProgressBar, QCheckBox,
                                QTabWidget, QSplitter, QStatusBar, QMessageBox, QDialog,
                                QTableWidget, QTableWidgetItem, QHeaderView, QDialogButtonBox)
    from PyQt5.QtCore import QThread, pyqtSignal, QSettings, QSize, Qt, QObject, QEvent
    from PyQt5.QtGui import QIcon, QCloseEvent
except ImportError:
    print("FATAL ERROR: PyQt5 not found. Please install with: pip install PyQt5")
    sys.exit(1)

try:
    from vosk import Model, KaldiRecognizer, SpkModel
except ImportError:
    print("FATAL ERROR: VOSK not installed. Please install with: pip install vosk")
    sys.exit(1)

try:
    import pyaudio
except ImportError:
    print("FATAL ERROR: PyAudio not found. Please install with: pip install pyaudio")
    sys.exit(1)

try:
    import requests
except ImportError:
    print("FATAL ERROR: Requests not found. Please install with: pip install requests")
    sys.exit(1)

try:
    import numpy as np
except ImportError:
    print("FATAL ERROR: NumPy not found. Please install with: pip install numpy")
    sys.exit(1)

# MODIFICATION: Add pynput for the "Outsource" feature
try:
    from pynput.keyboard import Controller
except ImportError:
    print("WARNING: pynput not found. 'Outsource' feature will be disabled. Please install with: pip install pynput")
    Controller = None # Define as None so we can check for its existence later

try:
    from vosk_extensions import VoskExtensionIntegrator
except ImportError:
    print("WARNING: vosk-extensions.py not found or has errors. Extension features will be unavailable.")
    VoskExtensionIntegrator = None


# --- Central Debug Logger ---
class DebugLogger:
    """A singleton-like class for handling debug logging."""
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DebugLogger, cls).__new__(cls)
            cls._instance.initialized = False
        return cls._instance

    def __init__(self):
        if self.initialized:
            return
        self.initialized = True
        self.enabled = False
        self.log_display_widget = None
        self.colors = {
            "DEBUG": "#888888",  # Gray
            "INFO": "#0000FF",   # Blue
            "WARN": "#FFA500",   # Orange
            "ERROR": "#FF0000",  # Red
            "SUCCESS": "#008000" # Green
        }
        self.console_colors = {
            "DEBUG": "\033[90m",   # Grey
            "INFO": "\033[94m",    # Blue
            "WARN": "\033[93m",    # Yellow
            "ERROR": "\033[91m",   # Red
            "SUCCESS": "\033[92m", # Green
            "ENDC": "\033[0m",
        }

    def log(self, message: str, level: str = "DEBUG"):
        if not self.enabled and level == "DEBUG":
            return

        level_upper = level.upper()

        # Console logging
        color = self.console_colors.get(level_upper, "")
        endc = self.console_colors["ENDC"]
        print(f"{color}[{level_upper}] {message}{endc}")

        # In-app logging
        if self.log_display_widget:
            html_color = self.colors.get(level_upper, "#000000")
            html_message = f'<span style="color:{html_color};"><b>[{level_upper}]</b> {message}</span>'
            self.log_display_widget.append(html_message)

logger = DebugLogger()


# --- Downloader Components ---

class DownloadThread(QThread):
    """Handles downloading a file in a separate thread."""
    progress = pyqtSignal(int)
    finished = pyqtSignal(str, str)

    def __init__(self, url: str, save_path: str):
        super().__init__()
        self.url = url
        self.save_path = save_path
        self._running = True

    def run(self):
        try:
            logger.log(f"Starting download from {self.url}", "INFO")
            with requests.get(self.url, stream=True, timeout=10) as r:
                r.raise_for_status()
                total_size = int(r.headers.get('content-length', 0))
                bytes_downloaded = 0
                with open(self.save_path, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        if not self._running:
                            logger.log("Download cancelled by user.", "WARN")
                            self.finished.emit("", "Download cancelled.")
                            return
                        f.write(chunk)
                        bytes_downloaded += len(chunk)
                        if total_size > 0:
                            self.progress.emit(int((bytes_downloaded / total_size) * 100))
            logger.log(f"Download finished: {self.save_path}", "SUCCESS")
            self.finished.emit(self.save_path, "")
        except Exception as e:
            logger.log(f"Download failed: {e}", "ERROR")
            self.finished.emit("", str(e))

    def stop(self):
        self._running = False


class ModelDownloaderDialog(QDialog):
    """Dialog to select and download VOSK models."""
    model_downloaded = pyqtSignal()

    MODEL_LIST = {
        "Vosk Model en-us (small)": "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
        "Vosk Model fr (small)": "https://alphacephei.com/vosk/models/vosk-model-small-fr-0.22.zip",
        "Vosk Model de (small)": "https://alphacephei.com/vosk/models/vosk-model-small-de-0.15.zip",
        "Speaker ID Model": "https://alphacephei.com/vosk/models/vosk-model-spk-0.4.zip",
    }

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("Download VOSK Model")
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        self.model_combo = QComboBox()
        self.model_combo.addItems(self.MODEL_LIST.keys())
        layout.addWidget(QLabel("Select a model to download:"))
        layout.addWidget(self.model_combo)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        layout.addWidget(self.status_label)

        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.button_box.accepted.connect(self.start_download)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)

        self.download_thread: Optional[DownloadThread] = None
        self.extraction_thread: Optional[threading.Thread] = None
        self._extraction_error: Optional[str] = None
        self._timer_id: Optional[int] = None

    def start_download(self):
        self.button_box.setEnabled(False)
        self.progress_bar.setVisible(True); self.progress_bar.setValue(0)

        model_name = self.model_combo.currentText()
        url = self.MODEL_LIST[model_name]
        filename = url.split('/')[-1]
        self.save_path = str(Path.home() / ".cache/vosk" / filename)
        Path(self.save_path).parent.mkdir(parents=True, exist_ok=True)

        self.status_label.setText(f"Downloading {model_name}...")
        self.download_thread = DownloadThread(url, self.save_path)
        self.download_thread.progress.connect(self.progress_bar.setValue)
        self.download_thread.finished.connect(self.on_download_finished)
        self.download_thread.start()

    def on_download_finished(self, final_path: str, error_msg: str):
        if not final_path or error_msg:
            QMessageBox.critical(self, "Download Error", f"Failed to download model: {error_msg}")
            self.reset_ui(); return

        self.status_label.setText("Download complete. Extracting...")
        self.progress_bar.setRange(0, 0)

        self.extraction_thread = threading.Thread(target=self.extract_model, args=(final_path,))
        self.extraction_thread.start()
        self._timer_id = self.startTimer(100)

    def timerEvent(self, a0: QEvent):
        if self.extraction_thread and not self.extraction_thread.is_alive():
            if self._timer_id: self.killTimer(self._timer_id); self._timer_id = None
            self.on_extraction_finished()

    def extract_model(self, zip_path: str):
        try:
            logger.log(f"Extracting model from {zip_path}", "INFO")
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(Path(zip_path).parent)
            os.remove(zip_path)
            self._extraction_error = None
            logger.log(f"Extraction successful, removed {zip_path}", "SUCCESS")
        except Exception as e:
            self._extraction_error = str(e)
            logger.log(f"Extraction failed: {e}", "ERROR")

    def on_extraction_finished(self):
        if self._extraction_error:
            QMessageBox.critical(self, "Extraction Error", f"Failed to extract model: {self._extraction_error}")
        else:
            QMessageBox.information(self, "Success", "Model successfully downloaded and extracted.")
            self.model_downloaded.emit(); self.accept()
        self.reset_ui()

    def reset_ui(self):
        self.button_box.setEnabled(True); self.progress_bar.setVisible(False); self.status_label.setText("")

    def closeEvent(self, a0: QCloseEvent):
        if self.download_thread and self.download_thread.isRunning():
            self.download_thread.stop(); self.download_thread.wait()
        super().closeEvent(a0)


# --- Recognition Threads ---
class BaseRecognitionThread(QThread):
    def stop(self): raise NotImplementedError


class AudioRecognitionThread(BaseRecognitionThread):
    result = pyqtSignal(dict); partial_result = pyqtSignal(str)
    volume_level = pyqtSignal(int); error = pyqtSignal(str)

    # MODIFICATION: Accept the VoskExtensionIntegrator instance
    def __init__(self, recognizer: KaldiRecognizer, sample_rate: int, device_index: Optional[int], integrator: Optional['VoskExtensionIntegrator']):
        super().__init__()
        self.recognizer, self.sample_rate, self.device_index = recognizer, sample_rate, device_index
        # MODIFICATION: Store the integrator to use its hooks
        self.integrator = integrator
        self._running = False
        logger.log(f"AudioRecognitionThread initialized for device index {device_index} at {sample_rate}Hz.", "DEBUG")

    def run(self):
        try:
            p = pyaudio.PyAudio()
            stream = p.open(format=pyaudio.paInt16, channels=1, rate=self.sample_rate,
                            input=True, frames_per_buffer=4000, input_device_index=self.device_index)
            self._running = True
            logger.log("Audio stream opened.", "INFO")
            while self._running:
                data = stream.read(4000, exception_on_overflow=False)

                # MODIFICATION: Route audio data through the pre-processing hook for noise reduction
                processed_data = data
                if self.integrator:
                    audio_data_np = np.frombuffer(data, dtype=np.int16)
                    processed_audio_np = self.integrator._audio_preprocessing_hook(audio_data_np)
                    processed_data = processed_audio_np.tobytes()

                # Calculate volume from original data
                audio_data = np.frombuffer(data, dtype=np.int16)
                rms = np.sqrt(np.mean(audio_data.astype(float)**2))
                self.volume_level.emit(int(min(rms / 200, 100.0)))

                # Pass the (potentially cleaned) audio data to the recognizer
                if self.recognizer.AcceptWaveform(processed_data):
                    result_dict = json.loads(self.recognizer.Result())
                    logger.log(f"Accepted waveform, final chunk result: {result_dict.get('text')}", "DEBUG")
                    if result_dict.get('text'):
                        self.result.emit(result_dict)
                else:
                    partial_text = json.loads(self.recognizer.PartialResult()).get('partial', '')
                    if partial_text: logger.log(f"Partial result: {partial_text}", "DEBUG")
                    self.partial_result.emit(partial_text)

            final_result_dict = json.loads(self.recognizer.FinalResult())
            if final_result_dict.get('text'):
                self.result.emit(final_result_dict)

            logger.log("Audio stream closing.", "INFO")
            stream.close(); p.terminate()
        except Exception as e:
            logger.log(f"Audio thread error: {e}", "ERROR")
            self.error.emit(f"Audio Error: {e}")

    def stop(self):
        logger.log("Stopping audio recognition thread.", "INFO")
        self._running = False


class FileRecognitionThread(BaseRecognitionThread):
    result = pyqtSignal(dict); progress = pyqtSignal(int)
    finished = pyqtSignal(); error = pyqtSignal(str)

    def __init__(self, recognizer: KaldiRecognizer, file_path: str, sample_rate: int):
        super().__init__()
        self.recognizer, self.file_path, self.sample_rate = recognizer, file_path, sample_rate
        logger.log(f"FileRecognitionThread initialized for file: {file_path}", "DEBUG")

    def run(self):
        try:
            with wave.open(self.file_path, "rb") as wf:
                if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or wf.getcomptype() != "NONE":
                    err = "Audio file must be WAV format mono 16-bit PCM."
                    logger.log(err, "ERROR")
                    self.error.emit(err); return
                if wf.getframerate() != self.sample_rate:
                    warn = f"Warning: File sample rate ({wf.getframerate()}) differs from model rate ({self.sample_rate})."
                    logger.log(warn, "WARN")
                    self.error.emit(warn)

                total_frames = wf.getnframes()
                logger.log(f"Starting file transcription. Total frames: {total_frames}", "INFO")
                while data := wf.readframes(4000):
                    self.progress.emit(int(wf.tell() * 100 / total_frames))
                    if self.recognizer.AcceptWaveform(data):
                        self.result.emit(json.loads(self.recognizer.Result()))
            self.result.emit(json.loads(self.recognizer.FinalResult()))
            logger.log("File transcription finished.", "SUCCESS")
        except Exception as e:
            logger.log(f"File processing error: {e}", "ERROR")
            self.error.emit(f"File Processing Error: {e}")
        finally:
            self.finished.emit()

    def stop(self): pass


# --- Central Service & GUI Widgets ---
class RecognizerService(QObject):
    recognizer_ready = pyqtSignal(bool); status_update = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.model: Optional[Model] = None; self.spk_model: Optional[SpkModel] = None
        self.model_path: Optional[str] = None; self.spk_model_path: Optional[str] = None

    def load_model(self, model_path: str, spk_model_path: Optional[str]):
        if not model_path or not os.path.exists(model_path):
            self.status_update.emit("Model path is invalid."); self.recognizer_ready.emit(False); return
        try:
            msg = f"Loading model: {Path(model_path).name}..."
            self.status_update.emit(msg); logger.log(msg, "INFO"); QApplication.processEvents()
            if self.model_path != model_path: self.model, self.model_path = Model(model_path), model_path
            if self.spk_model_path != spk_model_path and spk_model_path:
                spk_msg = f"Loading speaker model: {Path(spk_model_path).name}"
                self.status_update.emit(spk_msg); logger.log(spk_msg, "INFO")
                self.spk_model, self.spk_model_path = SpkModel(spk_model_path), spk_model_path
            elif not spk_model_path: self.spk_model = None
            msg = "Model loaded successfully."
            self.status_update.emit(msg); logger.log(msg, "SUCCESS"); self.recognizer_ready.emit(True)
        except Exception as e:
            err = f"Error loading model: {e}"
            self.status_update.emit(err); logger.log(err, "ERROR"); self.recognizer_ready.emit(False)

    def create_recognizer(self, sample_rate: int, grammar: Optional[str] = None) -> Optional[KaldiRecognizer]:
        if not self.model: return None
        try:
            recognizer = KaldiRecognizer(self.model, sample_rate)
            if self.spk_model: recognizer.SetSpkModel(self.spk_model)
            recognizer.SetWords(True)
            if grammar:
                try: json.loads(grammar); recognizer.SetGrammar(grammar); logger.log("Custom grammar applied.", "INFO")
                except json.JSONDecodeError:
                    warn = "Warning: Invalid JSON in grammar."
                    self.status_update.emit(warn); logger.log(warn, "WARN")
            logger.log("Recognizer created successfully.", "DEBUG")
            return recognizer
        except Exception as e:
            err = f"Failed to create recognizer: {e}"
            self.status_update.emit(err); logger.log(err, "ERROR"); return None

def get_themed_icon(name: str, fallback: Optional[str] = None) -> QIcon:
    icon = QIcon.fromTheme(name)
    return icon if not icon.isNull() or not fallback else QIcon.fromTheme(fallback)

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
        except PermissionError as e:
            logger.log(f"Permission error scanning {root_path}: {e}", "WARN")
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
        dialog = ModelDownloaderDialog(self)
        dialog.model_downloaded.connect(self.refresh_models)
        dialog.exec_()

    def browse_model_folder(self):
        if folder := QFileDialog.getExistingDirectory(self, "Scan Folder for Models"):
            dirs = self.settings.value("custom_model_dirs", [], type=list)
            if folder not in dirs: dirs.append(folder); self.settings.setValue("custom_model_dirs", dirs); logger.log(f"Added custom model directory: {folder}", "INFO")
            self.refresh_models()

    def get_selected_model_paths(self) -> Tuple[Optional[str], Optional[str]]:
        spk = self.spk_model_combo.currentData()
        return self.model_combo.currentData(), spk if spk != "None" else None

    def _emit_selection_change(self):
        if self.model_combo.count() > 0:
             self.model_selection_changed.emit(*self.get_selected_model_paths())

    def save_settings(self): self.settings.setValue("last_model_path", self.model_combo.currentData()); self.settings.setValue("last_spk_model_path", self.spk_model_combo.currentData())

class RecognitionSettingsWidget(QWidget):
    def __init__(self, settings: QSettings):
        super().__init__(); self.settings = settings; self.p_audio = pyaudio.PyAudio(); self.init_ui(); self.load_settings()

    def init_ui(self):
        layout = QVBoxLayout(self)

        # Audio Settings Group
        audio_group = QGroupBox("Audio Settings"); audio_layout = QVBoxLayout()
        self.sample_rate_combo = QComboBox(); self.sample_rate_combo.addItems(["8000", "16000", "44100", "48000"])
        self.mic_combo = QComboBox(); self.refresh_mic_list()
        audio_layout.addWidget(QLabel("Microphone:")); audio_layout.addWidget(self.mic_combo)
        audio_layout.addWidget(QLabel("Sample Rate:")); audio_layout.addWidget(self.sample_rate_combo)
        audio_group.setLayout(audio_layout)

        # Recognition Settings Group
        rec_group = QGroupBox("Recognition"); rec_layout = QVBoxLayout(); rec_layout.addWidget(QLabel("Custom Grammar (JSON):"))
        self.grammar_edit = QTextEdit(); self.grammar_edit.setPlaceholderText('e.g., ["hello world", "[unk]"]'); self.grammar_edit.setFixedHeight(100)
        rec_layout.addWidget(self.grammar_edit)

        # General Settings Group
        general_group = QGroupBox("General"); general_layout = QVBoxLayout()
        self.outsource_checkbox = QCheckBox("Outsource to cursor (system-wide)")
        self.outsource_checkbox.setToolTip("When checked, transcribed text is typed at the current cursor position in any application.")
        if Controller is None:
            self.outsource_checkbox.setEnabled(False)
            self.outsource_checkbox.setText("Outsource to cursor (pynput not installed)")
        general_layout.addWidget(self.outsource_checkbox)

        # Debug Checkbox
        self.debug_checkbox = QCheckBox("Enable Debug Logging")
        self.debug_checkbox.setToolTip("Show detailed logs in the 'Log' tab and console. May affect performance.")
        self.debug_checkbox.stateChanged.connect(self.on_debug_toggle)
        general_layout.addWidget(self.debug_checkbox)
        general_group.setLayout(general_layout)

        layout.addWidget(audio_group); layout.addWidget(rec_group); layout.addWidget(general_group); layout.addStretch()

    def on_debug_toggle(self, state):
        logger.enabled = (state == Qt.Checked)
        logger.log(f"Debug logging {'enabled' if logger.enabled else 'disabled'}.", "INFO")

    def refresh_mic_list(self):
        self.mic_combo.clear()
        try:
            for i in range(self.p_audio.get_device_count()):
                if int(self.p_audio.get_device_info_by_index(i).get('maxInputChannels', 0)) > 0:
                    self.mic_combo.addItem(str(self.p_audio.get_device_info_by_index(i).get('name')), i)
        except Exception as e:
            logger.log(f"Could not enumerate audio devices: {e}", "ERROR")

    def get_settings(self) -> Dict[str, Any]: return {'sample_rate': int(self.sample_rate_combo.currentText()), 'device_index': self.mic_combo.currentData(), 'grammar': self.grammar_edit.toPlainText().strip(), 'outsource': self.outsource_checkbox.isChecked(), 'debug': self.debug_checkbox.isChecked()}

    def load_settings(self):
        self.sample_rate_combo.setCurrentText(self.settings.value("sample_rate", "16000"))
        if (mic_idx := self.settings.value("mic_index", type=int)) is not None and (idx := self.mic_combo.findData(mic_idx)) >= 0: self.mic_combo.setCurrentIndex(idx)
        self.grammar_edit.setPlainText(self.settings.value("grammar", ""))
        self.outsource_checkbox.setChecked(self.settings.value("outsource", False, type=bool))
        self.debug_checkbox.setChecked(self.settings.value("debug_enabled", False, type=bool))
        logger.enabled = self.debug_checkbox.isChecked()

    def save_settings(self):
        self.settings.setValue("sample_rate", self.sample_rate_combo.currentText())
        self.settings.setValue("mic_index", self.mic_combo.currentData())
        self.settings.setValue("grammar", self.grammar_edit.toPlainText())
        self.settings.setValue("outsource", self.outsource_checkbox.isChecked())
        self.settings.setValue("debug_enabled", self.debug_checkbox.isChecked())

    def __del__(self): self.p_audio.terminate()

class ExtensionsWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.integrator = VoskExtensionIntegrator() if VoskExtensionIntegrator else None
        self.controls = {}
        self.indicators = {}

        self.live_settings = {}
        self.pending_settings = {}

        self.init_ui()
        self.load_settings()
        self.commit_pending_changes()
        self.update_command_list()

    def init_ui(self):
        main_layout = QVBoxLayout(self)

        checkbox_group = QGroupBox("Extension Features")
        self.checkbox_layout = QVBoxLayout()

        if self.integrator:
            controls_data = self.integrator.get_feature_controls()
            for key, control_data in controls_data.items():
                control_widget = QWidget()
                h_layout = QHBoxLayout(control_widget)
                h_layout.setContentsMargins(0, 0, 0, 0)

                indicator = QLabel("●")
                indicator.setFixedWidth(15)
                h_layout.addWidget(indicator)
                self.indicators[key] = indicator

                if control_data['type'] == 'checkbox':
                    control = QCheckBox(control_data['label'])
                    control.setChecked(control_data['enabled'])
                    control.toggled.connect(self._on_setting_changed)
                elif control_data['type'] == 'select':
                    label = QLabel(control_data['label'] + ":")
                    h_layout.addWidget(label)
                    control = QComboBox()
                    control.addItems(control_data['options'])
                    control.setCurrentText(control_data.get('value', ''))
                    control.currentIndexChanged.connect(self._on_setting_changed)

                control.setProperty("feature_key", key)
                control.setProperty("description", control_data['description'])
                control.installEventFilter(self) # For hover events
                h_layout.addWidget(control)
                h_layout.addStretch()
                self.controls[key] = control
                self.checkbox_layout.addWidget(control_widget)
        else:
            self.checkbox_layout.addWidget(QLabel("Vosk Extensions module not loaded. Features unavailable."))

        checkbox_group.setLayout(self.checkbox_layout)

        # Info Group
        info_group = QGroupBox("Feature Information")
        info_layout = QVBoxLayout()
        self.feature_info_label = QLabel("Hover over a feature to see its description.")
        self.feature_info_label.setWordWrap(True)
        self.feature_info_label.setMinimumHeight(40)
        info_layout.addWidget(self.feature_info_label)
        info_group.setLayout(info_layout)

        # Registered Commands Group
        commands_group = QGroupBox("Registered Commands")
        commands_layout = QVBoxLayout()
        self.command_list_display = QTextEdit()
        self.command_list_display.setReadOnly(True)
        self.command_list_display.setFontFamily("monospace")
        self.command_list_display.setFixedHeight(80)
        commands_layout.addWidget(self.command_list_display)
        commands_group.setLayout(commands_layout)


        self.restart_notice_label = QLabel("Restart recognition to apply changes.")
        self.restart_notice_label.setStyleSheet("color: orange;")
        self.restart_notice_label.setVisible(False)
        self.checkbox_layout.addWidget(self.restart_notice_label)

        # Main Layout Construction
        main_layout.addWidget(checkbox_group)
        main_layout.addStretch() # Pushes info group and command list to the bottom
        main_layout.addWidget(info_group)
        main_layout.addWidget(commands_group)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Enter: # Hover Enter
            description = obj.property("description")
            if description:
                self.feature_info_label.setText(description)
        elif event.type() == QEvent.Leave: # Hover Leave
             self.feature_info_label.setText("Hover over a feature to see its description.")
        return super().eventFilter(obj, event)

    def _on_setting_changed(self):
        if not self.integrator: return
        self.read_pending_settings_from_ui()
        self.update_all_indicators()

    def read_pending_settings_from_ui(self):
        for key, control in self.controls.items():
            if isinstance(control, QCheckBox):
                self.pending_settings[key] = control.isChecked()
            elif isinstance(control, QComboBox):
                self.pending_settings[key] = control.currentText()
        logger.log(f"UI settings changed. Pending: {self.pending_settings}", "DEBUG")

    def update_all_indicators(self):
        restart_needed = False
        controls_data = self.integrator.get_feature_controls()
        for key, indicator in self.indicators.items():
            control_data = controls_data.get(key, {})
            status = control_data.get('status', 'ok')
            is_pending_enabled = self.pending_settings.get(key, False)
            is_live_enabled = self.live_settings.get(key, False)

            tooltip = f"Status: {status}"
            color = "#808080" # Grey (disabled)

            if is_pending_enabled:
                if status != 'ok':
                    color = "#FF0000" # Red (error)
                    tooltip += "\nThis feature failed to load."
                elif self.pending_settings.get(key) != self.live_settings.get(key):
                    color = "#FFA500" # Orange (pending)
                    tooltip += "\nChange is pending recognition restart."
                    restart_needed = True
                else:
                    color = "#00FF00" # Green (live & ok)
                    tooltip += "\nThis feature is active."

            indicator.setStyleSheet(f"color: {color};")
            indicator.setToolTip(tooltip)

        self.restart_notice_label.setVisible(restart_needed)

    def commit_pending_changes(self):
        """Called when recognition starts to make pending settings live."""
        if not self.integrator: return
        logger.log("Committing pending extension settings.", "INFO")
        self.read_pending_settings_from_ui() # Ensure pending is up-to-date
        self.integrator.apply_feature_settings(self.pending_settings)
        self.live_settings = self.pending_settings.copy()
        self.update_all_indicators()
        self.save_settings()

    def load_settings(self):
        if not self.integrator: return
        settings = QSettings("VoskPro", "ASRManager")
        for key, control in self.controls.items():
            if isinstance(control, QCheckBox):
                enabled = settings.value(f"extension_{key}_enabled", control.isChecked(), type=bool)
                control.setChecked(enabled)
            elif isinstance(control, QComboBox):
                value = settings.value(f"extension_{key}_value", control.currentText())
                control.setCurrentText(value)
        self.read_pending_settings_from_ui()

    def save_settings(self):
        if not self.integrator: return
        settings = QSettings("VoskPro", "ASRManager")
        for key, value in self.pending_settings.items():
             if isinstance(self.controls[key], QCheckBox):
                 settings.setValue(f"extension_{key}_enabled", value)
             elif isinstance(self.controls[key], QComboBox):
                 settings.setValue(f"extension_{key}_value", value)
        logger.log("Extension settings saved.", "DEBUG")

    def update_command_list(self):
        if not self.integrator:
            self.command_list_display.setText("Extensions not loaded.")
            return

        commands = self.integrator.get_registered_commands()
        if commands:
            self.command_list_display.setText("\n".join(sorted(commands)))
        else:
            self.command_list_display.setText("No voice commands registered.")

class PerformanceWidget(QWidget):
    def __init__(self, integrator: Optional[VoskExtensionIntegrator], parent=None):
        super().__init__(parent)
        self.integrator = integrator
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        group = QGroupBox("Extension Performance Monitor")
        group_layout = QVBoxLayout()

        self.report_display = QTextEdit()
        self.report_display.setReadOnly(True)
        self.report_display.setFontFamily("monospace")
        group_layout.addWidget(self.report_display)

        refresh_btn = QPushButton(get_themed_icon("view-refresh"), "Refresh Report")
        refresh_btn.clicked.connect(self.update_report)
        group_layout.addWidget(refresh_btn)

        group.setLayout(group_layout)
        layout.addWidget(group)

        if not self.integrator:
            self.report_display.setText("Performance monitoring unavailable (extensions not loaded).")
            refresh_btn.setEnabled(False)
        else:
            self.update_report()

    def update_report(self):
        if not self.integrator: return
        logger.log("Refreshing performance report.", "DEBUG")
        report_data = self.integrator.performance_monitor.get_performance_report()

        report_text = "VOSK Extensions Performance Report\n"
        report_text += "=================================\n\n"

        if report_data.get('status') == 'No data available':
            report_text += "No processing calls have been made yet.\n"
        else:
            grade_color = {"A+": "darkgreen", "A": "green", "B": "darkorange", "C": "orange", "D": "red", "F": "darkred"}.get(report_data.get('performance_grade', ''), 'black')
            report_text += f"Overall Grade: <b style='color:{grade_color};'>{report_data.get('performance_grade', 'N/A')}</b>\n"
            report_text += f"Total Calls:   {report_data.get('total_calls', 0)}\n\n"

            report_text += "Processing Time (ms):\n"
            avg_time = report_data.get('avg_processing_time', 0) * 1000
            max_time = report_data.get('max_processing_time', 0) * 1000
            min_time = report_data.get('min_processing_time', 0) * 1000
            report_text += f"  - Average: {avg_time:.2f} ms\n"
            report_text += f"  - Maximum: {max_time:.2f} ms\n"
            report_text += f"  - Minimum: {min_time:.2f} ms\n\n"

            recommendations = report_data.get('recommendations', [])
            if recommendations:
                report_text += "Recommendations:\n"
                for rec in recommendations:
                    report_text += f"  - {rec}\n"

        self.report_display.setHtml(f"<pre>{report_text}</pre>")


class TranscriptionWidget(QWidget):
    recognition_started = pyqtSignal()

    def __init__(self, recognizer_service: RecognizerService, settings_widget: RecognitionSettingsWidget, extensions_widget: ExtensionsWidget):
        super().__init__()
        self.recognizer_service, self.settings_widget = recognizer_service, settings_widget
        self.integrator = extensions_widget.integrator if extensions_widget else None
        self.extensions_widget = extensions_widget
        self.recognition_thread: Optional[BaseRecognitionThread] = None
        self.speaker_map: Dict[float, int] = {}; self.next_speaker_id = 0; self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self); control_bar = QHBoxLayout(); self.start_btn = QPushButton(get_themed_icon("media-record", "media-playback-start"), "Start"); self.stop_btn = QPushButton(get_themed_icon("media-playback-stop"), "Stop"); self.transcribe_file_btn = QPushButton(get_themed_icon("document-open"), "File..."); self.start_btn.clicked.connect(self.start_recording); self.stop_btn.clicked.connect(self.stop_recording); self.transcribe_file_btn.clicked.connect(self.start_file_transcription); self.stop_btn.setEnabled(False); self.start_btn.setEnabled(False); control_bar.addWidget(self.start_btn); control_bar.addWidget(self.stop_btn); control_bar.addWidget(self.transcribe_file_btn); control_bar.addStretch(); self.volume_meter = QProgressBar(); self.volume_meter.setRange(0, 100); self.volume_meter.setTextVisible(False); self.volume_meter.setFixedSize(150, 15); control_bar.addWidget(QLabel("Mic Level:")); control_bar.addWidget(self.volume_meter)
        self.results_tabs = QTabWidget(); self.plain_text_display = QTextEdit(); self.plain_text_display.setReadOnly(True); self.detailed_table = QTableWidget(); self.detailed_table.setColumnCount(5); self.detailed_table.setHorizontalHeaderLabels(["Speaker", "Start", "End", "Confidence", "Word"]); header = self.detailed_table.horizontalHeader();
        if header: header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch); header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.detailed_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        self.log_display = QTextEdit(); self.log_display.setReadOnly(True); self.log_display.setFontFamily("monospace")

        self.results_tabs.addTab(self.plain_text_display, "Plain Text"); self.results_tabs.addTab(self.detailed_table, "Detailed View"); self.results_tabs.addTab(self.log_display, "Log")
        self.partial_display = QLabel("Partial: "); self.partial_display.setStyleSheet("color: gray; font-style: italic;"); self.file_progress_bar = QProgressBar(); self.file_progress_bar.setVisible(False)
        bottom_bar = QHBoxLayout(); self.clear_btn = QPushButton(get_themed_icon("edit-clear"), "Clear"); self.save_btn = QPushButton(get_themed_icon("document-save"), "Save"); self.clear_btn.clicked.connect(self.clear_transcript); self.save_btn.clicked.connect(self.save_transcript); bottom_bar.addStretch(); bottom_bar.addWidget(self.clear_btn); bottom_bar.addWidget(self.save_btn)
        layout.addLayout(control_bar); layout.addWidget(self.results_tabs); layout.addWidget(self.partial_display); layout.addWidget(self.file_progress_bar); layout.addLayout(bottom_bar)

    def set_controls_enabled(self, is_ready: bool): self.start_btn.setEnabled(is_ready); self.transcribe_file_btn.setEnabled(is_ready)

    def start_recording(self):
        self.extensions_widget.commit_pending_changes() # Make settings live
        settings = self.settings_widget.get_settings()
        if not (recognizer := self.recognizer_service.create_recognizer(settings['sample_rate'], settings['grammar'])): self.handle_error("Could not create recognizer."); return
        self.recognition_thread = AudioRecognitionThread(recognizer, settings['sample_rate'], settings['device_index'], self.integrator)
        self.recognition_thread.result.connect(self.add_result); self.recognition_thread.partial_result.connect(self.update_partial); self.recognition_thread.volume_level.connect(self.volume_meter.setValue); self.recognition_thread.error.connect(self.handle_error); self.recognition_thread.finished.connect(self.on_thread_finished); self.recognition_thread.start()
        self.start_btn.setEnabled(False); self.stop_btn.setEnabled(True); self.transcribe_file_btn.setEnabled(False)
        self.recognition_started.emit()

    def stop_recording(self):
        if self.recognition_thread: self.recognition_thread.stop(); self.stop_btn.setEnabled(False)

    def start_file_transcription(self):
        if not (path := QFileDialog.getOpenFileName(self, "Select Audio File", "", "WAV Files (*.wav)")[0]): return
        self.extensions_widget.commit_pending_changes() # Make settings live
        if not (rec := self.recognizer_service.create_recognizer(self.settings_widget.get_settings()['sample_rate'])): self.handle_error("Could not create recognizer."); return
        self.clear_transcript(); self.recognition_thread = FileRecognitionThread(rec, path, self.settings_widget.get_settings()['sample_rate']); self.recognition_thread.result.connect(self.add_result); self.recognition_thread.progress.connect(self.file_progress_bar.setValue); self.recognition_thread.error.connect(self.handle_error); self.recognition_thread.finished.connect(self.on_thread_finished); self.recognition_thread.start()
        self.file_progress_bar.setVisible(True); self.set_controls_enabled(False)
        self.recognition_started.emit()

    def on_thread_finished(self): self.set_controls_enabled(True); self.stop_btn.setEnabled(False); self.volume_meter.setValue(0); self.partial_display.setText("Partial: "); self.file_progress_bar.setVisible(False); self.recognition_thread = None

    def add_result(self, result: dict):
        original_text = result.get('text')
        if not original_text:
            return

        processed_data = {'original_text': original_text, 'formatted_text': original_text}
        if self.integrator:
            processed_data = self.integrator._post_recognition_hook(text=original_text, audio_data=None)

        if processed_data.get('command_executed'):
            logger.log(f"Voice command executed for text: '{original_text}'", "SUCCESS")
            # Don't display the command itself in the transcript
            self.partial_display.setText("Partial: ")
            return

        final_text = processed_data.get('formatted_text', original_text)
        logger.log(f"Final text: '{final_text}' (Original: '{original_text}')", "DEBUG")

        self.plain_text_display.append(final_text)

        settings = self.settings_widget.get_settings()
        if settings.get('outsource'):
            if Controller:
                try:
                    keyboard = Controller()
                    keyboard.type(final_text + ' ')
                except Exception as e:
                    error_msg = (f"Failed to outsource text: {e}\n\n"
                                 "This can happen due to OS security restrictions (e.g., 'Input Monitoring' on macOS "
                                 "or not running as administrator on Windows).\n\n"
                                 "The 'Outsource' feature has been disabled.")
                    QMessageBox.warning(self, "Outsource Error", error_msg)
                    self.settings_widget.outsource_checkbox.setChecked(False)
                    logger.log(f"Outsource error: {e}", "ERROR")

        self.partial_display.setText("Partial: ")

        if 'result' in result:
            for word_info in result['result']:
                row = self.detailed_table.rowCount(); self.detailed_table.insertRow(row)
                spk = f"SPK {self.speaker_map.setdefault(word_info.get('spk', -1.0), len(self.speaker_map))}" if 'spk' in word_info else "N/A"
                self.detailed_table.setItem(row, 0, QTableWidgetItem(spk)); self.detailed_table.setItem(row, 1, QTableWidgetItem(f"{word_info['start']:.2f}")); self.detailed_table.setItem(row, 2, QTableWidgetItem(f"{word_info['end']:.2f}")); self.detailed_table.setItem(row, 3, QTableWidgetItem(f"{word_info['conf']:.2f}")); self.detailed_table.setItem(row, 4, QTableWidgetItem(word_info['word']))
            self.detailed_table.scrollToBottom()

    def update_partial(self, text: str): self.partial_display.setText(f"Partial: {text}")
    def handle_error(self, msg: str): QMessageBox.warning(self, "Recognition Error", msg); self.on_thread_finished()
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
            QMessageBox.information(self, "Success", f"Transcript saved to {path}")
            logger.log(f"Transcript saved to {path}", "SUCCESS")
        except Exception as e:
            QMessageBox.critical(self, "Save Error", f"Could not save: {e}")
            logger.log(f"Failed to save transcript: {e}", "ERROR")

    def _export_json(self, f):
        data = []
        for row in range(self.detailed_table.rowCount()):
            items = [self.detailed_table.item(row, c) for c in range(5)]
            if all(item is not None for item in items):
                data.append({'speaker': items[0].text(), 'start': float(items[1].text()), 'end': float(items[2].text()), 'confidence': float(items[3].text()), 'word': items[4].text()})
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
        self.recognizer_service = RecognizerService()
        self.extensions_widget = ExtensionsWidget()
        self.performance_widget = PerformanceWidget(self.extensions_widget.integrator)
        self.init_ui()
        self.load_app_settings()

        # Connect signals
        self.model_manager.model_selection_changed.connect(self.recognizer_service.load_model)
        self.recognizer_service.recognizer_ready.connect(self.transcription_widget.set_controls_enabled)
        self.recognizer_service.status_update.connect(self.status_bar.showMessage)
        self.transcription_widget.recognition_started.connect(self.extensions_widget.commit_pending_changes)

        # Initial model load
        self.model_manager._emit_selection_change()

    def init_ui(self):
        self.setWindowTitle("VOSK ASR Manager Pro"); self.setWindowIcon(get_themed_icon("audio-input-microphone"))
        central = QWidget(); self.setCentralWidget(central); main_layout = QHBoxLayout(central); splitter = QSplitter(Qt.Orientation.Horizontal)
        left_pane = QWidget(); left_layout = QVBoxLayout(left_pane); left_layout.setContentsMargins(0,0,0,0)
        self.settings_tabs = QTabWidget(); self.model_manager = ModelManagerWidget(self.settings); self.settings_widget = RecognitionSettingsWidget(self.settings)

        self.settings_tabs.addTab(self.model_manager, "Models")
        self.settings_tabs.addTab(self.settings_widget, "Settings")
        self.settings_tabs.addTab(self.extensions_widget, "Extensions")
        self.settings_tabs.addTab(self.performance_widget, "Performance")
        left_layout.addWidget(self.settings_tabs)

        self.transcription_widget = TranscriptionWidget(self.recognizer_service, self.settings_widget, self.extensions_widget)
        logger.log_display_widget = self.transcription_widget.log_display # Wire up logger

        splitter.addWidget(left_pane); splitter.addWidget(self.transcription_widget); splitter.setStretchFactor(0, 35); splitter.setStretchFactor(1, 65); main_layout.addWidget(splitter)
        self.status_bar = QStatusBar(); self.setStatusBar(self.status_bar); self.status_bar.showMessage("Ready. Select a model to begin.")
        logger.log("Application GUI Initialized.", "SUCCESS")

    def load_app_settings(self):
        self.resize(self.settings.value("window_size", QSize(1200, 800)))
        self.move(self.settings.value("window_pos", self.pos()))
        logger.enabled = self.settings.value("debug_enabled", False, type=bool)

    def save_app_settings(self):
        self.settings.setValue("window_size", self.size())
        self.settings.setValue("window_pos", self.pos())
        self.model_manager.save_settings()
        self.settings_widget.save_settings()
        if hasattr(self, 'extensions_widget') and self.extensions_widget:
            self.extensions_widget.save_settings()
        logger.log("Application settings saved.", "INFO")

    def closeEvent(self, a0: QCloseEvent):
        if self.transcription_widget.recognition_thread and self.transcription_widget.recognition_thread.isRunning():
            self.transcription_widget.stop_recording();
            self.transcription_widget.recognition_thread.wait(500)
        self.save_app_settings(); a0.accept()

def main():
    app = QApplication(sys.argv); app.setApplicationName("VoskManagerPro"); app.setOrganizationName("VoskPro")
    window = VoskManagerGUI(); window.show(); sys.exit(app.exec())

if __name__ == "__main__":
    main()
```
---
### 2. Updated File: `vosk_extensions.py`

This is the critical fix. I've corrected the logic in `apply_feature_settings` to properly activate the `VoiceCommandEngine`. I also added a method to expose the list of registered command triggers to the UI.

```python
# -*- coding: utf-8 -*-
"""
VOSK ASR Manager Pro - Advanced Extensions Module (v1.3 - Command Execution Fix)
Revolutionary features for next-level speech recognition capabilities.

Features:
- Real-time voice commands with hotkey system (Now defined in voice_commands.py)
- AI-powered transcript correction and enhancement
- Multi-language auto-detection and switching
- Voice biometrics for speaker identification
- Live translation and sentiment analysis
- Smart punctuation and formatting
- Voice-controlled system automation (Standardized on pynput)
- Advanced noise reduction and echo cancellation
- Conversation summarization and keyword extraction
- Voice-to-code generation for developers
- Integrated performance monitoring.
- Component initialization status reporting for GUI integration.
- FIX: Voice command engine activation logic.
"""

import json
import time
import sys
import threading
from collections import defaultdict, deque
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Callable, Any, Tuple
from pathlib import Path
import re
import hashlib

try:
    import numpy as np
    from scipy.signal import wiener, butter, filtfilt
    from scipy.stats import pearsonr
except ImportError:
    np = wiener = butter = filtfilt = pearsonr = None

try:
    from transformers import pipeline, AutoTokenizer, AutoModel
    import torch
except ImportError:
    pipeline = AutoTokenizer = AutoModel = torch = None

try:
    from pynput.keyboard import Controller, Key
    import pyperclip
    import subprocess
    from googletrans import Translator
    import nltk
    from textblob import TextBlob
except ImportError:
    Controller = Key = pyperclip = subprocess = Translator = nltk = TextBlob = None

# ============== CORE DATA STRUCTURES ==============

@dataclass
class VoiceCommand:
    trigger: str
    action: Callable
    params: Dict = None
    cooldown: float = 0.5
    last_executed: float = 0

    def can_execute(self) -> bool:
        return time.time() - self.last_executed >= self.cooldown

@dataclass
class SpeakerProfile:
    id: str
    voice_features: np.ndarray
    confidence: float
    name: str = ""
    metadata: Dict = None

@dataclass
class TranscriptSegment:
    text: str
    timestamp: float
    confidence: float
    speaker_id: str = ""
    language: str = "en"
    sentiment: float = 0.0
    keywords: List[str] = None
    corrected_text: str = ""

# ============== VOICE COMMAND SYSTEM ==============

class VoiceCommandEngine:
    def __init__(self):
        self.commands: Dict[str, VoiceCommand] = {}
        self.active = False
        self.hotkey_combinations = []

    def register_command(self, trigger: str, action: Callable, **kwargs):
        """Register voice command with fuzzy matching support"""
        self.commands[trigger.lower()] = VoiceCommand(trigger, action, **kwargs)

    def process_text(self, text: str) -> bool:
        """Process text for voice commands with fuzzy matching"""
        if not self.active:
            return False

        text_lower = text.lower().strip()
        best_match = None
        best_score = 0

        for trigger, cmd in self.commands.items():
            score = self._fuzzy_match(text_lower, trigger)
            if score > 0.8 and score > best_score and cmd.can_execute():
                best_match = cmd
                best_score = score

        if best_match:
            best_match.last_executed = time.time()
            threading.Thread(target=best_match.action,
                           args=(text,), daemon=True).start()
            return True
        return False

    def _fuzzy_match(self, text: str, trigger: str) -> float:
        """Calculate fuzzy match score between text and trigger"""
        if trigger in text:
            return 1.0
        words = text.split()
        trigger_words = trigger.split()
        if not trigger_words: return 0.0
        matches = sum(1 for w in trigger_words if any(w in word for word in words))
        return matches / len(trigger_words)

# ============== AI-POWERED TRANSCRIPT CORRECTION ==============

class TranscriptCorrector:
    def __init__(self):
        self.correction_model = None
        self.context_window = deque(maxlen=10)
        self.user_corrections = {}
        self.load_correction_model()

    def load_correction_model(self):
        """Load lightweight correction model"""
        if pipeline:
            try:
                self.correction_model = pipeline("text2text-generation",
                                                model="t5-small",
                                                max_length=512)
            except Exception:
                self.correction_model = None # Ensure it is None on failure
                raise

    def correct_text(self, text: str, context: List[str] = None) -> str:
        """Correct text using AI model and user patterns"""
        if not text.strip():
            return text

        # Apply user-defined corrections first
        corrected = self._apply_user_corrections(text)

        # Use AI model if available
        if self.correction_model:
            try:
                context_str = " ".join(context or list(self.context_window))
                prompt = f"correct grammar and spelling: {context_str} {corrected}"
                result = self.correction_model(prompt, max_length=len(corrected) * 2)
                corrected = result[0]['generated_text']
            except Exception:
                pass # Fallback to user-corrected text if model fails

        self.context_window.append(corrected)
        return corrected

    def _apply_user_corrections(self, text: str) -> str:
        """Apply user-defined correction patterns"""
        for pattern, replacement in self.user_corrections.items():
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
        return text

    def learn_correction(self, original: str, corrected: str):
        """Learn from user corrections"""
        if original != corrected:
            pattern = re.escape(original.lower())
            self.user_corrections[corrected] = corrected

# ============== MULTI-LANGUAGE AUTO-DETECTION ==============

class LanguageDetector:
    def __init__(self):
        self.supported_languages = {
            'en': 'english', 'es': 'spanish', 'fr': 'french',
            'de': 'german', 'it': 'italian', 'pt': 'portuguese',
            'ru': 'russian', 'zh': 'chinese', 'ja': 'japanese'
        }
        self.language_patterns = self._build_language_patterns()
        self.current_language = 'en'

    def detect_language(self, text: str) -> str:
        """Detect language using pattern matching and character analysis"""
        if not text.strip():
            return self.current_language

        scores = {}
        for lang_code, patterns in self.language_patterns.items():
            score = sum(1 for pattern in patterns if re.search(pattern, text, re.IGNORECASE))
            scores[lang_code] = score / len(patterns) if patterns else 0

        # Add character-based detection
        for lang_code in scores:
            scores[lang_code] += self._character_score(text, lang_code)

        detected = max(scores, key=scores.get) if scores else 'en'
        if scores.get(detected, 0) > 0.3:  # Confidence threshold
            self.current_language = detected

        return self.current_language

    def _build_language_patterns(self) -> Dict[str, List[str]]:
        """Build language detection patterns"""
        return {
            'en': [r'\b(the|and|that|have|for|not|with|you|this|but|his|from|they)\b'],
            'es': [r'\b(el|la|de|que|y|en|un|es|se|no|te|lo|le|da|su|por|son)\b'],
            'fr': [r'\b(le|de|et|à|un|il|être|et|en|avoir|que|pour|dans|ce|son)\b'],
            'de': [r'\b(der|die|und|in|den|von|zu|das|mit|sich|des|auf|für|ist)\b'],
            'it': [r'\b(il|di|che|la|è|per|una|in|del|da|non|un|le|con|si|su)\b'],
            'pt': [r'\b(de|a|o|e|da|em|para|é|do|uma|com|não|um|os|as|se|na)\b'],
            'ru': [r'[а-я]{2,}'],
            'zh': [r'[\u4e00-\u9fff]'],
            'ja': [r'[\u3040-\u309f\u30a0-\u30ff]']
        }

    def _character_score(self, text: str, lang_code: str) -> float:
        """Score based on character patterns"""
        try:
            if lang_code == 'zh':
                return len(re.findall(r'[\u4e00-\u9fff]', text)) / max(len(text), 1)
            elif lang_code == 'ja':
                return len(re.findall(r'[\u3040-\u309f\u30a0-\u30ff]', text)) / max(len(text), 1)
            elif lang_code == 'ru':
                return len(re.findall(r'[а-я]', text, re.IGNORECASE)) / max(len(text), 1)
        except Exception:
            return 0.0
        return 0

# ============== VOICE BIOMETRICS ==============

class VoiceBiometrics:
    def __init__(self):
        if np is None or pearsonr is None:
            raise ImportError("NumPy and SciPy are required for VoiceBiometrics.")
        self.speaker_profiles: Dict[str, SpeakerProfile] = {}
        self.feature_extractor = VoiceFeatureExtractor()

    def extract_features(self, audio_data: np.ndarray) -> np.ndarray:
        """Extract voice features for biometric identification"""
        return self.feature_extractor.extract(audio_data)

    def identify_speaker(self, audio_data: np.ndarray) -> Optional[str]:
        """Identify speaker from voice features"""
        if not self.speaker_profiles or audio_data is None or not audio_data.any():
            return None

        features = self.extract_features(audio_data)
        best_match = None
        best_confidence = 0

        for speaker_id, profile in self.speaker_profiles.items():
            similarity = self._calculate_similarity(features, profile.voice_features)
            if similarity > 0.7 and similarity > best_confidence:
                best_match = speaker_id
                best_confidence = similarity

        return best_match

    def register_speaker(self, speaker_id: str, audio_samples: List[np.ndarray],
                        name: str = "") -> bool:
        """Register new speaker with voice samples"""
        features_list = [self.extract_features(sample) for sample in audio_samples if sample is not None and sample.any()]
        if not features_list:
            return False

        avg_features = np.mean(features_list, axis=0)
        confidence = np.mean([self._calculate_similarity(avg_features, f)
                             for f in features_list])

        self.speaker_profiles[speaker_id] = SpeakerProfile(
            id=speaker_id,
            voice_features=avg_features,
            confidence=float(confidence),
            name=name or speaker_id
        )
        return True

    def _calculate_similarity(self, features1: np.ndarray, features2: np.ndarray) -> float:
        """Calculate similarity between voice features"""
        if pearsonr:
            try:
                f1_flat = features1.flatten()
                f2_flat = features2.flatten()
                if len(f1_flat) != len(f2_flat): # Ensure same size
                    min_len = min(len(f1_flat), len(f2_flat))
                    f1_flat, f2_flat = f1_flat[:min_len], f2_flat[:min_len]

                correlation, _ = pearsonr(f1_flat, f2_flat)
                return max(0, correlation) if not np.isnan(correlation) else 0.0
            except ValueError:
                pass # Catches case where input is constant

        # Fallback to cosine similarity
        dot_product = np.dot(features1.flatten(), features2.flatten())
        norm_product = np.linalg.norm(features1) * np.linalg.norm(features2)
        return dot_product / max(norm_product, 1e-10)

class VoiceFeatureExtractor:
    def extract(self, audio_data: np.ndarray) -> np.ndarray:
        """Extract MFCC-like features from audio"""
        if not np or audio_data is None or not audio_data.any():
            return np.array([])

        features = []

        fft = np.fft.rfft(audio_data)
        magnitude = np.abs(fft)
        features.extend(magnitude[:50])

        features.extend([
            np.mean(audio_data), np.std(audio_data),
            np.max(audio_data), np.min(audio_data), np.median(audio_data)
        ])

        zcr = np.mean(np.diff(np.signbit(audio_data)).astype(int))
        features.append(zcr)

        return np.array(features)

# ============== LIVE TRANSLATION ==============

class LiveTranslator:
    def __init__(self):
        self.translator = None
        self.target_language = 'es'
        self.translation_cache = {}
        self.initialize_translator()

    def initialize_translator(self):
        """Initialize translation service"""
        if Translator:
            try:
                self.translator = Translator()
            except Exception:
                self.translator = None
                raise

    def translate(self, text: str, target_lang: str = None) -> str:
        """Translate text with caching"""
        if not text.strip() or not self.translator:
            return text

        target = target_lang or self.target_language
        cache_key = f"{text}:{target}"

        if cache_key in self.translation_cache:
            return self.translation_cache[cache_key]

        try:
            result = self.translator.translate(text, dest=target)
            translated = result.text
            self.translation_cache[cache_key] = translated
            return translated
        except Exception:
            return text

# ============== SENTIMENT ANALYSIS ==============

class SentimentAnalyzer:
    def __init__(self):
        self.sentiment_pipeline = None
        self.emotion_keywords = self._load_emotion_keywords()
        self.initialize_models()

    def initialize_models(self):
        """Initialize sentiment analysis models"""
        if pipeline:
            try:
                self.sentiment_pipeline = pipeline("sentiment-analysis",
                                                 return_all_scores=True)
            except Exception:
                self.sentiment_pipeline = None
                raise

    def analyze_sentiment(self, text: str) -> Dict[str, float]:
        """Analyze sentiment with multiple approaches"""
        results = {'positive': 0, 'negative': 0, 'neutral': 0, 'compound': 0}

        if self.sentiment_pipeline:
            try:
                scores = self.sentiment_pipeline(text)[0]
                for score in scores:
                    label = score['label'].lower()
                    if 'pos' in label: results['positive'] = score['score']
                    elif 'neg' in label: results['negative'] = score['score']
            except Exception:
                pass

        keyword_sentiment = self._keyword_sentiment(text)
        results['compound'] = keyword_sentiment

        return results

    def _keyword_sentiment(self, text: str) -> float:
        """Calculate sentiment based on keywords"""
        words = text.lower().split()
        positive_count = sum(1 for word in words if word in self.emotion_keywords['positive'])
        negative_count = sum(1 for word in words if word in self.emotion_keywords['negative'])

        total = positive_count + negative_count
        if total == 0: return 0.0
        return (positive_count - negative_count) / total

    def _load_emotion_keywords(self) -> Dict[str, List[str]]:
        return { 'positive': ['good', 'great', 'excellent', 'amazing', 'wonderful', 'fantastic', 'awesome', 'perfect', 'love', 'happy'],
                 'negative': ['bad', 'terrible', 'awful', 'horrible', 'hate', 'angry', 'frustrated', 'disappointed', 'sad', 'annoyed'] }

# ============== ADVANCED NOISE REDUCTION ==============

class NoiseReducer:
    def __init__(self):
        if np is None:
            raise ImportError("NumPy is required for NoiseReducer.")
        self.noise_profile = None
        self.adapting = True

    def reduce_noise(self, audio_data: np.ndarray) -> np.ndarray:
        """Apply noise reduction to audio data"""
        if not np or audio_data is None or not audio_data.any():
            return audio_data

        if wiener:
            try:
                # Scipy Wiener filter expects 1-D array
                return wiener(audio_data.astype(np.int16))
            except Exception:
                pass

        return self._high_pass_filter(audio_data)

    def _high_pass_filter(self, audio_data: np.ndarray, cutoff: float = 80) -> np.ndarray:
        """Simple high-pass filter to remove low-frequency noise"""
        if not butter or not filtfilt:
            return audio_data

        try:
            nyquist = 8000 # Assume 16kHz sample rate
            normalized_cutoff = cutoff / nyquist
            b, a = butter(4, normalized_cutoff, btype='high')
            return filtfilt(b, a, audio_data)
        except (ValueError, TypeError): # Handles invalid data
            return audio_data

    def estimate_noise(self, audio_data: np.ndarray) -> np.ndarray:
        """Estimate noise profile from quiet segments"""
        noise_length = max(1, len(audio_data) // 10)
        return audio_data[:noise_length]

# ============== CONVERSATION SUMMARIZER ==============

class ConversationSummarizer:
    def __init__(self):
        self.conversation_buffer = deque(maxlen=1000)
        self.keyword_extractor = KeywordExtractor()
        self.summary_cache = {}

    def add_segment(self, segment: TranscriptSegment):
        self.conversation_buffer.append(segment)

    def generate_summary(self, time_window: int = 300) -> Dict[str, Any]:
        """Generate conversation summary for specified time window"""
        current_time = time.time()
        relevant_segments = [s for s in self.conversation_buffer if current_time - s.timestamp <= time_window]

        if not relevant_segments:
            return {'summary': '', 'keywords': [], 'sentiment': 0, 'speakers': []}

        full_text = ' '.join(s.corrected_text or s.text for s in relevant_segments)

        keywords = self.keyword_extractor.extract_keywords(full_text)
        sentiments = [s.sentiment for s in relevant_segments if s.sentiment]
        avg_sentiment = np.mean(sentiments) if np and sentiments else 0.0
        speakers = list(set(s.speaker_id for s in relevant_segments if s.speaker_id))

        summary = self._generate_extractive_summary(relevant_segments)

        return { 'summary': summary, 'keywords': keywords, 'sentiment': float(avg_sentiment), 'speakers': speakers,
                 'duration': time_window, 'segment_count': len(relevant_segments) }

    def _generate_extractive_summary(self, segments: List[TranscriptSegment]) -> str:
        """Generate extractive summary from segments"""
        if not segments: return ""

        sentences = [{'text': s.corrected_text or s.text, 'confidence': s.confidence, 'timestamp': s.timestamp}
                     for s in segments if (s.corrected_text or s.text).strip()]

        sentences.sort(key=lambda x: x['confidence'], reverse=True)
        top_sentences = sentences[:min(3, len(sentences))]

        return ' '.join(s['text'] for s in top_sentences)

class KeywordExtractor:
    def __init__(self):
        self.stop_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'is', 'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might', 'must', 'i', 'you', 'he', 'she', 'it', 'we', 'they', 'this', 'that', 'these', 'those'}

    def extract_keywords(self, text: str, max_keywords: int = 10) -> List[str]:
        if not text.strip(): return []

        words = re.findall(r'\b\w+\b', text.lower())
        words = [w for w in words if w not in self.stop_words and len(w) > 2]

        word_freq = defaultdict(int)
        for word in words: word_freq[word] += 1

        scored_words = []
        total_words = len(words) if words else 1

        for word, freq in word_freq.items():
            tf = freq / total_words
            length_bonus = min(len(word) / 10, 0.5)
            score = tf + length_bonus
            scored_words.append((word, score))

        scored_words.sort(key=lambda x: x[1], reverse=True)
        return [word for word, _ in scored_words[:max_keywords]]

# ============== VOICE-TO-CODE GENERATOR ==============

class VoiceToCodeGenerator:
    def __init__(self):
        self.code_templates = self._load_code_templates()
        self.programming_keywords = self._load_programming_keywords()
        self.code_buffer = []

    def generate_code(self, text: str, language: str = 'python') -> str:
        text = text.lower().strip()

        for pattern, template in self.code_templates.get(language, {}).items():
            if self._matches_pattern(text, pattern):
                return self._fill_template(template, text)

        return f"# {text}"

    def _matches_pattern(self, text: str, pattern: str) -> bool:
        pattern_words = pattern.split()
        text_words = text.split()
        if not pattern_words: return False

        matches = sum(1 for word in pattern_words if any(word in text_word for text_word in text_words))
        return matches / len(pattern_words) > 0.6

    def _fill_template(self, template: str, text: str) -> str:
        words = text.split()

        var_name = "variable"
        for i, word in enumerate(words):
            if word in ["variable", "called", "named"] and i + 1 < len(words):
                var_name = words[i + 1]
                break

        value = "0"
        for word in words:
            if word.isdigit(): value = word; break
            if word.startswith('"') or word.startswith("'"): value = word; break

        return template.format(var_name=var_name, value=value)

    def _load_code_templates(self) -> Dict[str, Dict[str, str]]:
        return {
            'python': { 'create variable': '{var_name} = {value}', 'define function': 'def {var_name}():\n    pass', 'import module': 'import {var_name}', 'print statement': 'print({value})', 'for loop': 'for i in range({value}):\n    pass', 'if statement': 'if {var_name}:\n    pass', 'class definition': 'class {var_name}:\n    pass' },
            'javascript': { 'create variable': 'let {var_name} = {value};', 'define function': 'function {var_name}() {{\n    \n}}', 'console log': 'console.log({value});', 'for loop': 'for (let i = 0; i < {value}; i++) {{\n    \n}}', 'if statement': 'if ({var_name}) {{\n    \n}}' }
        }

    def _load_programming_keywords(self) -> Dict[str, List[str]]:
        return {
            'python': ['def', 'class', 'if', 'else', 'for', 'while', 'import', 'return', 'try', 'except', 'with', 'as'],
            'javascript': ['function', 'var', 'let', 'const', 'if', 'else', 'for', 'while', 'return', 'try', 'catch']
        }

# ============== SYSTEM AUTOMATION ==============

class SystemAutomation:
    def __init__(self):
        if Controller is None or Key is None:
            raise ImportError("pynput is required for SystemAutomation.")
        self.enabled = True
        self.keyboard = Controller()
        self.safe_commands = {
            'open calculator': self._open_calculator,
            'open notepad': self._open_notepad,
            'copy text': self._copy_to_clipboard,
            'paste text': self._paste_from_clipboard,
            'switch window': self._switch_window,
            'minimize window': self._minimize_window,
            'maximize window': self._maximize_window
        }

    def execute_command(self, command: str, text: str = "") -> bool:
        if not self.enabled: return False
        command_lower = command.lower().strip()

        for trigger, action in self.safe_commands.items():
            if trigger in command_lower:
                try: action(text); return True
                except Exception: return False
        return False

    def _open_calculator(self, text: str = ""):
        if subprocess:
            try:
                if sys.platform == "win32": subprocess.Popen("calc.exe")
                elif sys.platform == "darwin": subprocess.Popen(["open", "-a", "Calculator"])
                else: subprocess.Popen("gnome-calculator")
            except Exception: pass

    def _open_notepad(self, text: str = ""):
        if subprocess:
            try:
                if sys.platform == "win32": subprocess.Popen("notepad.exe")
                elif sys.platform == "darwin": subprocess.Popen(["open", "-a", "TextEdit"])
                else: subprocess.Popen("gedit")
            except Exception: pass

    def _copy_to_clipboard(self, text: str):
        modifier = Key.cmd if sys.platform == "darwin" else Key.ctrl
        with self.keyboard.pressed(modifier):
            self.keyboard.press('c')
            self.keyboard.release('c')

    def _paste_from_clipboard(self, text: str = ""):
        modifier = Key.cmd if sys.platform == "darwin" else Key.ctrl
        with self.keyboard.pressed(modifier):
            self.keyboard.press('v')
            self.keyboard.release('v')

    def _switch_window(self, text: str = ""):
        modifier = Key.alt if sys.platform == "win32" else Key.cmd
        with self.keyboard.pressed(modifier):
            self.keyboard.press(Key.tab)
            self.keyboard.release(Key.tab)

    def _minimize_window(self, text: str = ""):
        if sys.platform == "win32":
            with self.keyboard.pressed(Key.cmd):
                self.keyboard.press(Key.down)
                self.keyboard.release(Key.down)
        elif sys.platform == "darwin":
            with self.keyboard.pressed(Key.cmd):
                self.keyboard.press('m')
                self.keyboard.release('m')

    def _maximize_window(self, text: str = ""):
        if sys.platform == "win32":
            with self.keyboard.pressed(Key.cmd):
                self.keyboard.press(Key.up)
                self.keyboard.release(Key.up)
        elif sys.platform == "darwin":
            with self.keyboard.pressed(Key.ctrl):
                with self.keyboard.pressed(Key.cmd):
                    self.keyboard.press('f')
                    self.keyboard.release('f')


# ============== MAIN EXTENSION MANAGER ==============

class VoskExtensionManager:
    """Main manager for all VOSK extensions"""

    def __init__(self):
        self.component_status = {}

        def _init_component(name, class_ref):
            try:
                instance = class_ref()
                self.component_status[name] = 'ok'
                return instance
            except Exception as e:
                self.component_status[name] = f'Error: {e}'
                print(f"WARNING: {class_ref.__name__} not initialized: {e}")
                return None

        self.voice_commands = _init_component('voice_commands', VoiceCommandEngine)
        self.transcript_corrector = _init_component('text_correction', TranscriptCorrector)
        self.language_detector = _init_component('language_detection', LanguageDetector)
        self.voice_biometrics = _init_component('voice_biometrics', VoiceBiometrics)
        self.translator = _init_component('translation', LiveTranslator)
        self.sentiment_analyzer = _init_component('sentiment_analysis', SentimentAnalyzer)
        self.noise_reducer = _init_component('noise_reduction', NoiseReducer)
        self.summarizer = _init_component('conversation_summary', ConversationSummarizer)
        self.code_generator = _init_component('code_generation', VoiceToCodeGenerator)
        self.system_automation = _init_component('system_automation', SystemAutomation)

        self.enabled_features = set()
        self.setup_default_commands()

    def enable_feature(self, feature_name: str): self.enabled_features.add(feature_name)
    def disable_feature(self, feature_name: str): self.enabled_features.discard(feature_name)

    def process_transcript(self, text: str, audio_data: np.ndarray = None,
                         confidence: float = 1.0) -> Dict[str, Any]:
        """Process transcript through all enabled extensions"""
        results = {'original_text': text, 'formatted_text': text, 'command_executed': False}

        if 'voice_commands' in self.enabled_features and self.voice_commands:
            if self.voice_commands.process_text(text):
                results['command_executed'] = True
                return results # Stop processing if a command was executed

        if 'language_detection' in self.enabled_features and self.language_detector:
            results['detected_language'] = self.language_detector.detect_language(text)

        current_text = text
        if 'text_correction' in self.enabled_features and self.transcript_corrector:
            current_text = self.transcript_corrector.correct_text(text)
        results['corrected_text'] = current_text
        results['formatted_text'] = current_text

        if 'voice_biometrics' in self.enabled_features and self.voice_biometrics and audio_data is not None:
            results['speaker_id'] = self.voice_biometrics.identify_speaker(audio_data)

        if 'translation' in self.enabled_features and self.translator:
            results['translated_text'] = self.translator.translate(current_text)

        if 'sentiment_analysis' in self.enabled_features and self.sentiment_analyzer:
            results['sentiment'] = self.sentiment_analyzer.analyze_sentiment(current_text)

        if 'code_generation' in self.enabled_features and self.code_generator:
            if any(keyword in text.lower() for keyword in ['function', 'variable', 'class', 'import', 'define']):
                results['generated_code'] = self.code_generator.generate_code(text)

        if 'conversation_summary' in self.enabled_features and self.summarizer:
            segment = TranscriptSegment( text=text, timestamp=time.time(), confidence=confidence,
                                         speaker_id=results.get('speaker_id', ''), language=results.get('detected_language', 'en'),
                                         sentiment=results.get('sentiment', {}).get('compound', 0.0), corrected_text=current_text )
            self.summarizer.add_segment(segment)

        return results

    def process_audio(self, audio_data: np.ndarray) -> np.ndarray:
        if 'noise_reduction' in self.enabled_features and self.noise_reducer:
            return self.noise_reducer.reduce_noise(audio_data)
        return audio_data

    def get_conversation_summary(self, time_window: int = 300) -> Dict[str, Any]:
        if 'conversation_summary' in self.enabled_features and self.summarizer:
            return self.summarizer.generate_summary(time_window)
        return {}

    def setup_default_commands(self):
        """Setup default voice commands by calling the external registrar."""
        try:
            from voice_commands import register_all_commands
            register_all_commands(self)
        except ImportError:
            print("WARNING: voice_commands.py not found. No custom commands will be loaded.")
        except Exception as e:
            print(f"ERROR: Failed to register voice commands from voice_commands.py: {e}")

    def save_settings(self, filepath: str):
        settings = {
            'enabled_features': list(self.enabled_features),
            'voice_commands_active': self.voice_commands.active if self.voice_commands else False,
            'target_language': self.translator.target_language if self.translator else 'es',
            'user_corrections': dict(self.transcript_corrector.user_corrections) if self.transcript_corrector else {},
            'speaker_profiles': { sid: { 'id': p.id, 'name': p.name, 'confidence': p.confidence, 'voice_features': p.voice_features.tolist() if hasattr(p.voice_features, 'tolist') else [] }
                                  for sid, p in self.voice_biometrics.speaker_profiles.items() if self.voice_biometrics }
        }
        try:
            with open(filepath, 'w', encoding='utf-8') as f: json.dump(settings, f, indent=2)
        except Exception: pass

    def load_settings(self, filepath: str):
        try:
            with open(filepath, 'r', encoding='utf-8') as f: settings = json.load(f)

            self.enabled_features = set(settings.get('enabled_features', []))
            if self.voice_commands: self.voice_commands.active = settings.get('voice_commands_active', False)
            if self.translator: self.translator.target_language = settings.get('target_language', 'es')
            if self.transcript_corrector: self.transcript_corrector.user_corrections.update(settings.get('user_corrections', {}))

            if self.voice_biometrics and np:
                for sid, data in settings.get('speaker_profiles', {}).items():
                    if data.get('voice_features'):
                        self.voice_biometrics.speaker_profiles[sid] = SpeakerProfile(
                            id=data['id'], name=data['name'], confidence=data['confidence'],
                            voice_features=np.array(data['voice_features']))
        except Exception: pass

# ============== SMART PUNCTUATION ENGINE ==============

class SmartPunctuator:
    """Advanced punctuation and formatting engine"""

    def __init__(self):
        self.punctuation_rules = self._load_punctuation_rules()
        self.capitalization_rules = self._load_capitalization_rules()
        self.context_memory = deque(maxlen=5)

    def format_text(self, text: str, context: List[str] = None) -> str:
        """Apply smart punctuation and formatting"""
        if not text.strip(): return text

        formatted = text.strip().lower()
        formatted = self._apply_punctuation(formatted, context or [])
        formatted = self._apply_capitalization(formatted)
        formatted = self._format_numbers(formatted)
        formatted = self._format_special_cases(formatted)

        self.context_memory.append(formatted)
        return formatted

    def _apply_punctuation(self, text: str, context: List[str]) -> str:
        if not text: return ""
        words = text.split()

        # Simple end-of-sentence detection
        if len(words) > 3 and not text.endswith(('.', '!', '?')):
            if any(qw in words[:3] for qw in self.punctuation_rules['question_starters']):
                text += '?'
            else:
                text += '.'
        return text

    def _apply_capitalization(self, text: str) -> str:
        """Apply smart capitalization rules"""
        # Capitalize the first letter of the entire string
        if not text: return ""
        text = text[0].upper() + text[1:]

        # Capitalize "I"
        text = re.sub(r'\bi\b', 'I', text)

        # Capitalize proper nouns and special words
        for i, word in enumerate(text.split()):
            if word.lower() in self.capitalization_rules['always_capitalize']:
                text = text.replace(word, word.capitalize())

        return text

    def _format_numbers(self, text: str) -> str:
        number_patterns = { r'\bone\b': '1', r'\btwo\b': '2', r'\bthree\b': '3', r'\bfour\b': '4', r'\bfive\b': '5', r'\bsix\b': '6', r'\bseven\b': '7', r'\beight\b': '8', r'\bnine\b': '9', r'\bten\b': '10' }
        for pattern, replacement in number_patterns.items():
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
        return text

    def _format_special_cases(self, text: str) -> str:
        text = re.sub(r'\s+@\s+', '@', re.sub(r'\bat\b', ' @ ', text))
        text = re.sub(r'\s+\.\s+', '.', re.sub(r'\bdot\b', ' . ', text))
        abbreviations = { r'\betc\b': 'etc.', r'\bi e\b': 'i.e.', r'\be g\b': 'e.g.', r'\bvs\b': 'vs.', r'\bmr\b': 'Mr.', r'\bmrs\b': 'Mrs.', r'\bdr\b': 'Dr.', r'\bprof\b': 'Prof.' }
        for pattern, replacement in abbreviations.items():
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
        return text

    def _load_punctuation_rules(self) -> Dict[str, List[str]]:
        return { 'question_starters': ['what', 'where', 'when', 'why', 'how', 'who', 'which'], 'comma_triggers': ['however', 'therefore', 'moreover', 'furthermore', 'meanwhile'], 'exclamation_words': ['wow', 'amazing', 'incredible', 'fantastic', 'awesome'] }

    def _load_capitalization_rules(self) -> Dict[str, List[str]]:
        return { 'always_capitalize': ['i', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday', 'january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'],
                 'proper_nouns': ['usa', 'uk', 'eu', 'nato', 'nasa', 'fbi', 'cia'] }

# ============== REAL-TIME PERFORMANCE MONITOR ==============

class PerformanceMonitor:
    def __init__(self):
        self.metrics = defaultdict(deque)
        self.max_samples = 100
        self.thresholds = {'processing_time': 0.1, 'memory_usage': 100, 'cpu_usage': 50}
        self.optimization_enabled = True

    def measure_performance(self, func: Callable, *args, **kwargs) -> Tuple[Any, Dict[str, float]]:
        start_time = time.perf_counter()
        try:
            result = func(*args, **kwargs)
            processing_time = time.perf_counter() - start_time
            if len(self.metrics['processing_time']) >= self.max_samples: self.metrics['processing_time'].popleft()
            self.metrics['processing_time'].append(processing_time)
            return result, {'processing_time': processing_time, 'success': True}
        except Exception as e:
            processing_time = time.perf_counter() - start_time
            return None, {'processing_time': processing_time, 'success': False, 'error': str(e)}

    def get_performance_report(self) -> Dict[str, Any]:
        if not self.metrics['processing_time']:
            return {'status': 'No data available'}

        times = list(self.metrics['processing_time'])
        avg_time = sum(times) / len(times)

        return { 'avg_processing_time': avg_time, 'max_processing_time': max(times), 'min_processing_time': min(times),
                 'total_calls': len(times), 'performance_grade': self._calculate_grade(avg_time),
                 'recommendations': self._generate_recommendations(avg_time, max(times)) }

    def _calculate_grade(self, avg_time: float) -> str:
        if avg_time < 0.05: return 'A+'
        elif avg_time < 0.1: return 'A'
        elif avg_time < 0.2: return 'B'
        elif avg_time < 0.5: return 'C'
        elif avg_time < 1.0: return 'D'
        else: return 'F'

    def _generate_recommendations(self, avg_time: float, max_time: float) -> List[str]:
        recommendations = []
        if avg_time > self.thresholds['processing_time']:
            recommendations.append("Consider disabling CPU-intensive features (e.g., AI Correction) to improve response time.")
        if max_time > 1.0:
            recommendations.append("High latency spikes detected. Check for blocking operations or resource contention.")
        return recommendations

# ============== INTEGRATION HELPER ==============

class VoskExtensionIntegrator:
    """Helper class for easy integration with main VOSK application"""

    def __init__(self, main_app_instance=None):
        self.main_app = main_app_instance
        self.extension_manager = VoskExtensionManager()
        self.punctuator = SmartPunctuator()
        self.performance_monitor = PerformanceMonitor()

    def _pre_recognition_hook(self, audio_data: np.ndarray) -> np.ndarray:
        processed_audio, _ = self.performance_monitor.measure_performance(
            self.extension_manager.process_audio, audio_data
        )
        return processed_audio if processed_audio is not None else audio_data

    def _post_recognition_hook(self, text: str, audio_data: np.ndarray = None) -> Dict[str, Any]:
        results, _ = self.performance_monitor.measure_performance(
            self.extension_manager.process_transcript, text, audio_data
        )
        if not results: results = {'original_text': text, 'corrected_text': text}

        # Apply smart formatting on the corrected text if it wasn't a command
        if not results.get('command_executed') and 'corrected_text' in results:
            formatted_text, _ = self.performance_monitor.measure_performance(
                self.punctuator.format_text, results['corrected_text']
            )
            results['formatted_text'] = formatted_text or results['corrected_text']

        return results

    def _audio_preprocessing_hook(self, audio_data: np.ndarray) -> np.ndarray:
        if 'noise_reduction' in self.extension_manager.enabled_features and self.extension_manager.noise_reducer:
            return self.extension_manager.noise_reducer.reduce_noise(audio_data)
        return audio_data

    def _text_postprocessing_hook(self, text: str) -> str:
        return self.punctuator.format_text(text)

    def get_feature_controls(self) -> Dict[str, Dict[str, Any]]:
        """Get UI controls for extension features"""
        em = self.extension_manager
        controls = {
            'voice_commands': {'type': 'checkbox', 'label': 'Voice Commands', 'description': 'Execute system commands via voice. Definitions are in voice_commands.py.'},
            'text_correction': {'type': 'checkbox', 'label': 'AI Text Correction', 'description': 'Automatically correct grammar and spelling using a T5 model.'},
            'language_detection': {'type': 'checkbox', 'label': 'Language Detection', 'description': 'Auto-detect spoken language from a list of common languages.'},
            'translation': {'type': 'checkbox', 'label': 'Live Translation', 'description': 'Translate speech in real-time using Google Translate services.'},
            'sentiment_analysis': {'type': 'checkbox', 'label': 'Sentiment Analysis', 'description': 'Analyze emotional tone of speech using an AI model.'},
            'voice_biometrics': {'type': 'checkbox', 'label': 'Speaker ID', 'description': 'Identify speakers by voice (requires speaker registration).'},
            'noise_reduction': {'type': 'checkbox', 'label': 'Noise Reduction', 'description': 'Apply a Wiener or high-pass filter to reduce audio noise.'},
            'conversation_summary': {'type': 'checkbox', 'label': 'Conversation Summary', 'description': 'Generate summaries and extract keywords from the conversation.'},
            'code_generation': {'type': 'checkbox', 'label': 'Voice-to-Code', 'description': 'Generate simple code snippets from voice commands.'},
            'target_language': {'type': 'select', 'label': 'Translation Target', 'options': ['es', 'fr', 'de', 'it', 'pt', 'ru', 'zh', 'ja'], 'description': 'Target language for the Live Translation feature.'}
        }
        for key, data in controls.items():
            data['enabled'] = key in em.enabled_features
            data['status'] = em.component_status.get(key, 'not found')
            if em.translator and key == 'target_language': data['value'] = em.translator.target_language
        return controls

    def apply_feature_settings(self, settings: Dict[str, Any]):
        """Apply feature settings from UI"""
        em = self.extension_manager
        for feature_name, value in settings.items():
            if isinstance(value, bool):
                if value: em.enable_feature(feature_name)
                else: em.disable_feature(feature_name)

        # --- FIX: Explicitly activate/deactivate the voice command engine ---
        if 'voice_commands' in settings and em.voice_commands:
            is_enabled = settings.get('voice_commands', False)
            em.voice_commands.active = is_enabled
            print(f"DEBUG: VoiceCommandEngine active state set to: {is_enabled}")

        if 'target_language' in settings and em.translator:
            em.translator.target_language = settings['target_language']

    def get_registered_commands(self) -> List[str]:
        """Get a list of all registered voice command triggers."""
        if self.extension_manager and self.extension_manager.voice_commands:
            return list(self.extension_manager.voice_commands.commands.keys())
        return []

    def get_status_info(self) -> Dict[str, Any]:
        """Get current status information for UI display"""
        em = self.extension_manager
        return {
            'enabled_features': len(em.enabled_features),
            'voice_commands_active': em.voice_commands.active if em.voice_commands else False,
            'registered_speakers': len(em.voice_biometrics.speaker_profiles) if em.voice_biometrics else 0,
            'performance_grade': self.performance_monitor._calculate_grade(self.performance_monitor.get_performance_report().get('avg_processing_time', 1.0)),
            'conversation_segments': len(em.summarizer.conversation_buffer) if em.summarizer else 0,
            'target_language': em.translator.target_language if em.translator else 'N/A',
            'correction_patterns': len(em.transcript_corrector.user_corrections) if em.transcript_corrector else 0
        }

# ============== EXPORT INTERFACE ==============
__all__ = [ 'VoskExtensionManager', 'VoskExtensionIntegrator', 'VoiceCommandEngine', 'TranscriptCorrector', 'LanguageDetector', 'VoiceBiometrics', 'LiveTranslator', 'SentimentAnalyzer', 'NoiseReducer', 'ConversationSummarizer', 'VoiceToCodeGenerator', 'SystemAutomation', 'SmartPunctuator', 'PerformanceMonitor' ]

def quick_setup(enable_all_features: bool = False) -> VoskExtensionIntegrator:
    """Quick setup function for immediate integration"""
    integrator = VoskExtensionIntegrator()
    if enable_all_features:
        features = [ 'voice_commands', 'text_correction', 'language_detection', 'translation', 'sentiment_analysis', 'voice_biometrics', 'noise_reduction', 'conversation_summary', 'code_generation' ]
        for feature in features:
            integrator.extension_manager.enable_feature(feature)
    return integrator
```
---
### 3. No Changes Required for Other Files

*   `voice_commands.py` is correct as-is.
*   `vosk-extensions.md` already explains the modular command structure.

With these changes, your application will now correctly execute voice commands when the feature is enabled, and the UI will provide a helpful list of all available commands.