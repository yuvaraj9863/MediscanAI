"""MediX: simple offline starter assistant. Not a diagnostic chatbot.

Replies exist in English, Tamil, Hindi and Telugu. The caller passes
``lang`` — the language the user spoke (auto-detected from voice) or the
UI language (for typed questions). The app UI language itself never
changes because of a MediX answer; only the answer language follows the
spoken language.

Keywords are matched in all four languages, so a question asked in Tamil,
Hindi or Telugu is understood even though the reply language comes from
the detected language.
"""

# Keywords per topic, per language. English keywords also catch Latin-script
# transliteration ("sugar level enna").
_KEYWORDS = {
    "hemoglobin": {
        "en": ["hemoglobin", "haemoglobin", "hb"],
        "ta": ["ஹீமோகுளோபின்"],
        "hi": ["हीमोग्लोबिन"],
        "te": ["హీమోగ్లోబిన్"],
    },
    "glucose": {
        "en": ["glucose", "sugar", "diabetes"],
        "ta": ["சர்க்கரை", "குளுக்கோஸ்", "நீரிழிவு"],
        "hi": ["शुगर", "ग्लूकोज़", "ग्लूकोज", "मधुमेह", "डायबिटीज"],
        "te": ["చక్కెర", "గ్లూకోజ్", "మధుమేహం", "డయాబెటిస్"],
    },
    "cholesterol": {
        "en": ["cholesterol"],
        "ta": ["கொலஸ்ட்ரால்"],
        "hi": ["कोलेस्ट्रॉल"],
        "te": ["కొలెస్ట్రాల్"],
    },
    "my report": {
        "en": ["my report", "my result", "uploaded", "analysis"],
        "ta": ["அறிக்கை", "முடிவு"],
        "hi": ["रिपोर्ट", "परिणाम"],
        "te": ["రిపోర్టు", "ఫలితం"],
    },
    "medicine": {
        "en": ["medicine", "medication", "tablet", "dose", "prescribe"],
        "ta": ["மருந்து", "மாத்திரை"],
        "hi": ["दवा", "दवाई", "गोली", "खुराक"],
        "te": ["మందు", "మాత్ర", "మోతాదు"],
    },
    "emergency": {
        "en": ["pain", "emergency", "chest", "breathing", "unconscious"],
        "ta": ["வலி", "அவசரம்", "நெஞ்சு", "மூச்சு"],
        "hi": ["दर्द", "आपातकाल", "सीने", "सांस", "बेहोश"],
        "te": ["నొప్పి", "అత్యవసర", "ఛాతీ", "శ్వాస"],
    },
}

_REPLIES = {
    "hemoglobin": {
        "en": ("Hemoglobin is a protein in red blood cells that carries oxygen. "
               "The meaning of a result depends on the laboratory's range and your clinical context."),
        "ta": ("ஹீமோகுளோபின் என்பது சிவப்பு இரத்த அணுக்களில் உள்ள ஒரு புரதம்; "
               "இது ஆக்ஸிஜனை எடுத்துச் செல்கிறது. ஒரு முடிவின் பொருள் ஆய்வகத்தின் "
               "அளவு வரம்பையும் உங்கள் மருத்துவ சூழலையும் பொறுத்தது."),
        "hi": ("हीमोग्लोबिन लाल रक्त कोशिकाओं में पाया जाने वाला एक प्रोटीन है जो "
               "ऑक्सीजन ले जाता है। किसी परिणाम का अर्थ प्रयोगशाला की सीमा और "
               "आपकी चिकित्सीय स्थिति पर निर्भर करता है।"),
        "te": ("హీమోగ్లోబిన్ అనేది ఎర్ర రక్త కణాలలో ఉండే ఒక ప్రోటీన్; ఇది "
               "ఆక్సిజన్‌ను మోస్తుంది. ఫలితం అర్థం ల్యాబ్ పరిధి మరియు మీ వైద్య "
               "పరిస్థితిపై ఆధారపడి ఉంటుంది."),
    },
    "glucose": {
        "en": ("Blood glucose measures the amount of sugar in the blood. Fasting status, timing, "
               "laboratory method and clinical context matter when interpreting a result."),
        "ta": ("இரத்த சர்க்கரை (குளுக்கோஸ்) என்பது இரத்தத்தில் உள்ள சர்க்கரையின் அளவு. "
               "உணவுக்கு முன்/பின் நிலை, நேரம், ஆய்வக முறை மற்றும் மருத்துவ சூழல் "
               "ஆகியவை முடிவைப் புரிந்துகொள்ளும்போது முக்கியம்."),
        "hi": ("रक्त शर्करा (ग्लूकोज़) रक्त में शर्करा की मात्रा है। उपवास की स्थिति, "
               "समय, प्रयोगशाला की विधि और चिकित्सीय संदर्भ परिणाम को समझने में "
               "महत्वपूर्ण हैं।"),
        "te": ("రక్తంలో చక్కెర (గ్లూకోజ్) అనేది రక్తంలోని చక్కెర పరిమాణం. ఉపవాస "
               "స్థితి, సమయం, ల్యాబ్ పద్ధతి మరియు వైద్య సందర్భం ఫలితాన్ని అర్థం "
               "చేసుకోవడంలో ముఖ్యమైనవి."),
    },
    "cholesterol": {
        "en": ("Cholesterol is a type of blood lipid. HDL and LDL are different measurements; "
               "a clinician considers the full lipid profile and cardiovascular risk."),
        "ta": ("கொலஸ்ட்ரால் என்பது இரத்தத்தில் உள்ள ஒரு வகை கொழுப்பு. HDL மற்றும் LDL "
               "வெவ்வேறு அளவீடுகள்; மருத்துவர் முழு கொழுப்பு சுயவிவரத்தையும் "
               "இதய ஆபத்தையும் சேர்த்துப் பார்ப்பார்."),
        "hi": ("कोलेस्ट्रॉल रक्त में पाया जाने वाला एक प्रकार का वसा है। HDL और LDL "
               "अलग-अलग माप हैं; डॉक्टर पूरी लिपिड प्रोफ़ाइल और हृदय जोखिम को देखते हैं।"),
        "te": ("కొలెస్ట్రాల్ అనేది రక్తంలో ఉండే ఒక రకమైన కొవ్వు. HDL మరియు LDL "
               "వేర్వేరు కొలతలు; వైద్యుడు పూర్తి లిపిడ్ ప్రొఫైల్ మరియు గుండె "
               "ప్రమాదాన్ని కలిపి చూస్తారు."),
    },
    "medicine": {
        "en": ("I can't recommend or prescribe medication or doses. Please ask a qualified healthcare professional "
               "who knows your medical history."),
        "ta": ("நான் மருந்தையோ அளவையோ பரிந்துரைக்க முடியாது. உங்கள் மருத்துவ "
               "வரலாற்றை அறிந்த தகுதியான மருத்துவ நிபுணரைக் கேளுங்கள்."),
        "hi": ("मैं दवा या खुराक की सिफारिश नहीं कर सकता। कृपया अपने चिकित्सा "
               "इतिहास को जानने वाले योग्य स्वास्थ्य पेशेवर से पूछें।"),
        "te": ("నేను మందు లేదా మోతాదును సిఫార్సు చేయలేను. దయచేసి మీ వైద్య చరిత్ర "
               "తెలిసిన అర్హత కలిగిన ఆరోగ్య నిపుణుడిని అడగండి."),
    },
    "emergency": {
        "en": ("If symptoms are severe, sudden, or potentially life-threatening, seek urgent medical care "
               "or contact your local emergency number now."),
        "ta": ("அறிகுறிகள் கடுமையாகவோ திடீரெனவோ உயிருக்கு ஆபத்தானவையாகவோ இருந்தால், "
               "உடனடியாக மருத்துவ உதவியை நாடுங்கள் அல்லது உங்கள் உள்ளூர் அவசர "
               "எண்ணை அழைக்கவும்."),
        "hi": ("यदि लक्षण गंभीर, अचानक या जानलेवा हों, तो तुरंत चिकित्सा सहायता लें "
               "या अपने स्थानीय आपातकालीन नंबर पर कॉल करें।"),
        "te": ("లక్షణాలు తీవ్రంగా, అకస్మాత్తుగా లేదా ప్రాణాంతకంగా ఉంటే, వెంటనే "
               "వైద్య సహాయం తీసుకోండి లేదా మీ స్థానిక అత్యవసర నంబర్‌కు కాల్ చేయండి."),
    },
    "default": {
        "en": ("I can explain common laboratory terms and how report sections work. Try asking about hemoglobin, "
               "glucose, cholesterol, or a value extracted from your report. I can't diagnose or replace a clinician."),
        "ta": ("பொதுவான ஆய்வக சொற்களையும் அறிக்கைப் பகுதிகள் எவ்வாறு செயல்படுகின்றன "
               "என்பதையும் நான் விளக்க முடியும். ஹீமோகுளோபின், சர்க்கரை, கொலஸ்ட்ரால் "
               "அல்லது உங்கள் அறிக்கையிலிருந்து ஒரு மதிப்பு பற்றிக் கேளுங்கள். நான் "
               "நோயறிதல் செய்யவோ மருத்துவருக்குப் பதிலாக இருக்கவோ முடியாது."),
        "hi": ("मैं सामान्य प्रयोगशाला शब्दों और रिपोर्ट के हिस्सों के बारे में समझा "
               "सकता हूँ। हीमोग्लोबिन, शुगर, कोलेस्ट्रॉल या अपनी रिपोर्ट के किसी मान "
               "के बारे में पूछें। मैं निदान नहीं कर सकता और डॉक्टर की जगह नहीं ले सकता।"),
        "te": ("నేను సాధారణ ల్యాబ్ పదాలను మరియు రిపోర్టు భాగాలు ఎలా పనిచేస్తాయో "
               "వివరించగలను. హీమోగ్లోబిన్, చక్కెర, కొలెస్ట్రాల్ లేదా మీ రిపోర్టు "
               "నుండి ఒక విలువ గురించి అడగండి. నేను నిర్ధారణ చేయలేను, వైద్యుడి "
               "స్థానంలో ఉండలేను."),
    },
}

_REPORT_INTRO = {
    "en": "Here are the values extracted from your latest report:",
    "ta": "உங்கள் சமீபத்திய அறிக்கையிலிருந்து எடுக்கப்பட்ட மதிப்புகள்:",
    "hi": "आपकी नवीनतम रिपोर्ट से निकाले गए मान:",
    "te": "మీ తాజా రిపోర్టు నుండి తీసిన విలువలు:",
}

_REPORT_FOOTER = {
    "en": "Please verify each value and unit against the original report. These flags are not diagnoses.",
    "ta": "ஒவ்வொரு மதிப்பையும் அலகையும் அசல் அறிக்கையுடன் சரிபார்க்கவும். இந்தக் குறியீடுகள் நோயறிதல் அல்ல.",
    "hi": "कृपया प्रत्येक मान और इकाई को मूल रिपोर्ट से जाँचें। ये निशान निदान नहीं हैं।",
    "te": "దయచేసి ప్రతి విలువను మరియు యూనిట్‌ను అసలు రిపోర్టుతో సరిచూడండి. ఈ గుర్తులు నిర్ధారణ కాదు.",
}

_REPORT_NONE = {
    "en": "I don't have an analyzed report in this session yet. Upload a report in Analyze Report first.",
    "ta": "இந்த அமர்வில் இன்னும் பகுப்பாய்வு செய்யப்பட்ட அறிக்கை எதுவும் இல்லை. முதலில் Analyze Report பகுதியில் ஒரு அறிக்கையைப் பதிவேற்றவும்.",
    "hi": "इस सत्र में अभी तक कोई विश्लेषित रिपोर्ट नहीं है। पहले Analyze Report में एक रिपोर्ट अपलोड करें।",
    "te": "ఈ సెషన్‌లో ఇంకా విశ్లేషించిన రిపోర్టు లేదు. ముందుగా Analyze Reportలో ఒక రిపోర్టు అప్‌లోడ్ చేయండి.",
}


def _matches(question: str, topic: str) -> bool:
    """True when any keyword for the topic, in any language, is in the question."""
    return any(word in question
               for words in _KEYWORDS[topic].values() for word in words)


def medix_reply(question, latest_results=None, lang="en"):
    """Simple offline starter assistant. Not a diagnostic chatbot.

    ``lang`` is 'en', 'ta', 'hi' or 'te' (anything else falls back to
    English). The reply is in that language; the question itself is
    matched against keywords in all four languages.
    """
    lang = lang if lang in ("en", "ta", "hi", "te") else "en"
    q = question.lower().strip()
    if _matches(q, "hemoglobin"):
        return _REPLIES["hemoglobin"][lang]
    if _matches(q, "glucose"):
        return _REPLIES["glucose"][lang]
    if _matches(q, "cholesterol"):
        return _REPLIES["cholesterol"][lang]
    if _matches(q, "my report"):
        if latest_results:
            lines = [f"- {r['parameter']}: {r['value']} {r['unit']} ({r['status']})"
                     for r in latest_results]
            return (_REPORT_INTRO[lang] + "\n" + "\n".join(lines)
                    + "\n" + _REPORT_FOOTER[lang])
        return _REPORT_NONE[lang]
    if _matches(q, "medicine"):
        return _REPLIES["medicine"][lang]
    if _matches(q, "emergency"):
        return _REPLIES["emergency"][lang]
    return _REPLIES["default"][lang]
