# VOSK ASR Manager Pro

VOSK ASR Manager Pro is an advanced Graphical User Interface (GUI) for the VOSK Speech Recognition Toolkit. It provides a rich, user-friendly experience for both live and file-based transcription and serves as a platform for a powerful set of AI-driven extension features.

This application is designed to be both a practical tool for daily use and a demonstration of how to build a modular, robust, and feature-rich voice application in Python.

## Key Features

### Core Functionality
- **Live Transcription**: Transcribe audio in real-time from any connected microphone.
- **File Transcription**: Process `.wav` audio files for offline transcription.
- **Model Management**: A built-in downloader and manager for VOSK's language and speaker identification models.
- **Speaker Diarization**: Identifies different speakers in the audio stream (requires a speaker ID model).
- **Detailed Output**: Provides detailed, word-by-word transcription results with timestamps and confidence scores.
- **Multiple Export Formats**: Save your transcripts as Plain Text (`.txt`), JSON (`.json`), or SubRip Subtitle (`.srt`).
- **"Outsource" to Cursor**: A unique feature that allows the application to type the transcribed text into any active window on your system.
- **Debug Logging**: An in-app, color-coded log viewer for debugging and monitoring.

### Advanced Extension System (`vosk-extensions.py`)
The application includes a powerful, modular extension system that provides a wide array of advanced capabilities:

- **AI-Powered Text Correction**: Uses a T5 transformer model to automatically correct grammar and spelling in the transcript.
- **Voice-Controlled System Automation**: Execute safe, predefined system commands like "open calculator" or "copy text".
- **Real-Time Translation**: Translate the transcript into other languages in real-time using Google Translate services.
- **Sentiment Analysis**: Analyzes the emotional tone of the speech.
- **Smart Punctuation**: Automatically adds periods, question marks, and capitalization to the transcript for improved readability.
- **Voice Biometrics**: Can identify registered speakers by the sound of their voice.
- **Noise Reduction**: Applies audio filters to reduce background noise and improve recognition accuracy.
- **Conversation Summarization**: Generates a summary of the recent conversation and extracts keywords.
- **Voice-to-Code**: A tool for developers to generate simple code snippets from voice commands.
- **Performance Monitor**: An in-app tab to monitor the performance of the extension features.

## Requirements

### Core Requirements
- Python 3.x
- The main dependencies are listed in `requirements.txt`. You can install them with `pip install -r requirements.txt`.
- Key dependencies include:
    - `PyQt5`: For the graphical user interface.
    - `vosk`: The core speech recognition engine.
    - `pyaudio`: For accessing the microphone audio stream.

### Optional Dependencies for Extensions
The advanced extension features rely on several optional libraries. The application is designed to **run without them**, but the corresponding features will be disabled. To enable all features, install the following:

- `torch` and `transformers`: For AI-based Text Correction and Sentiment Analysis.
- `pynput`: For the "Outsource" feature and System Automation.
- `googletrans`: For the Live Translation feature.
- `numpy` and `scipy`: For Noise Reduction and Voice Biometrics.
- `nltk` and `textblob`: For Conversation Summarization.

## How to Run

1.  **Clone the repository:**
    ```bash
    git clone <repository-url>
    cd <repository-directory>
    ```
2.  **Install the dependencies:**
    ```bash
    pip install -r requirements.txt
    ```
    *Note: For full functionality, ensure you have also installed the optional dependencies listed above.*

3.  **Run the application:**
    ```bash
    python vosk_asr_v1.4.py
    ```
4.  **First Run**: On the first run, you will need to use the "Models" tab to download a language model (e.g., "Vosk Model en-us (small)").

## How to Customize Voice Commands

Voice commands are now fully data-driven and can be customized by editing a single JSON file, with no Python coding required for most cases.

1.  Open the `conf/voice_cmds.json` file in a text editor.
2.  Add a new JSON object to the `commands` list to define your new command.
3.  Specify a `"trigger"` phrase and an `"action"` object.
4.  For a full guide on the available action types and their parameters, please see the **[Voice Command Definition Guide](docs/voice-commands.md)**.

*Example of adding a new command:*
```json
{
  "trigger": "insert my signature",
  "description": "Types out a predefined signature.",
  "action": {
    "type": "TYPE_TEXT",
    "params": { "text": "Regards, Jules" }
  }
}
```

## Architecture Overview

The project is broken down into several key files to ensure a clean separation of concerns (UI vs. Backend):

-   **`vosk_asr_v1.4.py`**: The main application entry point. This file contains the UI (View) layer, built with PyQt5. It is responsible for creating all windows and widgets and displaying data.
-   **`asr_mngr.py`**: The backend (Controller/Model) layer. This file contains the `ASRManager` engine, which handles all core logic like managing transcription threads, loading models, and processing audio. It communicates with the UI via signals.
-   **`vosk_extensions.py`**: A modular plugin system that provides all the advanced AI and automation features. It is designed to be robust and fail-safe.
-   **`themes.py`**: The theme management module, which loads themes from `conf/themes.json` and generates the application's stylesheet.
-   **`voice_commands.py`**: The Python backend for voice commands. It contains the *handlers* for the actions defined in the JSON file.
-   **`conf/`**: A directory containing user-editable JSON configurations for themes, hotkeys, and voice commands.
