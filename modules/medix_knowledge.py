"""MediX knowledge base (Pro 16): everything MediX knows without the
internet, so it can answer demands about the app itself and about
every laboratory parameter MediScan AI understands.

Two kinds of knowledge:
  1. App knowledge — every page, feature and how-to (upload, login,
     reminders, .ics phone alerts, voice, languages, the MediX key,
     Google fetch setup, privacy, status meanings).
  2. Parameter knowledge — a plain-English description of all 63
     numeric parameters (ranges come live from modules.analyzer, so
     they can never drift from the analyser) plus aliases users
     actually type ("sgpt", "sugar", "hb", "plt").

``knowledge_answer`` returns an instant answer for app questions and
for normal-range / my-value questions. General health questions are
NOT answered here first — agent.py fetches those from Google / the
web, and uses this module as the offline fallback and as context
for the LLM system prompt (``app_knowledge_summary``).
"""
import re

from modules.analyzer import DUAL_RANGES, RANGES

# ---------------------------------------------------------- parameters
# One plain sentence per parameter: what it is / what it reflects.
PARAMETER_INFO = {
    "Hemoglobin": "the protein in red blood cells that carries oxygen around the body; low values are a sign of anaemia.",
    "WBC Count": "the number of white blood cells, the infection-fighting cells; high often means infection or inflammation, low can mean weak immunity.",
    "RBC Count": "the number of red blood cells that carry oxygen.",
    "Platelet Count": "the number of platelets, the cell fragments that help blood clot.",
    "Fasting Blood Glucose": "blood sugar after at least 8 hours without food; the main screening test for diabetes.",
    "Random Blood Glucose": "blood sugar measured at any time of day, regardless of meals.",
    "Postprandial Blood Sugar": "blood sugar 2 hours after a meal; under 140 is normal, 140-199 is the prediabetes range, 200+ is the diabetes range.",
    "HbA1c": "average blood sugar over the last 2-3 months; 5.7-6.4% is prediabetes and 6.5% or more is the diabetes range.",
    "Total Cholesterol": "the total amount of cholesterol in the blood; lower is generally better for heart health.",
    "HDL Cholesterol": "the 'good' cholesterol that carries cholesterol away from arteries; higher is protective.",
    "LDL Cholesterol": "the 'bad' cholesterol that builds up in artery walls; lower is better.",
    "Triglycerides": "a type of fat in the blood; high values raise heart and pancreas risk.",
    "Creatinine": "a waste product filtered by the kidneys; high values suggest the kidneys are not filtering well.",
    "Urea": "a waste product from protein breakdown, cleared by the kidneys.",
    "Uric Acid": "a waste product from purines; high values can cause gout and kidney stones.",
    "ALT (SGPT)": "a liver enzyme; high values suggest liver cell irritation or damage.",
    "AST (SGOT)": "an enzyme found in liver, heart and muscle; high values suggest tissue damage, often liver.",
    "Total Bilirubin": "a yellow pigment from broken-down red cells, processed by the liver; high values cause jaundice.",
    "Albumin": "the main protein made by the liver; low values can mean liver, kidney or nutrition problems.",
    "Total Protein": "albumin plus globulins in the blood; reflects nutrition, liver and immune status.",
    "ALP": "an enzyme from liver, bile ducts and bone; high values can mean bile duct blockage or bone activity.",
    "Sodium": "the main electrolyte controlling fluid balance and nerve function.",
    "Potassium": "an electrolyte vital for heart rhythm and muscle function; both high and low are dangerous.",
    "Calcium": "the mineral for bones, nerves and muscles, tightly controlled by hormones.",
    "Vitamin D": "the sunshine vitamin needed for bone health and immunity; low values are very common.",
    "Vitamin B12": "a vitamin needed for nerves and red blood cells; low values cause anaemia and nerve symptoms.",
    "TSH": "the pituitary hormone that controls the thyroid; high usually means an underactive thyroid, low an overactive one.",
    "MCV": "the average size of red blood cells; helps classify the type of anaemia.",
    "MCH": "the average amount of hemoglobin in each red blood cell.",
    "MCHC": "the average concentration of hemoglobin inside red blood cells.",
    "RDW": "how much red blood cell sizes vary; high values appear early in iron deficiency.",
    "Hematocrit": "the percentage of blood volume made up of red blood cells.",
    "Free T3": "the active thyroid hormone that sets body metabolism speed.",
    "Free T4": "the main thyroid hormone, converted to active T3 in tissues.",
    "Total T3": "total thyroid T3 hormone, bound plus free.",
    "Total T4": "total thyroid T4 hormone, bound plus free.",
    "Troponin I": "a heart-muscle protein released when heart muscle is damaged; any rise needs urgent medical review.",
    "CK-MB": "an enzyme released from damaged heart muscle.",
    "BNP": "a hormone released when the heart is stretched; high values suggest heart failure strain.",
    "CRP": "a general inflammation marker; rises with infection and inflammation anywhere in the body.",
    "hs-CRP": "high-sensitivity CRP, used to estimate heart-disease risk from low-grade inflammation.",
    "ESR": "how fast red cells settle; a slow, general marker of inflammation.",
    "Ferritin": "the iron-storage protein; low means iron deficiency, high can mean inflammation or iron overload.",
    "Serum Iron": "the iron circulating in blood right now; varies through the day.",
    "TIBC": "the blood's total capacity to carry iron; high in iron deficiency.",
    "Folate": "a B vitamin needed to make red blood cells; low values cause anaemia.",
    "Chloride": "an electrolyte that works with sodium to balance fluids and acid levels.",
    "Bicarbonate": "the blood's main base, keeping acid levels balanced; reflects kidney and lung function.",
    "Phosphorus": "a mineral for bones and energy, balanced with calcium by the kidneys.",
    "Direct Bilirubin": "the processed form of bilirubin; high values point to liver or bile duct problems.",
    "GGT": "a liver/bile-duct enzyme sensitive to alcohol and bile flow problems.",
    "LDH": "an enzyme in almost all tissues; high values mean some tissue damage somewhere.",
    "BUN": "blood urea nitrogen, another kidney-function waste marker.",
    "VLDL": "a cholesterol-carrying particle rich in triglycerides; lower is better.",
    "PSA": "a prostate protein; high values need prostate evaluation, not only cancer.",
    "Urine pH": "how acidic or alkaline the urine is.",
    "Urine Specific Gravity": "how concentrated the urine is; reflects hydration and kidney concentrating ability.",
    "Neutrophils": "the most common white cells; they rise first in bacterial infection.",
    "Lymphocytes": "white cells that fight viruses and make antibodies.",
    "Monocytes": "white cells that clean up debris and fight chronic infection.",
    "Eosinophils": "white cells linked to allergy and parasites.",
    "Basophils": "the rarest white cells, involved in allergic reactions.",
    "Magnesium": "a mineral needed for muscles, nerves and heart rhythm.",
}

# Words users type -> canonical parameter name.
PARAMETER_ALIASES = {
    "hb": "Hemoglobin", "haemoglobin": "Hemoglobin", "hemoglobin": "Hemoglobin",
    "wbc": "WBC Count", "rbc": "RBC Count", "plt": "Platelet Count",
    "platelet": "Platelet Count", "platelets": "Platelet Count",
    "fbs": "Fasting Blood Glucose", "fasting sugar": "Fasting Blood Glucose",
    "rbs": "Random Blood Glucose", "random sugar": "Random Blood Glucose",
    "ppbs": "Postprandial Blood Sugar", "postprandial": "Postprandial Blood Sugar",
    "after food sugar": "Postprandial Blood Sugar",
    "hba1c": "HbA1c", "a1c": "HbA1c",
    "hdl": "HDL Cholesterol", "ldl": "LDL Cholesterol",
    "triglyceride": "Triglycerides", "tg": "Triglycerides",
    "sgpt": "ALT (SGPT)", "alt": "ALT (SGPT)",
    "sgot": "AST (SGOT)", "ast": "AST (SGOT)",
    "bilirubin": "Total Bilirubin", "alp": "ALP", "alkaline phosphatase": "ALP",
    "tsh": "TSH", "thyroid": "TSH",
    "vitamin d3": "Vitamin D", "25-oh": "Vitamin D",
    "b12": "Vitamin B12", "cobalamin": "Vitamin B12",
    "pcv": "Hematocrit", "hematocrit": "Hematocrit", "haematocrit": "Hematocrit",
    "mcv": "MCV", "mch": "MCH", "mchc": "MCHC", "rdw": "RDW",
    "crp": "CRP", "esr": "ESR", "psa": "PSA", "bun": "BUN",
    "ggt": "GGT", "ldh": "LDH", "tibc": "TIBC", "vldl": "VLDL",
    "creatinine": "Creatinine", "urea": "Urea", "uric acid": "Uric Acid",
    "sodium": "Sodium", "potassium": "Potassium", "calcium": "Calcium",
    "albumin": "Albumin", "ferritin": "Ferritin", "folate": "Folate",
    "magnesium": "Magnesium", "chloride": "Chloride",
    "phosphorus": "Phosphorus", "bicarbonate": "Bicarbonate",
    "troponin": "Troponin I", "cholesterol": "Total Cholesterol",
    "glucose": "Random Blood Glucose", "sugar": "Random Blood Glucose",
}

_RANGE_LINE = {
    "en": "Normal range used by MediScan AI: {range}.",
    "ta": "MediScan AI பயன்படுத்தும் இயல்பு வரம்பு: {range}.",
    "hi": "MediScan AI द्वारा उपयोग की जाने वाली सामान्य सीमा: {range}.",
    "te": "MediScan AI ఉపయోగించే సాధారణ పరిధి: {range}.",
}
_YOUR_VALUE = {
    "en": "In your latest analysed report: {value} {unit} ({status}).",
    "ta": "உங்கள் சமீபத்திய அறிக்கையில்: {value} {unit} ({status}).",
    "hi": "आपकी नवीनतम रिपोर्ट में: {value} {unit} ({status}).",
    "te": "మీ తాజా నివేదికలో: {value} {unit} ({status}).",
}


def range_text(name: str) -> str:
    """'70–99 mg/dL' for a parameter, from the analyser's own table."""
    if name in DUAL_RANGES:
        return " or ".join(f"{lo:g}–{hi:g} {unit}"
                            for unit, (lo, hi) in DUAL_RANGES[name].items())
    low, high, unit = RANGES[name]
    if high >= 999:  # open-ended top (HDL: higher is protective)
        return f"above {low:g} {unit}".strip()
    if low == 0:
        return f"up to {high:g} {unit}".strip()
    return f"{low:g}–{high:g} {unit}".strip()


def find_parameter(question: str):
    """Canonical parameter name mentioned in the question, or None.
    Longest match wins so 'fasting blood glucose' beats 'glucose'."""
    q = " " + re.sub(r"[^a-z0-9%+.-]+", " ", (question or "").lower()) + " "
    best, best_len = None, 0
    names = {name.lower(): name for name in PARAMETER_INFO}
    names.update(PARAMETER_ALIASES)
    for alias, canonical in names.items():
        if len(alias) <= best_len:
            continue
        if f" {alias} " in q or f" {alias}s " in q:
            best, best_len = canonical, len(alias)
    return best


def parameter_answer(name: str, latest_results=None, lang: str = "en") -> str:
    """Description + normal range + the user's own value when known."""
    lines = [f"{name} is {PARAMETER_INFO[name]}"]
    lines.append(_RANGE_LINE.get(lang, _RANGE_LINE["en"]).format(
        range=range_text(name)))
    for r in latest_results or []:
        if r.get("parameter") == name:
            lines.append(_YOUR_VALUE.get(lang, _YOUR_VALUE["en"]).format(
                value=r.get("value"), unit=r.get("unit", ""),
                status=r.get("status", "")))
            break
    return " ".join(lines)


# ------------------------------------------------------------- app help
# (keywords, answer). First match wins; keep specific entries first.
APP_KNOWLEDGE = [
    (("google", "fetch", "search the web", "internet"),
     "I fetch details for your questions in this order: if the app owner "
     "has set a Gemini key, I ask Gemini with Google Search grounding, so "
     "answers come from Google with source links. If a Google Custom "
     "Search key is configured, I fetch Google results directly. With no "
     "key at all, I fetch from DuckDuckGo and Wikipedia. Either way I "
     "show the source under the answer."),
    (("api key", "gemini key", "medix key", "openai key", "set the key",
      "add key", "own key"),
     "The MediX key is set by the app owner only — there is no key box in "
     "the app. On Streamlit Cloud it goes in App settings → Secrets as "
     "MEDIX_API_KEY (a Gemini key from Google AI Studio, or an OpenAI "
     "sk- key). Locally it can sit in a .medix_key file in the app "
     "folder. With a Gemini key I also fetch answers from Google Search."),
    (("upload", "analyse a report", "analyze a report", "add report",
      "scan report", "photo of report", "pdf report"),
     "Open Analyze Lab Report, upload a PDF or a clear photo/scan of the "
     "report, then press Analyze. MediScan AI reads the values with OCR, "
     "flags each one against its normal range, and saves it to your "
     "account. For best results use a straight, well-lit image with the "
     "full table visible."),
    (("login", "log in", "register", "sign up", "account", "password",
      "forgot password", "logout", "log out"),
     "Everything in MediScan AI needs an account: register with name, "
     "email and password, then log in. Passwords are stored hashed on "
     "this computer/app only and cannot be recovered — if you forget "
     "yours, create a new account. Each account sees only its own "
     "reports, reminders and profile. Log out from the sidebar."),
    (("reminder", "alarm", "medicine time", "ics", "phone alert",
      "notification"),
     "Set reminders on the Reminders page, or just ask me: \"remind me to "
     "take my tablet at 8 pm\", \"remind me every day at 7:30 am\". "
     "Reminders show inside the app while it is open; for a phone alert, "
     "download the reminder's .ics file and import it into Google "
     "Calendar or Outlook — the file carries the repeat and alert time."),
    (("voice", "speak", "microphone", "record", "talk to you", "audio"),
     "Use Record a question under my chat in the sidebar: speak in "
     "English, Tamil, Hindi or Telugu and I answer in the same language, "
     "in text and by voice. You can also type. If recording fails, allow "
     "microphone permission in the browser and try again."),
    (("language", "tamil", "hindi", "telugu", "translate"),
     "The whole app and my answers work in English, Tamil, Hindi and "
     "Telugu. Pick the interface language in the sidebar; I detect the "
     "language of each message you send and reply in that language."),
    (("dashboard", "patient dashboard"),
     "Patient Dashboard shows your latest report at a glance: flagged "
     "values first, gauges, and how each parameter sits against its "
     "normal range."),
    (("3d", "body", "organ"),
     "The 3D Body page shows an interactive body model; flagged "
     "parameters highlight the related organ system so you can see where "
     "a result belongs."),
    (("compare", "comparison", "trend", "progress", "previous report"),
     "Compare Reports puts two analysed reports side by side so you can "
     "see whether a value improved or worsened between dates."),
    (("analytics", "chart", "graph", "visual"),
     "Visual Analytics draws charts of your parameters over time and "
     "against their normal ranges, from all reports saved in your "
     "account."),
    (("health summary", "summary pdf", "download pdf", "export"),
     "Health Summary builds a readable summary of your latest results "
     "and lets you download it as a PDF."),
    (("doctor", "share with doctor", "doctor sharing"),
     "Doctor Sharing prepares a pack for your clinician: latest results, "
     "flagged values and suggested questions, downloadable as a PDF to "
     "share or print."),
    (("history", "past reports", "old reports", "saved reports"),
     "Report History lists every report analysed in your account, "
     "newest first. On Streamlit Cloud the database resets when the app "
     "restarts, so history there is per-restart; locally it persists."),
    (("slightly high", "slightly low", "status", "flagged", "colour",
      "color", "amber", "red"),
     "Statuses: Normal is inside the range. Slightly High/Low means "
     "outside the range by up to 20% (amber). High/Low means more than "
     "20% outside (red). Flagged values are the ones worth discussing "
     "with a clinician first."),
    (("reference range", "range used", "which range"),
     "MediScan AI judges values against built-in standard adult ranges "
     "(combined male/female), shown next to every result — ask me "
     "\"normal range of creatinine\" for any test. Your laboratory's own "
     "printed range may differ slightly."),
    (("privacy", "my data", "stored", "safe", "secure"),
     "Reports, reminders and your profile are stored in the app's own "
     "database under your account; passwords are hashed. Nothing is "
     "shared unless you download/share a PDF yourself. When I fetch web "
     "details, only your question text is sent to the search service."),
    (("accuracy", "accurate", "wrong value", "ocr", "misread", "error in"),
     "Values are read by OCR, so always verify extracted numbers against "
     "the printed report before acting on them — a blurry photo can "
     "misread digits. MediScan AI is an educational prototype and does "
     "not diagnose or prescribe."),
    (("what can you do", "help", "features", "pages", "options"),
     None),  # handled by the localised help text in agent.py
    (("mediscan", "this app", "about this app", "about mediscan"),
     "MediScan AI reads laboratory reports (PDF/photo), extracts the "
     "values, flags them against normal ranges, and helps you track "
     "them over time: dashboard, 3D body, compare, analytics, "
     "reminders, health summary PDF and doctor sharing — in English, "
     "Tamil, Hindi and Telugu, with me, MediX, as your assistant."),
]

_RANGE_QUESTION = ("normal range", "range of", "range for", "should be",
                   "is my", "my value", "is it normal", "is that normal",
                   "high or low", "too high", "too low")


def knowledge_answer(question: str, latest_results=None, lang: str = "en"):
    """Instant offline answer for app questions and range/my-value
    questions, or None when the question should be fetched instead.
    App answers are English-only (the localised help text covers
    other languages); range answers carry a localised range line."""
    q = (question or "").lower()
    # A named parameter + range wording beats generic app answers:
    # "normal range of creatinine" is about creatinine, not the app.
    name = find_parameter(question)
    if name and any(w in q for w in _RANGE_QUESTION):
        return parameter_answer(name, latest_results, lang)
    if lang == "en":
        for keywords, answer in APP_KNOWLEDGE:
            if answer and any(k in q for k in keywords):
                return answer
    return None


def parameter_fallback(question: str, latest_results=None, lang: str = "en"):
    """Offline fallback: if the question names a known parameter,
    answer from knowledge when fetching found nothing."""
    name = find_parameter(question)
    if name:
        return parameter_answer(name, latest_results, lang)
    return None


def app_knowledge_summary() -> str:
    """Compact app + parameter knowledge for the LLM system prompt,
    so a key-backed MediX knows the whole app and every test."""
    pages = ("Overview, Patient Dashboard, 3D Body, Analyze Lab Report "
             "(upload PDF/photo, OCR extraction), Compare Reports, "
             "Visual Analytics, Reminders (voice-set, .ics phone "
             "alerts), Health Summary (PDF), Doctor Sharing (PDF pack), "
             "Report History, About")
    params = "; ".join(f"{name} ({range_text(name)})"
                       for name in PARAMETER_INFO)
    return (
        "About the MediScan AI app you live in: login/registration is "
        "required for everything; each account sees only its own data. "
        f"Pages: {pages}. Languages: English, Tamil, Hindi, Telugu; "
        "voice questions and spoken answers in all four. Statuses: "
        "Normal, Slightly High/Low (<=20% outside range, amber), "
        "High/Low (>20% outside, red). The MediX API key is owner-set "
        "via Streamlit Secrets MEDIX_API_KEY; there is no Settings page. "
        "You fetch general health details from Google Search / the web "
        "and cite sources. "
        f"Parameters MediScan AI understands, with normal ranges: {params}. "
        "Urine word-findings (glucose, protein, blood, etc.) are "
        "normally Absent/Negative."
    )
