from dotenv import load_dotenv
load_dotenv()

import os
import sys
import re
from typing import AsyncIterator

from livekit.plugins.groq import LLM as GroqLLM
from livekit.plugins.silero import VAD as SileroVAD
from livekit.plugins import sarvam, deepgram
from livekit.agents import stt
from livekit import rtc

# --- Hinglish to Devanagari Transliteration System ---

_HINGLISH_TO_DEVANAGARI = {
    r'\bappointment\b': 'अपॉइंटमेंट',
    r'\bappointments\b': 'अपॉइंटमेंट्स',
    r'\bbook\b': 'बुक',
    r'\bbooking\b': 'बुकिंग',
    r'\bdoctor\b': 'डॉक्टर',
    r'\bdoctors\b': 'डॉक्टर्स',
    r'\bdr\.?\b': 'डॉक्टर',
    r'\bpatient\b': 'पेशेंट',
    r'\bpatients\b': 'पेशेंट्स',
    r'\bslot\b': 'स्लॉट',
    r'\bslots\b': 'स्लॉट्स',
    r'\btime\b': 'टाइम',
    r'\bdate\b': 'डेट',
    r'\bfee\b': 'फीस',
    r'\bfees\b': 'फीस',
    r'\bphone\b': 'फोन',
    r'\bmobile\b': 'मोबाइल',
    r'\bnumber\b': 'नंबर',
    r'\bcontact\b': 'कांटेक्ट',
    r'\bconfirm\b': 'कंफर्म',
    r'\bconfirmation\b': 'कंफर्मेशन',
    r'\bcancel\b': 'कैंसिल',
    r'\bschedule\b': 'शेड्यूल',
    r'\breschedule\b': 'रीशेड्यूल',
    r'\bgeneral\b': 'जनरल',
    r'\bmedicine\b': 'मेडिसिन',
    r'\bphysician\b': 'फिजिशियन',
    r'\bcheck\b': 'चेक',
    r'\bspecialist\b': 'स्पेशलिस्ट',
    r'\bconsultation\b': 'कंसल्टेशन',
    r'\bavailable\b': 'अवेलेबल',
    r'\bavailability\b': 'अवेलेबिलिटी',
    r'\bhospital\b': 'हॉस्पिटल',
    r'\bclinic\b': 'क्लिनिक',
    r'\bopd\b': 'ओपीडी',
    r'\bid\b': 'आईडी',
    r'\bsymptoms\b': 'सिम्पटम्स',
    r'\bconcern\b': 'कंसर्न',
    r'\bok\b': 'ओके',
    r'\bokay\b': 'ओके',
    r'\bhello\b': 'हेलो',
    r'\bhi\b': 'हाय',
    r'\byes\b': 'हाँ',
    r'\bno\b': 'नहीं',
    r'\bplease\b': 'प्लीज',
    r'\bthank\s+you\b': 'थैंक यू',
    r'\bthanks\b': 'थैंक्स',
    r'\bsorry\b': 'सॉरी',
    r'\bhelp\b': 'हेल्प',
}

_HINGLISH_PATTERNS = [
    (re.compile(pattern, re.IGNORECASE), replacement)
    for pattern, replacement in _HINGLISH_TO_DEVANAGARI.items()
]

# Add Deepgram smart_format fix for phone numbers (e.g. 87650:404094 -> 87650404094)
_HINGLISH_PATTERNS.append((re.compile(r'(\d+):(\d+)'), r'\1\2'))

def transliterate_hinglish_to_devanagari(text: str) -> str:
    if not text:
        return text
    for pattern, replacement in _HINGLISH_PATTERNS:
        text = pattern.sub(replacement, text)
    return text

class TransliteratingSpeechStream(stt.SpeechStream):
    def __init__(self, real_stream: stt.SpeechStream):
        self._real_stream = real_stream

    async def _run(self) -> None:
        pass

    @property
    def start_time_offset(self) -> float:
        return self._real_stream.start_time_offset

    @start_time_offset.setter
    def start_time_offset(self, value: float) -> None:
        self._real_stream.start_time_offset = value

    def push_frame(self, frame: rtc.AudioFrame) -> None:
        self._real_stream.push_frame(frame)

    def flush(self) -> None:
        self._real_stream.flush()

    def end_input(self) -> None:
        self._real_stream.end_input()

    async def aclose(self) -> None:
        await self._real_stream.aclose()

    def __aiter__(self) -> AsyncIterator[stt.SpeechEvent]:
        return self

    async def __anext__(self) -> stt.SpeechEvent:
        event = await self._real_stream.__anext__()
        if event and event.alternatives:
            for alt in event.alternatives:
                if alt.text:
                    alt.text = transliterate_hinglish_to_devanagari(alt.text)
        return event

    def __getattr__(self, name):
        return getattr(self._real_stream, name)

class TransliteratingSTT(stt.STT):
    def __init__(self, target_stt: stt.STT):
        super().__init__(capabilities=target_stt.capabilities)
        self._stt = target_stt

    @property
    def model(self) -> str:
        return self._stt.model

    @property
    def provider(self) -> str:
        return self._stt.provider

    def stream(self, **kwargs) -> stt.SpeechStream:
        real_stream = self._stt.stream(**kwargs)
        return TransliteratingSpeechStream(real_stream)

    async def _recognize_impl(self, *args, **kwargs) -> stt.SpeechEvent:
        event = await self._stt._recognize_impl(*args, **kwargs)
        if event and event.alternatives:
            for alt in event.alternatives:
                if alt.text:
                    alt.text = transliterate_hinglish_to_devanagari(alt.text)
        return event


# Monkeypatch Sarvam TTS 1.5.1 streaming bug
# (Forces MP3 codec and handles decoding properly without upgrading packages)
import json
import aiohttp
from livekit.agents import tts

_original_send_str = aiohttp.ClientWebSocketResponse.send_str
async def _patched_send_str(self, data, *args, **kwargs):
    try:
        if isinstance(data, str):
            msg = json.loads(data)
            if msg.get("type") == "config":
                if "data" in msg:
                    msg["data"]["output_audio_codec"] = "mp3"
                data = json.dumps(msg)
    except Exception:
        pass
    return await _original_send_str(self, data, *args, **kwargs)
aiohttp.ClientWebSocketResponse.send_str = _patched_send_str

_original_initialize = tts.AudioEmitter.initialize
def _patched_initialize(self, *args, **kwargs):
    frame = sys._getframe()
    is_streaming_sarvam = False
    while frame:
        filename = frame.f_code.co_filename
        if "sarvam" in filename:
            if kwargs.get("stream") is True:
                is_streaming_sarvam = True
                break
        frame = frame.f_back

    if is_streaming_sarvam:
        kwargs["mime_type"] = "audio/mpeg"

    return _original_initialize(self, *args, **kwargs)
tts.AudioEmitter.initialize = _patched_initialize



_initialized = False


def _ensure_env():
    global _initialized
    if _initialized:
        return
    missing = []
    if not os.getenv("DEEPGRAM_API_KEY"):
        missing.append("DEEPGRAM_API_KEY")
    if not os.getenv("LIVEKIT_API_KEY"):
        missing.append("LIVEKIT_API_KEY")
    if not os.getenv("LIVEKIT_API_SECRET"):
        missing.append("LIVEKIT_API_SECRET")

    preferred_llm = os.getenv("PREFERRED_LLM", "").lower()
    if preferred_llm == "openrouter":
        if not os.getenv("OPENROUTER_API_KEY"):
            missing.append("OPENROUTER_API_KEY")
    elif preferred_llm == "google":
        if not os.getenv("GOOGLE_API_KEY") and not os.getenv("GEMINI_API_KEY"):
            missing.append("GOOGLE_API_KEY or GEMINI_API_KEY")
    else:
        if not os.getenv("GROQ_API_KEY"):
            missing.append("GROQ_API_KEY")

    if missing:
        print(f"[ENV] Missing: {', '.join(missing)}")
        sys.exit(1)
    _initialized = True
    print("[ENV] All required keys present")


def create_stt(language: str = "en"):
    _ensure_env()
    from livekit.plugins import groq
    
    if language == "hi":
        base_stt = groq.STT(
            model="whisper-large-v3",
            language="hi"
        )
        return TransliteratingSTT(base_stt)
    else:
        return groq.STT(
            model="whisper-large-v3",
            language="en"
        )


def create_llm():
    _ensure_env()
    
    preferred_provider = os.getenv("PREFERRED_LLM", "").lower()
    preferred_model = os.getenv("PREFERRED_MODEL", "")

    # 1. Groq
    if preferred_provider == "groq" or (not preferred_provider and os.getenv("GROQ_API_KEY")):
        model_name = preferred_model or "gpt-oss-20b"
        print(f"[LLM] Initializing Groq with model: {model_name}")
        return GroqLLM(
            model=model_name,
            temperature=0.3,
        )

    # 2. OpenRouter
    openrouter_key = os.getenv("OPENROUTER_API_KEY")
    if preferred_provider == "openrouter" or (not preferred_provider and openrouter_key):
        model_name = preferred_model or "google/gemini-2.5-flash"
        from livekit.plugins import openai
        print(f"[LLM] Initializing OpenRouter with model: {model_name}")
        return openai.LLM(
            model=model_name,
            base_url="https://openrouter.ai/api/v1",
            api_key=openrouter_key,
            max_completion_tokens=512,
            temperature=0.2,
        )

    # 3. Direct Google Gemini LLM
    google_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if preferred_provider == "google" or (not preferred_provider and google_key):
        model_name = preferred_model or "gemini-1.5-flash"
        try:
            from livekit.plugins import google
            print(f"[LLM] Initializing Google Gemini with model: {model_name}")
            return google.LLM(
                model=model_name,
            )
        except Exception as e:
            print(f"[LLM] Direct Google plugin initialization failed: {e}")

    # Fallback to Groq gpt-oss-20b
    print("[LLM] Initializing Groq gpt-oss-20b (fallback)")
    return GroqLLM(
        model="gpt-oss-20b",
        temperature=0.3,
    )



def create_tts(language: str = "en"):
    _ensure_env()
    if language == "hi":
        return sarvam.TTS(
            target_language_code="hi-IN",
            model="bulbul:v3",
            speaker="pooja",
            speech_sample_rate=22050,
            min_buffer_size=30,
            max_chunk_length=120,
            enable_preprocessing=False,
        )
    else:
        return sarvam.TTS(
            target_language_code="en-IN",
            model="bulbul:v3",
            speaker="shubh",
            speech_sample_rate=22050,
            min_buffer_size=30,
            max_chunk_length=120,
            enable_preprocessing=False,
        )


def create_vad():
    _ensure_env()
    vad = SileroVAD.load(
        activation_threshold=0.40,
        deactivation_threshold=0.50,
        min_silence_duration=2.0,
        prefix_padding_duration=0.4,
        sample_rate=16000,
    )
    return vad