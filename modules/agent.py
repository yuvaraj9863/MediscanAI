"""MediX agent (Aurora Pro 7, Pro 8): MediX now understands and ACTS, not just
answers.

Intents, in routing order:
  (a) set-reminder — voice-command reminders, parsed from typed text
      AND transcribed voice the same way; created with the existing
      reminders functions (same SQLite table + .ics behaviour).
  (b) explain-my-report — a plain-language walkthrough of the latest
      analysed report, flagged values first.
  (c) parameter / report question — the existing rule-based answers
      from modules.medix (kept as-is).
  (d) general health question — free keyless web lookup (DuckDuckGo
      Instant Answer, Wikipedia REST summary as fallback). No key
      needed; timeouts mandatory; no internet means a plain statement
      + the built-in rules, never a crash or a hang.
  (e) open-ended question — only when the user has pasted his own
      LLM key in Settings: Google Gemini or OpenAI (sk-...). Without
      a key the app works exactly as before (web + rules). Pro 8: every
      LLM failure is classified into a plain, specific reason (wrong
      key, model not available, quota, no internet...), the key is
      stripped of whitespace and quotes, Gemini falls back from
      gemini-2.0-flash to gemini-1.5-flash on a 404, and Settings has a
      "Test key" button that checks the key with one small call.
  (f) app help — how to use the app.

Pro 9: (1) the LLM call picks its model from the LIVE models list
instead of hard-coded names, and "Test key" makes a REAL minimal
generateContent call — testing only the models list is what let a
key pass the test while the real call failed with 404. (2) One
language per reply: the reply language is detected from the user's
own message (Tamil / Hindi / Telugu script wins, otherwise English),
and every part of the reply — confirmations, errors, explanations —
is in that one language. (3) Reminder commands work in Tamil,
Hindi and Telugu, not just English.

The key is stored locally in ``.medix_key`` in the app folder, never
printed, never included in any export (CSV / PDF / text). On
Streamlit Cloud the app folder is wiped on every restart, so there
the key belongs in Streamlit Secrets as ``MEDIX_API_KEY`` (app.py
bridges it into the environment; see load_medix_key). The medical
disclaimer is kept on web and LLM answers.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

import requests

from modules import medix
from modules.analyzer import FLAGGED_STATUSES
from modules.i18n import status_word, t
from modules.medix_knowledge import (app_knowledge_summary,
                                     knowledge_answer, parameter_fallback)
from modules.report_parser import qualitative_reference

# ---------------------------------------------------------------- key file

_KEY_FILE = Path(__file__).resolve().parent.parent / ".medix_key"
# Streamlit Cloud wipes the app folder on every restart/sleep, so a key
# saved into .medix_key there vanishes and Settings looks broken
# (Pro 12). The durable home on Cloud is Streamlit Secrets:
#     MEDIX_API_KEY = "your-key"
# in App settings -> Secrets. app.py bridges that secret into this
# environment variable at startup; load_medix_key prefers it over the
# file, so the key survives restarts. On a laptop there is no such
# variable and the file works exactly as before.
_KEY_ENV = "MEDIX_API_KEY"


def clean_medix_key(raw: str) -> str:
    """Strip the whitespace AND one layer of surrounding quotes from a
    pasted key. A key copied with a trailing space/newline — or with
    quotes around it ("AIza...") — is the most common reason a good
    key fails, so both are removed here, on save AND on load."""
    key = (raw or "").strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in ("'", '"'):
        key = key[1:-1].strip()
    return key


def load_medix_key() -> str:
    """The user's own MediX AI key, or "" when none is saved.

    The MEDIX_API_KEY environment variable (Streamlit Secrets on
    Cloud, bridged by app.py) wins over the .medix_key file, because
    on Cloud the file is wiped on restart while Secrets persist."""
    env_key = clean_medix_key(os.environ.get(_KEY_ENV, ""))
    if env_key:
        return env_key
    try:
        return clean_medix_key(_KEY_FILE.read_text(encoding="utf-8"))
    except OSError:
        return ""


def medix_key_source() -> str:
    """Where the current key comes from: "secrets" (environment /
    Streamlit Secrets), "file" (.medix_key in the app folder), or ""
    when no key is set. Settings uses this to say plainly whether
    the key will survive a restart."""
    if clean_medix_key(os.environ.get(_KEY_ENV, "")):
        return "secrets"
    try:
        if clean_medix_key(_KEY_FILE.read_text(encoding="utf-8")):
            return "file"
    except OSError:
        pass
    return ""


def save_medix_key(key: str) -> None:
    """Save the key locally (plain file ``.medix_key`` in the app folder,
    readable only by this user). An empty key clears it."""
    key = clean_medix_key(key)
    if not key:
        clear_medix_key()
        return
    _KEY_FILE.write_text(key + "\n", encoding="utf-8")
    try:
        os.chmod(_KEY_FILE, 0o600)
    except OSError:
        pass


def clear_medix_key() -> None:
    try:
        _KEY_FILE.unlink()
    except OSError:
        pass


def key_is_set() -> bool:
    return bool(load_medix_key())


# ------------------------------------------------------- language detection

# Unicode script ranges: Tamil U+0B80–U+0BFF, Devanagari (Hindi)
# U+0900–U+097F, Telugu U+0C00–U+0C7F. The script with the most
# characters wins; a message with no non-English script is English.
_SCRIPT_RANGES = {"ta": (0x0B80, 0x0BFF), "hi": (0x0900, 0x097F),
                  "te": (0x0C00, 0x0C7F)}


def detect_language(text: str) -> str:
    """'ta' / 'hi' / 'te' when the message is written in that script,
    else 'en'. One language per reply: the reply follows the message,
    not the UI language selector."""
    counts = {"ta": 0, "hi": 0, "te": 0}
    for ch in text or "":
        code = ord(ch)
        for lang, (low, high) in _SCRIPT_RANGES.items():
            if low <= code <= high:
                counts[lang] += 1
                break
    best = max(counts, key=counts.get)
    return best if counts[best] else "en"


# Tamil / Devanagari / Telugu digits -> ASCII, so "௭:௩௦" and "८:३०"
# parse exactly like "7:30".
_DIGIT_MAP = {chr(0x0BE6 + i): str(i) for i in range(10)}
_DIGIT_MAP.update({chr(0x0966 + i): str(i) for i in range(10)})
_DIGIT_MAP.update({chr(0x0C66 + i): str(i) for i in range(10)})


def _normalize_digits(text: str) -> str:
    return "".join(_DIGIT_MAP.get(ch, ch) for ch in text or "")


# ------------------------------------------------------- reminder parsing

_WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
             "friday": 4, "saturday": 5, "sunday": 6}
_MEDICINE_WORDS = {"medicine", "tablet", "pill", "vitamin", "dose",
                   "capsule", "syrup", "injection", "insulin", "drug",
                   "medicines", "tablets", "pills", "capsules"}
# Voice transcription writes the meridiem dotted — "5:00 p.m.", "8:30
# a.m" — and sometimes the minutes dotted too ("9.00 p.m."). Accept
# pm / p.m / p.m. / p. m. and "5 o'clock pm" (Pro 14; before this,
# only bare "pm" matched and dotted forms fell through to the 24-hour
# pattern, turning a 5 PM reminder into 5 AM).
_TIME_12H = re.compile(
    r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(?:o'?clock\s*)?([ap])\.?\s?m\.?\b", re.I)
_TIME_24H = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")

# --- Pro 9: reminder words in Tamil / Hindi / Telugu. ---
# Period words move a 1–12 hour into the right half of the day:
# morning -> as-is, afternoon / evening / night -> +12 (night 12 -> 0).
_ML_PERIODS = {
    "ta": {"morning": ["காலை"], "afternoon": ["மதியம்", "பிற்பகல்"],
           "evening": ["மாலை"], "night": ["இரவு"]},
    "hi": {"morning": ["सुबह", "प्रातः"], "afternoon": ["दोपहर"],
           "evening": ["शाम"], "night": ["रात"]},
    "te": {"morning": ["ఉదయం"], "afternoon": ["మధ్యాహ్నం"],
           "evening": ["సాయంత్రం"], "night": ["రాత్రి"]},
}
_ML_OCLOCK = r"(?:மணிக்கு|மணி|बजे|గంటలకు|గంటలు)"
_ML_TOMORROW = {"ta": ["நாளை"], "hi": ["कल"], "te": ["రేపు"]}
_ML_DAILY = {"ta": ["தினமும்", "ஒவ்வொரு நாளும்", "தினசரி"],
             "hi": ["हर दिन", "रोज़", "रोज", "प्रतिदिन"],
             "te": ["ప్రతిరోజూ", "ప్రతి రోజు", "రోజూ"]}
_ML_WEEKDAYS = {
    "ta": {"திங்கள்": 0, "திங்கட்கிழமை": 0, "செவ்வாய்": 1, "செவ்வாய்க்கிழமை": 1,
           "புதன்": 2, "புதன்கிழமை": 2, "வியாழன்": 3, "வியாழக்கிழமை": 3,
           "வெள்ளி": 4, "வெள்ளிக்கிழமை": 4, "சனி": 5, "சனிக்கிழமை": 5,
           "ஞாயிறு": 6, "ஞாயிற்றுக்கிழமை": 6},
    "hi": {"सोमवार": 0, "मंगलवार": 1, "बुधवार": 2, "गुरुवार": 3, "गुरूवार": 3,
           "शुक्रवार": 4, "शनिवार": 5, "रविवार": 6},
    "te": {"సోమవారం": 0, "మంగళవారం": 1, "బుధవారం": 2, "గురువారం": 3,
           "శుక్రవారం": 4, "శనివారం": 5, "ఆదివారం": 6},
}
_ML_TRIGGERS = {
    "ta": ["நினைவூட்டு", "நினைவூட்டல்", "ஞாபகப்படுத்து", "நினைவுபடுத்து"],
    "hi": ["याद दिला", "याद दिलाओ", "याद दिलाना", "रिमाइंडर", "रिमाइंड"],
    "te": ["గుర్తు చేయి", "గుర్తుచేయి", "గుర్తు", "రిమైండర్"],
}
_ML_MEDICINE = {
    "ta": ["மருந்து", "மருந்தை", "மாத்திரை", "வைட்டமின்", "டோஸ்", "ஊசி", "காப்ஸ்யூல்"],
    "hi": ["दवा", "दवाई", "गोली", "विटामिन", "टैबलेट", "खुराक"],
    "te": ["మందు", "మాత్ర", "విటమిన్", "మోతాదు", "టాబ్లెట్", "ఇంజెక్షన్"],
}
# Verb leftovers stripped from the title ("take the tablet" -> "tablet").
_ML_TAKE = {
    "ta": ["எடுத்துக்கொள்ள", "எடுத்துக்கொள்", "எடுக்க", "சாப்பிட", "குடிக்க",
           "செய்ய", "வேண்டும்"],
    "hi": ["लेने के लिए", "लेने", "लेना", "खाने", "पीने", "के लिए", "करने"],
    "te": ["వేసుకోవడానికి", "వేసుకో", "తీసుకోవడానికి", "తీసుకో",
           "తినడానికి", "తాగడానికి", "కోసం", "చేయడానికి"],
}


def _to_12h(time24: str) -> str:
    """'HH:MM' (24h) -> 'h:MM AM/PM' for display."""
    hour, minute = (int(p) for p in time24.split(":"))
    if hour == 0:
        return f"12:{minute:02d} AM"
    if hour < 12:
        return f"{hour}:{minute:02d} AM"
    if hour == 12:
        return f"12:{minute:02d} PM"
    return f"{hour - 12}:{minute:02d} PM"


# Period word -> 12-hour display, per language ("காலை 8:00 மணி").
_PERIOD_DISPLAY = {
    "ta": [(0, 4, "இரவு"), (4, 12, "காலை"), (12, 16, "மதியம்"),
           (16, 19, "மாலை"), (19, 24, "இரவு")],
    "hi": [(0, 4, "रात"), (4, 12, "सुबह"), (12, 16, "दोपहर"),
           (16, 19, "शाम"), (19, 24, "रात")],
    "te": [(0, 4, "రాత్రి"), (4, 12, "ఉదయం"), (12, 16, "మధ్యాహ్నం"),
           (16, 19, "సాయంత్రం"), (19, 24, "రాత్రి")],
}
_OCLOCK_SUFFIX = {"ta": " மணி", "hi": " बजे", "te": " గంటలకు"}


def _format_time_for_lang(time24: str, lang: str) -> str:
    """'20:00' -> '8:00 PM' (en), 'இரவு 8:00 மணி' (ta),
    'रात 8:00 बजे' (hi), 'రాత్రి 8:00 గంటలకు' (te)."""
    hour, minute = (int(p) for p in time24.split(":"))
    if lang == "en":
        return _to_12h(time24)
    hour12 = 12 if hour % 12 == 0 else hour % 12
    for low, high, word in _PERIOD_DISPLAY[lang]:
        if low <= hour < high:
            return f"{word} {hour12}:{minute:02d}{_OCLOCK_SUFFIX[lang]}"
    return f"{hour12}:{minute:02d}{_OCLOCK_SUFFIX[lang]}"


def _apply_period(hour: int, minute: int, period):
    """(hour24, minute): a period word moves a 1–12 hour into the
    right half of the day; without one the hour is taken as given."""
    if period is None or hour > 12:
        return hour, minute
    if period in ("afternoon", "evening", "night"):
        if period == "night" and hour == 12:
            return 0, minute  # midnight
        return (12 if hour == 12 else hour + 12), minute
    return hour, minute  # morning: as-is


def _ml_period(text: str, near_pos: int):
    """The period word in the text nearest to the time expression, or
    None. ('morning' / 'afternoon' / 'evening' / 'night')."""
    best, best_dist = None, None
    for periods in _ML_PERIODS.values():
        for period, words in periods.items():
            for w in words:
                pos = text.find(w)
                while pos >= 0:
                    dist = abs(pos - near_pos)
                    if best_dist is None or dist < best_dist:
                        best, best_dist = period, dist
                    pos = text.find(w, pos + 1)
    return best


def _extract_time_ml(text: str):
    """Tamil / Hindi / Telugu time: 'காலை 8 மணிக்கு', 'सुबह 8 बजे',
    'ఉదయం 8 గంటలకు', 'தினமும் காலை 7:30 மணி', '௭:௩௦ மணி'.
    Returns (hour24, minute, matched) or None."""
    s = _normalize_digits(text)
    m = re.search(r"(\d{1,2})[.:](\d{2})(\s*" + _ML_OCLOCK + r")?", s)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2))
        period = _ml_period(s, m.start())
        # Pro 14: a bare "5:00" with no o'clock word and no period
        # word is not a multilingual time — it is English ("5:00 pm"
        # or 24-hour), and claiming it here turned every PM reminder
        # with minutes into AM. Only claim H:MM when the text itself
        # carries multilingual evidence.
        if hour <= 23 and minute <= 59 and (m.group(3) or period):
            return *_apply_period(hour, minute, period), m.group(0)
    m = re.search(r"(\d{1,2})\s*" + _ML_OCLOCK, s)
    if m:
        hour = int(m.group(1))
        if hour <= 12:
            return *_apply_period(hour, 0, _ml_period(s, m.start())), m.group(0)
    return None


def extract_time_any(text: str):
    """(hour24, minute, matched) from a Tamil / Hindi / Telugu or
    English time expression, or None. The multilingual pattern is
    tried first: a bare '7:30' in 'மாலை 7:30 மணி' is 19:30, not 07:30."""
    found = _extract_time_ml(text)
    return found if found else _extract_time(text)


def _extract_time(text: str):
    """(hour24, minute, matched_text) for the first time expression,
    or None. 12-hour AM/PM wins over a bare 24-hour clock."""
    m = _TIME_12H.search(text)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        ampm = "pm" if m.group(3).lower() == "p" else "am"
        if hour > 12:  # "14 pm" is not a 12-hour time; fall through to 24h
            m = None
        else:
            hour24 = 0 if (ampm == "am" and hour == 12) else \
                12 if (ampm == "pm" and hour == 12) else \
                hour + 12 if ampm == "pm" else hour
            return hour24, minute, m.group(0)
    m = _TIME_24H.search(text)
    if m:
        return int(m.group(1)), int(m.group(2)), m.group(0)
    return None


def _clean_title(text: str, lang: str = "en") -> str:
    """Strip the command words, the time, the date words and the repeat
    words, leaving the thing to do. Works on the original-case text so
    "vitamin D" keeps its capital D."""
    s = _normalize_digits(text)
    if lang != "en":
        for w in sorted(_ML_TRIGGERS.get(lang, []), key=len, reverse=True):
            s = s.replace(w, " ")
        s = re.sub(r"\d{1,2}[.:]\d{2}\s*" + _ML_OCLOCK + r"?", " ", s)
        s = re.sub(r"\d{1,2}\s*" + _ML_OCLOCK, " ", s)
        for words in _ML_PERIODS.get(lang, {}).values():
            for w in words:
                s = s.replace(w, " ")
        for w in _ML_TOMORROW.get(lang, []) + _ML_DAILY.get(lang, []):
            s = s.replace(w, " ")
        for w in _ML_WEEKDAYS.get(lang, {}):
            s = s.replace(w, " ")
        for w in sorted(_ML_TAKE.get(lang, []), key=len, reverse=True):
            s = s.replace(w, " ")
        s = re.sub(r"\s+", " ", s).strip(" .,-")
        return s
    s = re.sub(r"\b(please|kindly)\b", " ", s, flags=re.I)
    s = re.sub(r"\b(set|create|add)\s+(a\s+)?(reminder|alarm)\s+(for|to)\b", " ", s, flags=re.I)
    s = re.sub(r"\bset\s+(a\s+)?(reminder|alarm)\b", " ", s, flags=re.I)
    s = re.sub(r"\bremind\s+me\s+to\b", " ", s, flags=re.I)
    s = re.sub(r"\bremind\s+me\b", " ", s, flags=re.I)
    s = re.sub(r"\breminder\b", " ", s, flags=re.I)
    s = _TIME_12H.sub(" ", s)
    s = _TIME_24H.sub(" ", s)
    s = re.sub(r"\bevery\s+day\b|\bdaily\b", " ", s, flags=re.I)
    s = re.sub(r"\btomorrow\b", " ", s, flags=re.I)
    s = re.sub(r"\b(" + "|".join(_WEEKDAYS) + r")\b", " ", s, flags=re.I)
    s = re.sub(r"\bat\b", " ", s, flags=re.I)
    s = re.sub(r"\bto\s+take\b", " take", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" .,-")
    # Leading "to" / "for" / "on" left over from the command ("remind
    # me to take...", "remind me on Monday...") is part of the
    # sentence, not the title — strip repeatedly ("on to call" -> "call").
    while re.match(r"^(to|for|on)\s+", s, flags=re.I):
        s = re.sub(r"^(to|for|on)\s+", "", s, flags=re.I)
    return (s[0].upper() + s[1:]) if s else ""


def parse_reminder_command(text: str, now: datetime | None = None) -> dict:
    """Parse a voice/text reminder command, in English, Tamil, Hindi
    or Telugu (the language is detected from the message itself).

    Returns a plan dict with keys: title, date ("YYYY-MM-DD"), time24
    ("HH:MM"), repeat ("once" | "daily" | "weekly"), kind ("Medicine" |
    "Appointment"), moved_to_tomorrow (bool), lang. When no usable time
    is found it returns {"needs_time": True, "title": <best guess>}
    and the caller must ask ONE clarifying question and create nothing.
    """
    now = now or datetime.now()
    lang = detect_language(text)
    low = _normalize_digits(text).lower()
    repeat = "once"
    day_offset = 0
    weekday = None
    if lang == "en":
        if re.search(r"\bevery\s+day\b|\bdaily\b", low):
            repeat = "daily"
        for name, num in _WEEKDAYS.items():
            if re.search(rf"\b{name}\b", low):
                weekday = num
                repeat = "weekly"
                break
        if re.search(r"\btomorrow\b", low):
            day_offset = 1
    else:
        for w in _ML_DAILY.get(lang, []):
            if w in low:
                repeat = "daily"
                break
        for name, num in _ML_WEEKDAYS.get(lang, {}).items():
            if name in low:
                weekday = num
                repeat = "weekly"
                break
        for w in _ML_TOMORROW.get(lang, []):
            if w in low:
                day_offset = 1
                break
    found = extract_time_any(text)
    if not found:
        return {"needs_time": True, "title": _clean_title(text, lang) or "Reminder",
                "lang": lang}
    hour24, minute, _matched = found
    target = now.date() + timedelta(days=day_offset)
    if weekday is not None and day_offset == 0:
        # Next occurrence of that weekday: today only if the time is
        # still ahead, otherwise next week.
        delta = (weekday - now.weekday()) % 7
        candidate = now.date() + timedelta(days=delta)
        if delta == 0 and (hour24, minute) <= (now.hour, now.minute):
            candidate = candidate + timedelta(days=7)
        target = candidate
    moved = False
    if target == now.date() and (hour24, minute) <= (now.hour, now.minute):
        # The time is already past today — set it for tomorrow and
        # say so, instead of creating a reminder that is already due.
        target = target + timedelta(days=1)
        moved = True
    title = _clean_title(text, lang) or "Reminder"
    medicine = set(_MEDICINE_WORDS) | set(_ML_MEDICINE.get(lang, []))
    kind = "Medicine" if any(w in low for w in medicine) else "Appointment"
    return {"title": title, "date": target.isoformat(),
            "time24": f"{hour24:02d}:{minute:02d}", "repeat": repeat,
            "kind": kind, "moved_to_tomorrow": moved, "needs_time": False,
            "lang": lang}


# --- Reminder confirmation, in the user's own language. ---
_DAY_TEXT = {"today": {"en": "today", "ta": "இன்று", "hi": "आज", "te": "ఈరోజు"},
             "tomorrow": {"en": "tomorrow", "ta": "நாளை", "hi": "कल", "te": "రేపు"}}
_WEEKDAY_NAMES = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "ta": ["திங்கட்கிழமை", "செவ்வாய்க்கிழமை", "புதன்கிழமை", "வியாழக்கிழமை",
           "வெள்ளிக்கிழமை", "சனிக்கிழமை", "ஞாயிற்றுக்கிழமை"],
    "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
    "te": ["సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం",
           "శుక్రవారం", "శనివారం", "ఆదివారం"],
}
_MOVED_NOTE = {
    "en": " (that time had already passed today, so I set it for tomorrow)",
    "ta": " (அந்த நேரம் இன்று கடந்துவிட்டது, அதனால் நாளைக்கு அமைத்துள்ளேன்)",
    "hi": " (वह समय आज बीत चुका था, इसलिए मैंने इसे कल के लिए निर्धारित किया है)",
    "te": " (ఆ సమయం ఈరోజు గడిచిపోయింది, కాబట్టి నేను దానిని రేపటికి సెట్ చేశాను)",
}
_CONFIRM_TMPL = {
    "en": "✅ Created reminder: {title} — {day} at {time}{repeat}.{moved}\n"
           "Done — I'll remind you to {title_lower} at {time}{repeat}.",
    "ta": "✅ நினைவூட்டல் உருவாக்கப்பட்டது: {title} — {day} {time}{repeat}.{moved}\n"
           "சரி — {time}{repeat} {title_lower} நினைவூட்டுவேன்.",
    "hi": "✅ अनुस्मारक बनाया गया: {title} — {day} {time}{repeat}।{moved}\n"
           "ठीक है — मैं {time}{repeat} {title_lower} की याद दिलाऊँगा।",
    "te": "✅ రిమైండర్ సృష్టించబడింది: {title} — {day} {time}{repeat}.{moved}\n"
           "సరే — {time}{repeat} {title_lower} గుర్తు చేస్తాను.",
}


def reminder_confirmation(plan: dict, lang: str = "en") -> str:
    """The visible confirmation: what was set, exactly — in the
    language the command was given in."""
    lang = plan.get("lang") or lang
    lang = lang if lang in ("en", "ta", "hi", "te") else "en"
    when = _format_time_for_lang(plan["time24"], lang)
    day = plan["date"]
    today = datetime.now().date()
    if day == today.isoformat():
        day_text = _DAY_TEXT["today"][lang]
    elif day == (today + timedelta(days=1)).isoformat():
        day_text = _DAY_TEXT["tomorrow"][lang]
    elif lang == "en":
        day_text = f"on {day}"
    elif lang == "ta":
        day_text = f"{day} அன்று"
    elif lang == "hi":
        day_text = f"{day} को"
    else:
        day_text = f"{day} నాడు"
    if plan["repeat"] == "daily":
        repeat_text = {"en": " every day", "ta": " தினமும்",
                       "hi": " हर दिन", "te": " ప్రతిరోజూ"}[lang]
    elif plan["repeat"] == "weekly":
        weekday = _WEEKDAY_NAMES[lang][datetime.strptime(day, "%Y-%m-%d").weekday()]
        repeat_text = {"en": f" every {weekday}", "ta": f" ஒவ்வொரு {weekday}",
                       "hi": f" हर {weekday}", "te": f" ప్రతి {weekday}"}[lang]
    else:
        repeat_text = ""
    moved = _MOVED_NOTE[lang] if plan.get("moved_to_tomorrow") else ""
    title = plan["title"]
    title_lower = (title[0].lower() + title[1:]) if lang == "en" and title else title
    return _CONFIRM_TMPL[lang].format(title=title, day=day_text, time=when,
                                       repeat=repeat_text, moved=moved,
                                       title_lower=title_lower)


# ------------------------------------------------------- explain my report

# One plain sentence per test, for the "explain my report" walkthrough.
# Non-diagnostic, general information only; a test not listed here gets
# the generic fallback line.
_PLAIN = {
    "Hemoglobin": "Hemoglobin is the protein in red blood cells that carries oxygen around the body.",
    "WBC Count": "The white blood cell count is a rough measure of the cells that fight infection.",
    "RBC Count": "The red blood cell count is the number of cells that carry oxygen in the blood.",
    "Platelet Count": "Platelets are the cells that help blood clot when you bleed.",
    "Fasting Blood Glucose": "Fasting blood sugar is the sugar level in the blood after not eating overnight.",
    "Random Blood Glucose": "Random blood sugar is the sugar level in the blood at the time the sample was taken.",
    "Postprandial Blood Sugar": "Postprandial blood sugar is the sugar level about two hours after a meal.",
    "HbA1c": "HbA1c reflects the average blood sugar level over roughly the past two to three months.",
    "Total Cholesterol": "Total cholesterol is the overall amount of cholesterol in the blood.",
    "HDL Cholesterol": "HDL cholesterol is often called the 'good' cholesterol because it carries cholesterol away from the arteries.",
    "LDL Cholesterol": "LDL cholesterol is often called the 'bad' cholesterol because high levels are linked to fatty build-up in the arteries.",
    "Triglycerides": "Triglycerides are a type of fat in the blood, often higher after eating.",
    "Creatinine": "Creatinine is a waste product the kidneys normally filter out of the blood.",
    "Urea": "Urea is a waste product from protein that the kidneys normally clear.",
    "Uric Acid": "Uric acid is a waste product that can form crystals in joints when it is very high.",
    "BUN": "Blood urea nitrogen is another way of looking at how the kidneys are clearing waste.",
    "ALT (SGPT)": "ALT is an enzyme mostly found in the liver, so it is used as a liver marker.",
    "AST (SGOT)": "AST is an enzyme found in the liver and other tissues, so it is used as a liver marker.",
    "Total Bilirubin": "Bilirubin is the pigment from broken-down red blood cells that the liver normally processes.",
    "Direct Bilirubin": "Direct bilirubin is the form of bilirubin after the liver has processed it.",
    "Albumin": "Albumin is the main protein in the blood, made by the liver.",
    "Total Protein": "Total protein is the combined amount of the proteins in the blood.",
    "ALP": "ALP is an enzyme linked to the liver and bones.",
    "GGT": "GGT is an enzyme used as a liver marker.",
    "LDH": "LDH is an enzyme found in many tissues, released when cells are damaged.",
    "Sodium": "Sodium is a salt that helps balance fluid in the body.",
    "Potassium": "Potassium is a salt important for muscles and the heart.",
    "Calcium": "Calcium is a mineral important for bones, muscles and nerves.",
    "Chloride": "Chloride is a salt that helps keep the body's fluid balance.",
    "Bicarbonate": "Bicarbonate helps keep the blood from becoming too acidic or too alkaline.",
    "Phosphorus": "Phosphorus is a mineral important for bones and energy.",
    "Magnesium": "Magnesium is a mineral involved in muscles, nerves and bones.",
    "Vitamin D": "Vitamin D helps the body absorb calcium for bones, and comes from sunlight and food.",
    "Vitamin B12": "Vitamin B12 is a vitamin needed for red blood cells and nerves.",
    "Folate": "Folate is a vitamin needed to make new cells, including red blood cells.",
    "Ferritin": "Ferritin reflects how much iron is stored in the body.",
    "Serum Iron": "Serum iron is the amount of iron travelling in the blood.",
    "TIBC": "TIBC measures how much iron the blood can carry.",
    "TSH": "TSH is the hormone that tells the thyroid gland how much thyroid hormone to make.",
    "Free T3": "Free T3 is one of the active thyroid hormones.",
    "Free T4": "Free T4 is the main hormone made by the thyroid gland.",
    "Total T3": "Total T3 is the total amount of the thyroid hormone T3 in the blood.",
    "Total T4": "Total T4 is the total amount of the thyroid hormone T4 in the blood.",
    "Troponin I": "Troponin I is a heart-muscle protein that rises when heart muscle is injured.",
    "CK-MB": "CK-MB is an enzyme found mostly in heart muscle.",
    "BNP": "BNP is a hormone released when the heart is under strain.",
    "CRP": "CRP is a marker of inflammation in the body.",
    "hs-CRP": "hs-CRP is a sensitive marker of low-level inflammation.",
    "ESR": "ESR measures how quickly red blood cells settle, which rises with inflammation.",
    "MCV": "MCV is the average size of a red blood cell.",
    "MCH": "MCH is the average amount of hemoglobin in one red blood cell.",
    "MCHC": "MCHC is the average concentration of hemoglobin in red blood cells.",
    "RDW": "RDW describes how much red blood cells vary in size.",
    "Hematocrit": "Hematocrit is the share of the blood made up of red blood cells.",
    "VLDL": "VLDL is a type of cholesterol particle that carries triglycerides.",
    "PSA": "PSA is a protein made by the prostate gland.",
    "Urine pH": "Urine pH tells how acidic or alkaline the urine is.",
    "Urine Specific Gravity": "Urine specific gravity tells how concentrated the urine is.",
}

# Pro 9: the same plain sentences in Tamil / Hindi / Telugu, for the
# tests on the user's own reports. A test not listed here falls back
# to the generic line (t("explain_generic")), so the reply still stays
# in one language — no English sentence ever leaks into a Tamil reply.
_PLAIN_ML = {
    "ta": {
        "Hemoglobin": "ஹீமோகுளோபின் என்பது சிவப்பு இரத்த அணுக்களில் உள்ள புரதம்; இது உடல் முழுவதும் ஆக்ஸிஜனை எடுத்துச் செல்கிறது.",
        "WBC Count": "வெள்ளை இரத்த அணுக்களின் எண்ணிக்கை, தொற்றை எதிர்த்துப் போராடும் செல்களின் தோராயமான அளவீடு.",
        "RBC Count": "சிவப்பு இரத்த அணுக்களின் எண்ணிக்கை, இரத்தத்தில் ஆக்ஸிஜனை எடுத்துச் செல்லும் செல்களின் எண்ணிக்கை.",
        "Platelet Count": "பிளேட்லெட்டுகள் என்பவை இரத்தம் வெளியேறும்போது உறைய உதவும் செல்கள்.",
        "Hematocrit": "ஹீமாடோக்ரிட் என்பது இரத்தத்தில் சிவப்பு இரத்த அணுக்கள் உள்ள பங்கு.",
        "Fasting Blood Glucose": "உண்ணாவிரத இரத்த சர்க்கரை என்பது இரவு முழுவதும் சாப்பிடாத பின் இரத்தத்தில் உள்ள சர்க்கரை அளவு.",
        "Random Blood Glucose": "சீரற்ற இரத்த சர்க்கரை என்பது மாதிரி எடுத்த நேரத்தில் இரத்தத்தில் உள்ள சர்க்கரை அளவு.",
        "Postprandial Blood Sugar": "உணவுக்குப் பின் இரத்த சர்க்கரை என்பது சாப்பிட்ட சுமார் இரண்டு மணி நேரத்துக்குப் பின் இரத்தத்தில் உள்ள சர்க்கரை அளவு.",
        "HbA1c": "HbA1c என்பது கடந்த இரண்டு முதல் மூன்று மாதங்களின் சராசரி இரத்த சர்க்கரை அளவைக் காட்டுகிறது.",
        "Total Cholesterol": "மொத்த கொலஸ்ட்ரால் என்பது இரத்தத்தில் உள்ள கொலஸ்ட்ராலின் மொத்த அளவு.",
        "HDL Cholesterol": "HDL கொலஸ்ட்ரால் 'நல்ல' கொலஸ்ட்ரால் என்று அழைக்கப்படுகிறது, ஏனெனில் இது கொலஸ்ட்ராலை தமனிகளிலிருந்து வெளியே எடுத்துச் செல்கிறது.",
        "LDL Cholesterol": "LDL கொலஸ்ட்ரால் 'கெட்ட' கொலஸ்ட்ரால் என்று அழைக்கப்படுகிறது, ஏனெனில் அதிக அளவு தமனிகளில் கொழுப்பு படிவதோடு தொடர்புடையது.",
        "Triglycerides": "டிரைகிளிசரைடுகள் என்பவை இரத்தத்தில் உள்ள ஒரு வகை கொழுப்பு, சாப்பிட்ட பின் பெரும்பாலும் அதிகமாக இருக்கும்.",
        "Creatinine": "கிரியேட்டினின் என்பது சிறுநீரகங்கள் இரத்தத்திலிருந்து வடிகட்டும் கழிவுப் பொருள்.",
        "Urea": "யூரியா என்பது புரதத்திலிருந்து வரும் கழிவுப் பொருள்; சிறுநீரகங்கள் இதை வெளியேற்றுகின்றன.",
        "Uric Acid": "யூரிக் அமிலம் என்பது மிக அதிகமாக இருக்கும்போது மூட்டுகளில் படிகங்களை உருவாக்கக்கூடிய கழிவுப் பொருள்.",
        "ALT (SGPT)": "ALT என்பது பெரும்பாலும் கல்லீரலில் காணப்படும் ஒரு நொதி; இது கல்லீரல் குறிகாட்டியாகப் பயன்படுகிறது.",
        "AST (SGOT)": "AST என்பது கல்லீரல் மற்றும் பிற திசுக்களில் காணப்படும் ஒரு நொதி; இது கல்லீரல் குறிகாட்டியாகப் பயன்படுகிறது.",
        "Total Bilirubin": "பிலிரூபின் என்பது சிதைந்த சிவப்பு இரத்த அணுக்களிலிருந்து வரும் நிறமி; கல்லீரல் இதைச் செயலாக்குகிறது.",
        "Albumin": "அல்புமின் என்பது இரத்தத்தில் உள்ள முக்கிய புரதம்; கல்லீரல் இதை உருவாக்குகிறது.",
        "Sodium": "சோடியம் என்பது உடலில் திரவ சமநிலையை பராமரிக்க உதவும் உப்பு.",
        "Potassium": "பொட்டாசியம் என்பது தசைகளுக்கும் இதயத்துக்கும் முக்கியமான உப்பு.",
        "Calcium": "கால்சியம் என்பது எலும்புகள், தசைகள் மற்றும் நரம்புகளுக்கு முக்கியமான தாது.",
        "Vitamin D": "வைட்டமின் D உடல் கால்சியத்தை உறிஞ்ச உதவுகிறது; இது சூரிய ஒளி மற்றும் உணவிலிருந்து கிடைக்கிறது.",
        "TSH": "TSH என்பது தைராய்டு சுரப்பி எவ்வளவு தைராய்டு ஹார்மோன் உருவாக்க வேண்டும் என்று சொல்லும் ஹார்மோன்.",
        "CRP": "CRP என்பது உடலில் வீக்கத்தைக் காட்டும் குறிகாட்டி.",
        "ESR": "ESR என்பது சிவப்பு இரத்த அணுக்கள் எவ்வளவு வேகமாக படிகின்றன என்பதை அளக்கிறது; வீக்கத்தின்போது இது அதிகரிக்கும்.",
    },
    "hi": {
        "Hemoglobin": "हीमोग्लोबिन लाल रक्त कोशिकाओं में पाया जाने वाला एक प्रोटीन है जो पूरे शरीर में ऑक्सीजन ले जाता है।",
        "WBC Count": "श्वेत रक्त कोशिका गिनती संक्रमण से लड़ने वाली कोशिकाओं का अनुमानित माप है।",
        "RBC Count": "लाल रक्त कोशिका गिनती रक्त में ऑक्सीजन ले जाने वाली कोशिकाओं की संख्या है।",
        "Platelet Count": "प्लेटलेट्स वे कोशिकाएँ हैं जो खून बहने पर रक्त को जमने में मदद करती हैं।",
        "Hematocrit": "हीमैटोक्रिट रक्त का वह हिस्सा है जो लाल रक्त कोशिकाओं से बना होता है।",
        "Fasting Blood Glucose": "उपवास रक्त शर्करा रात भर कुछ न खाने के बाद रक्त में शर्करा का स्तर है।",
        "Random Blood Glucose": "यादृच्छिक रक्त शर्करा नमूना लेते समय रक्त में शर्करा का स्तर है।",
        "Postprandial Blood Sugar": "भोजन के बाद रक्त शर्करा भोजन के लगभग दो घंटे बाद रक्त में शर्करा का स्तर है।",
        "HbA1c": "HbA1c पिछले लगभग दो से तीन महीनों के औसत रक्त शर्करा स्तर को दर्शाता है।",
        "Total Cholesterol": "कुल कोलेस्ट्रॉल रक्त में कोलेस्ट्रॉल की कुल मात्रा है।",
        "HDL Cholesterol": "HDL कोलेस्ट्रॉल को 'अच्छा' कोलेस्ट्रॉल कहा जाता है क्योंकि यह कोलेस्ट्रॉल को धमनियों से दूर ले जाता है।",
        "LDL Cholesterol": "LDL कोलेस्ट्रॉल को 'बुरा' कोलेस्ट्रॉल कहा जाता है क्योंकि इसका उच्च स्तर धमनियों में वसा जमने से जुड़ा होता है।",
        "Triglycerides": "ट्राइग्लिसराइड्स रक्त में पाया जाने वाला एक प्रकार का वसा है, जो खाने के बाद अक्सर अधिक होता है।",
        "Creatinine": "क्रिएटिनिन एक अपशिष्ट पदार्थ है जिसे गुर्दे रक्त से छानते हैं।",
        "Urea": "यूरिया प्रोटीन से बनने वाला अपशिष्ट पदार्थ है जिसे गुर्दे साफ़ करते हैं।",
        "Uric Acid": "यूरिक एसिड एक अपशिष्ट पदार्थ है जो बहुत अधिक होने पर जोड़ों में क्रिस्टल बना सकता है।",
        "ALT (SGPT)": "ALT मुख्य रूप से यकृत में पाया जाने वाला एक एंजाइम है, इसलिए इसे यकृत का संकेतक माना जाता है।",
        "AST (SGOT)": "AST यकृत और अन्य ऊतकों में पाया जाने वाला एक एंजाइम है, इसलिए इसे यकृत का संकेतक माना जाता है।",
        "Total Bilirubin": "बिलीरुबिन टूटे हुए लाल रक्त कोशिकाओं से बनने वाला वर्णक है जिसे यकृत संसाधित करता है।",
        "Albumin": "एल्बुमिन रक्त में मुख्य प्रोटीन है, जो यकृत द्वारा बनाया जाता है।",
        "Sodium": "सोडियम एक नमक है जो शरीर में द्रव संतुलन बनाए रखने में मदद करता है।",
        "Potassium": "पोटैशियम मांसपेशियों और हृदय के लिए महत्वपूर्ण नमक है।",
        "Calcium": "कैल्शियम हड्डियों, मांसपेशियों और नसों के लिए महत्वपूर्ण खनिज है।",
        "Vitamin D": "विटामिन D शरीर को हड्डियों के लिए कैल्शियम अवशोषित करने में मदद करता है; यह धूप और भोजन से मिलता है।",
        "TSH": "TSH वह हार्मोन है जो थायरॉयड ग्रंथि को बताता है कि कितना थायरॉयड हार्मोन बनाना है।",
        "CRP": "CRP शरीर में सूजन का एक संकेतक है।",
        "ESR": "ESR मापता है कि लाल रक्त कोशिकाएँ कितनी तेज़ी से बैठती हैं; सूजन होने पर यह बढ़ता है।",
    },
    "te": {
        "Hemoglobin": "హీమోగ్లోబిన్ అనేది ఎర్ర రక్త కణాలలో ఉండే ఒక ప్రోటీన్; ఇది శరీరమంతా ఆక్సిజన్‌ను మోస్తుంది.",
        "WBC Count": "తెల్ల రక్త కణాల సంఖ్య అనేది ఇన్ఫెక్షన్‌తో పోరాడే కణాల సుమారు కొలత.",
        "RBC Count": "ఎర్ర రక్త కణాల సంఖ్య అనేది రక్తంలో ఆక్సిజన్‌ను మోసే కణాల సంఖ్య.",
        "Platelet Count": "ప్లేట్‌లెట్లు అనేవి రక్తస్రావం అయినప్పుడు రక్తం గడ్డకట్టడానికి సహాయపడే కణాలు.",
        "Hematocrit": "హెమటోక్రిట్ అనేది రక్తంలో ఎర్ర రక్త కణాలతో ఏర్పడిన వాటా.",
        "Fasting Blood Glucose": "ఉపవాస రక్త చక్కెర అనేది రాత్రంతా ఏమీ తినకుండా ఉన్న తర్వాత రక్తంలో చక్కెర స్థాయి.",
        "Random Blood Glucose": "యాదృచ్ఛిక రక్త చక్కెర అనేది నమూనా తీసిన సమయంలో రక్తంలో చక్కెర స్థాయి.",
        "Postprandial Blood Sugar": "భోజనం తర్వాత రక్త చక్కెర అనేది తిన్న సుమారు రెండు గంటల తర్వాత రక్తంలో చక్కెర స్థాయి.",
        "HbA1c": "HbA1c అనేది గత రెండు నుండి మూడు నెలల సగటు రక్త చక్కెర స్థాయిని చూపుతుంది.",
        "Total Cholesterol": "మొత్తం కొలెస్ట్రాల్ అనేది రక్తంలో కొలెస్ట్రాల్ మొత్తం పరిమాణం.",
        "HDL Cholesterol": "HDL కొలెస్ట్రాల్‌ను 'మంచి' కొలెస్ట్రాల్ అంటారు, ఎందుకంటే ఇది కొలెస్ట్రాల్‌ను ధమనుల నుండి దూరంగా తీసుకువెళుతుంది.",
        "LDL Cholesterol": "LDL కొలెస్ట్రాల్‌ను 'చెడు' కొలెస్ట్రాల్ అంటారు, ఎందుకంటే దీని అధిక స్థాయిలు ధమనులలో కొవ్వు పేరుకుపోవడంతో ముడిపడి ఉంటాయి.",
        "Triglycerides": "ట్రైగ్లిజరైడ్లు అనేవి రక్తంలో ఉండే ఒక రకమైన కొవ్వు, తిన్న తర్వాత తరచుగా ఎక్కువగా ఉంటాయి.",
        "Creatinine": "క్రియేటినిన్ అనేది మూత్రపిండాలు రక్తం నుండి వడపోసే వ్యర్థ పదార్థం.",
        "Urea": "యూరియా అనేది ప్రోటీన్ నుండి వచ్చే వ్యర్థ పదార్థం; మూత్రపిండాలు దీనిని తొలగిస్తాయి.",
        "Uric Acid": "యూరిక్ యాసిడ్ అనేది చాలా ఎక్కువగా ఉన్నప్పుడు కీళ్లలో స్ఫటికాలను ఏర్పరచగల వ్యర్థ పదార్థం.",
        "ALT (SGPT)": "ALT అనేది ఎక్కువగా కాలేయంలో కనిపించే ఒక ఎంజైమ్; దీనిని కాలేయ సూచికగా ఉపయోగిస్తారు.",
        "AST (SGOT)": "AST అనేది కాలేయం మరియు ఇతర కణజాలాలలో కనిపించే ఒక ఎంజైమ్; దీనిని కాలేయ సూచికగా ఉపయోగిస్తారు.",
        "Total Bilirubin": "బిలిరుబిన్ అనేది విరిగిన ఎర్ర రక్త కణాల నుండి వచ్చే వర్ణద్రవ్యం; కాలేయం దీనిని ప్రాసెస్ చేస్తుంది.",
        "Albumin": "అల్బుమిన్ అనేది రక్తంలో ప్రధాన ప్రోటీన్; కాలేయం దీనిని తయారు చేస్తుంది.",
        "Sodium": "సోడియం అనేది శరీరంలో ద్రవ సమతుల్యతను కాపాడుకోవడంలో సహాయపడే లవణం.",
        "Potassium": "పొటాషియం అనేది కండరాలు మరియు గుండెకు ముఖ్యమైన లవణం.",
        "Calcium": "కాల్షియం అనేది ఎముకలు, కండరాలు మరియు నరాలకు ముఖ్యమైన ఖనిజం.",
        "Vitamin D": "విటమిన్ D శరీరం ఎముకల కోసం కాల్షియంను గ్రహించడంలో సహాయపడుతుంది; ఇది సూర్యకాంతి మరియు ఆహారం నుండి లభిస్తుంది.",
        "TSH": "TSH అనేది థైరాయిడ్ గ్రంథి ఎంత థైరాయిడ్ హార్మోన్ తయారు చేయాలో చెప్పే హార్మోన్.",
        "CRP": "CRP అనేది శరీరంలో వాపును సూచించే గుర్తు.",
        "ESR": "ESR అనేది ఎర్ర రక్త కణాలు ఎంత వేగంగా స్థిరపడతాయో కొలుస్తుంది; వాపు ఉన్నప్పుడు ఇది పెరుగుతుంది.",
    },
}


def _plain_sentence(parameter: str, lang: str) -> str:
    """One plain sentence about a test, in the reply language. English
    uses the full _PLAIN table; Tamil/Hindi/Telugu use the translated
    table for the common tests and a generic line for the rest."""
    if lang == "en":
        return _PLAIN.get(
            parameter,
            "This is one of the values on your report; the usual range is shown next to it.")
    return _PLAIN_ML.get(lang, {}).get(parameter) or t("explain_generic", lang)


def explain_report(results, qualitative=None, lang="en"):
    """A full plain-language walkthrough of the latest analysed report:
    flagged values first (one line each: value, range, status, one plain
    sentence about what the test is), then the normal values in one short
    line, then the qualitative findings, ending with the disclaimer.
    The whole reply is in one language (``lang``) — headings, statuses
    and the plain sentences; lab test names stay in English, as on the
    report itself."""
    lang = lang if lang in ("en", "ta", "hi", "te") else "en"
    qualitative = qualitative or []
    if not results and not qualitative:
        return t("explain_no_report", lang)
    lines = [t("explain_intro", lang)]
    flagged = [r for r in results if r.get("status") in FLAGGED_STATUSES]
    normal = [r for r in results if r.get("status") == "Normal"]
    other = [r for r in results
             if r.get("status") not in FLAGGED_STATUSES and r.get("status") != "Normal"]
    if flagged:
        lines.append(f"\n⚠ {t('explain_flagged', lang).format(n=len(flagged))}")
        for r in flagged:
            value = f"{r['value']:g}" if isinstance(r.get("value"), (int, float)) else str(r.get("value"))
            ref = r.get("reference_range", "not provided")
            plain = _plain_sentence(r["parameter"], lang)
            lines.append(f"• {r['parameter']}: {value} {r.get('unit', '')} — "
                         f"{status_word(r['status'], lang)} "
                         f"({t('explain_usual_range', lang)} {ref}). {plain}")
    if normal:
        items = ", ".join(
            f"{r['parameter']} {r['value']:g}" if isinstance(r.get("value"), (int, float))
            else f"{r['parameter']} {r.get('value')}" for r in normal)
        lines.append(f"\n✅ {t('explain_in_range', lang)} {items}.")
    if other:
        items = ", ".join(
            f"{r['parameter']} {r['value']:g} ({status_word(r['status'], lang)})"
            if isinstance(r.get("value"), (int, float))
            else f"{r['parameter']} {r.get('value')} ({status_word(r['status'], lang)})"
            for r in other)
        lines.append(f"\n• {t('explain_not_assessed', lang)} {items}.")
    if qualitative:
        items = ", ".join(
            f"{q['parameter']} {q['value_text']} "
            f"({status_word(q['status'], lang)}; {t('normally', lang)} "
            f"{q.get('reference') or qualitative_reference(q.get('parameter', ''))})"
            for q in qualitative)
        lines.append(f"\n{t('explain_other', lang)} {items}.")
    lines.append(f"\n{t('summary_disclaimer', lang)}")
    return "\n".join(lines)


# ------------------------------------------------------- web lookup (no key)

_DDG_URL = "https://api.duckduckgo.com/"
_WIKI_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/"
_WEB_TIMEOUT = 8


def _demo_web_answers():
    """Offline demo hook, used only for the screenshot run on this VM
    (which has no internet): when the env var MEDISCAN_DEMO_WEB points
    at a JSON file, canned answers are served from it instead of the
    live web. The file maps a query substring to
    {"text": ..., "source": ..., "url": ...}. Never set in normal use,
    and the demo file is never shipped in the zip."""
    path = os.environ.get("MEDISCAN_DEMO_WEB")
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def web_lookup(query: str, http_get=None):
    """Free keyless web lookup for a general health question.

    Returns a dict: {"status": "ok", "text": ..., "source": ...,
    "url": ...} on a hit; {"status": "not_found"} when both sources
    have nothing; {"status": "offline"} when the network cannot be
    reached. Never raises, never hangs (8s timeout). ``http_get`` is
    injected by the tests so no live network is needed there.
    """
    demo = _demo_web_answers()
    if demo:
        for needle, answer in demo.items():
            if needle.lower() in query.lower():
                return {"status": "ok", "text": answer["text"],
                        "source": answer.get("source", "Demo answer"),
                        "url": answer.get("url", "")}
        return {"status": "not_found"}
    get = http_get or requests.get
    try:
        resp = get(_DDG_URL, params={"q": query, "format": "json",
                                     "no_html": "1", "skip_disambig": "1"},
                   timeout=_WEB_TIMEOUT)
        data = resp.json()
        abstract = (data.get("AbstractText") or "").strip()
        if abstract:
            return {"status": "ok", "text": abstract,
                    "source": data.get("AbstractSource") or "DuckDuckGo",
                    "url": data.get("AbstractURL") or
                    f"https://duckduckgo.com/?q={requests.utils.quote(query)}"}
    except (requests.RequestException, ValueError):
        return {"status": "offline"}
    # DuckDuckGo had nothing — try the Wikipedia summary.
    title = re.sub(r"^(what|why|how|when|where)\s+(is|are|does|do|did|is|was|were)\s+",
                   "", query.strip().rstrip("?"), flags=re.I)
    title = re.sub(r"\s+(mean|means)\s*$", "", title, flags=re.I).strip()
    title = re.sub(r"^(define|explain|tell me about)\s+", "", title, flags=re.I).strip()
    if not title:
        return {"status": "not_found"}
    try:
        resp = get(_WIKI_URL + requests.utils.quote(title.replace(" ", "_")),
                   timeout=_WEB_TIMEOUT,
                   headers={"User-Agent": "MediScanAI/1.0 (educational prototype)"})
        if resp.status_code == 200:
            data = resp.json()
            extract = (data.get("extract") or "").strip()
            if extract:
                page_url = ""
                try:
                    page_url = data["content_urls"]["desktop"]["page"]
                except (KeyError, TypeError):
                    page_url = ""
                return {"status": "ok", "text": extract[:600],
                        "source": "Wikipedia", "url": page_url}
        return {"status": "not_found"}
    except (requests.RequestException, ValueError):
        return {"status": "offline"}


# ------------------------------------------- fetch details (Pro 16)
# MediX fetches details for EVERY user demand, not only questions.
# Google itself cannot be scraped (blocked, and against its terms),
# so Google details come through Google's own APIs:
#   1. Gemini with Google Search grounding (in llm_answer below) when
#      the owner has set a Gemini key — answers fetched from Google
#      with source links.
#   2. Google Custom Search JSON API when the owner sets
#      GOOGLE_SEARCH_API_KEY + GOOGLE_SEARCH_CX (Streamlit Secrets).
#   3. Keyless fetch for everyone: DuckDuckGo instant answer /
#      Wikipedia (web_lookup above), then DuckDuckGo HTML results
#      with the top page fetched and its readable text extracted.

_GOOGLE_CSE_URL = "https://www.googleapis.com/customsearch/v1"
_DDG_HTML_URL = "https://html.duckduckgo.com/html/"


def google_fetch(query: str, http_get=None):
    """Fetch details from Google via the Custom Search JSON API.
    Returns the same dict shape as web_lookup, or None when Google
    search is not configured (no key/CX in the environment)."""
    api_key = os.environ.get("GOOGLE_SEARCH_API_KEY", "").strip()
    cx = os.environ.get("GOOGLE_SEARCH_CX", "").strip()
    if not api_key or not cx:
        return None
    get = http_get or requests.get
    try:
        resp = get(_GOOGLE_CSE_URL,
                   params={"key": api_key, "cx": cx, "q": query, "num": 3},
                   timeout=_WEB_TIMEOUT)
        if resp.status_code != 200:
            return {"status": "not_found"}
        items = resp.json().get("items") or []
        if not items:
            return {"status": "not_found"}
        lines, links = [], []
        for item in items[:3]:
            title = (item.get("title") or "").strip()
            snippet = re.sub(r"\s+", " ", item.get("snippet") or "").strip()
            link = (item.get("link") or "").strip()
            if snippet:
                lines.append(f"• {title}: {snippet}" if title else f"• {snippet}")
            if link:
                links.append(link)
        if not lines:
            return {"status": "not_found"}
        return {"status": "ok", "text": "\n".join(lines),
                "source": "Google", "url": links[0] if links else "",
                "links": links}
    except (requests.RequestException, ValueError):
        return {"status": "offline"}


def _extract_page_text(html: str, limit: int = 900) -> str:
    """Readable text from a fetched page: drop scripts/styles/tags,
    keep the first substantial paragraphs. Never raises."""
    text = re.sub(r"(?is)<(script|style|noscript|header|footer|nav)[^>]*>.*?</\1>",
                  " ", html or "")
    paras = re.findall(r"(?is)<p[^>]*>(.*?)</p>", text)
    cleaned = []
    for para in paras:
        plain = re.sub(r"<[^>]+>", " ", para)
        plain = re.sub(r"\s+", " ", plain).strip()
        plain = (plain.replace("&amp;", "&").replace("&lt;", "<")
                 .replace("&gt;", ">").replace("&quot;", '"')
                 .replace("&#39;", "'").replace("&nbsp;", " "))
        if len(plain) >= 80:
            cleaned.append(plain)
    return " ".join(cleaned)[:limit].strip()


def _ddg_html_fetch(query: str, http_get=None):
    """DuckDuckGo HTML results: take the top result, fetch its page
    and extract readable details. Same dict shape as web_lookup."""
    get = http_get or requests.get
    try:
        resp = get(_DDG_HTML_URL, params={"q": query},
                   timeout=_WEB_TIMEOUT,
                   headers={"User-Agent": "Mozilla/5.0 (MediScanAI)"})
        html = resp.text or ""
    except (requests.RequestException, ValueError, AttributeError):
        return {"status": "offline"}
    # Result links look like //duckduckgo.com/l/?uddg=<encoded-url>&...
    links = re.findall(r'class="result__a"[^>]*href="([^"]+)"', html)
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html, re.S)
    urls = []
    for link in links:
        m = re.search(r"uddg=([^&]+)", link)
        url = requests.utils.unquote(m.group(1)) if m else link
        if url.startswith("http"):
            urls.append(url)
    if not urls:
        return {"status": "not_found"}
    snippet = ""
    if snippets:
        snippet = re.sub(r"<[^>]+>", " ", snippets[0])
        snippet = re.sub(r"\s+", " ", snippet).strip()
    # Fetch the top page for real details; fall back to the snippet.
    try:
        page = get(urls[0], timeout=_WEB_TIMEOUT,
                   headers={"User-Agent": "Mozilla/5.0 (MediScanAI)"})
        details = _extract_page_text(page.text or "")
    except (requests.RequestException, ValueError, AttributeError):
        details = ""
    text = details or snippet
    if not text:
        return {"status": "not_found"}
    host = re.sub(r"^https?://(www\.)?", "", urls[0]).split("/")[0]
    return {"status": "ok", "text": text, "source": host,
            "url": urls[0], "links": urls[:3]}


def fetch_details(query: str, http_get=None):
    """Fetch details for any user demand. Order: Google (Custom
    Search, when configured) -> DuckDuckGo/Wikipedia instant ->
    DuckDuckGo results with the top page fetched. Returns the
    web_lookup dict shape; "offline" only when nothing could be
    reached at all."""
    google = google_fetch(query, http_get=http_get)
    if google and google["status"] == "ok":
        return google
    web = web_lookup(query, http_get=http_get)
    if web["status"] == "ok":
        return web
    deep = _ddg_html_fetch(query, http_get=http_get)
    if deep["status"] == "ok":
        return deep
    if "offline" in (web["status"], deep["status"]) or \
            (google and google["status"] == "offline"):
        return {"status": "offline"}
    return {"status": "not_found"}


# ------------------------------------------------------- optional LLM (key)

_LLM_TIMEOUT = 15
_LLM_MODELS = ("gemini-2.0-flash", "gemini-1.5-flash")
_SYSTEM_PROMPT = (
    "You are MediX, a helpful assistant inside the MediScan AI app. "
    "Explain laboratory terms and general health information in plain, "
    "short words, in the user's language. Never diagnose, never prescribe "
    "medicine or doses, and never say what a specific person's result "
    "means for them — suggest discussing results with a clinician. "
    "Keep answers short. "
    # Pro 16: MediX is given ALL the app information — every page,
    # feature and all 63 parameters with normal ranges — so it can
    # answer any demand about the app or a test without guessing.
    + app_knowledge_summary()
)

# Plain, specific reason for every LLM failure, in the reply language.
# The messages never contain the key, a URL, or a raw exception (an
# exception string can carry the request URL, which carries the key).
_LLM_ERROR_MESSAGES = {
    "en": {
        "unauthorized": "Google rejected this key. Check you copied the whole key, and in Google AI Studio open the key and set API restrictions to 'None' (a restricted key fails here).",
        "model-not-found": "That Gemini model is not available for this key — the app owner should check the key set in Streamlit Secrets (MEDIX_API_KEY).",
        "bad-request": "Google rejected the request. Check the key was copied whole, with no extra spaces or quotes. If it still fails, open Google Cloud Console → APIs & Services → Credentials, open this key, and under API restrictions make sure 'Gemini API' is ticked (bind a service account if it asks) — a key whose project blocks the Gemini API fails exactly like this.",
        "timeout": "MediScan could not reach Google in time — check the internet connection and try again.",
        "offline": "MediScan could not reach Google — check the internet connection.",
        "quota": "The free key's limit was reached for now — try again later.",
        "no-answer": "Google answered but returned no text for this question.",
        "request-failed": "Google did not answer the request — check the internet connection and try again.",
        "no-key": "No MediX AI key is saved.",
    },
    "ta": {
        "unauthorized": "Google இந்த சாவியை நிராகரித்தது. முழு சாவியையும் நகலெடுத்தீர்களா எனச் சரிபார்த்து, Google AI Studio-வில் சாவியைத் திறந்து API restrictions-ஐ 'None' என அமைக்கவும் (கட்டுப்பாடு உள்ள சாவி இங்கு வேலை செய்யாது).",
        "model-not-found": "இந்த Gemini மாதிரி இந்த சாவிக்கு கிடைக்கவில்லை — செயலி உரிமையாளர் Streamlit Secrets-இல் (MEDIX_API_KEY) அமைத்த சாவியைச் சரிபார்க்க வேண்டும்.",
        "bad-request": "Google கோரிக்கையை நிராகரித்தது. சாவி முழுமையாக நகலெடுக்கப்பட்டதா எனச் சரிபார்க்கவும், கூடுதல் இடைவெளிகள் அல்லது மேற்கோள் குறிகள் இல்லாமல். அப்படியும் தோல்வியடைந்தால், Google Cloud Console → APIs & Services → Credentials-ஐத் திறந்து, இந்த சாவியைத் திறந்து, API restrictions-இல் 'Gemini API' தேர்ந்தெடுக்கப்பட்டுள்ளதா என உறுதிப்படுத்தவும் (கேட்டால் service account-ஐ இணைக்கவும்) — Gemini API-ஐத் தடுக்கும் திட்டத்தின் சாவி இப்படித்தான் தோல்வியடையும்.",
        "timeout": "MediScan-ஆல் Google-ஐ நேரத்தில் அணுக முடியவில்லை — இணைய இணைப்பைச் சரிபார்த்து மீண்டும் முயற்சிக்கவும்.",
        "offline": "MediScan-ஆல் Google-ஐ அணுக முடியவில்லை — இணைய இணைப்பைச் சரிபார்க்கவும்.",
        "quota": "இலவச சாவியின் வரம்பு இப்போதைக்கு நிறைவடைந்தது — பின்னர் மீண்டும் முயற்சிக்கவும்.",
        "no-answer": "Google பதிலளித்தது, ஆனால் இந்தக் கேள்விக்கு எந்த உரையும் திரும்பவில்லை.",
        "request-failed": "Google கோரிக்கைக்கு பதிலளிக்கவில்லை — இணைய இணைப்பைச் சரிபார்த்து மீண்டும் முயற்சிக்கவும்.",
        "no-key": "MediX AI சாவி எதுவும் சேமிக்கப்படவில்லை.",
    },
    "hi": {
        "unauthorized": "Google ने इस कुंजी को अस्वीकार कर दिया। जाँचें कि आपने पूरी कुंजी कॉपी की है, और Google AI Studio में कुंजी खोलकर API restrictions को 'None' पर सेट करें (प्रतिबंधित कुंजी यहाँ काम नहीं करती)।",
        "model-not-found": "यह Gemini मॉडल इस कुंजी के लिए उपलब्ध नहीं है — ऐप मालिक को Streamlit Secrets (MEDIX_API_KEY) में सेट कुंजी जाँचनी चाहिए।",
        "bad-request": "Google ने अनुरोध अस्वीकार कर दिया। जाँचें कि कुंजी पूरी कॉपी हुई है, बिना अतिरिक्त रिक्त स्थान या उद्धरण चिह्नों के। फिर भी विफल हो तो Google Cloud Console → APIs & Services → Credentials खोलें, यह कुंजी खोलें, और API restrictions में सुनिश्चित करें कि 'Gemini API' चुना हुआ है (माँगे तो service account जोड़ें) — जिस project में Gemini API अवरुद्ध है, उसकी कुंजी ठीक ऐसे ही विफल होती है।",
        "timeout": "MediScan समय पर Google तक नहीं पहुँच पाया — इंटरनेट कनेक्शन जाँचें और फिर से प्रयास करें।",
        "offline": "MediScan Google तक नहीं पहुँच पाया — इंटरनेट कनेक्शन जाँचें।",
        "quota": "मुफ़्त कुंजी की सीमा अभी के लिए पूरी हो गई है — बाद में फिर से प्रयास करें।",
        "no-answer": "Google ने उत्तर दिया, लेकिन इस प्रश्न के लिए कोई पाठ नहीं लौटा।",
        "request-failed": "Google ने अनुरोध का उत्तर नहीं दिया — इंटरनेट कनेक्शन जाँचें और फिर से प्रयास करें।",
        "no-key": "कोई MediX AI कुंजी सहेजी नहीं गई है।",
    },
    "te": {
        "unauthorized": "Google ఈ కీని తిరస్కరించింది. మీరు పూర్తి కీని కాపీ చేశారో లేదో తనిఖీ చేసి, Google AI Studioలో కీని తెరిచి API restrictionsను 'None'గా సెట్ చేయండి (పరిమితి ఉన్న కీ ఇక్కడ పని చేయదు).",
        "model-not-found": "ఈ Gemini మోడల్ ఈ కీకి అందుబాటులో లేదు — యాప్ యజమాని Streamlit Secrets (MEDIX_API_KEY)లో సెట్ చేసిన కీని తనిఖీ చేయాలి.",
        "bad-request": "Google అభ్యర్థనను తిరస్కరించింది. కీ పూర్తిగా కాపీ అయ్యిందో, అదనపు ఖాళీలు లేదా కొటేషన్ గుర్తులు లేకుండా ఉన్నాయో తనిఖీ చేయండి. అయినా విఫలమైతే, Google Cloud Console → APIs & Services → Credentials తెరిచి, ఈ కీని తెరిచి, API restrictionsలో 'Gemini API' ఎంచుకున్నారో లేదో నిర్ధారించుకోండి (అడిగితే service accountను కలపండి) — Gemini APIని అడ్డుకునే project కీ సరిగ్గా ఇలాగే విఫలమవుతుంది.",
        "timeout": "MediScan సమయానికి Googleను చేరుకోలేకపోయింది — ఇంటర్నెట్ కనెక్షన్‌ను తనిఖీ చేసి మళ్లీ ప్రయత్నించండి.",
        "offline": "MediScan Googleను చేరుకోలేకపోయింది — ఇంటర్నెట్ కనెక్షన్‌ను తనిఖీ చేయండి.",
        "quota": "ఉచిత కీ పరిమితి ప్రస్తుతానికి చేరుకుంది — తర్వాత మళ్లీ ప్రయత్నించండి.",
        "no-answer": "Google సమాధానం ఇచ్చింది, కానీ ఈ ప్రశ్నకు ఎటువంటి వచనం తిరిగి రాలేదు.",
        "request-failed": "Google అభ్యర్థనకు సమాధానం ఇవ్వలేదు — ఇంటర్నెట్ కనెక్షన్‌ను తనిఖీ చేసి మళ్లీ ప్రయత్నించండి.",
        "no-key": "MediX AI కీ ఏదీ సేవ్ చేయబడలేదు.",
    },
}


def llm_error_message(error: str, lang: str = "en") -> str:
    """The plain reason for an LLM error code, in the reply language
    (see _LLM_ERROR_MESSAGES)."""
    msgs = _LLM_ERROR_MESSAGES.get(lang) or _LLM_ERROR_MESSAGES["en"]
    return msgs.get(error, msgs["request-failed"])


def _classify_llm_status(status: int) -> str:
    """An HTTP status from Google/OpenAI -> a short error code."""
    if status in (401, 403):
        return "unauthorized"
    if status == 404:
        return "model-not-found"
    if status == 400:
        return "bad-request"
    if status == 429:
        return "quota"
    return "request-failed"


def _extract_openai_text(payload: dict):
    """The answer text from an OpenAI chat-completions payload, or None
    when the payload has no usable answer (a 200 with no choices)."""
    try:
        text = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None
    return text.strip() or None


def _extract_gemini_text(payload: dict):
    """The answer text from a Gemini generateContent payload, or None
    when the payload has no usable answer (a 200 with no candidates —
    e.g. the reply was blocked — used to crash into 'request-failed')."""
    try:
        parts = payload["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError):
        return None
    return "".join(p.get("text", "") for p in parts).strip() or None


def _extract_grounding_sources(payload: dict):
    """Source links from a Google-Search-grounded Gemini reply
    (groundingMetadata.groundingChunks), as (title, uri) pairs."""
    try:
        chunks = payload["candidates"][0]["groundingMetadata"]["groundingChunks"]
    except (KeyError, IndexError, TypeError):
        return []
    sources = []
    for chunk in chunks or []:
        web = (chunk or {}).get("web") or {}
        uri = (web.get("uri") or "").strip()
        if uri:
            sources.append(((web.get("title") or uri).strip(), uri))
    return sources[:3]


def list_gemini_models(http_get=None):
    """(models, error): the short model ids this key can actually use,
    read from the LIVE /v1beta/models list (only models whose
    supportedGenerationMethods include generateContent). error is None
    on success, else a short code ('no-key', 'unauthorized',
    'bad-request', 'quota', 'timeout', 'offline', 'request-failed').
    Never raises, never puts the key in any message.

    Key transport (Pro 11): the Gemini key travels ONLY in the
    ``x-goog-api-key`` request header — never as a ``?key=`` URL
    parameter (URLs get logged) and never as an ``Authorization:
    Bearer`` token (Google returns 401 API_KEY_SERVICE_BLOCKED for
    the new "AQ." keys sent that way). AI Studio now issues keys
    starting "AQ." as well as the older "AIza" keys; both are real
    keys and both go in this header.

    Why live: the Pro 8 bug was that a key can pass the models-list
    check (200) while generateContent 404s on every hard-coded model —
    the list alone proves the key is valid, not that any model is
    available to it. The answer call below therefore only tries models
    this list actually returns.
    """
    key = load_medix_key()
    if not key:
        return [], "no-key"
    get = http_get or requests.get
    try:
        resp = get("https://generativelanguage.googleapis.com/v1beta/models",
                   headers={"x-goog-api-key": key}, timeout=10)
    except requests.Timeout:
        return [], "timeout"
    except requests.ConnectionError:
        return [], "offline"
    except requests.RequestException:
        return [], "request-failed"
    if resp.status_code != 200:
        return [], _classify_llm_status(resp.status_code)
    try:
        data = resp.json()
    except ValueError:
        return [], "request-failed"
    models = []
    for m in data.get("models", []):
        name = m.get("name", "")
        if not name.startswith("models/"):
            continue
        if "generateContent" in (m.get("supportedGenerationMethods") or []):
            models.append(name[len("models/"):])
    return models, None


def _pick_gemini_models(live_models):
    """Order the live models: the preferred flash models first (in
    that order), then every other generateContent model in list order."""
    picked = [m for m in _LLM_MODELS if m in live_models]
    for m in live_models:
        if m not in picked:
            picked.append(m)
    return picked


def llm_answer(question: str, lang: str = "en", http_post=None, http_get=None,
               context: str = ""):
    """Ask the user's own LLM key (Gemini, or OpenAI when the key starts
    with 'sk-'). Returns (text, error): text is None when there is no
    key or the call failed; error is None on success, else a short
    reason ('no-key', 'unauthorized', 'model-not-found', 'bad-request',
    'timeout', 'offline', 'quota', 'no-answer', 'request-failed').
    Never raises, and never puts the key or a raw exception into any
    message. For Gemini the models are picked from the LIVE models
    list (see list_gemini_models) — a 404 on one model tries the next
    live model, and when the list itself fails its error is reported.

    Pro 16: Gemini answers are fetched from Google — the request
    carries the google_search grounding tool, so Gemini searches
    Google and the reply cites its sources. If a model rejects the
    grounding tool (400), the same model is retried plain once, so a
    grounding refusal never masks the real key error. ``context``
    carries the user's latest results so MediX knows their report."""
    key = load_medix_key()
    if not key:
        return None, "no-key"
    post = http_post or requests.post
    lang_name = {"en": "English", "ta": "Tamil", "hi": "Hindi", "te": "Telugu"}.get(lang, "English")
    system = _SYSTEM_PROMPT + f" Answer in {lang_name}."
    if context:
        system += (" The user's latest analysed report (use it when "
                   f"relevant, never diagnose from it): {context}")
    try:
        if key.startswith("sk-"):
            resp = post("https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {key}",
                                 "Content-Type": "application/json"},
                        json={"model": "gpt-4o-mini",
                              "messages": [{"role": "system", "content": system},
                                           {"role": "user", "content": question}],
                              "temperature": 0.3, "max_tokens": 400},
                        timeout=_LLM_TIMEOUT)
            if resp.status_code != 200:
                return None, _classify_llm_status(resp.status_code)
            text = _extract_openai_text(resp.json())
            return (text, None) if text else (None, "no-answer")
        live, list_error = list_gemini_models(http_get=http_get)
        if list_error:
            return None, list_error
        candidates = _pick_gemini_models(live)
        if not candidates:
            return None, "model-not-found"
        for model in candidates:
            url = ("https://generativelanguage.googleapis.com/v1beta/models/"
                   f"{model}:generateContent")
            headers = {"x-goog-api-key": key,
                       "Content-Type": "application/json"}
            base = {"system_instruction": {"parts": [{"text": system}]},
                    "contents": [{"parts": [{"text": question}]}]}
            # Fetch from Google first: google_search grounding.
            resp = post(url, headers=headers,
                        json={**base, "tools": [{"google_search": {}}]},
                        timeout=_LLM_TIMEOUT)
            if resp.status_code == 400:
                # Grounding refused (older model / key restriction):
                # retry plain so the real error, if any, still shows.
                resp = post(url, headers=headers, json=base,
                            timeout=_LLM_TIMEOUT)
            if resp.status_code == 404:
                continue  # this model is not available for this key — try the next
            if resp.status_code != 200:
                return None, _classify_llm_status(resp.status_code)
            payload = resp.json()
            text = _extract_gemini_text(payload)
            if not text:
                return None, "no-answer"
            sources = _extract_grounding_sources(payload)
            if sources:
                text += "\n\nSources (Google): " + "; ".join(
                    f"{title} — {uri}" for title, uri in sources)
            return text, None
        return None, "model-not-found"
    except requests.Timeout:
        return None, "timeout"
    except requests.ConnectionError:
        return None, "offline"
    except (requests.RequestException, ValueError):
        return None, "request-failed"


def test_medix_key(http_get=None, http_post=None):
    """Check whether the saved key works — with a REAL minimal call,
    not just the models list. For Gemini it asks a live-discovered
    model to answer "Say OK" (one line); for OpenAI it makes a tiny
    chat completion (max_tokens 5). Returns (ok, message): ok is True
    only when the model actually answers; otherwise False with the
    plain reason from llm_error_message(). The key never appears in
    the message. ``http_get`` / ``http_post`` are injected by the
    tests.

    Pro 8 tested only GET /v1beta/models, which returns 200 for a
    valid key even when generateContent 404s on every model — that is
    exactly the contradiction the user saw (Settings said "Key works"
    while the chat said the model is not available)."""
    key = load_medix_key()
    if not key:
        return False, "No key is saved yet. Paste a key in Settings first."
    post = http_post or requests.post
    try:
        if key.startswith("sk-"):
            resp = post("https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {key}",
                                 "Content-Type": "application/json"},
                        json={"model": "gpt-4o-mini",
                              "messages": [{"role": "user", "content": "Say OK"}],
                              "max_tokens": 5},
                        timeout=10)
            if resp.status_code == 200:
                if _extract_openai_text(resp.json()):
                    return True, "Key works — MediX can use OpenAI."
                return False, llm_error_message("no-answer")
            return False, llm_error_message(_classify_llm_status(resp.status_code))
        live, list_error = list_gemini_models(http_get=http_get)
        if list_error:
            return False, llm_error_message(list_error)
        candidates = _pick_gemini_models(live)
        if not candidates:
            return False, llm_error_message("model-not-found")
        for model in candidates:
            resp = post(
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent",
                headers={"x-goog-api-key": key,
                         "Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": "Say OK"}]}]},
                timeout=10)
            if resp.status_code == 404:
                continue
            if resp.status_code != 200:
                return False, llm_error_message(_classify_llm_status(resp.status_code))
            if _extract_gemini_text(resp.json()):
                return True, "Key works — MediX can use Gemini."
            return False, llm_error_message("no-answer")
        return False, llm_error_message("model-not-found")
    except requests.Timeout:
        return False, llm_error_message("timeout")
    except requests.ConnectionError:
        return False, llm_error_message("offline")
    except (requests.RequestException, ValueError):
        return False, llm_error_message("request-failed")


# ------------------------------------------------------- clear chat (Pro 8)

GREETING = ("Hello! I'm MediX. I can explain common lab terms and the "
            "values extracted by MediScan AI. I don't diagnose or prescribe.")


def clear_chat_history(state) -> None:
    """Empty the MediX conversation in ``state`` (a stand-in for
    st.session_state in the tests; the app passes st.session_state
    itself) and leave only the greeting, so the chat renders empty
    afterwards. Also clears the pending reminder, the last answer and
    the just-replied flag, so Dr. MediX goes back to idle. One tap is
    enough — chat history is just the conversation, not medical data."""
    state["medix_messages"] = [{"role": "assistant", "content": GREETING}]
    state["medix_pending_reminder"] = None
    state["last_medix_answer"] = ""
    state["last_medix_answer_lang"] = "en"
    state["medix_just_replied"] = False


# ------------------------------------------------------- intent routing

# --- Pro 9: help text in the user's own language, with examples in
# that language too. ---
_HELP_TEXT = {
    "en": (
        "Here's what I can do:\n"
        "• Set a reminder — try \"remind me to take my tablet at 8 pm\" or "
        "\"remind me every day at 7:30 am to take my medicine\".\n"
        "• Explain your report — try \"explain my report\".\n"
        "• Explain a lab term — try \"what is HbA1c\" or \"why is LDL bad\".\n"
        "• Ask anything about this app — pages, uploading, reminders, voice, your account.\n"
        "• Ask any health question or demand — I fetch the details from Google / the web and show the source.\n"
        "• With the owner's Gemini key set, my answers are fetched from Google Search directly.\n"
        "I don't diagnose or prescribe — please check results with a clinician."
    ),
    "ta": (
        "நான் இவற்றைச் செய்ய முடியும்:\n"
        "• நினைவூட்டல் அமைக்க — \"காலை 8 மணிக்கு மாத்திரை எடுக்க நினைவூட்டு\" என்று சொல்லுங்கள்.\n"
        "• உங்கள் அறிக்கையை விளக்க — \"என் அறிக்கையை விளக்கு\" என்று சொல்லுங்கள்.\n"
        "• ஆய்வகச் சொல்லை விளக்க — \"HbA1c என்றால் என்ன\" என்று கேளுங்கள்.\n"
        "• பொதுவான சுகாதாரக் கேள்வி — இணையத்தில் தேடிச் சொல்வேன், சாவி தேவையில்லை.\n"
        "• Settings-இல் உங்கள் AI சாவி இருந்தால், ChatGPT போல திறந்த கேள்விகளுக்கும் பதிலளிப்பேன்.\n"
        "நான் நோயறிதல் செய்யவோ மருந்து பரிந்துரைக்கவோ மாட்டேன் — முடிவுகளை மருத்துவரிடம் கலந்து ஆலோசிக்கவும்."
    ),
    "hi": (
        "मैं ये कर सकता हूँ:\n"
        "• अनुस्मारक सेट करना — \"सुबह 8 बजे दवा लेने के लिए याद दिलाओ\" कहें।\n"
        "• अपनी रिपोर्ट समझाना — \"मेरी रिपोर्ट समझाओ\" कहें।\n"
        "• लैब शब्द समझाना — \"HbA1c क्या है\" पूछें।\n"
        "• सामान्य स्वास्थ्य प्रश्न — मैं वेब पर खोजकर बताऊँगा, कुंजी की ज़रूरत नहीं।\n"
        "• Settings में आपकी AI कुंजी हो तो ChatGPT की तरह खुले सवालों के भी जवाब दूँगा।\n"
        "मैं निदान नहीं करता और दवा नहीं लिखता — परिणामों पर डॉक्टर से चर्चा करें।"
    ),
    "te": (
        "నేను ఇవి చేయగలను:\n"
        "• రిమైండర్ సెట్ చేయడం — \"ఉదయం 8 గంటలకు మాత్ర వేసుకోవడానికి గుర్తు చేయి\" అని చెప్పండి.\n"
        "• మీ రిపోర్టు వివరించడం — \"నా రిపోర్టు వివరించు\" అని చెప్పండి.\n"
        "• ల్యాబ్ పదం వివరించడం — \"HbA1c అంటే ఏమిటి\" అని అడగండి.\n"
        "• సాధారణ ఆరోగ్య ప్రశ్న — నేను వెబ్‌లో వెతికి చెబుతాను, కీ అవసరం లేదు.\n"
        "• Settingsలో మీ AI కీ ఉంటే ChatGPTలా ఓపెన్ ప్రశ్నలకు కూడా సమాధానం ఇస్తాను.\n"
        "నేను నిర్ధారణ చేయను, మందు రాయను — ఫలితాల గురించి వైద్యుడితో చర్చించండి."
    ),
}

_NO_STORE_TEXT = {
    "en": ("I understood the reminder — {title} at {time} on {date} ({repeat}) — "
           "but no reminder store was connected, so it was not saved."),
    "ta": ("நினைவூட்டல் புரிந்தது — {title}, {date} {time} ({repeat}) — "
           "ஆனால் நினைவூட்டல் சேமிப்பு இணைக்கப்படவில்லை, அதனால் சேமிக்கப்படவில்லை."),
    "hi": ("मैं अनुस्मारक समझ गया — {title}, {date} {time} ({repeat}) — "
           "लेकिन अनुस्मारक भंडारण जुड़ा नहीं था, इसलिए यह सहेजा नहीं गया।"),
    "te": ("రిమైండర్ అర్థమైంది — {title}, {date} {time} ({repeat}) — "
           "కానీ రిమైండర్ స్టోరేజ్ కనెక్ట్ కాలేదు, కాబట్టి ఇది సేవ్ చేయబడలేదు."),
}

_QUESTION_WORDS = ("what", "why", "how", "when", "where", "which", "who",
                   "does", "do", "is", "are", "can", "could", "should", "define")
_QUESTION_WORDS_ML = ("என்ன", "ஏன்", "எப்படி", "எப்போது", "எங்கே", "யார்",
                      "क्या", "क्यों", "कैसे", "कब", "कहाँ", "कौन",
                      "ఏమిటి", "ఎందుకు", "ఎలా", "ఎప్పుడు", "ఎక్కడ", "ఎవరు")
_EXPLAIN_WORDS = {"en": ["explain"], "ta": ["விளக்கு", "விளக்கம்"],
                  "hi": ["समझाओ", "समझाएँ", "बताओ"], "te": ["వివరించు", "వివరించండి"]}
_REPORT_WORDS = {"en": ["report", "result"], "ta": ["அறிக்கை"],
                 "hi": ["रिपोर्ट", "परिणाम"], "te": ["రిపోర్టు", "ఫలితం"]}
_HELP_WORDS = {"en": ["help", "what can you do"], "ta": ["உதவி"],
               "hi": ["मदद"], "te": ["సహాయం"]}


def _looks_like_question(q: str) -> bool:
    return (q.strip().endswith("?")
            or q.startswith(_QUESTION_WORDS)
            or " mean" in q or " means" in q
            or any(w in q for w in _QUESTION_WORDS_ML))


def agent_reply(question, latest_results=None, qualitative=None, lang="en",
                now=None, create_reminder=None, pending_reminder=None,
                http_get=None, http_post=None):
    """Route one MediX question (typed or transcribed voice) and act.

    ``create_reminder`` is called with the parsed plan dict when a
    reminder is understood (the app passes a callback into the existing
    add_reminder(); the tests pass a recording fake). ``pending_reminder``
    is a plan from a previous turn that was missing its time: a bare
    time in this message completes it.

    Pro 9 — one language per reply: the reply language is detected
    from the user's own message (Tamil / Hindi / Telugu script wins,
    otherwise English is the default), and EVERY part of the reply —
    confirmations, error notes, explanations — is in that one
    language. The passed ``lang`` is only a fallback for an empty
    message. Returns a dict: {"text", "intent", "reminder" (plan or
    None), "needs_time" (bool), "pending_reminder" (plan or None),
    "lang" (the reply language)}.
    """
    # Pro 9: the message decides the reply language, not the UI selector.
    reply_lang = detect_language(question or "") if (question or "").strip() \
        else (lang if lang in ("en", "ta", "hi", "te") else "en")
    lang = reply_lang
    q = (question or "").lower().strip()
    now = now or datetime.now()
    latest_results = latest_results or []
    qualitative = qualitative or []

    def _out(text, intent, reminder=None, needs_time=False, pending=None):
        return {"text": text, "intent": intent, "reminder": reminder,
                "needs_time": needs_time, "pending_reminder": pending,
                "lang": lang}

    # --- (pending) a previous reminder that was missing its time ---
    _pending_time = extract_time_any(question or "") if pending_reminder else None
    if pending_reminder and _pending_time:
        plan = dict(pending_reminder)
        hour24, minute, _m = _pending_time
        plan["time24"] = f"{hour24:02d}:{minute:02d}"
        plan["needs_time"] = False
        plan["lang"] = lang
        if (hour24, minute) <= (now.hour, now.minute):
            plan["date"] = (now.date() + timedelta(days=1)).isoformat()
            plan["moved_to_tomorrow"] = True
        if create_reminder is not None:
            create_reminder(plan)
        return _out(reminder_confirmation(plan, lang), "set-reminder",
                    reminder=plan)

    # --- (a) set-reminder (English, Tamil, Hindi, Telugu) ---
    _is_reminder = ("remind" in q or "set a reminder" in q or "set an alarm" in q
                    or any(w in q for words in _ML_TRIGGERS.values() for w in words))
    if _is_reminder:
        plan = parse_reminder_command(question, now=now)
        if plan.get("needs_time"):
            return _out(t("ask_time", lang), "set-reminder", needs_time=True,
                        pending={"title": plan["title"],
                                 "date": now.date().isoformat(),
                                 "repeat": "once", "kind": "Appointment",
                                 "moved_to_tomorrow": False, "lang": lang})
        if create_reminder is not None:
            create_reminder(plan)
        else:
            return _out(_NO_STORE_TEXT[lang].format(
                title=plan["title"],
                time=_format_time_for_lang(plan["time24"], lang),
                date=plan["date"], repeat=plan["repeat"]),
                "set-reminder", reminder=plan)
        return _out(reminder_confirmation(plan, lang), "set-reminder",
                    reminder=plan)

    # --- (b) explain-my-report ---
    _is_explain = any(w in q for words in _EXPLAIN_WORDS.values() for w in words)
    _is_report = any(w in q for words in _REPORT_WORDS.values() for w in words)
    if _is_explain and _is_report:
        return _out(explain_report(latest_results, qualitative, lang=lang),
                    "explain-report")

    # --- (c0) emergency first, always: never knowledge, never fetch. ---
    if medix._matches(q, "emergency"):
        return _out(medix.medix_reply(question, latest_results, lang=lang),
                    "rule")

    # --- (f) MediX knowledge: app questions + normal-range / my-value
    # questions are answered instantly from the built-in knowledge
    # base (Pro 16: MediX is given all the app information). ---
    known = knowledge_answer(question, latest_results, lang)
    if known:
        return _out(known + f"\n\n{t('summary_disclaimer', lang)}",
                    "knowledge")

    # --- (f2) app help (localised) ---
    if ("how do i" in q or "how to use" in q or q in ("help", "what can you do")
            or "what can you do" in q
            or any(w in q for words in _HELP_WORDS.values() for w in words)):
        return _out(_HELP_TEXT[lang], "help")

    # --- (c) prescribing safety: medicine/dose demands are never
    # fetched from the web. ---
    if medix._matches(q, "medicine") and any(
            w in q for w in ("should", "which", "dose", "dosage",
                             "prescribe", "take for", "give me")):
        return _out(medix.medix_reply(question, latest_results, lang=lang),
                    "rule")

    # --- (e) the owner's LLM key: Gemini fetches from Google Search
    # (grounding) with the full app knowledge + the user's results as
    # context. A failed key never blocks the fetch below — its plain
    # reason is shown above the fetched answer. ---
    notes = ""
    if key_is_set():
        context = "; ".join(
            f"{r.get('parameter')} {r.get('value')} {r.get('unit', '')} "
            f"({r.get('status', '')})" for r in latest_results[:20])
        text, error = llm_answer(question, lang=lang, context=context,
                                 http_post=http_post, http_get=http_get)
        if text:
            return _out(text + f"\n\n{t('summary_disclaimer', lang)}", "llm")
        if error in ("unauthorized", "quota", "request-failed",
                     "model-not-found", "bad-request", "timeout",
                     "offline", "no-answer"):
            notes += t("key_failed_note", lang).format(
                reason=llm_error_message(error, lang)) + "\n\n"

    # --- (d) fetch details for EVERY remaining demand: Google Custom
    # Search when configured, else DuckDuckGo/Wikipedia, else the top
    # web result fetched and read. Not only questions — "diet for
    # diabetes" and "tell me about dengue" fetch too (Pro 16). ---
    fetched = fetch_details(question, http_get=http_get)
    if fetched["status"] == "ok":
        source_note = t("web_source_note", lang)
        text = (fetched["text"]
                + f"\n\n{t('web_source', lang)} {fetched['source']}"
                + (f" — {fetched['url']}" if fetched.get("url") else "")
                + f"\n{t('summary_disclaimer', lang)}")
        if source_note:
            text = source_note + "\n\n" + text
        return _out(notes + text, "web")
    if fetched["status"] == "offline":
        notes += t("offline_note", lang) + "\n\n"

    # --- offline knowledge fallback: a named parameter is answered
    # from the built-in knowledge when fetching found nothing. ---
    known = parameter_fallback(question, latest_results, lang)
    if known:
        return _out(notes + known + f"\n\n{t('summary_disclaimer', lang)}",
                    "knowledge")

    # --- fallback: the built-in default answer ---
    return _out(notes + medix.medix_reply(question, latest_results, lang=lang),
                "rule")
