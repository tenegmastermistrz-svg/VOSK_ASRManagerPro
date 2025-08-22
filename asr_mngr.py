# -*- coding: utf-8 -*-
"""
ASR Manager Backend

This module contains the non-UI backend logic for the VOSK ASR Manager Pro,
including the core recognition engine, audio processing threads, and model
management services.
"""

import sys
import os
import json
import threading
import wave
import zipfile
from pathlib import Path
from typing import Optional, Dict, Any, Enum

# --- Library Imports with User-Friendly Error Messages ---
try:
    from PyQt5.QtCore import QThread, pyqtSignal, QObject
    from PyQt5.QtWidgets import QApplication # For processEvents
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

# --- Recognition Threads ---
class BaseRecognitionThread(QThread):
    def stop(self): raise NotImplementedError


class AudioRecognitionThread(BaseRecognitionThread):
    result = pyqtSignal(dict)
    partial_result = pyqtSignal(str)
    volume_level = pyqtSignal(int)
    error = pyqtSignal(str)

    def __init__(self, recognizer: KaldiRecognizer, sample_rate: int, device_index: Optional[int], integrator: Optional['VoskExtensionIntegrator']):
        super().__init__()
        self.recognizer, self.sample_rate, self.device_index = recognizer, sample_rate, device_index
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

                processed_data = data
                if self.integrator:
                    audio_data_np = np.frombuffer(data, dtype=np.int16)
                    processed_audio_np = self.integrator._audio_preprocessing_hook(audio_data_np)
                    processed_data = processed_audio_np.tobytes()

                audio_data = np.frombuffer(data, dtype=np.int16)
                rms = np.sqrt(np.mean(audio_data.astype(float)**2))
                self.volume_level.emit(int(min(rms / 200, 100.0)))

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
            stream.close()
            p.terminate()
        except Exception as e:
            logger.log(f"Audio thread error: {e}", "ERROR")
            self.error.emit(f"Audio Error: {e}")

    def stop(self):
        logger.log("Stopping audio recognition thread.", "INFO")
        self._running = False


class FileRecognitionThread(BaseRecognitionThread):
    result = pyqtSignal(dict)
    progress = pyqtSignal(int)
    finished = pyqtSignal()
    error = pyqtSignal(str)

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
                    self.error.emit(err)
                    return
                if wf.getframerate() != self.sample_rate:
                    warn = f"Warning: File sample rate ({wf.getframerate()}) differs from model rate ({self.sample_rate})."
                    logger.log(warn, "WARN")
                    self.error.emit(warn)

                total_frames = wf.getnframes()
                logger.log(f"Starting file transcription. Total frames: {total_frames}", "INFO")
                while (data := wf.readframes(4000)):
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

    def stop(self):
        pass


# --- Central Service & GUI Widgets ---
class RecognizerService(QObject):
    recognizer_ready = pyqtSignal(bool)
    status_update = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.model: Optional[Model] = None
        self.spk_model: Optional[SpkModel] = None
        self.model_path: Optional[str] = None
        self.spk_model_path: Optional[str] = None

    def load_model(self, model_path: str, spk_model_path: Optional[str]):
        if not model_path or not os.path.exists(model_path):
            self.status_update.emit("Model path is invalid.")
            self.recognizer_ready.emit(False)
            return
        try:
            msg = f"Loading model: {Path(model_path).name}..."
            self.status_update.emit(msg)
            logger.log(msg, "INFO")
            QApplication.processEvents()
            if self.model_path != model_path:
                self.model, self.model_path = Model(model_path), model_path
            if self.spk_model_path != spk_model_path and spk_model_path:
                spk_msg = f"Loading speaker model: {Path(spk_model_path).name}"
                self.status_update.emit(spk_msg)
                logger.log(spk_msg, "INFO")
                self.spk_model, self.spk_model_path = SpkModel(spk_model_path), spk_model_path
            elif not spk_model_path:
                self.spk_model = None
            msg = "Model loaded successfully."
            self.status_update.emit(msg)
            logger.log(msg, "SUCCESS")
            self.recognizer_ready.emit(True)
        except Exception as e:
            err = f"Error loading model: {e}"
            self.status_update.emit(err)
            logger.log(err, "ERROR")
            self.recognizer_ready.emit(False)

    def create_recognizer(self, sample_rate: int, grammar: Optional[str] = None) -> Optional[KaldiRecognizer]:
        if not self.model:
            return None
        try:
            recognizer = KaldiRecognizer(self.model, sample_rate)
            if self.spk_model:
                recognizer.SetSpkModel(self.spk_model)
            recognizer.SetWords(True)
            if grammar:
                try:
                    json.loads(grammar)
                    recognizer.SetGrammar(grammar)
                    logger.log("Custom grammar applied.", "INFO")
                except json.JSONDecodeError:
                    warn = "Warning: Invalid JSON in grammar."
                    self.status_update.emit(warn)
                    logger.log(warn, "WARN")
            logger.log("Recognizer created successfully.", "DEBUG")
            return recognizer
        except Exception as e:
            err = f"Failed to create recognizer: {e}"
            self.status_update.emit(err)
            logger.log(err, "ERROR")
            return None

class ASRManager(QObject):
    """
    The main backend engine for the ASR application. It manages models,
    threads, and communication with the UI layer.
    """
    # Signals for the UI to connect to
    status_update = pyqtSignal(str)
    recognizer_ready = pyqtSignal(bool)
    new_partial_result = pyqtSignal(str)
    new_final_result = pyqtSignal(dict)
    volume_level = pyqtSignal(int)
    file_progress = pyqtSignal(int)
    recognition_error = pyqtSignal(str)
    recognition_finished = pyqtSignal()

    def __init__(self, integrator: 'VoskExtensionIntegrator', state_manager: 'ApplicationStateManager', parent=None):
        super().__init__(parent)
        self.integrator = integrator
        self.state_manager = state_manager
        self.recognizer_service = RecognizerService()
        self.recognition_thread: Optional[BaseRecognitionThread] = None

        # Connect internal signals
        self.recognizer_service.status_update.connect(self.status_update)
        self.recognizer_service.recognizer_ready.connect(self.recognizer_ready)

    def load_model(self, model_path: str, spk_model_path: Optional[str]):
        """Pass-through method to load a model."""
        self.state_manager.set_state(AppState.LOADING_MODEL)
        self.recognizer_service.load_model(model_path, spk_model_path)
        # The service will emit recognizer_ready, which should set state back to IDLE
        if not (model_path and os.path.exists(model_path)):
            self.state_manager.set_state(AppState.IDLE)


    def start_live_recognition(self, settings: Dict[str, Any]):
        """Starts a new live recognition thread."""
        if self.recognition_thread and self.recognition_thread.isRunning():
            self.stop_live_recognition()

        recognizer = self.recognizer_service.create_recognizer(settings['sample_rate'], settings.get('grammar'))
        if not recognizer:
            self.recognition_error.emit("Could not create recognizer.")
            self.state_manager.set_state(AppState.ERROR)
            return

        self.recognition_thread = AudioRecognitionThread(
            recognizer, settings['sample_rate'], settings.get('device_index'), self.integrator
        )

        self.recognition_thread.result.connect(self.new_final_result)
        self.recognition_thread.partial_result.connect(self.new_partial_result)
        self.recognition_thread.volume_level.connect(self.volume_level)
        self.recognition_thread.error.connect(self.handle_thread_error)
        self.recognition_thread.finished.connect(self.handle_thread_finished)

        self.recognition_thread.start()
        self.state_manager.set_state(AppState.LISTENING)

    def stop_live_recognition(self):
        """Stops the current recognition thread."""
        if self.recognition_thread and self.recognition_thread.isRunning():
            self.recognition_thread.stop()
            # Finished signal will trigger state change

    def transcribe_file(self, file_path: str, settings: Dict[str, Any]):
        """Starts a new file transcription thread."""
        if self.recognition_thread and self.recognition_thread.isRunning():
            return

        recognizer = self.recognizer_service.create_recognizer(settings['sample_rate'])
        if not recognizer:
            self.recognition_error.emit("Could not create recognizer.")
            self.state_manager.set_state(AppState.ERROR)
            return

        self.recognition_thread = FileRecognitionThread(
            recognizer, file_path, settings['sample_rate']
        )

        self.recognition_thread.result.connect(self.new_final_result)
        self.recognition_thread.progress.connect(self.file_progress)
        self.recognition_thread.error.connect(self.handle_thread_error)
        self.recognition_thread.finished.connect(self.handle_thread_finished)

        self.recognition_thread.start()
        self.state_manager.set_state(AppState.PROCESSING_FILE)

    def handle_thread_finished(self):
        """Slot to handle thread completion and reset state."""
        self.state_manager.set_state(AppState.IDLE)
        self.recognition_finished.emit()

    def handle_thread_error(self, error_msg: str):
        """Slot to handle thread errors and set error state."""
        self.state_manager.set_state(AppState.ERROR)
        self.recognition_error.emit(error_msg)


class AppState(Enum):
    IDLE = 0
    LOADING_MODEL = 1
    LISTENING = 2
    PROCESSING_FILE = 3
    ERROR = 4

class ApplicationStateManager(QObject):
    """Manages the global state of the application."""
    stateChanged = pyqtSignal(AppState)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = AppState.IDLE

    @property
    def state(self):
        return self._state

    def set_state(self, new_state: AppState):
        if self._state != new_state:
            self._state = new_state
            logger.log(f"Application state changed to: {new_state.name}", "INFO")
            self.stateChanged.emit(new_state)
