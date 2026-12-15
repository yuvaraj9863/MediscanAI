"""MediX voice: record a question, transcribe it, speak the answer.

Uses SpeechRecognition (Google speech endpoint) for transcription and gTTS
for spoken answers. Both need internet access. Typed chat always remains
available as a fallback, and every failure raises a clear RuntimeError
instead of crashing the page.
"""
from __future__ import annotations

import io
import re

# Google speech-recognition language code -> MediScan language code.
LANG_CODE = {"en-IN": "en", "ta-IN": "ta", "hi-IN": "hi", "te-IN": "te"}

_TAMIL_RE = re.compile(r"[\u0b80-\u0bff]")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
_TELUGU_RE = re.compile(r"[\u0c00-\u0c7f]")


def detect_script_lang(transcript: str):
    """Detect the language of a transcript from its script.

    Tamil U+0B80–U+0BFF, Devanagari (Hindi) U+0900–U+097F, Telugu
    U+0C00–U+0C7F. Returns 'ta' / 'hi' / 'te', or None when the text is
    Latin script (English) or too short to tell. Two or more characters
    of one script count as a signal; a single stray character does not.
    """
    counts = {
        "ta": len(_TAMIL_RE.findall(transcript)),
        "hi": len(_DEVANAGARI_RE.findall(transcript)),
        "te": len(_TELUGU_RE.findall(transcript)),
    }
    best = max(counts, key=counts.get)
    return best if counts[best] >= 2 else None


def transcribe_audio_auto(audio_bytes: bytes, ui_language: str = "en-IN"):
    """Transcribe a recording, trying each supported language, and detect
    which language was actually spoken.

    The UI language is tried first, then English, Tamil, Hindi and Telugu.
    A transcript whose script matches its own language (e.g. Tamil script
    from the ta-IN recogniser) is a strong signal and wins over a plain
    confidence score; otherwise the highest-confidence transcript wins.
    Returns (transcript, lang_code) with lang_code in 'en'/'ta'/'hi'/'te'.
    Every failure raises a clear RuntimeError, never a crash.
    """
    try:
        import speech_recognition as sr
    except ImportError as exc:
        raise RuntimeError(
            "Voice input needs SpeechRecognition. Run: pip install -r requirements.txt"
        ) from exc
    if not audio_bytes:
        raise RuntimeError("No recording was captured. Please record again.")
    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            audio = recognizer.record(source)
    except ValueError as exc:
        raise RuntimeError(
            "That recording could not be read. Please record again in the app "
            "(Streamlit records WAV audio)."
        ) from exc
    candidates = list(dict.fromkeys([ui_language, "en-IN", "ta-IN", "hi-IN", "te-IN"]))
    results = []  # (candidate order, lang code, transcript, confidence)
    saw_request_error = False
    for order, code in enumerate(candidates):
        try:
            raw = recognizer.recognize_google(audio, language=code, show_all=True)
        except sr.UnknownValueError:
            continue
        except sr.RequestError:
            saw_request_error = True
            continue
        if not raw or not isinstance(raw, dict):
            continue
        alternatives = raw.get("alternative") or []
        if not alternatives:
            continue
        best_alt = alternatives[0]
        transcript = (best_alt.get("transcript") or "").strip()
        if not transcript:
            continue
        results.append((order, LANG_CODE[code], transcript,
                        best_alt.get("confidence")))
    if not results:
        if saw_request_error:
            raise RuntimeError(
                "Speech recognition service is unavailable. Check your internet "
                "connection or type your question instead."
            )
        raise RuntimeError(
            "I couldn't understand that recording. Please speak clearly and try again."
        )
    script_hits = [(o, lang, txt, conf) for o, lang, txt, conf in results
                   if detect_script_lang(txt) == lang]
    pool = script_hits or results
    # Highest confidence wins; a tie keeps the earliest candidate
    # (the UI language first).
    _order, lang, transcript, _conf = max(
        pool, key=lambda item: (item[3] if item[3] is not None else 0.0, -item[0]))
    return transcript, lang


def transcribe_audio(audio_bytes: bytes, language: str = "en-IN") -> str:
    """Transcribe a Streamlit audio_input recording (WAV bytes)."""
    try:
        import speech_recognition as sr
    except ImportError as exc:
        raise RuntimeError(
            "Voice input needs SpeechRecognition. Run: pip install -r requirements.txt"
        ) from exc
    if not audio_bytes:
        raise RuntimeError("No recording was captured. Please record again.")
    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            audio = recognizer.record(source)
        return recognizer.recognize_google(audio, language=language)
    except ValueError as exc:
        raise RuntimeError(
            "That recording could not be read. Please record again in the app "
            "(Streamlit records WAV audio)."
        ) from exc
    except sr.UnknownValueError as exc:
        raise RuntimeError(
            "I couldn't understand that recording. Please speak clearly and try again."
        ) from exc
    except sr.RequestError as exc:
        raise RuntimeError(
            "Speech recognition service is unavailable. Check your internet "
            "connection or type your question instead."
        ) from exc


def make_speech(text: str, language: str = "en") -> bytes:
    """Create spoken audio with gTTS; requires internet access."""
    try:
        from gtts import gTTS
    except ImportError as exc:
        raise RuntimeError(
            "Spoken answers need gTTS. Run: pip install -r requirements.txt"
        ) from exc
    if not text or not text.strip():
        raise RuntimeError("There is no answer to speak yet. Ask MediX a question first.")
    output = io.BytesIO()
    try:
        gTTS(text=text[:4000], lang=language).write_to_fp(output)
    except Exception as exc:
        raise RuntimeError(
            "The speech service is busy or unavailable right now (Google's free "
            "speech service sometimes limits requests). The written answer is "
            "still shown above — try the speaker button again in a minute."
        ) from exc
    return output.getvalue()
