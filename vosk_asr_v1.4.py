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
