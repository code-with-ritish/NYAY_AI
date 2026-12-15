"""Regional Indian Language registry, AI/Draft localization, and OCR language mapping."""

from __future__ import annotations

from typing import Any

SUPPORTED_LANGUAGES: dict[str, dict[str, str]] = {
    "en": {
        "code": "en",
        "name": "English",
        "native_name": "English",
        "ocr_lang": "eng",
        "llm_instruction": "Respond in formal Indian legal English.",
    },
    "hi": {
        "code": "hi",
        "name": "Hindi",
        "native_name": "हिन्दी",
        "ocr_lang": "hin+eng",
        "llm_instruction": (
            "Respond in clear Hindi (Devanagari script) suitable for Indian District & High Court practice, "
            "keeping exact Act names, Section numbers, and Supreme Court/High Court citations in English alongside Hindi explanations."
        ),
    },
    "mr": {
        "code": "mr",
        "name": "Marathi",
        "native_name": "मराठी",
        "ocr_lang": "mar+eng",
        "llm_instruction": (
            "Respond in formal Marathi (Devanagari script) for Maharashtra legal practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
    "ta": {
        "code": "ta",
        "name": "Tamil",
        "native_name": "தமிழ்",
        "ocr_lang": "tam+eng",
        "llm_instruction": (
            "Respond in formal Tamil for Madras High Court & Tamil Nadu District Court practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
    "te": {
        "code": "te",
        "name": "Telugu",
        "native_name": "తెలుగు",
        "ocr_lang": "tel+eng",
        "llm_instruction": (
            "Respond in formal Telugu for Andhra Pradesh & Telangana court practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
    "bn": {
        "code": "bn",
        "name": "Bengali",
        "native_name": "বাংলা",
        "ocr_lang": "ben+eng",
        "llm_instruction": (
            "Respond in formal Bengali for Calcutta High Court & West Bengal court practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
    "gu": {
        "code": "gu",
        "name": "Gujarati",
        "native_name": "ગુજરાતી",
        "ocr_lang": "guj+eng",
        "llm_instruction": (
            "Respond in formal Gujarati for Gujarat High Court & District Court practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
    "kn": {
        "code": "kn",
        "name": "Kannada",
        "native_name": "ಕನ್ನಡ",
        "ocr_lang": "kan+eng",
        "llm_instruction": (
            "Respond in formal Kannada for Karnataka High Court & District Court practice, "
            "keeping exact Act names, Section numbers, and SC/HC citations in English."
        ),
    },
}

REGIONAL_LEGAL_LABELS: dict[str, dict[str, str]] = {
    "hi": {
        "memo_heading": "भारतीय विधिक अनुसंधान एवं विश्लेषण ज्ञापन (हिन्दी)",
        "verified_law": "1. प्रमाणित कानून (अधिनियम एवं धाराएँ)",
        "precedents": "2. माननीय सर्वोच्च न्यायालय / उच्च न्यायालय के निर्णय",
        "interpretation": "3. विधिक विश्लेषण एवं व्याख्या",
        "strategy": "4. सुझाई गई रणनीति एवं अगले कदम (अधिवक्ता समीक्षा हेतु)",
        "disclaimer": (
            "विधिक अस्वीकरण: यह सामग्री केवल अधिवक्ता के शोध और समीक्षा सहायता के लिए है। "
            "न्यायालय में दाखिल करने से पहले योग्य अधिवक्ता द्वारा सत्यापन अनिवार्य है।"
        ),
        "draft_notice": "कानूनी नोटिस (LEGAL NOTICE)",
        "draft_bail": "ज़मानत प्रार्थना-पत्र (BAIL APPLICATION)",
        "draft_abail": "अग्रिम ज़मानत प्रार्थना-पत्र (ANTICIPATORY BAIL APPLICATION)",
        "draft_vakalatnama": "वकालतनामा (VAKALATNAMA)",
        "draft_review_note": "केवल अधिवक्ता की समीक्षा एवं अनुमोदन हेतु प्रारूप — बिना सत्यापन न्यायालय में दाखिल न करें।",
    },
    "mr": {
        "memo_heading": "भारतीय कायदेशीर संशोधन आणि विश्लेषण टिपण (मराठी)",
        "verified_law": "1. प्रमाणित कायदा (अधिनियम आणि कलमे)",
        "precedents": "2. सर्वोच्च / उच्च न्यायालयाचे न्यायनिवाडे",
        "interpretation": "3. कायदेशीर विश्लेषण आणि अर्थनिर्णय",
        "strategy": "4. सुचवलेली रणनीती आणि पुढील पावले (वकिलांच्या पुनरावलोकनासाठी)",
        "disclaimer": "सूचना: हे संशोधन केवळ पात्र वकिलांच्या मदतीसाठी आहे; प्रत्यक्ष दाखल करण्यापूर्वी सर्व संदर्भ तपासा.",
        "draft_notice": "कायदेशीर नोटीस (LEGAL NOTICE)",
        "draft_bail": "जामीन अर्ज (BAIL APPLICATION)",
        "draft_abail": "अटकपूर्व जामीन अर्ज (ANTICIPATORY BAIL APPLICATION)",
        "draft_vakalatnama": "वकालतनामा (VAKALATNAMA)",
        "draft_review_note": "केवळ वकिलांच्या पुनरावलोकनासाठी मसुदा — मंजुरीशिवाय दाखल करू नये.",
    },
    "ta": {
        "memo_heading": "இந்திய சட்ட ஆராய்ச்சி மற்றும் பகுப்பாய்வு குறிப்பு (தமிழ்)",
        "verified_law": "1. சரிபார்க்கப்பட்ட சட்டம் (சட்டங்கள் & பிரிவுகள்)",
        "precedents": "2. உச்ச நீதிமன்ற / உயர் நீதிமன்ற தீர்ப்புகள்",
        "interpretation": "3. சட்ட விளக்கம் மற்றும் பகுப்பாய்வு",
        "strategy": "4. பரிந்துரைக்கப்பட்ட செயல்முறை (வழக்கறிஞர் பார்வைக்கு)",
        "disclaimer": "அறிவிப்பு: இது தகுதியான வழக்கறிஞரின் ஆராய்ச்சி உதவிக்காக மட்டுமே; தொழில்முறை சட்ட ஆலோசனைக்கு மாற்றல்ல.",
        "draft_notice": "சட்ட அறிவிப்பு (LEGAL NOTICE)",
        "draft_bail": "பிணை மனு (BAIL APPLICATION)",
        "draft_abail": "முன்ஜாமீன் மனு (ANTICIPATORY BAIL APPLICATION)",
        "draft_vakalatnama": "வக்காலத்து நாமா (VAKALATNAMA)",
        "draft_review_note": "வழக்கறிஞர் ஒப்புதலுக்கான வரைவு மட்டுமே.",
    },
    "te": {
        "memo_heading": "భారతీయ న్యాయ పరిశోధన మరియు విశ్లేషణ పత్రం (తెలుగు)",
        "verified_law": "1. ధృవీకరించబడిన చట్టం (చట్టాలు & సెక్షన్లు)",
        "precedents": "2. సుప్రీంకోర్టు / హైకోర్టు తీర్పులు",
        "interpretation": "3. న్యాయ విశ్లేషణ",
        "strategy": "4. సూచించిన తదుపరి చర్యలు (న్యాయవాది సమీక్ష కోసం)",
        "disclaimer": "గమనిక: ఇది అర్హత కలిగిన న్యాయవాది పరిశోధన సహాయం కోసం మాత్రమే.",
        "draft_notice": "లీగల్ నోటీసు (LEGAL NOTICE)",
        "draft_bail": "బెయిల్ దరఖాస్తు (BAIL APPLICATION)",
        "draft_abail": "ముందస్తు బెయిల్ దరఖాస్తు (ANTICIPATORY BAIL)",
        "draft_vakalatnama": "వకాలత్నామా (VAKALATNAMA)",
        "draft_review_note": "న్యాయవాది సమీక్ష మరియు ఆమోదం కోసం మాత్రమే.",
    },
    "bn": {
        "memo_heading": "ভারতীয় আইনি গবেষণা ও বিশ্লেষণ স্মারকলিপি (বাংলা)",
        "verified_law": "1. যাচাইকৃত আইন (আইন ও ধারা)",
        "precedents": "2. সুপ্রিম কোর্ট ও হাইকোর্টের নজির",
        "interpretation": "3. আইনি ব্যাখ্যা ও বিশ্লেষণ",
        "strategy": "4. প্রস্তাবিত কৌশল ও পরবর্তী পদক্ষেপ (আইনজীবীর পর্যালোচনার জন্য)",
        "disclaimer": "সতর্কীকরণ: এটি কেবল যোগ্য আইনজীবীর গবেষণার সহায়তার জন্য প্রস্তুত।",
        "draft_notice": "আইনি নোটিশ (LEGAL NOTICE)",
        "draft_bail": "জামিনের আবেদন (BAIL APPLICATION)",
        "draft_abail": "আগাম জামিনের আবেদন (ANTICIPATORY BAIL)",
        "draft_vakalatnama": "ওকালতনামা (VAKALATNAMA)",
        "draft_review_note": "আইনজীবীর অনুমোদনের জন্য খসড়া।",
    },
    "gu": {
        "memo_heading": "ભારતીય કાયદાકીય સંશોધન અને વિશ્લેષણ નોંધ (ગુજરાતી)",
        "verified_law": "1. પ્રમાણિત કાયદો (અધિનિયમો અને કલમો)",
        "precedents": "2. સુપ્રીમ કોર્ટ / હાઈકોર્ટના ચુકાદાઓ",
        "interpretation": "3. કાયદાકીય અર્થઘટન અને વિશ્લેષણ",
        "strategy": "4. સૂચવેલ વ્યૂહરચના અને આગળના પગલાં (વકીલની સમીક્ષા માટે)",
        "disclaimer": "નોંધ: આ સામગ્રી માત્ર લાયકાત ધરાવતા વકીલની સંશોધન સહાય માટે છે.",
        "draft_notice": "કાનૂની નોટિસ (LEGAL NOTICE)",
        "draft_bail": "જામીન અરજી (BAIL APPLICATION)",
        "draft_abail": "આગોતરા જામીન અરજી (ANTICIPATORY BAIL)",
        "draft_vakalatnama": "વકાલતનામું (VAKALATNAMA)",
        "draft_review_note": "વકીલની સમીક્ષા અને મંજૂરી માટેનો મુસદ્દો.",
    },
    "kn": {
        "memo_heading": "ಭಾರತೀಯ ಕಾನೂನು ಸಂಶೋಧನೆ ಮತ್ತು ವಿಶ್ಲೇಷಣೆ ಟಿಪ್ಪಣಿ (ಕನ್ನಡ)",
        "verified_law": "1. ಪರಿಶೀಲಿಸಿದ ಕಾನೂನು (ಕಾಯಿದೆಗಳು ಮತ್ತು ಕಲಂಗಳು)",
        "precedents": "2. ಸುಪ್ರೀಂ ಕೋರ್ಟ್ / ಹೈಕೋರ್ಟ್ ತೀರ್ಪುಗಳು",
        "interpretation": "3. ಕಾನೂನು ವಿಶ್ಲೇಷಣೆ",
        "strategy": "4. ಶಿಫಾರಸು ಮಾಡಲಾದ ಮುಂದಿನ ಕ್ರಮಗಳು (ವಕೀಲರ ಪರಿಶೀಲನೆಗೆ)",
        "disclaimer": "ಸೂಚನೆ: ಇದು ಅರ್ಹ ವಕೀಲರ ಸಂಶೋಧನಾ ಸಹಾಯಕ್ಕಾಗಿ ಮಾತ್ರ.",
        "draft_notice": "ಕಾನೂನು ನೋಟಿಸ್ (LEGAL NOTICE)",
        "draft_bail": "ಜಾಮೀನು ಅರ್ಜಿ (BAIL APPLICATION)",
        "draft_abail": "ನಿರೀಕ್ಷಣಾ ಜಾಮೀನು ಅರ್ಜಿ (ANTICIPATORY BAIL)",
        "draft_vakalatnama": "ವಕಾಲತ್ತುನಾಮಾ (VAKALATNAMA)",
        "draft_review_note": "ವಕೀಲರ ಅನುಮೋದನೆಗಾಗಿ ಕರಡು ಮಾತ್ರ.",
    },
}


def normalize_lang(code: str | None) -> str:
    c = (code or "en").strip().lower()
    return c if c in SUPPORTED_LANGUAGES else "en"


def get_language_meta(code: str | None) -> dict[str, str]:
    return SUPPORTED_LANGUAGES[normalize_lang(code)]


def get_regional_labels(code: str | None) -> dict[str, str] | None:
    return REGIONAL_LEGAL_LABELS.get(normalize_lang(code))


def list_supported_languages() -> list[dict[str, str]]:
    return [
        {"code": v["code"], "name": v["name"], "native_name": v["native_name"], "ocr_lang": v["ocr_lang"]}
        for v in SUPPORTED_LANGUAGES.values()
    ]
