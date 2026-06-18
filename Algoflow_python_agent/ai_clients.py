from dotenv import load_dotenv
load_dotenv()

import os
import sys

from livekit.plugins.groq import LLM as GroqLLM
from livekit.plugins.silero import VAD as SileroVAD
from livekit.plugins import sarvam, deepgram


_initialized = False


def _ensure_env():
    global _initialized
    if _initialized:
        return
    missing = []
    if not os.getenv("DEEPGRAM_API_KEY"):
        missing.append("DEEPGRAM_API_KEY")
    if not os.getenv("GROQ_API_KEY"):
        missing.append("GROQ_API_KEY")
    if not os.getenv("LIVEKIT_API_KEY"):
        missing.append("LIVEKIT_API_KEY")
    if not os.getenv("LIVEKIT_API_SECRET"):
        missing.append("LIVEKIT_API_SECRET")
    if missing:
        print(f"[ENV] Missing: {', '.join(missing)}")
        sys.exit(1)
    _initialized = True
    print("[ENV] All required keys present")


def create_stt(language: str = "en"):
    _ensure_env()
    if language == "hi":
        return sarvam.STT(
            language="hi-IN",
            model="saarika:v2.5",
            mode="transcribe",
        )
    else:
        return sarvam.STT(
            language="en-IN",
            model="saarika:v2.5",
            mode="transcribe",
        )


def create_llm():
    _ensure_env()
    return GroqLLM(
        model="llama-3.3-70b-versatile",
        temperature=0.6,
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
        activation_threshold=0.35,
        deactivation_threshold=0.45,
        min_silence_duration=0.15,
        prefix_padding_duration=0.2,
        sample_rate=16000,
    )
    return vad