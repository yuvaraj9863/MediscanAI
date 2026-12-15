"""MediScan AI — Aurora Glass Edition, Pro 17.
  reads as 245 (10^3/uL, Normal) instead of 245000 flagged High. A
  bare/raw unit ("/uL", "/µL", "cells/uL", "cells/cumm", "/cumm",
  "mm3", "ul", or no unit) divides by 1000 (1,000,000 for RBC) only
  when the magnitude proves a raw count (value >= 1000 / >= 1,000,000),
  with the printed reference range's low end as the tiebreak for
  ambiguous magnitudes. The opposite case still works: "Platelet 380
  10*3/uL" (Tesseract misreading "10^3" as "10*3", unit "/uL") stays
  380 Normal, because 380 < 1000. The printed range is used ONLY for
  this scale tiebreak; flagging still uses the built-in defaults.
- Bug 2 fixed — the analytics chart no longer plots raw values from
  different units on one axis. It now plots each value's "Position
  within reference range" (0 = low end, 100 = high end, clamped to
  -50..150) with the 0–100 normal zone shaded, plus an "Other
  findings" block on the analytics page (word findings cannot be
  bar-charted, so they are listed with value, reference and status).
- Severity colours: outside the range by <= 20% is "Slightly High" /
  "Slightly Low" (amber #f59e0b); more than 20% out is "High" / "Low"
  (red). Applied everywhere — results table, metric cards, Plotly
  gauges, 3D organ panel, PDFs, health summary, compare trends and
  the dashboard flagged count (Slightly counts as flagged). The
  status words are translated (en/ta/hi/te).
- Display gap fixed — the reference for EVERY qualitative finding is
  now visible and used wherever it appears: health summary lines
  ("Urine Glucose: +1 (Present; normally Absent)"), compare rows,
  doctor pack + PDF, dashboard flagged list, and the analytics page's
  "Other findings" block. No view renders a blank or unknown
  reference for a qualitative finding.

NEW in Pro 5 (2026-12-06):
- Complete homepage: hero, live stats from the database, quick-action
  buttons, nine feature cards, "How it works" in three steps, and the
  latest analysis snapshot (the old Overview content, kept).
- Registration / login with LOCAL accounts only (no cloud, no email):
  passwords are hashed with PBKDF2-HMAC-SHA256 (100k iterations, a
  per-user random salt). Logged-in users see only their own reports,
  reminders and profile; logged out ("Demo mode", the default) the app
  behaves exactly as before and all existing data stays visible.
- Animated 3D anatomy: a new "3D Body" page with a stylised human body
  built from Three.js primitives only (glass shell, brain, thyroid,
  heart, lungs, liver, stomach, pancreas, kidneys, spine). Slow
  auto-rotate, drag to rotate, a pulsing heart; tapping an organ shows
  what it does plus the related parameters from the latest report. If
  the Three.js CDN cannot load, a clickable SVG body diagram is shown
  instead. Below the viewer, one Plotly gauge per numeric parameter.
- Multilingual explanations: the health summary can now be read in
  English, Tamil, Hindi or Telugu (summary sentences translated;
  parameter names, numbers and dates stay as they are). The
  doctor-sharing questions stay English — they are for a doctor visit.

NEW in Pro 4 (2026-12-06):
- 36 more numeric tests (63 total): CBC differential in % and absolute
  10^3/uL forms, red-cell indices, thyroid, cardiac/inflammation,
  iron/vitamins, electrolytes/minerals, liver, kidney — plus numeric
  Urine pH and Urine Specific Gravity. Each has a built-in default adult
  range researched from MedlinePlus / Medscape-StatPearls / Apollo / Lupin.
- Urine findings are now part of the analysis, not just a side table:
  6 new word findings (Protein, Blood, Leukocytes, Nitrites, Bilirubin,
  Urobilinogen) with their own normal values; the "Analysis complete"
  count, the dashboard "Parameters tracked" / "Flagged for review"
  metrics, the AI health summary, report comparison (with an Improved /
  Worsened / Unchanged / Changed trend) and the doctor-sharing pack all
  include them.
- Decimal commas are read correctly: "5,6" is 5.6 and "1,25" is 1.25,
  while "12,500" and "1,45,000" are still thousands grouping.
- Result values print cleanly (198, not 198.000000) in the app tables,
  CSV exports and PDFs.

NEW in Pro 3 (2026-12-05):
- Postprandial Blood Sugar is now detected (27 numeric tests): the value
  picker no longer mistakes the "(PPBS, 2 hrs)" qualifier for the result,
  and 140-199 / 200+ get a prediabetes / diabetes-range note.
- Urine findings: Urine Glucose and Urine Ketone Bodies are shown in a
  separate "Other findings" table (Present in red), saved with history,
  and added to the PDF.
- MediX Voice is multilingual: a "Speak in" selector (Auto-detect,
  English, Tamil, Hindi, Telugu) — the question is transcribed and
  answered in the spoken language, and the answer is spoken back in that
  language. Typed questions still answer in the UI language.
- Reminders: AM/PM time picker, Repeat (Once / Every day / Every week)
  and "Alert me" (at the time / 15 / 30 / 60 min before); the .ics now
  carries a real RRULE + VALARM; the banner shows reminders due NOW
  (not just due today) with a "Check now" refresh. Honest note kept:
  in-app reminders work while the app is open; a phone alert needs the
  .ics imported into Google Calendar / Outlook.
- Crash fixes: Tesseract errors now show a clear message instead of a
  TypeError; a broken history database no longer kills the whole app;
  pinned requirements; run_web.bat for one-click Windows launch.
"""
import json
import os
import time
from datetime import date, datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from modules.auth import register_user, authenticate
from modules.gauges import gauge_figure, organ_parameters, position_in_range
from modules.document_reader import extract_document
from modules.report_parser import extract_parameters, extract_qualitative_findings, qualitative_reference
from modules.analyzer import FLAGGED_STATUSES, analyze_parameters
from modules.pdf_report import (
    create_pdf_report, create_health_summary_pdf, create_doctor_pack_pdf,
)
from modules.database import (
    init_db, save_analysis, get_history, get_history_details, delete_analysis,
    get_profile, save_profile,
    add_reminder, get_reminders, set_reminder_done, delete_reminder,
    reminders_due_on, reminders_due_now, reminder_to_ics, to_24h, to_12h,
)
from modules.agent import GREETING, agent_reply, clear_chat_history
from modules.doctor import render_doctor_html
from modules.voice import transcribe_audio, transcribe_audio_auto, make_speech
from modules.i18n import LANGUAGES, SPEECH_LANG, TTS_LANG, t, status_word
from modules.features import compare_reports, build_health_summary, consultation_prep

st.set_page_config(page_title="MediScan AI", page_icon="🧬", layout="wide", initial_sidebar_state="expanded")

# Pro 12 — Streamlit Cloud wipes the app folder on every restart, so a
# MediX key saved into .medix_key there vanishes. On Cloud the key
# belongs in Streamlit Secrets (App settings -> Secrets):
#     MEDIX_API_KEY = "your-key"
# Bridge it into the environment, where modules.agent looks first.
# Locally there is usually no secrets file — accessing st.secrets then
# raises, which is fine: the .medix_key file path is used instead.
try:
    _secret_key = st.secrets.get("MEDIX_API_KEY", "")
    # Pro 16: optional Google Custom Search fetch for MediX
    # (GOOGLE_SEARCH_API_KEY + GOOGLE_SEARCH_CX in Secrets).
    for _gname in ("GOOGLE_SEARCH_API_KEY", "GOOGLE_SEARCH_CX"):
        _gval = st.secrets.get(_gname, "")
        if _gval and not os.environ.get(_gname):
            os.environ[_gname] = str(_gval)
except Exception:
    _secret_key = ""
if _secret_key and not os.environ.get("MEDIX_API_KEY"):
    os.environ["MEDIX_API_KEY"] = str(_secret_key)

# FIXED: a database failure used to kill the whole app before anything
# rendered. History is best-effort; the app must still open.
try:
    init_db()
    DB_OK = True
except Exception as exc:
    DB_OK = False
    st.warning(f"Report history is unavailable on this computer ({exc}). You can still analyze reports.")

if "lang_select" not in st.session_state:
    st.session_state["lang_select"] = "en"
# The language selectbox itself owns the current language (key="lang_select").
# It is initialized here so widget state always exists, which also keeps
# automated tests and reruns from hitting a missing-key error.
LANG = st.session_state["lang_select"]

# Pro 5 — local accounts. Pro 13: registration / login is mandatory —
# nothing in the app (pages, MediX, data) is reachable logged out;
# the gate below renders only the login/register screen until a user
# is logged in. A logged-in user sees only their own reports,
# reminders and profile (see _uid()).
if "current_user" not in st.session_state:
    st.session_state.current_user = None


def _uid():
    """Current user's id. The Pro 13 login gate stops the script
    before any data load when nobody is logged in, so data queries
    always run with a real user id."""
    user = st.session_state.get("current_user")
    return user["id"] if user else None


def _ask_medix(text, lang):
    """One MediX turn (typed or transcribed voice): route through the
    Pro 7 agent, show the action taken, and remember the reply so
    Dr. MediX can speak it. Returns the agent result dict."""
    with st.spinner("MediX is working…"):
        result = agent_reply(
            text,
            latest_results=st.session_state.get("latest_results", []),
            qualitative=st.session_state.get("latest_qualitative", []),
            lang=lang,
            create_reminder=lambda plan: add_reminder(
                plan["kind"], plan["title"], plan["date"], plan["time24"],
                note="Set by MediX", repeat=plan["repeat"],
                alarm_minutes=0, user_id=_uid()),
            pending_reminder=st.session_state.get("medix_pending_reminder"))
    st.session_state["medix_pending_reminder"] = result.get("pending_reminder")
    st.session_state["last_medix_answer"] = result["text"]
    # Pro 9: the reply language is detected from the user's message,
    # so the spoken answer uses that language, not the UI language.
    st.session_state["last_medix_answer_lang"] = result.get("lang", lang)
    st.session_state["medix_just_replied"] = True
    st.session_state.medix_messages.append({"role": "user", "content": text})
    st.session_state.medix_messages.append({"role": "assistant", "content": result["text"]})
    return result

# ---------- Visual system: Aurora Glass ----------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
:root { color-scheme: dark; }
.stApp {
  background:
    radial-gradient(ellipse at 8% 8%, rgba(0,220,190,.15), transparent 30%),
    radial-gradient(ellipse at 92% 14%, rgba(100,80,255,.18), transparent 34%),
    radial-gradient(ellipse at 55% 100%, rgba(0,160,255,.12), transparent 36%),
    linear-gradient(135deg,#07111f 0%,#0b1528 48%,#10102a 100%);
  color:#eaf4ff; font-family:'DM Sans',sans-serif;
}
[data-testid="stHeader"] { background:rgba(5,12,24,.35); }
[data-testid="stSidebar"] {
  background:linear-gradient(180deg,rgba(13,31,52,.97),rgba(10,15,35,.98));
  border-right:1px solid rgba(100,220,230,.18);
}
/* Sidebar text must stay light on the dark sidebar even if the theme
   config is not picked up (Streamlit's default light theme renders
   near-black text, which is unreadable here). Selectbox / input values
   keep their own dark-on-white styling, so they are not touched. */
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] *,
[data-testid="stSidebar"] [data-testid="stRadio"] *,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] *,
[data-testid="stSidebar"] [data-testid="stChatMessage"] *,
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] * { color:#eaf4ff !important; }
.block-container { max-width:1450px; padding-top:1.25rem; padding-bottom:3rem; }
h1,h2,h3 { font-family:'Space Grotesk',sans-serif !important; letter-spacing:-.35px; }
h1 { color:#f5fbff; }
.hero {
  position:relative; overflow:hidden; padding:28px 32px; border-radius:24px;
  border:1px solid rgba(116,235,235,.25);
  background:linear-gradient(115deg,rgba(14,48,68,.94),rgba(24,31,73,.88) 55%,rgba(8,102,111,.75));
  box-shadow:0 18px 60px rgba(0,0,0,.26), inset 0 1px rgba(255,255,255,.10);
  margin-bottom:22px; animation:heroEnter .8s cubic-bezier(.2,.8,.2,1) both;
}
.hero:before {
  content:""; position:absolute; width:360px;height:360px;right:-90px;top:-210px;border-radius:50%;
  background:radial-gradient(circle,rgba(81,255,230,.28),transparent 68%);
  animation:orb 7s ease-in-out infinite alternate;
}
.hero:after {
  content:""; position:absolute; inset:0; pointer-events:none;
  background:linear-gradient(110deg,transparent 20%,rgba(255,255,255,.07) 48%,transparent 68%);
  transform:translateX(-120%); animation:shimmer 7s ease-in-out infinite;
}
.hero h1 {font-size:clamp(2rem,4vw,3rem);margin:0;color:#fff;position:relative;z-index:1}
.hero p {color:#c4f7f1;margin:.45rem 0 0;position:relative;z-index:1}
.hero .eyebrow {color:#7ef8df;text-transform:uppercase;letter-spacing:2.5px;font-size:.72rem;font-weight:700}
/* Pro 7: the small Dr. MediX on the hero (wide screens only, so the
   headline never collides with him on a narrow window). */
.hero-doctor { display:none; }
@media(min-width:1000px){
  .hero { padding-right:210px; }
  .hero-doctor { display:block; position:absolute; right:24px; top:50%;
    transform:translateY(-50%); width:150px; z-index:1; }
}
.glass-card {
  background:linear-gradient(145deg,rgba(22,43,67,.88),rgba(15,28,52,.78));
  border:1px solid rgba(145,190,230,.17); border-radius:18px; padding:17px 19px;
  box-shadow:0 12px 34px rgba(0,0,0,.18); backdrop-filter:blur(14px);
  animation:cardEnter .65s ease both; transition:transform .25s ease,border-color .25s ease,box-shadow .25s ease;
}
.glass-card:hover {transform:translateY(-4px);border-color:rgba(91,240,221,.48);box-shadow:0 16px 38px rgba(0,0,0,.28),0 0 22px rgba(25,220,200,.08)}
.metric-label {color:#9bb5cf;font-size:.78rem;text-transform:uppercase;letter-spacing:1.2px}
.metric-value {font-family:'Space Grotesk';font-size:2rem;color:#f5fbff;font-weight:700;margin-top:4px}
.metric-note {font-size:.78rem;color:#7fe9db}
.pulse-dot {display:inline-block;width:9px;height:9px;border-radius:50%;background:#47f2c7;box-shadow:0 0 0 0 rgba(71,242,199,.65);animation:pulse 1.8s infinite;margin-right:8px}
.stButton>button,.stDownloadButton>button {
  border:1px solid rgba(82,232,220,.55)!important;border-radius:13px!important;
  background:linear-gradient(105deg,#087e8c,#2465a8)!important;color:white!important;
  font-weight:700!important;transition:transform .18s ease,box-shadow .22s ease,filter .22s ease!important;
  box-shadow:0 7px 20px rgba(0,150,170,.17)!important;position:relative;overflow:hidden;
}
.stButton>button:hover,.stDownloadButton>button:hover {transform:translateY(-3px) scale(1.01)!important;filter:brightness(1.16);box-shadow:0 12px 28px rgba(0,210,200,.28)!important}
.stButton>button:active,.stDownloadButton>button:active {transform:scale(.96)!important;filter:brightness(1.3)}
.stButton>button:after {content:"";position:absolute;top:-50%;left:-80%;width:45%;height:200%;background:rgba(255,255,255,.18);transform:skewX(-22deg);transition:left .5s ease}
.stButton>button:hover:after {left:140%}
[data-testid="stTabs"] button {font-weight:700!important;color:#a9c1d8!important;transition:all .25s ease!important}
[data-testid="stTabs"] button[aria-selected="true"] {color:#71f4df!important;text-shadow:0 0 14px rgba(80,255,220,.4)}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] {background:linear-gradient(90deg,#24e4c2,#5e8dff)!important;height:3px!important;border-radius:8px}
[data-testid="stFileUploader"] section {background:rgba(16,35,58,.82);border:1px dashed rgba(75,223,218,.55);border-radius:17px}
[data-testid="stMetric"] {background:linear-gradient(145deg,rgba(21,45,68,.9),rgba(14,27,48,.9));border:1px solid rgba(145,190,230,.17);padding:13px 15px;border-radius:15px}
[data-testid="stDataFrame"] {border:1px solid rgba(110,170,210,.2);border-radius:13px;overflow:hidden}
[data-testid="stChatMessage"] {background:rgba(18,38,61,.72);border:1px solid rgba(120,180,210,.12);border-radius:14px}
div[data-testid="stExpander"] {background:rgba(15,31,51,.55);border:1px solid rgba(120,180,210,.16);border-radius:14px}
div[data-testid="stProgress"] > div > div > div {background:linear-gradient(90deg,#20d7b5,#5b8cff)}
section.main > div {animation:pageIn .45s ease both}
.small-muted {color:#9bb5cf;font-size:.86rem}
@keyframes pulse {0%{box-shadow:0 0 0 0 rgba(71,242,199,.55)}70%{box-shadow:0 0 0 9px rgba(71,242,199,0)}100%{box-shadow:0 0 0 0 rgba(71,242,199,0)}}
@keyframes orb {from{transform:translate(0,0) scale(.85)}to{transform:translate(-80px,80px) scale(1.25)}}
@keyframes shimmer {0%,55%{transform:translateX(-120%)}85%,100%{transform:translateX(140%)}}
@keyframes heroEnter {from{opacity:0;transform:translateY(-18px) scale(.99)}to{opacity:1;transform:translateY(0) scale(1)}}
@keyframes cardEnter {from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:translateY(0)}}
@keyframes pageIn {from{opacity:0;transform:translateY(9px)}to{opacity:1;transform:translateY(0)}}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important}}
</style>
""", unsafe_allow_html=True)

# ---------- Sidebar: language, navigation, MediX + voice ----------
# Pro 13: no Settings page — the MediX key is set by the app owner
# only (Streamlit Secrets MEDIX_API_KEY on Cloud, .medix_key file
# locally), never typed into the app by a visitor.
PAGES = ["overview", "dashboard", "3d_body", "analyze", "compare", "analytics",
         "reminders", "summary", "doctor", "history", "about"]


def _render_hero():
    _hero_doctor = render_doctor_html("idle", compact=True)
    st.markdown(f"""
<div class="hero">
  <div class="eyebrow">INTELLIGENT HEALTH REPORT WORKSPACE</div>
  <h1>🧬 MediScan AI</h1>
  <p>Understand laboratory reports through document intelligence, visual analytics and your MediX assistant.</p>
  <div class="hero-doctor">{_hero_doctor}</div>
</div>
""", unsafe_allow_html=True)


def _render_auth():
    """Register / log in tabs (local accounts only). Shown by the
    Pro 13 login gate — the only thing a logged-out visitor can do."""
    _tab_login, _tab_register = st.tabs([t("login", LANG), t("register", LANG)])
    with _tab_login:
        st.caption("Passwords are stored hashed on this computer only and cannot be recovered — "
                   "if you forget yours, create a new account.")
        _lemail = st.text_input(t("email", LANG), key="login_email")
        _lpw = st.text_input(t("password", LANG), type="password", key="login_password")
        if st.button(t("login", LANG), key="login_btn", type="primary"):
            _u = authenticate(_lemail, _lpw)
            if _u:
                st.session_state.current_user = _u
                st.success(f"Welcome back, {_u['name']}.")
                st.rerun()
            else:
                st.error("Wrong email or password. Please try again.")
    with _tab_register:
        _rname = st.text_input(t("your_name", LANG), key="reg_name")
        _remail = st.text_input(t("email", LANG), key="reg_email")
        _rpw = st.text_input(t("password", LANG), type="password", key="reg_password")
        _rpw2 = st.text_input(t("confirm_password", LANG), type="password", key="reg_password2")
        if st.button(t("register", LANG), key="register_btn", type="primary"):
            _ok, _result = register_user(_rname, _remail, _rpw, _rpw2)
            if not _ok:
                st.error(_result)
            else:
                st.session_state.current_user = _result
                st.success("Account created — you are now logged in.")
                st.rerun()


# Pro 9: quick-action buttons (and the sidebar "Log in / Register"
# button) must NOT assign the nav radio's widget key after the radio
# exists — Streamlit raises StreamlitAPIException for that (the Pro 8
# crash: st.session_state["nav_page"] = "analyze" at app.py line 581).
# Buttons set the non-widget key "nav_target" instead; it is applied
# here, at the top of the script, BEFORE the radio is instantiated.
_target = st.session_state.pop("nav_target", None)
if _target in PAGES:
    st.session_state["nav_page"] = _target

# ---------- Pro 13 login gate ----------
# Every action — pages, MediX chat/voice, uploads, data — happens
# only after registration and login. A logged-out visitor gets the
# language picker, the hero and the register/login tabs, nothing
# else; the script stops before any data is loaded.
if not st.session_state.get("current_user"):
    with st.sidebar:
        st.markdown("## 🧬 MediScan AI")
        st.markdown('<span class="pulse-dot"></span><span style="color:#82f3df;font-size:.8rem">SYSTEM ONLINE</span>', unsafe_allow_html=True)
        st.selectbox(t("language", LANG), list(LANGUAGES),
                     index=list(LANGUAGES).index(st.session_state["lang_select"]),
                     format_func=lambda code: LANGUAGES[code], key="lang_select")
        LANG = st.session_state["lang_select"]
        st.divider()
        st.markdown("### 👤 " + t("account", LANG))
        st.caption(t("login_required_note", LANG))
        st.divider()
        st.caption("Aurora Glass UI · Python + Streamlit")
    _render_hero()
    st.markdown("### 👤 " + t("account", LANG))
    st.info("🔐 " + t("login_required_note", LANG))
    _render_auth()
    st.caption(t("not_diagnosis", LANG))
    st.stop()

with st.sidebar:
    st.markdown("## 🧬 MediScan AI")
    st.markdown('<span class="pulse-dot"></span><span style="color:#82f3df;font-size:.8rem">SYSTEM ONLINE</span>', unsafe_allow_html=True)
    st.selectbox(t("language", LANG), list(LANGUAGES),
                 index=list(LANGUAGES).index(st.session_state["lang_select"]),
                 format_func=lambda code: LANGUAGES[code], key="lang_select")
    LANG = st.session_state["lang_select"]
    page = st.radio("NAVIGATION", PAGES, format_func=lambda k: t(k, LANG),
                    label_visibility="visible", key="nav_page")
    st.divider()
    # --- Pro 5: local account in the sidebar. The Pro 13 gate means
    # this only ever renders for a logged-in user. ---
    st.markdown("### 👤 " + t("account", LANG))
    _sb_user = st.session_state.get("current_user")
    st.success(f"👤 {_sb_user['name']}")
    if st.button(t("logout", LANG), use_container_width=True, key="sidebar_logout"):
        st.session_state.current_user = None
        st.rerun()
    st.divider()
    st.markdown("### 💬 MediX Assistant")
    st.caption("Ask about lab terminology and your extracted values.")
    # --- Pro 7: Dr. MediX, the cartoon doctor, above the chat. He is
    # "speaking" while the latest MediX reply is the most recent chat
    # activity (the bubble shows that reply), and idle before the first
    # reply. His "working" state is the Streamlit spinner while a reply
    # is being produced — the component cannot receive live state
    # mid-run (see TESTS_RUN.md).
    if st.session_state.get("medix_just_replied"):
        _dr_state = "speaking"
        _dr_bubble = st.session_state.get("last_medix_answer", "")
    else:
        _dr_state, _dr_bubble = "idle", None
    components.html(render_doctor_html(_dr_state, _dr_bubble), height=315, scrolling=False)
    if "medix_messages" not in st.session_state:
        st.session_state.medix_messages = [{"role": "assistant", "content": GREETING}]
    for msg in st.session_state.medix_messages[-5:]:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])
    # --- MediX Voice: record a question in any language, transcribe it,
    # answer in that same language, and speak the answer back in it. ---
    speak_choice = st.selectbox(t("speak_in", LANG), ["auto", "en", "ta", "hi", "te"],
                                format_func=lambda c: t("auto_detect", LANG) if c == "auto" else LANGUAGES[c],
                                key="medix_speak_in")
    if hasattr(st, "audio_input"):
        audio = st.audio_input(t("record_question", LANG), key="medix_voice")
        if audio and st.button("▶ " + t("record_question", LANG), key="voice_ask"):
            try:
                if speak_choice == "auto":
                    spoken, detected = transcribe_audio_auto(
                        audio.getvalue(), ui_language=SPEECH_LANG[LANG])
                else:
                    spoken = transcribe_audio(audio.getvalue(), language=SPEECH_LANG[speak_choice])
                    detected = speak_choice
                st.write(f"**{t('you_said', LANG)}:**", spoken)
                st.caption(f"{t('detected_language', LANG)}: {LANGUAGES[detected]}")
                result = _ask_medix(spoken, detected)
                st.markdown("**MediX:** " + result["text"])
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    else:
        st.info("Voice recording needs Streamlit 1.41+. Typing below still works.")
    if st.session_state.get("last_medix_answer") and st.button(t("speak_answer", LANG), key="voice_speak"):
        try:
            speak_lang = st.session_state.get("last_medix_answer_lang", LANG)
            st.audio(make_speech(st.session_state["last_medix_answer"], language=TTS_LANG[speak_lang]),
                     format="audio/mp3")
        except Exception as exc:
            st.error(str(exc))
    prompt = st.chat_input(t("ask_medix", LANG), key="medix_input")
    if prompt:
        _ask_medix(prompt, LANG)
        st.rerun()
    # Pro 8: one tap empties the MediX conversation (all message
    # bubbles, including voice transcripts — they share the same
    # history list) and leaves only the greeting. No confirmation
    # step: chat history is just the conversation, not medical data.
    if st.button(t("clear_chat", LANG), key="medix_clear_chat", use_container_width=True):
        clear_chat_history(st.session_state)
        st.rerun()
    st.divider()
    st.caption("Aurora Glass UI · Python + Streamlit")

_render_hero()

latest = st.session_state.get("latest_results", [])
# Pro 5: every load is filtered by the logged-in user. Pro 13: the
# login gate above guarantees a user is logged in by this point.
history = get_history(user_id=_uid()) if DB_OK else []
try:
    details = get_history_details(user_id=_uid()) if DB_OK else []
except Exception:
    details = []
profile = get_profile(user_id=_uid()) if DB_OK else {f: "" for f in
                                       ("name", "age", "sex", "blood_group", "conditions", "allergies", "doctor")}
today_str = date.today().isoformat()
now_str = datetime.now().strftime("%H:%M")
# Due NOW (date reached and time at or before now), not just due today.
due_now = reminders_due_now(today_str, now_str, user_id=_uid()) if DB_OK else []

def status_color(status):
    # Pro 6 severity: High / Low red, Slightly High / Slightly Low amber.
    return {"High": "#ff4d6d", "Low": "#ff4d6d",
            "Slightly High": "#f59e0b", "Slightly Low": "#f59e0b",
            "Normal": "#2ee6a6", "Check unit": "#9b8cff"}.get(status, "#8ba6c1")

def fmt_value(v):
    """Display a result value without the float wart (198, not 198.000000);
    word findings (Absent / +1) pass through as-is."""
    if isinstance(v, (int, float)):
        return f"{v:g}"
    return str(v)


def _load_anatomy_html(organ_params: dict, has_report: bool) -> str:
    """Load assets/anatomy.html with the latest report's organ data
    injected as JSON (placeholders __PARAMS_JSON__ / __HAS_REPORT__).
    The "</" escape keeps a stray "</script>" in data from closing the
    script tag early."""
    path = os.path.join(os.path.dirname(__file__), "assets", "anatomy.html")
    with open(path, encoding="utf-8") as fh:
        html = fh.read()
    payload = json.dumps(organ_params, ensure_ascii=False).replace("</", "<\\/")
    return html.replace("__PARAMS_JSON__", payload).replace(
        "__HAS_REPORT__", "true" if has_report else "false")

def render_analytics(results, qualitative=None):
    if not results:
        st.info("Analyze a report first to unlock visual analytics.")
        return
    df = pd.DataFrame(results)
    counts = df["status"].value_counts().reset_index()
    counts.columns = ["Status", "Count"]
    color_map = {"High": "#ff4d6d", "Low": "#ff4d6d",
                 "Slightly High": "#f59e0b", "Slightly Low": "#f59e0b",
                 "Normal": "#2ee6a6", "Check unit": "#9b8cff", "Not assessed": "#8ba6c1"}
    left, right = st.columns([1, 1.4])
    with left:
        fig = px.pie(counts, values="Count", names="Status", hole=.68,
                     color="Status", color_discrete_map=color_map)
        fig.update_traces(textposition="inside", textinfo="label+percent",
                          marker=dict(line=dict(color="#0b1728", width=3)),
                          pull=[0.06 if s in ("High", "Low", "Slightly High", "Slightly Low") else 0 for s in counts["Status"]])
        fig.update_layout(title="Result distribution", paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", font_color="#eaf4ff",
                          legend=dict(orientation="h", y=-.18), margin=dict(t=55, b=15, l=10, r=10),
                          transition=dict(duration=800, easing="cubic-in-out"))
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    with right:
        # Pro 6 (Bug 2): the old chart plotted raw values from different
        # units (mg/dL, %, 10^3/uL) on ONE axis, so a raw platelet count
        # of 245000 dwarfed everything else. This chart plots each
        # value's POSITION inside its own built-in reference range
        # (0 = low end, 100 = high end, clamped to -50..150), so values
        # in different units share one axis honestly. The 0–100 band
        # is the normal zone; a marker outside it is flagged.
        pos_rows = []
        for r in results:
            pos = position_in_range(r)
            if pos is None:
                continue
            pos_rows.append({
                "parameter": r["parameter"],
                "position": pos,
                "status": r["status"],
                "label": f"{r['value']:g} {r.get('unit', '')}".strip(),
                "reference": r.get("reference_range", ""),
            })
        if pos_rows:
            fig = go.Figure()
            fig.add_vrect(x0=0, x1=100, fillcolor="rgba(46,230,166,.14)",
                          line_width=0, annotation_text="Normal zone (0–100)",
                          annotation_position="top left",
                          annotation_font_color="#2ee6a6")
            for status in ["Normal", "Slightly High", "Slightly Low", "High", "Low", "Check unit", "Not assessed"]:
                part = [p for p in pos_rows if p["status"] == status]
                if not part:
                    continue
                fig.add_trace(go.Scatter(
                    x=[p["position"] for p in part], y=[p["parameter"] for p in part],
                    mode="markers", name=status,
                    marker=dict(color=color_map.get(status, "#8ba6c1"), size=13,
                                line=dict(color="#0b1728", width=1.5), symbol="diamond"),
                    text=[f"{p['label']} — {p['reference']} ({p['position']:.0f}%)" for p in part],
                    hovertemplate="%{y}<br>%{text}<extra>" + status + "</extra>"))
            fig.update_layout(title="Position within reference range",
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#eaf4ff",
                margin=dict(t=55, b=20, l=10, r=15),
                xaxis=dict(gridcolor="rgba(160,190,220,.13)", title="Position within reference range (%)",
                           range=[-50, 150], zeroline=False),
                yaxis=dict(gridcolor="rgba(0,0,0,0)", autorange="reversed"),
                legend=dict(orientation="h", y=-.2), transition=dict(duration=850, easing="cubic-in-out"))
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            st.caption("Each value is shown relative to its own reference range (0–100 = inside the normal "
                       "range), not in raw units — so values reported in different units (mg/dL, %, 10³/µL) "
                       "can be compared on one chart. A marker outside the green band is outside its range.")
        else:
            st.info("No parameter in this report has a built-in reference range, so no position chart could be drawn.")
    st.markdown("#### Parameter status cards")
    cols = st.columns(min(4, len(results)))
    for i, r in enumerate(results):
        with cols[i % len(cols)]:
            col = status_color(r["status"])
            st.markdown(f"""<div class="glass-card">
              <div class="metric-label">{r['parameter']}</div>
              <div class="metric-value">{r['value']:g}</div>
              <div class="metric-note">{r.get('unit', '')}</div>
              <div style="margin-top:10px;color:{col};font-weight:700">● {status_word(r['status'], LANG)}</div>
              <div class="small-muted">Reference: {r['reference_range']}</div>
            </div>""", unsafe_allow_html=True)
    # Pro 6 (display gap): the word findings get their own block here
    # too, with value, reference and status — they cannot be plotted on
    # the position chart (they are words, not numbers), so they are
    # listed instead of being left out of the analytics page.
    if qualitative:
        st.markdown(f"#### {t('other_findings', LANG)}")
        st.caption("Word findings (Absent / +1 / Trace) cannot be plotted on a chart — they are words, "
                   "not numbers — so they are listed here with their reference instead.")
        qdf = pd.DataFrame([{
            "Finding": q["parameter"], "Result": q["value_text"],
            "Reference": q.get("reference") or qualitative_reference(q.get("parameter", "")),
            "Status": q["status"]} for q in qualitative])
        def paint_qual(v):
            if v == "Present":
                return "background-color:#b91c1c;color:white;font-weight:800"
            if v == "Normal":
                return "background-color:#166534;color:white;font-weight:800"
            return "background-color:#334155;color:white"
        st.dataframe(qdf.style.map(paint_qual, subset=["Status"]),
                     use_container_width=True, hide_index=True)

# ============================ HOME (was Overview) ============================
# Pro 5 homepage: hero (rendered above, on every page), live stats,
# quick actions, account (register / log in), feature cards, "How it
# works", and the latest analysis snapshot — the old Overview content,
# kept and reachable here.
if page == "overview":
    st.subheader(t("overview", LANG))
    if due_now:
        st.warning(f"⏰ {t('due_now', LANG)} ({len(due_now)}): " +
                   ", ".join(f"{r['title']} ({to_12h(r['remind_time'])})" for r in due_now))
    # --- Live stats from the database (this user's). ---
    # Pro 6: Slightly High / Slightly Low count as flagged, like High/Low.
    _flagged = sum(1 for h in details for r in h["results"]
                   if r["status"] in FLAGGED_STATUSES)
    _flagged += sum(1 for h in details for q in h.get("qualitative", [])
                    if q.get("status") == "Present")
    a, b, c = st.columns(3)
    a.metric(t("reports_analyzed", LANG), len(history))
    b.metric(t("parameters_tracked", LANG),
             len({p.get("parameter") for h in details for p in h["results"]}
                 | {q.get("parameter") for h in details for q in h.get("qualitative", [])}))
    c.metric(t("flagged", LANG), _flagged)
    # --- Quick actions. ---
    st.markdown("### " + t("quick_actions", LANG))
    qa1, qa2, qa3 = st.columns(3)
    if qa1.button("📄 " + t("analyze", LANG), use_container_width=True, key="qa_analyze"):
        st.session_state["nav_target"] = "analyze"
        st.rerun()
    if qa2.button("📊 " + t("dashboard", LANG), use_container_width=True, key="qa_dashboard"):
        st.session_state["nav_target"] = "dashboard"
        st.rerun()
    if qa3.button("⏰ " + t("reminders", LANG), use_container_width=True, key="qa_reminders"):
        st.session_state["nav_target"] = "reminders"
        st.rerun()
    # --- Account status. Registration / login happens at the Pro 13
    # gate before any page renders; here the user is always logged in. ---
    st.markdown("### 👤 " + t("account", LANG))
    _home_user = st.session_state.get("current_user")
    st.success(f"👤 {_home_user['name']} ({_home_user['email']}) — "
               "your reports, reminders and profile are private to this account on this computer.")
    if st.button(t("logout", LANG), key="home_logout"):
        st.session_state.current_user = None
        st.rerun()
    # --- Feature cards. ---
    st.markdown("### " + t("features_title", LANG))
    _features = [
        ("🏠", "Home & accounts", "Register and log in first — every action opens only after login, and your space is private to your account."),
        ("📊", "Patient dashboard", "Your profile, report statistics and trends over time."),
        ("📄", "Upload & OCR", "PDF or image reports, read page by page with full-document OCR."),
        ("🧠", "Analysis & AI insights", "63 lab tests plus 8 urine findings, judged against built-in standard ranges."),
        ("🔬", "MediX voice", "Ask in English, Tamil, Hindi or Telugu — spoken or typed. Sets reminders by voice, explains your report, and looks up health questions on the web."),
        ("🧍", "3D Body & gauges", "A rotating 3D body: tap an organ to see your related results and gauges."),
        ("⚖️", "Compare & summaries", "Two reports side by side, and a health summary in four languages."),
        ("⏰", "Reminders", "Medicine and appointment reminders with .ics calendar export."),
        ("📑", "PDF & doctor sharing", "Downloadable summaries and a doctor-ready pack."),
    ]
    for _row in range(3):
        _cols = st.columns(3)
        for _j, (_icon, _title, _text) in enumerate(_features[_row * 3:(_row + 1) * 3]):
            with _cols[_j]:
                st.markdown(f'<div class="glass-card"><div style="font-size:26px">{_icon}</div>'
                            f'<h3>{_title}</h3><p class="small-muted">{_text}</p></div>',
                            unsafe_allow_html=True)
    # --- How it works, in three steps. ---
    st.markdown("### " + t("how_it_works", LANG))
    h1, h2, h3 = st.columns(3)
    h1.markdown('<div class="glass-card"><div class="metric-label">STEP 1</div><h3>📤 Upload</h3>'
                '<p class="small-muted">Upload a PDF or a photo of your lab report.</p></div>', unsafe_allow_html=True)
    h2.markdown('<div class="glass-card"><div class="metric-label">STEP 2</div><h3>🔍 Analyse</h3>'
                '<p class="small-muted">The app reads every page, finds the tests and flags each value.</p></div>', unsafe_allow_html=True)
    h3.markdown('<div class="glass-card"><div class="metric-label">STEP 3</div><h3>💡 Understand &amp; share</h3>'
                '<p class="small-muted">Read the summary, explore the 3D body, and share a pack with your doctor.</p></div>', unsafe_allow_html=True)
    st.markdown("### Latest analysis snapshot")
    if latest:
        render_analytics(latest)
    else:
        st.info("No report analyzed in this session yet. Open Analyze Lab Report to begin.")
    st.caption(t("not_diagnosis", LANG))

# ============================ 3D BODY ============================
# Pro 5: animated 3D anatomy + interactive parameter gauges.
elif page == "3d_body":
    st.subheader(t("3d_body", LANG))
    st.markdown('<div class="small-muted">A stylised 3D body. Drag to rotate, tap an organ to see what it does '
                'and your related results from the latest saved report. The heart beats; the gauges below show '
                'each value against its reference range.</div>', unsafe_allow_html=True)
    _results = details[-1]["results"] if details else []
    _html = _load_anatomy_html(organ_parameters(_results), bool(details))
    components.html(_html, height=760, scrolling=True)
    st.markdown("### Parameter gauges")
    if not _results:
        st.info("No report analysed yet — analyse a report and the gauges will appear here, one per parameter.")
    else:
        _n = 0
        _cols = st.columns(3)
        for _i, _r in enumerate(_results):
            _fig = gauge_figure(_r)
            if _fig is None:
                continue
            with _cols[_n % 3]:
                st.plotly_chart(_fig, use_container_width=True,
                                config={"displayModeBar": False}, key=f"gauge_{_i}")
            _n += 1
        if _n == 0:
            st.info("This report has no parameters with a built-in range, so no gauge could be drawn.")

# ============================ PATIENT DASHBOARD ============================
elif page == "dashboard":
    st.subheader(t("dashboard", LANG))
    st.markdown(f"### {t('profile', LANG)}")
    with st.form("profile_form"):
        c1, c2, c3 = st.columns(3)
        name = c1.text_input("Name", value=profile.get("name", ""))
        age = c2.text_input("Age", value=profile.get("age", ""))
        sex = c3.selectbox("Sex", ["", "Female", "Male", "Other"],
                           index=["", "Female", "Male", "Other"].index(profile.get("sex", "") or ""))
        c4, c5, c6 = st.columns(3)
        blood = c4.selectbox("Blood group", ["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"],
                             index=["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].index(profile.get("blood_group", "") or ""))
        conditions = c5.text_input("Known conditions", value=profile.get("conditions", ""),
                                   placeholder="e.g. Diabetes, Hypertension")
        allergies = c6.text_input("Allergies", value=profile.get("allergies", ""),
                                  placeholder="e.g. Penicillin")
        doctor = st.text_input("Doctor / clinic", value=profile.get("doctor", ""))
        if st.form_submit_button(t("save", LANG), type="primary"):
            save_profile({"name": name, "age": age, "sex": sex, "blood_group": blood,
                          "conditions": conditions, "allergies": allergies, "doctor": doctor},
                         user_id=_uid())
            st.success("Profile saved.")
            st.rerun()
    st.markdown("### Report statistics")
    s1, s2, s3, s4 = st.columns(4)
    s1.metric(t("reports_analyzed", LANG), len(history))
    s2.metric(t("parameters_tracked", LANG),
              len({p.get("parameter") for h in details for p in h["results"]}
                  | {q.get("parameter") for h in details for q in h.get("qualitative", [])}))
    latest_flagged = details[-1]["results"] if details else []
    latest_qual = details[-1].get("qualitative", []) if details else []
    s3.metric(t("flagged", LANG),
              sum(r["status"] in FLAGGED_STATUSES for r in latest_flagged)
              + sum(q.get("status") == "Present" for q in latest_qual))
    s4.metric(t("due_now", LANG), len(due_now))
    if details:
        st.markdown("### Latest values")
        last = details[-1]
        df = pd.DataFrame(last["results"])[["parameter", "value", "unit", "reference_range", "status"]]
        df["value"] = df["value"].map(fmt_value)
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.markdown("### Trend over time")
        params = sorted({p.get("parameter") for h in details for p in h["results"]})
        chosen = st.selectbox("Parameter", params)
        rows = []
        for h in details:
            for r in h["results"]:
                if r["parameter"] == chosen:
                    rows.append({"date": h["created_at"][:10], "value": r["value"],
                                 "status": r["status"], "report": h["label"]})
        if rows:
            tdf = pd.DataFrame(rows)
            fig = px.line(tdf, x="date", y="value", markers=True, title=f"{chosen} over time",
                          color_discrete_sequence=["#2ee6a6"])
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              font_color="#eaf4ff")
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            st.dataframe(tdf, use_container_width=True, hide_index=True)
    else:
        st.info("No saved reports yet. Analyze a report to build your dashboard.")

# ============================ ANALYZE ============================
elif page == "analyze":
    st.subheader(t("analyze", LANG))
    st.markdown('<div class="small-muted">Upload a PDF or image. The scanner checks every PDF page and shows the extracted text so you can verify completeness.</div>', unsafe_allow_html=True)
    uploaded = st.file_uploader("Select medical report", type=["pdf", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"])
    label = st.text_input("Report label (optional)", placeholder="e.g. Complete blood count")
    if uploaded:
        st.markdown(f'<div class="glass-card"><span class="pulse-dot"></span><b>{uploaded.name}</b><br><span class="small-muted">{uploaded.size / 1024:.1f} KB · Ready for scanning</span></div>', unsafe_allow_html=True)
        if st.button("🚀 Run full document analysis", type="primary", use_container_width=True):
            progress = st.progress(0)
            status = st.empty()
            try:
                status.markdown("#### <span class='pulse-dot'></span> Stage 1/4 · Reading document pages", unsafe_allow_html=True)
                raw_text, scan_info = extract_document(uploaded.getvalue(), uploaded.name)
                progress.progress(42)
                status.markdown("#### 🧠 Stage 2/4 · Identifying laboratory parameters")
                params = extract_parameters(raw_text)
                qualitative = extract_qualitative_findings(raw_text)
                progress.progress(68)
                status.markdown("#### 📈 Stage 3/4 · Preparing visual insights")
                results = analyze_parameters(params)
                progress.progress(86)
                status.markdown("#### 📄 Stage 4/4 · Generating downloadable report")
                summary = {"label": label.strip() or uploaded.name, "parameters": results,
                           "qualitative": qualitative}
                pdf = create_pdf_report(summary)
                # FIXED: a history-save failure must not wipe out results.
                try:
                    save_analysis(summary["label"], results, qualitative=qualitative,
                                  user_id=_uid())
                except Exception as exc:
                    st.warning(f"Results are shown below, but they could not be saved to history ({exc}).")
                progress.progress(100)
                if qualitative:
                    status.success(f"Analysis complete — {len(results)} parameter(s) + "
                                   f"{len(qualitative)} other finding(s) detected.")
                else:
                    status.success(f"Analysis complete — {len(results)} parameter(s) detected.")
                st.session_state["latest_results"] = results
                st.session_state["latest_qualitative"] = qualitative
                st.session_state["latest_pdf"] = pdf
                st.session_state["latest_label"] = summary["label"]
                st.session_state["latest_extracted_text"] = raw_text
                st.session_state["latest_scan_info"] = scan_info
            except Exception as exc:
                status.error("Scanning failed.")
                st.error(str(exc))
    results = st.session_state.get("latest_results")
    if results is not None:
        info = st.session_state.get("latest_scan_info", {})
        st.markdown("### Scan diagnostics")
        x1, x2, x3, x4 = st.columns(4)
        x1.metric("Pages", info.get("pages", 0))
        x2.metric("OCR pages", info.get("ocr_pages", 0))
        x3.metric("Text-layer pages", info.get("text_pages", 0))
        x4.metric("Characters", f"{info.get('characters', 0):,}")
        st.markdown("### Extracted results")
        if results:
            df = pd.DataFrame(results)[["parameter", "value", "unit", "reference_range", "status"]]
            df["value"] = df["value"].map(fmt_value)
            def paint(v):
                # Pro 6 severity: High / Low red, Slightly High / Low amber.
                if v in ("High", "Low"):
                    return "background-color:#b91c1c;color:white;font-weight:800"
                if v in ("Slightly High", "Slightly Low"):
                    return "background-color:#b45309;color:white;font-weight:800"
                if v == "Normal":
                    return "background-color:#166534;color:white;font-weight:800"
                return "background-color:#334155;color:white"
            st.dataframe(df.style.map(paint, subset=["status"]), use_container_width=True, hide_index=True)
            for r in results:
                if r.get("note"):
                    st.warning(f"**{r['parameter']}:** {r['note']}")
            csv = df.to_csv(index=False).encode("utf-8")
            st.download_button("⬇ Download results as CSV", csv, "MediScan_results.csv", "text/csv")
            st.download_button("📄 Download formatted PDF report", st.session_state["latest_pdf"],
                               "MediScan_AI_Report_Summary.pdf", "application/pdf")
            qual = st.session_state.get("latest_qualitative")
            with st.expander("Open interactive charts", expanded=True):
                render_analytics(results, qual)
            if qual:
                st.markdown(f"### {t('other_findings', LANG)}")
                qdf = pd.DataFrame([{"Finding": q["parameter"], "Result": q["value_text"],
                                    # Pro 6: the real reference, never blank.
                                    "Reference": q.get("reference") or qualitative_reference(q.get("parameter", "")),
                                    "Status": q["status"]} for q in qual])
                def paint_qual(v):
                    if v == "Present":
                        return "background-color:#b91c1c;color:white;font-weight:800"
                    if v == "Normal":
                        return "background-color:#166534;color:white;font-weight:800"
                    return "background-color:#334155;color:white"
                st.dataframe(qdf.style.map(paint_qual, subset=["Status"]),
                             use_container_width=True, hide_index=True)
        else:
            st.warning("No supported parameter values were recognized. Inspect the OCR text below; unknown laboratory tests are not guessed.")
        with st.expander("🔎 Full extracted OCR / PDF text", expanded=not bool(results)):
            st.text(st.session_state.get("latest_extracted_text", "")[:50000])

# ============================ COMPARE REPORTS ============================
elif page == "compare":
    st.subheader(t("compare", LANG))
    st.markdown('<div class="small-muted">Pick two saved reports. Shared parameters are shown with the change, the percentage change and whether the value improved, worsened or stayed the same.</div>', unsafe_allow_html=True)
    if len(details) < 2:
        st.info("Analyze and save at least two reports to compare them.")
    else:
        options = {f"{h['label']} — {h['created_at'][:10]} (#{h['id']})": h for h in details}
        labels = list(options)
        c1, c2 = st.columns(2)
        older_label = c1.selectbox("Earlier report", labels, index=0)
        newer_label = c2.selectbox("Later report", labels, index=len(labels) - 1)
        older, newer = options[older_label], options[newer_label]
        if older["id"] == newer["id"]:
            st.warning("Pick two different reports to compare.")
        else:
            if older["created_at"] > newer["created_at"]:
                older, newer = newer, older
            comp = compare_reports(older, newer)
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Parameters compared", len(comp["rows"]) + len(comp["qual_rows"]))
            m2.metric(t("improved", LANG), comp["improved"])
            m3.metric(t("worsened", LANG), comp["worsened"])
            m4.metric(t("unchanged", LANG), comp["unchanged"])
            if comp["rows"]:
                rows = []
                for r in comp["rows"]:
                    rows.append({
                        "Parameter": r["parameter"],
                        f"Earlier ({older['created_at'][:10]})": f"{r['old_value']:g} {r['old_unit']} ({status_word(r['old_status'], LANG)})",
                        f"Later ({newer['created_at'][:10]})": f"{r['new_value']:g} {r['new_unit']} ({status_word(r['new_status'], LANG)})",
                        "Change": f"{r['delta']:+g}" + (f" ({r['pct_change']:+.1f}%)" if r["pct_change"] is not None else ""),
                        "Trend": t(r["trend"].lower(), LANG) if r["trend"] in ("Improved", "Worsened", "Unchanged") else r["trend"],
                    })
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
                fig = go.Figure()
                fig.add_trace(go.Bar(y=[r["parameter"] for r in comp["rows"]],
                                     x=[r["old_value"] for r in comp["rows"]],
                                     name=f"Earlier ({older['created_at'][:10]})",
                                     orientation="h", marker_color="#5b8cff"))
                fig.add_trace(go.Bar(y=[r["parameter"] for r in comp["rows"]],
                                     x=[r["new_value"] for r in comp["rows"]],
                                     name=f"Later ({newer['created_at'][:10]})",
                                     orientation="h", marker_color="#2ee6a6"))
                fig.update_layout(title="Earlier vs later values", barmode="group",
                                  paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                  font_color="#eaf4ff", yaxis=dict(autorange="reversed"))
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                st.download_button("⬇ Download comparison CSV",
                                   pd.DataFrame(rows).to_csv(index=False).encode("utf-8"),
                                   "MediScan_comparison.csv", "text/csv")
            else:
                st.info("These two reports share no recognized parameters.")
            if comp["qual_rows"]:
                st.markdown(f"#### {t('other_findings', LANG)}")
                qrows = []
                for r in comp["qual_rows"]:
                    qrows.append({
                        "Finding": r["parameter"],
                        f"Earlier ({older['created_at'][:10]})": f"{r['old_value_text']} ({status_word(r['old_status'], LANG)})",
                        f"Later ({newer['created_at'][:10]})": f"{r['new_value_text']} ({status_word(r['new_status'], LANG)})",
                        # Pro 6: the reference is shown, never left blank.
                        "Reference": r.get("reference") or qualitative_reference(r["parameter"]),
                        "Trend": t(r["trend"].lower(), LANG) if r["trend"] in ("Improved", "Worsened", "Unchanged", "Changed") else r["trend"],
                    })
                st.dataframe(pd.DataFrame(qrows), use_container_width=True, hide_index=True)
            if comp["only_in_older"] or comp["only_in_newer"] or comp["qual_only_in_older"] or comp["qual_only_in_newer"]:
                st.caption("Only in earlier report: " + (", ".join(comp["only_in_older"] + comp["qual_only_in_older"]) or "—") +
                           " · Only in later report: " + (", ".join(comp["only_in_newer"] + comp["qual_only_in_newer"]) or "—"))

# ============================ VISUAL ANALYTICS ============================
elif page == "analytics":
    st.subheader(t("analytics", LANG))
    render_analytics(latest, st.session_state.get("latest_qualitative"))

# ============================ REMINDERS ============================
elif page == "reminders":
    st.subheader(t("reminders", LANG))
    st.markdown('<div class="small-muted">Reminders work while this app is open: the list below and the "Due now" banner show what is due. '
                'Streamlit cannot send phone notifications by itself, so for a phone alert import each reminder\'s .ics file into '
                'Google Calendar or Outlook — the file carries the repeat and the alert time, so your phone will remind you.</div>',
                unsafe_allow_html=True)
    if st.button("🔄 " + t("check_now", LANG), key="reminders_check_now"):
        st.rerun()
    if due_now:
        st.warning(f"⏰ {t('due_now', LANG)}: " +
                   ", ".join(f"{r['title']} ({to_12h(r['remind_time'])})" for r in due_now))
        st.markdown(f"### {t('due_now', LANG)}")
        for r in due_now:
            dc = st.columns([4, 1])
            dc[0].markdown(f"**{r['title']}** · {to_12h(r['remind_time'])}"
                           + (f"  \n<span class='small-muted'>{r['note']}</span>" if r.get("note") else ""),
                           unsafe_allow_html=True)
            if dc[1].button("Done", key=f"due_done_{r['id']}"):
                set_reminder_done(r["id"], True, user_id=_uid())
                st.rerun()
    with st.form("reminder_form"):
        f1, f2, f3 = st.columns(3)
        kind = f1.selectbox("Type", ["Medicine", "Appointment"],
                            format_func=lambda k: t("medicine", LANG) if k == "Medicine" else t("appointment", LANG))
        title = f2.text_input("Title", placeholder="e.g. Vitamin D tablet / Dr. Rao visit")
        rdate = f3.date_input("Date", value=date.today())
        f4, f5, f6 = st.columns(3)
        hour12 = f4.selectbox("Hour", list(range(1, 13)), index=8)
        minute = f5.selectbox("Minute", [f"{m:02d}" for m in range(0, 60, 5)], index=0)
        ampm = f6.selectbox("AM / PM", ["AM", "PM"], index=0)
        f7, f8 = st.columns(2)
        repeat_choice = f7.selectbox(t("repeat", LANG), ["once", "daily", "weekly"],
                                     format_func=lambda v: {"once": t("repeat_once", LANG),
                                                          "daily": t("repeat_daily", LANG),
                                                          "weekly": t("repeat_weekly", LANG)}[v])
        alarm_choice = f8.selectbox(t("alert_me", LANG), [0, 15, 30, 60],
                                    format_func=lambda v: {0: t("alert_at_time", LANG),
                                                         15: t("alert_15", LANG),
                                                         30: t("alert_30", LANG),
                                                         60: t("alert_60", LANG)}[v])
        note = st.text_input("Note (optional)", placeholder="e.g. After breakfast")
        if st.form_submit_button("＋ Add reminder", type="primary"):
            if not title.strip():
                st.error("Please enter a title for the reminder.")
            else:
                rtime24 = to_24h(hour12, int(minute), ampm)
                add_reminder(kind, title.strip(), rdate.isoformat(), rtime24, note.strip(),
                             repeat=repeat_choice, alarm_minutes=alarm_choice, user_id=_uid())
                st.success("Reminder added.")
                st.rerun()
    st.markdown("### Upcoming reminders")
    upcoming = get_reminders(user_id=_uid()) if DB_OK else []
    if not upcoming:
        st.info("No reminders yet. Add a medicine or appointment reminder above.")
    for r in upcoming:
        cols = st.columns([3, 2, 2, 1, 1, 1])
        extra = []
        if r.get("repeat", "once") != "once":
            extra.append({"daily": t("repeat_daily", LANG),
                          "weekly": t("repeat_weekly", LANG)}.get(r["repeat"], ""))
        if r.get("alarm_minutes"):
            extra.append(f"⏰ {r['alarm_minutes']} min before")
        detail = (r.get("note", "") or "") + ((" · " + " · ".join(extra)) if extra else "")
        cols[0].markdown(f"**{r['title']}**" + (f"  \n<span class='small-muted'>{detail}</span>" if detail else ""),
                         unsafe_allow_html=True)
        cols[1].write("💊 " + t("medicine", LANG) if r["kind"] == "Medicine" else "🩺 " + t("appointment", LANG))
        cols[2].write(f"{r['remind_date']} · {to_12h(r['remind_time'])}")
        if cols[3].button("Done", key=f"done_{r['id']}"):
            set_reminder_done(r["id"], True, user_id=_uid())
            st.rerun()
        cols[4].download_button("📅 .ics", reminder_to_ics(r),
                                file_name=f"MediScan_reminder_{r['id']}.ics",
                                mime="text/calendar", key=f"ics_{r['id']}")
        if cols[5].button("✕", key=f"del_{r['id']}"):
            delete_reminder(r["id"], user_id=_uid())
            st.rerun()

# ============================ HEALTH SUMMARY ============================
elif page == "summary":
    st.subheader(t("summary", LANG))
    if not details:
        st.info("Analyze and save at least one report to generate a health summary.")
    else:
        # Pro 5: the summary sentences are translated; parameter names,
        # numbers and dates stay as they are. The doctor-sharing
        # questions stay English — they are for a doctor visit.
        summary_lang = st.selectbox(t("summary_language", LANG), ["en", "ta", "hi", "te"],
                                    format_func=lambda c: LANGUAGES[c], index=0, key="summary_lang")
        summary = build_health_summary(profile, details, lang=summary_lang)
        st.markdown(f"**{summary['reports']}** report(s) · **{summary['total_parameters']}** parameters · "
                    f"{summary['first_date'][:10]} → {summary['last_date'][:10]}")
        for line in summary["lines"]:
            st.markdown(f"- {line}")
        if summary["flagged"]:
            # Pro 6: a flagged word finding shows its reference —
            # "Urine Glucose +1 (Present; normally Absent)" — instead
            # of leaving the reference unknown.
            def _flag_label(f):
                if f.get("reference"):
                    return (f"{f['parameter']} {fmt_value(f['value'])} "
                            f"({status_word(f['status'], LANG)}; normally {f['reference']})")
                return (f"{f['parameter']} — {fmt_value(f['value'])} {f['unit']} "
                        f"({status_word(f['status'], LANG)})")
            st.warning("⚠ Currently flagged: " + ", ".join(_flag_label(f) for f in summary["flagged"]))
        # The downloadable PDF is always English: the PDF font cannot
        # render Tamil / Hindi / Telugu script.
        summary_en = build_health_summary(profile, details, lang="en") if summary_lang != "en" else summary
        pdf_bytes = create_health_summary_pdf(profile, summary_en)
        txt = "\n".join([f"MediScan AI — Health Summary",
                         f"Reports: {summary['reports']} | {summary['first_date'][:10]} to {summary['last_date'][:10]}",
                         ""] + summary["lines"])
        d1, d2 = st.columns(2)
        d1.download_button("📄 " + t("download_pdf", LANG), pdf_bytes,
                           "MediScan_AI_Health_Summary.pdf", "application/pdf")
        d2.download_button("⬇ Download summary as text", txt.encode("utf-8"),
                           "MediScan_AI_Health_Summary.txt", "text/plain")
        st.caption("The downloadable PDF is in English because the PDF font cannot render Tamil / Hindi / Telugu script. The summary above is shown in your chosen language; the doctor-sharing questions stay English — they are for a doctor visit.")

# ============================ DOCTOR SHARING ============================
elif page == "doctor":
    st.subheader(t("doctor", LANG))
    st.markdown('<div class="small-muted">Build a clean, exportable pack for your doctor: the reports you choose, a visit summary and questions to ask. Share the PDF on WhatsApp, email or print it.</div>', unsafe_allow_html=True)
    if not details:
        st.info("Analyze and save at least one report to share it with your doctor.")
    else:
        options = {f"{h['label']} — {h['created_at'][:10]} (#{h['id']})": h for h in details}
        chosen_labels = st.multiselect("Choose reports to include", list(options),
                                       default=[list(options)[-1]])
        include_questions = st.checkbox("Include visit summary and questions", value=True)
        if chosen_labels:
            chosen = [options[label] for label in chosen_labels]
            prep = consultation_prep(chosen[-1]["results"], chosen[-1]["label"],
                                     qualitative=chosen[-1].get("qualitative", []))
            st.markdown("#### Visit summary")
            st.text_area("Copy this summary for your appointment", prep["summary"], height=200,
                         key="doctor_summary_text")
            st.markdown("#### Questions you may want to ask")
            for q in prep["questions"]:
                st.markdown(f"- {q}")
            pack_pdf = create_doctor_pack_pdf(profile, chosen, prep["summary"],
                                              prep["questions"] if include_questions else [])
            txt = (f"MediScan AI — Report pack for your doctor\n\n" + prep["summary"] +
                   "\n\nQuestions to ask:\n" + "\n".join("- " + q for q in prep["questions"]))
            all_rows = []
            for h in chosen:
                for r in h["results"]:
                    all_rows.append({"Report": h["label"], "Date": h["created_at"][:10],
                                     "Parameter": r["parameter"], "Value": fmt_value(r["value"]),
                                     "Unit": r.get("unit", ""), "Reference": r.get("reference_range", ""),
                                     "Status": r.get("status", "")})
                for q in h.get("qualitative", []):
                    all_rows.append({"Report": h["label"], "Date": h["created_at"][:10],
                                     "Parameter": q["parameter"], "Value": q["value_text"],
                                     # Pro 6: the real reference, never a generic fallback.
                                     "Unit": "", "Reference": q.get("reference") or qualitative_reference(q.get("parameter", "")),
                                     "Status": q.get("status", "")})
            c1, c2, c3 = st.columns(3)
            c1.download_button("📄 Download doctor pack (PDF)", pack_pdf,
                               "MediScan_Doctor_Pack.pdf", "application/pdf")
            c2.download_button("⬇ Download pack as text", txt.encode("utf-8"),
                               "MediScan_Doctor_Pack.txt", "text/plain")
            c3.download_button("⬇ Download all values (CSV)",
                               pd.DataFrame(all_rows).to_csv(index=False).encode("utf-8"),
                               "MediScan_Doctor_Pack.csv", "text/csv")
            st.caption("Tip: on your phone, share the downloaded PDF to WhatsApp or email straight from the Downloads folder.")
        else:
            st.info("Select at least one report above.")

# ============================ REPORT HISTORY ============================
elif page == "history":
    st.subheader(t("history", LANG))
    if history:
        hist_df = pd.DataFrame(history)
        st.dataframe(hist_df, use_container_width=True, hide_index=True)
        st.download_button("⬇ Export history CSV", hist_df.to_csv(index=False).encode("utf-8"),
                           "MediScan_history.csv", "text/csv")
        st.markdown("#### View or delete a saved report")
        options = {f"{h['label']} — {h['created_at'][:10]} (#{h['id']})": h for h in details}
        chosen_label = st.selectbox("Saved report", list(options))
        chosen = options[chosen_label]
        _hist_df = pd.DataFrame(chosen["results"])[["parameter", "value", "unit", "reference_range", "status"]]
        _hist_df["value"] = _hist_df["value"].map(fmt_value)
        st.dataframe(_hist_df,
                     use_container_width=True, hide_index=True)
        if chosen.get("qualitative"):
            st.markdown(f"#### {t('other_findings', LANG)}")
            # Pro 6: the real reference, never blank (old saved rows
            # may lack "reference").
            _qdf = pd.DataFrame([{
                "parameter": q["parameter"], "value_text": q["value_text"],
                "reference": q.get("reference") or qualitative_reference(q.get("parameter", "")),
                "status": q["status"]} for q in chosen["qualitative"]])
            st.dataframe(_qdf[["parameter", "value_text", "reference", "status"]],
                         use_container_width=True, hide_index=True)
        if st.button("🗑 Delete this report", key="delete_report"):
            delete_analysis(chosen["id"], user_id=_uid())
            st.success("Report deleted.")
            st.rerun()
    else:
        st.info("No saved reports yet. Analyze a report to build your history.")
        st.caption("If you upgraded from an older version, your reports are in that folder's "
                   "database file — copy database/medical_history.db from the old app folder "
                   "into this one's database folder.")

# ============================ ABOUT ============================
else:
    st.subheader(t("about", LANG))
    st.markdown("""
    **MediScan AI — Aurora Pro** is a Python-based educational prototype for document extraction, selected laboratory parameter parsing, visualization and report organization.
      MediScan AI contributes to sustainability by using Artificial Intelligence to analyse medical reports quickly and efficiently, reducing the need for excessive paperwork and manual work. It promotes digital healthcare by allowing users to upload and analyse medical reports online, saving paper, time, and resources. It also helps reduce unnecessary hospital visits by making medical information easier to access and understand. By improving healthcare efficiency and supporting eco-friendly digital solutions, MediScan AI contributes to environmental sustainability and promotes better healthcare services for everyone.
    **Included features**
    - **Home** — hero, live statistics, quick actions, feature cards and "How it works", plus local registration / login (see below)
    - **3D Body** — animated stylised 3D anatomy (Three.js primitives only) with a pulsing heart; tap an organ to see what it does and your related results, with one Plotly gauge per parameter. If the 3D library cannot load, a clickable SVG body diagram is shown instead.
    - **Multilingual health summary** — the summary sentences can be read in English, Tamil, Hindi or Telugu; parameter names, numbers and dates stay as they are, and the doctor-sharing questions stay English
    - Hybrid PDF text extraction and page-by-page Tesseract OCR
    - Laboratory parameter parsing (63 numeric tests, plus 8 urine findings as word findings) and example-range flags — word findings now count in the analysis totals, the health summary, report comparison and the doctor pack
    - Decimal-comma readings ("5,6") are understood as 5.6, while Indian thousands grouping ("1,45,000") is kept as 145000
    - Interactive Plotly charts and animated Aurora Glass interface
    - **Patient Dashboard** — personal profile, report statistics and trends
    - **Compare Reports** — two reports across dates, with deltas and trends
    - **MediX Voice** — record a question, get a spoken answer (needs internet). Pick a language or use Auto-detect: MediX understands and answers in English, Tamil, Hindi or Telugu, and speaks the answer in that language. MediX also sets reminders from voice or text, explains your report in plain words, and looks up general health questions on the free web with the source shown.
    - **Accounts & login** — registration and login come first: nothing in the app opens until you are logged in, and your reports, reminders and profile are visible only to your account.
    - **Multilingual UI** — English, Tamil, Hindi, Telugu for navigation, headings, buttons and status words
    - **Reminders** — medicine / appointment reminders with AM/PM time, Repeat (Once / Every day / Every week) and "Alert me" (at the time / 15 / 30 / 60 min before), plus .ics calendar export with a real repeat rule and alarm
    - **AI Health Summary** — plain-language summary across all reports, downloadable PDF
    - **Doctor Sharing** — exportable PDF + text + CSV pack for your doctor
    - CSV and PDF report exports, local SQLite report history

    **Accounts (local only)**
    - Registration and login work on this computer only — there is no cloud account and no email is sent. Passwords are stored hashed (PBKDF2-HMAC-SHA256, 100,000 iterations, a random salt per user) and cannot be recovered: if you forget yours, create a new account.
    - **Login is mandatory** — every action opens only after registration and login; there is no Demo mode. Reports saved in the old Demo mode belong to no account and no longer appear.

    **Notes**
    - Voice transcription and spoken answers need internet access; typing to MediX always works.
    - Reminders are in-app plus .ics calendar files — the in-app list and "Due now" banner work while the app is open. Streamlit cannot send phone notifications by itself, so import the .ics file into Google Calendar or Outlook and your phone will remind you.
    - PDF headings are in English because the PDF font cannot render Tamil / Hindi / Telugu script; the app interface itself is translated.

    **Reference ranges:** This app judges every value against its own built-in standard adult reference ranges, researched from MedlinePlus, Medscape/StatPearls and Indian lab references (Apollo, Lupin) — see REFERENCE_RANGES.md for the full table and sources. It does NOT use the range printed on your report: upload your test results, and the app applies its own defaults. Standard ranges vary slightly by laboratory, age and sex, so a borderline flag is a prompt to check with your clinician, not a diagnosis.

    **Medical safety:** This software does not diagnose, predict disease, or recommend treatment. Verify every extracted value against the original report and consult a qualified healthcare professional.
    """)
