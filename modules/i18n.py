"""Multilingual UI strings: English, Tamil, Hindi, Telugu.

Scope (stated honestly in the README): the navigation, headings, buttons,
status words and summary headings are translated. Detailed medical
explanations stay in English, and laboratory test names stay in English
because that is how they are printed on Indian lab reports.
"""
from __future__ import annotations

LANGUAGES = {"en": "English", "ta": "தமிழ் (Tamil)", "hi": "हिन्दी (Hindi)", "te": "తెలుగు (Telugu)"}

# Language codes for speech recognition (Google) and gTTS.
SPEECH_LANG = {"en": "en-IN", "ta": "ta-IN", "hi": "hi-IN", "te": "te-IN"}
TTS_LANG = {"en": "en", "ta": "ta", "hi": "hi", "te": "te"}

_STRINGS = {
    "overview": {"en": "Overview", "ta": "மேலோட்டம்", "hi": "अवलोकन", "te": "అవలోకనం"},
    "dashboard": {"en": "Patient Dashboard", "ta": "நோயாளி டாஷ்போர்டு", "hi": "रोगी डैशबोर्ड", "te": "రోగి డాష్‌బోర్డ్"},
    "analyze": {"en": "Analyze Lab Report", "ta": "ஆய்வக அறிக்கையை பகுப்பாய்வு செய்க", "hi": "लैब रिपोर्ट विश्लेषण", "te": "ల్యాబ్ రిపోర్ట్ విశ్లేషణ"},
    "compare": {"en": "Compare Reports", "ta": "அறிக்கைகளை ஒப்பிடுக", "hi": "रिपोर्ट तुलना", "te": "రిపోర్టుల పోలిక"},
    "analytics": {"en": "Visual Analytics", "ta": "காட்சி பகுப்பாய்வு", "hi": "दृश्य विश्लेषण", "te": "దృశ్య విశ్లేషణ"},
    "reminders": {"en": "Reminders", "ta": "நினைவூட்டல்கள்", "hi": "अनुस्मारक", "te": "రిమైండర్లు"},
    "summary": {"en": "Health Summary", "ta": "சுகாதார சுருக்கம்", "hi": "स्वास्थ्य सारांश", "te": "ఆరోగ్య సారాంశం"},
    "doctor": {"en": "Doctor Sharing", "ta": "மருத்துவர் பகிர்வு", "hi": "डॉक्टर साझाकरण", "te": "డాక్టర్ షేరింగ్"},
    "history": {"en": "Report History", "ta": "அறிக்கை வரலாறு", "hi": "रिपोर्ट इतिहास", "te": "రిపోర్ట్ చరిత్ర"},
    "settings": {"en": "Settings", "ta": "அமைப்புகள்", "hi": "सेटिंग्स", "te": "సెట్టింగులు"},
    "about": {"en": "About", "ta": "பற்றி", "hi": "के बारे में", "te": "గురించి"},
    "reports_analyzed": {"en": "Reports analyzed", "ta": "பகுப்பாய்வு செய்யப்பட்ட அறிக்கைகள்", "hi": "विश्लेषित रिपोर्ट", "te": "విశ్లేషించిన రిపోర్టులు"},
    "parameters_tracked": {"en": "Parameters tracked", "ta": "கண்காணிக்கப்படும் அளவுருக்கள்", "hi": "ट्रैक किए गए पैरामीटर", "te": "ట్రాక్ చేసిన పారామితులు"},
    "flagged": {"en": "Flagged for review", "ta": "மதிப்பாய்வுக்கு குறிக்கப்பட்டவை", "hi": "समीक्षा हेतु चिह्नित", "te": "సమీక్ష కోసం గుర్తించినవి"},
    "high": {"en": "High", "ta": "அதிகம்", "hi": "उच्च", "te": "ఎక్కువ"},
    "low": {"en": "Low", "ta": "குறைவு", "hi": "कम", "te": "తక్కువ"},
    "slightly_high": {"en": "Slightly High", "ta": "சற்று அதிகம்", "hi": "थोड़ा उच्च", "te": "కొద్దిగా ఎక్కువ"},
    "slightly_low": {"en": "Slightly Low", "ta": "சற்று குறைவு", "hi": "थोड़ा कम", "te": "కొద్దిగా తక్కువ"},
    "normal": {"en": "Normal", "ta": "இயல்பு", "hi": "सामान्य", "te": "సాధారణ"},
    "check_unit": {"en": "Check unit", "ta": "அலகை சரிபார்க்கவும்", "hi": "इकाई जाँचें", "te": "యూనిట్ తనిఖీ చేయండి"},
    "improved": {"en": "Improved", "ta": "மேம்பட்டது", "hi": "सुधार", "te": "మెరుగుపడింది"},
    "worsened": {"en": "Worsened", "ta": "மோசமானது", "hi": "बिगड़ा", "te": "చెడిపోయింది"},
    "unchanged": {"en": "Unchanged", "ta": "மாறாமல்", "hi": "अपरिवर्तित", "te": "మారలేదు"},
    "changed": {"en": "Changed", "ta": "மாறியது", "hi": "बदला", "te": "మారింది"},
    "profile": {"en": "Your profile", "ta": "உங்கள் சுயவிவரம்", "hi": "आपकी प्रोफ़ाइल", "te": "మీ ప్రొఫైల్"},
    "save": {"en": "Save", "ta": "சேமி", "hi": "सहेजें", "te": "సేవ్ చేయండి"},
    "due_today": {"en": "Due today", "ta": "இன்று செய்ய வேண்டியது", "hi": "आज देय", "te": "ఈరోజు చేయవలసినది"},
    "medicine": {"en": "Medicine", "ta": "மருந்து", "hi": "दवा", "te": "మందు"},
    "appointment": {"en": "Appointment", "ta": "சந்திப்பு", "hi": "अपॉइंटमेंट", "te": "అపాయింట్‌మెంట్"},
    "download_pdf": {"en": "Download PDF", "ta": "PDF பதிவிறக்குக", "hi": "PDF डाउनलोड करें", "te": "PDF డౌన్‌లోడ్ చేయండి"},
    "not_diagnosis": {
        "en": "Educational aid only — not a diagnosis. Verify every value against your original report and consult a doctor.",
        "ta": "இது கல்வி உதவி மட்டுமே — நோயறிதல் அல்ல. ஒவ்வொரு மதிப்பையும் உங்கள் அசல் அறிக்கையுடன் சரிபார்த்து மருத்துவரை அணுகவும்.",
        "hi": "केवल शैक्षिक सहायता — निदान नहीं। प्रत्येक मान को अपनी मूल रिपोर्ट से जाँचें और डॉक्टर से सलाह लें।",
        "te": "ఇది విద్యా సహాయం మాత్రమే — నిర్ధారణ కాదు. ప్రతి విలువను మీ అసలు రిపోర్టుతో సరిచూసి వైద్యుడిని సంప్రదించండి.",
    },
    "ask_medix": {"en": "Ask MediX…", "ta": "MediX-இடம் கேளுங்கள்…", "hi": "MediX से पूछें…", "te": "MediXని అడగండి…"},
    "clear_chat": {"en": "🗑 Clear chat", "ta": "🗑 அரட்டையை நீக்கு", "hi": "🗑 चैट साफ़ करें", "te": "🗑 చాట్ తొలగించు"},
    "speak_answer": {"en": "🔊 Speak answer", "ta": "🔊 பதிலை ஒலிக்கச் செய்", "hi": "🔊 उत्तर सुनें", "te": "🔊 సమాధానం వినండి"},
    "record_question": {"en": "🎙️ Record a question", "ta": "🎙️ கேள்வியை பதிவு செய்க", "hi": "🎙️ प्रश्न रिकॉर्ड करें", "te": "🎙️ ప్రశ్న రికార్డ్ చేయండి"},
    "language": {"en": "Language / மொழி / भाषा / భాష", "ta": "மொழி", "hi": "भाषा", "te": "భాష"},
    "speak_in": {"en": "Speak in", "ta": "பேசும் மொழி", "hi": "बोलने की भाषा", "te": "మాట్లాడే భాష"},
    "auto_detect": {"en": "Auto-detect", "ta": "தானாகக் கண்டறி", "hi": "स्वतः पहचानें", "te": "ఆటో-గుర్తింపు"},
    "you_said": {"en": "You said", "ta": "நீங்கள் சொன்னது", "hi": "आपने कहा", "te": "మీరు చెప్పింది"},
    "detected_language": {"en": "Detected language", "ta": "கண்டறியப்பட்ட மொழி", "hi": "पहचानी गई भाषा", "te": "గుర్తించిన భాష"},
    "due_now": {"en": "Due now", "ta": "இப்போது செய்ய வேண்டியது", "hi": "अभी देय", "te": "ఇప్పుడు చేయవలసినది"},
    "check_now": {"en": "Check now", "ta": "இப்போது சரிபார்", "hi": "अभी जाँचें", "te": "ఇప్పుడు తనిఖీ చేయండి"},
    "repeat": {"en": "Repeat", "ta": "மீண்டும்", "hi": "दोहराएँ", "te": "పునరావృతం"},
    "repeat_once": {"en": "Once", "ta": "ஒரு முறை", "hi": "एक बार", "te": "ఒకసారి"},
    "repeat_daily": {"en": "Every day", "ta": "ஒவ்வொரு நாளும்", "hi": "हर दिन", "te": "ప్రతిరోజూ"},
    "repeat_weekly": {"en": "Every week (same weekday)", "ta": "ஒவ்வொரு வாரமும் (அதே வார நாள்)", "hi": "हर हफ्ते (उसी दिन)", "te": "ప్రతి వారం (అదే వారపు రోజు)"},
    "alert_me": {"en": "Alert me", "ta": "எனக்கு எச்சரி", "hi": "मुझे सचेत करें", "te": "నాకు హెచ్చరించండి"},
    "alert_at_time": {"en": "At the time", "ta": "அந்த நேரத்தில்", "hi": "समय पर", "te": "ఆ సమయంలో"},
    "alert_15": {"en": "15 minutes before", "ta": "15 நிமிடங்களுக்கு முன்", "hi": "15 मिनट पहले", "te": "15 నిమిషాల ముందు"},
    "alert_30": {"en": "30 minutes before", "ta": "30 நிமிடங்களுக்கு முன்", "hi": "30 मिनट पहले", "te": "30 నిమిషాల ముందు"},
    "alert_60": {"en": "1 hour before", "ta": "1 மணி நேரத்துக்கு முன்", "hi": "1 घंटा पहले", "te": "1 గంట ముందు"},
    "other_findings": {"en": "Other findings", "ta": "பிற கண்டுபிடிப்புகள்", "hi": "अन्य निष्कर्ष", "te": "ఇతర ఫలితాలు"},
    "present": {"en": "Present", "ta": "உள்ளது", "hi": "उपस्थित", "te": "ఉంది"},
    # --- Pro 5: homepage, accounts, 3D Body, multilingual summary ---
    "3d_body": {"en": "3D Body", "ta": "3D உடல்", "hi": "3D शरीर", "te": "3D శరీరం"},
    "account": {"en": "Account", "ta": "கணக்கு", "hi": "खाता", "te": "ఖాతా"},
    "login": {"en": "Log in", "ta": "உள்நுழை", "hi": "लॉग इन करें", "te": "లాగిన్"},
    "register": {"en": "Register", "ta": "பதிவு செய்", "hi": "रजिस्टर करें", "te": "నమోదు"},
    "logout": {"en": "Log out", "ta": "வெளியேறு", "hi": "लॉग आउट", "te": "లాగ్ అవుట్"},
    "email": {"en": "Email", "ta": "மின்னஞ்சல்", "hi": "ईमेल", "te": "ఇమెయిల్"},
    "password": {"en": "Password", "ta": "கடவுச்சொல்", "hi": "पासवर्ड", "te": "పాస్‌వర్డ్"},
    "confirm_password": {"en": "Confirm password", "ta": "கடவுச்சொல்லை உறுதி செய்", "hi": "पासवर्ड की पुष्टि करें", "te": "పాస్‌వర్డ్ నిర్ధారించండి"},
    "your_name": {"en": "Your name", "ta": "உங்கள் பெயர்", "hi": "आपका नाम", "te": "మీ పేరు"},
    "demo_mode": {"en": "Demo mode", "ta": "டெமோ முறை", "hi": "डेमो मोड", "te": "డెమో మోడ్"},
    "demo_mode_note": {
        "en": "Demo mode — this computer's shared data. Log in from the Home page for your own private space.",
        "ta": "டெமோ முறை — இந்த கணினியின் பகிரப்பட்ட தரவு. உங்கள் தனிப்பட்ட இடத்திற்கு முகப்பு பக்கத்தில் உள்நுழையவும்.",
        "hi": "डेमो मोड — इस कंप्यूटर का साझा डेटा। अपनी निजी जगह के लिए होम पेज से लॉग इन करें।",
        "te": "డెమో మోడ్ — ఈ కంప్యూటర్ భాగస్వామ్య డేటా. మీ స్వంత ప్రైవేట్ స్థలం కోసం హోమ్ పేజీ నుండి లాగిన్ చేయండి.",
    },
    # Pro 13: nothing in the app works until the user registers / logs in.
    "login_required_note": {
        "en": "Register or log in to use MediScan AI — reports, analysis, MediX and every other action open only after login. Your data stays private to your account.",
        "ta": "MediScan AI-ஐப் பயன்படுத்த பதிவு செய்யவும் அல்லது உள்நுழையவும் — அறிக்கைகள், பகுப்பாய்வு, MediX மற்றும் மற்ற எல்லா செயல்களும் உள்நுழைந்த பிறகே திறக்கும். உங்கள் தரவு உங்கள் கணக்கிற்கு மட்டுமே தனிப்பட்டது.",
        "hi": "MediScan AI का उपयोग करने के लिए पंजीकरण करें या लॉग इन करें — रिपोर्ट, विश्लेषण, MediX और हर अन्य कार्य लॉग इन के बाद ही खुलता है। आपका डेटा केवल आपके खाते के लिए निजी रहता है।",
        "te": "MediScan AIని ఉపయోగించడానికి నమోదు చేయండి లేదా లాగిన్ చేయండి — నివేదికలు, విశ్లేషణ, MediX మరియు ప్రతి ఇతర చర్య లాగిన్ తర్వాతే తెరుచుకుంటుంది. మీ డేటా మీ ఖాతాకు మాత్రమే ప్రైవేట్‌గా ఉంటుంది.",
    },
    "how_it_works": {"en": "How it works", "ta": "இது எப்படி வேலை செய்கிறது", "hi": "यह कैसे काम करता है", "te": "ఇది ఎలా పనిచేస్తుంది"},
    "features_title": {"en": "Everything in one place", "ta": "அனைத்தும் ஒரே இடத்தில்", "hi": "सब कुछ एक जगह", "te": "అన్నీ ఒకే చోట"},
    "quick_actions": {"en": "Quick actions", "ta": "விரைவு செயல்கள்", "hi": "त्वरित कार्य", "te": "త్వరిత చర్యలు"},
    "summary_language": {"en": "Summary language", "ta": "சுருக்க மொழி", "hi": "सारांश भाषा", "te": "సారాంశ భాష"},
    "rose": {"en": "rose", "ta": "உயர்ந்தது", "hi": "बढ़ा", "te": "పెరిగింది"},
    "fell": {"en": "fell", "ta": "குறைந்தது", "hi": "घटा", "te": "తగ్గింది"},
    "summary_cover": {
        "en": "Health summary for {name}, covering {n} report(s) from {d1} to {d2}.",
        "ta": "{name} அவர்களுக்கான சுகாதார சுருக்கம்: {d1} முதல் {d2} வரை {n} அறிக்கை(கள்).",
        "hi": "{name} के लिए स्वास्थ्य सारांश: {d1} से {d2} तक {n} रिपोर्ट।",
        "te": "{name} గారి ఆరోగ్య సారాంశం: {d1} నుండి {d2} వరకు {n} రిపోర్టు(లు).",
    },
    "summary_moved": {
        "en": "{param} {direction} from {v1} {unit} ({d1}) to {v2} {unit} ({d2}), currently {status}.",
        "ta": "{param} {v1} {unit} ({d1}) இலிருந்து {v2} {unit} ({d2}) ஆக {direction}, தற்போது {status}.",
        "hi": "{param} {v1} {unit} ({d1}) से {v2} {unit} ({d2}) तक {direction}, वर्तमान में {status}.",
        "te": "{param} {v1} {unit} ({d1}) నుండి {v2} {unit} ({d2})కు {direction}, ప్రస్తుతం {status}.",
    },
    "summary_latest": {
        "en": "{param}: latest {value} {unit} ({date}), {status}.",
        "ta": "{param}: சமீபத்திய மதிப்பு {value} {unit} ({date}), {status}.",
        "hi": "{param}: नवीनतम {value} {unit} ({date}), {status}.",
        "te": "{param}: తాజా విలువ {value} {unit} ({date}), {status}.",
    },
    "summary_qual_changed": {
        "en": "{param} changed from {v1} ({d1}) to {v2} ({d2}), currently {status} (normally {reference}).",
        "ta": "{param} {v1} ({d1}) இலிருந்து {v2} ({d2}) ஆக மாறியது, தற்போது {status} (வழக்கமாக {reference}).",
        "hi": "{param} {v1} ({d1}) से {v2} ({d2}) में बदल गया, वर्तमान में {status} (सामान्यतः {reference})।",
        "te": "{param} {v1} ({d1}) నుండి {v2} ({d2})కు మారింది, ప్రస్తుతం {status} (సాధారణంగా {reference}).",
    },
    "summary_qual_latest": {
        "en": "{param}: {value} ({status}; normally {reference})",
        "ta": "{param}: {value} ({status}; வழக்கமாக {reference})",
        "hi": "{param}: {value} ({status}; सामान्यतः {reference})",
        "te": "{param}: {value} ({status}; సాధారణంగా {reference})",
    },
    "summary_flagged": {
        "en": "{n} value(s) are currently flagged for review: {items}. Discuss these with a clinician.",
        "ta": "{n} மதிப்பு(கள்) தற்போது மதிப்பாய்வுக்கு குறிக்கப்பட்டுள்ளன: {items}. இதை மருத்துவரிடம் கலந்து ஆலோசிக்கவும்.",
        "hi": "{n} मान समीक्षा के लिए चिह्नित हैं: {items}। अपने डॉक्टर से इस पर चर्चा करें।",
        "te": "{n} విలువ(లు) ప్రస్తుతం సమీక్ష కోసం గుర్తించబడ్డాయి: {items}. దీని గురించి వైద్యుడితో చర్చించండి.",
    },
    "summary_no_flagged": {
        "en": "No values are currently flagged. This does not mean everything is normal — it only reflects the parameters this app recognizes.",
        "ta": "தற்போது எந்த மதிப்பும் குறிக்கப்படவில்லை. எல்லாம் இயல்பாக உள்ளது என்று இது அர்த்தப்படுத்தாது — இந்த செயலி அடையாளம் காணும் அளவுருக்களை மட்டுமே இது காட்டுகிறது.",
        "hi": "वर्तमान में कोई मान चिह्नित नहीं है। इसका मतलब यह नहीं है कि सब कुछ सामान्य है — यह केवल उन पैरामीटरों को दर्शाता है जिन्हें यह ऐप पहचानता है।",
        "te": "ప్రస్తుతం ఏ విలువా గుర్తించబడలేదు. అంటే అన్నీ సాధారణంగా ఉన్నాయని కాదు — ఈ యాప్ గుర్తించే పారామితులను మాత్రమే ఇది చూపుతుంది.",
    },
    "summary_disclaimer": {
        "en": "This summary is generated from extracted report values only. It does not diagnose, predict disease, or recommend treatment.",
        "ta": "இந்த சுருக்கம் அறிக்கையிலிருந்து எடுக்கப்பட்ட மதிப்புகளிலிருந்து மட்டுமே உருவாக்கப்பட்டது. இது நோயறிதல் அல்ல, நோயைக் கணிக்காது, சிகிச்சையை பரிந்துரைக்காது.",
        "hi": "यह सारांश केवल रिपोर्ट से निकाले गए मानों से तैयार किया गया है। यह निदान नहीं करता, रोग की भविष्यवाणी नहीं करता और उपचार की सिफारिश नहीं करता।",
        "te": "ఈ సారాంశం రిపోర్టు నుండి తీసిన విలువల నుండి మాత్రమే రూపొందించబడింది. ఇది నిర్ధారణ చేయదు, వ్యాధిని అంచనా వేయదు, చికిత్సను సిఫార్సు చేయదు.",
    },
    # --- Pro 9: one language per MediX reply (detected from the message) ---
    "ask_time": {
        "en": "What time should I remind you?",
        "ta": "எந்த நேரத்தில் நினைவூட்ட வேண்டும்?",
        "hi": "किस समय याद दिलाऊँ?",
        "te": "ఏ సమయంలో గుర్తు చేయాలి?",
    },
    "offline_note": {
        "en": "I can't reach the internet right now, so I'll use my built-in answers instead.",
        "ta": "இப்போது இணையத்தை அணுக முடியவில்லை, அதனால் எனது உள்ளமைக்கப்பட்ட பதில்களைப் பயன்படுத்துகிறேன்.",
        "hi": "मैं अभी इंटरनेट तक नहीं पहुँच पा रहा हूँ, इसलिए अपने अंतर्निहित उत्तरों का उपयोग करूँगा।",
        "te": "నేను ఇప్పుడు ఇంటర్నెట్‌ను చేరుకోలేకపోతున్నాను, కాబట్టి నా అంతర్నిర్మిత సమాధానాలను ఉపయోగిస్తాను.",
    },
    "key_failed_note": {
        "en": "The AI key didn't work — {reason} I'm using my built-in answers instead.",
        "ta": "AI சாவி வேலை செய்யவில்லை — {reason} எனது உள்ளமைக்கப்பட்ட பதில்களைப் பயன்படுத்துகிறேன்.",
        "hi": "AI कुंजी काम नहीं कर रही — {reason} मैं अपने अंतर्निहित उत्तरों का उपयोग कर रहा हूँ।",
        "te": "AI కీ పని చేయలేదు — {reason} నేను నా అంతర్నిర్మిత సమాధానాలను ఉపయోగిస్తున్నాను.",
    },
    "explain_intro": {
        "en": "Here's your report, in plain words:",
        "ta": "உங்கள் அறிக்கை, எளிய வார்த்தைகளில்:",
        "hi": "आपकी रिपोर्ट, सरल शब्दों में:",
        "te": "మీ రిపోర్టు, సరళమైన మాటల్లో:",
    },
    "explain_flagged": {
        "en": "Needs a closer look ({n}):",
        "ta": "கவனமாகப் பார்க்க வேண்டியவை ({n}):",
        "hi": "ध्यान से देखने लायक ({n}):",
        "te": "దగ్గరగా చూడవలసినవి ({n}):",
    },
    "explain_in_range": {
        "en": "In range:",
        "ta": "வரம்புக்குள்:",
        "hi": "सीमा में:",
        "te": "పరిధిలో:",
    },
    "explain_not_assessed": {
        "en": "Not assessed / check unit:",
        "ta": "மதிப்பிடப்படவில்லை / அலகை சரிபார்க்கவும்:",
        "hi": "आकलन नहीं हुआ / इकाई जाँचें:",
        "te": "అంచనా వేయలేదు / యూనిట్ తనిఖీ చేయండి:",
    },
    "explain_other": {
        "en": "Other findings:",
        "ta": "பிற கண்டுபிடிப்புகள்:",
        "hi": "अन्य निष्कर्ष:",
        "te": "ఇతర ఫలితాలు:",
    },
    "explain_no_report": {
        "en": "I don't have an analyzed report in this session yet. Upload a report in Analyze Report first.",
        "ta": "இந்த அமர்வில் இன்னும் பகுப்பாய்வு செய்யப்பட்ட அறிக்கை எதுவும் இல்லை. முதலில் Analyze Report பகுதியில் ஒரு அறிக்கையைப் பதிவேற்றவும்.",
        "hi": "इस सत्र में अभी तक कोई विश्लेषित रिपोर्ट नहीं है। पहले Analyze Report में एक रिपोर्ट अपलोड करें।",
        "te": "ఈ సెషన్‌లో ఇంకా విశ్లేషించిన రిపోర్టు లేదు. ముందుగా Analyze Reportలో ఒక రిపోర్టు అప్‌లోడ్ చేయండి.",
    },
    "explain_usual_range": {
        "en": "usual range",
        "ta": "வழக்கமான வரம்பு",
        "hi": "सामान्य सीमा",
        "te": "సాధారణ పరిధి",
    },
    "explain_generic": {
        "en": "This is one of the values on your report; the usual range is shown next to it.",
        "ta": "இது உங்கள் அறிக்கையில் உள்ள மதிப்புகளில் ஒன்று; வழக்கமான வரம்பு அருகில் காட்டப்பட்டுள்ளது.",
        "hi": "यह आपकी रिपोर्ट के मानों में से एक है; सामान्य सीमा इसके बगल में दिखाई गई है।",
        "te": "ఇది మీ రిపోర్టులోని విలువలలో ఒకటి; సాధారణ పరిధి దాని పక్కన చూపబడింది.",
    },
    "web_source_note": {
        "en": "",
        "ta": "கீழே உள்ள தகவல் ஆங்கிலத்தில் உள்ளது.",
        "hi": "नीचे दी गई जानकारी अंग्रेज़ी में है।",
        "te": "క్రింద ఉన్న సమాచారం ఆంగ్లంలో ఉంది.",
    },
    "web_source": {
        "en": "Source:",
        "ta": "மூலம்:",
        "hi": "स्रोत:",
        "te": "మూలం:",
    },
    "normally": {
        "en": "normally",
        "ta": "வழக்கமாக",
        "hi": "सामान्यतः",
        "te": "సాధారణంగా",
    },
}


def t(key: str, lang: str = "en") -> str:
    """Translate a UI key; falls back to English for unknown keys/languages."""
    entry = _STRINGS.get(key)
    if not entry:
        return key
    return entry.get(lang, entry["en"])


def status_word(status: str, lang: str = "en") -> str:
    return {
        "High": t("high", lang),
        "Low": t("low", lang),
        "Slightly High": t("slightly_high", lang),
        "Slightly Low": t("slightly_low", lang),
        "Normal": t("normal", lang),
        "Check unit": t("check_unit", lang),
        "Present": t("present", lang),
    }.get(status, status)
