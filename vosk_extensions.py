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