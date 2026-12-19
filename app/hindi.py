"""Hindi (Devanagari) questions -> the English / Hinglish the assistant understands.

Voice input in Hindi mode arrives in Devanagari ("मेरे क्लेम का स्टेटस क्या है"). The safety checks, fixed rules
and search all work on English and romanised Hinglish, so a Hindi question is rewritten first:
  1. phrases that carry the intent ("कितने दिन", "समय पर रिपोर्ट", "अप्रूव कर दो") become their English form;
  2. insurance words, usually English loanwords written in Devanagari ("क्लेम", "पॉलिसी"), become English;
  3. any other Devanagari is transliterated to Latin letters (Hinglish), which search already handles.
Claim numbers, policy numbers and amounts pass through unchanged. Deterministic: no AI model is used.
"""
from __future__ import annotations

import re
import unicodedata

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_L = r"(?<![ऀ-ॿ\w])"   # word start (\b does not work with Devanagari vowel signs)
_R = r"(?![ऀ-ॿ\w])"    # word end

# Intent phrases, matched before single words. Longest first.
_PHRASES: list[tuple[str, str]] = [
    (r"(?:मेरा|मेरे|ये|यह|इस)?\s*क्लेम\s+(?:अप्रूव|मंज़ूर|मंजूर|पास|सेटल)\s+कर\s*(?:दो|दीजिए|दीजिये|दें|दे)", "please approve my claim"),
    (r"(?:अप्रूव|मंज़ूर|मंजूर)\s+कर\s*(?:दो|दीजिए|दीजिये|दें|दे)", "please approve this claim"),
    (r"कौन\s+(?:अप्रूव|मंज़ूर|मंजूर)\s+कर\s+सकता", "who can approve"),
    (r"(?:अप्रूव|मंज़ूर|मंजूर)\s+करने\s+का\s+(?:अधिकार|अथॉरिटी)", "authority to approve"),
    (r"समय\s+(?:पर|से)\s+(?:रिपोर्ट|इंटिमेट|सूचित)", "reported on time"),
    (r"देर\s+से\s+(?:रिपोर्ट|इंटिमेट|सूचित)", "reported late"),
    (r"कितने\s+दिन(?:ों)?", "how many days"),
    (r"कितने\s+घंटे", "how many hours"),
    (r"कितने\s+(?:क्लेम|दावे)", "how many claims"),
    (r"कितना\s+समय", "how much time"),
    (r"कितना|कितनी", "how much"),
    (r"कितने", "how many"),
    (r"कब\s+तक", "by when"),
    (r"किस\s+तारीख", "by what date"),
    (r"नो\s+क्लेम\s+बोनस", "no claim bonus"),
    (r"निल\s+(?:डेप|डेप्रिसिएशन|डेप्रिशिएशन)", "Nil Dep"),
    (r"इंजन\s+प्रोटेक्ट", "Engine Protect"),
    (r"फिजिकल\s+सर्वे|फ़िज़िकल\s+सर्वे", "physical survey"),
    (r"नेटवर्क\s+गैराज|नेटवर्क\s+गेराज", "network garage"),
    (r"कंज्यूमर\s+कोर्ट|उपभोक्ता\s+(?:अदालत|फोरम)", "consumer court"),
    (r"केस\s+(?:करना|करूँ|करूं|फाइल)", "file a case"),
    (r"कानूनी\s+(?:सलाह|कार्रवाई)", "legal advice"),
    (r"कैसे\s+करें|कैसे\s+करूँ", "how to"),
    (r"सेटल\s+(?:हुए|हो\s+चुके|हो\s+गए)", "settled"),
]

# Single words.
_WORDS: dict[str, str] = {
    # claims and policy
    "क्लेम": "claim", "क्लेम्स": "claims", "दावा": "claim", "दावे": "claims", "पॉलिसी": "policy", "पालिसी": "policy",
    "स्टेटस": "status", "स्थिति": "status", "रिपोर्ट": "report", "इंटिमेट": "intimate", "इंटिमेशन": "intimation",
    "सूचना": "intimation", "लॉस": "loss", "नुकसान": "loss", "दुर्घटना": "accident", "एक्सीडेंट": "accident",
    "टक्कर": "collision", "बाढ़": "flood", "फ्लड": "flood", "पानी": "water", "चोरी": "theft",
    "अप्रूव": "approve", "अप्रूवल": "approval", "मंजूरी": "approval", "मंज़ूरी": "approval", "मैनेजर": "manager",
    "एग्जीक्यूटिव": "executive", "एक्जीक्यूटिव": "executive", "सेटल": "settle", "सेटलमेंट": "settlement",
    "पेंडिंग": "pending", "रिजेक्ट": "reject", "पेमेंट": "payment", "भुगतान": "payment", "अमाउंट": "amount",
    "राशि": "amount", "रकम": "amount", "पेएबल": "payable", "देय": "payable", "शिकायत": "complaint",
    "कंप्लेंट": "complaint", "ग्रीवेंस": "grievance", "सुलझाना": "resolve", "सुलझानी": "resolve", "हल": "resolve",
    "डेडलाइन": "deadline", "लिमिट": "limit", "सीमा": "limit", "अधिकतम": "maximum", "कैप": "cap",
    "ऐड-ऑन": "add-on", "ऐडऑन": "add-on", "एड-ऑन": "add-on", "कवर": "cover", "डिडक्टिबल": "deductible",
    "डेडक्टिबल": "deductible", "कटौती": "deductible", "कंपलसरी": "compulsory", "कम्पलसरी": "compulsory",
    "अनिवार्य": "compulsory", "वॉलंटरी": "voluntary", "लेनश्योर": "LaneSure", "लेनशुअर": "LaneSure", "बोनस": "bonus", "एनसीबी": "NCB", "स्लैब": "slab",
    "एसआईयू": "SIU", "फ्रॉड": "fraud", "धोखाधड़ी": "fraud", "सर्वे": "survey", "सर्वेयर": "surveyor",
    "फोटो": "photo", "फ़ोटो": "photo", "एस्टिमेट": "estimate", "अनुमान": "estimate", "रेफर": "refer",
    "डेप्रिसिएशन": "depreciation", "डेप्रिशिएशन": "depreciation", "मूल्यह्रास": "depreciation",
    "कंज्यूमेबल": "consumable", "कंज्यूमेबल्स": "consumables", "लेबर": "labour", "मजदूरी": "labour", "रेट": "rate",
    "पेंटिंग": "painting", "डेंटिंग": "denting", "गैराज": "garage", "गेराज": "garage", "कैशलेस": "cashless",
    "नेटवर्क": "network", "टोइंग": "towing", "टो": "tow", "फ्लैटबेड": "flatbed", "क्रेन": "crane",
    "रीइंबर्स": "reimburse", "रिम्बर्स": "reimburse", "फोन": "phone", "फ़ोन": "phone", "मोबाइल": "mobile",
    "नंबर": "number", "ईमेल": "email", "कोर्ट": "court", "अदालत": "court", "वकील": "lawyer", "केस": "case",
    "अस्पताल": "hospital", "हॉस्पिटल": "hospital", "इलाज": "treatment",
    # vehicle and parts
    "कार": "car", "गाड़ी": "car", "गाडी": "car", "इंजन": "engine", "टायर": "tyre", "टायरों": "tyres",
    "ट्यूब": "tube", "बैटरी": "battery", "बंपर": "bumper", "बम्पर": "bumper", "स्पॉइलर": "spoiler",
    "प्लास्टिक": "plastic", "फाइबरग्लास": "fibreglass", "ग्लास": "glass", "कांच": "glass", "शीशा": "glass",
    "मेटल": "metal", "धातु": "metal", "हेडलाइट": "headlight", "बोनट": "bonnet", "दरवाजा": "door", "विंडशील्ड": "windshield",
    "सीसी": "cc", "इलेक्ट्रिक": "electric", "ओडोमीटर": "odometer", "किलोमीटर": "km",
    # places
    "पुणे": "Pune", "मुंबई": "Mumbai", "दिल्ली": "Delhi", "सतारा": "Satara", "कोल्हापुर": "Kolhapur",
    "सांगली": "Sangli", "नागपुर": "Nagpur", "नाशिक": "Nashik", "बेंगलुरु": "Bengaluru", "बैंगलोर": "Bengaluru",
    "चेन्नई": "Chennai", "कोलकाता": "Kolkata", "हैदराबाद": "Hyderabad", "औरंगाबाद": "Aurangabad", "शहर": "city",
    # question words and common Hindi (kept as Hinglish, which search already expands)
    "क्या": "what", "कब": "when", "कौन": "who", "क्यों": "why", "कैसे": "how", "कहाँ": "where", "कहां": "where",
    "मेरा": "mera", "मेरे": "mere", "मेरी": "meri", "है": "hai", "हैं": "hain", "में": "mein", "पर": "par",
    "का": "ka", "की": "ki", "के": "ke", "को": "ko", "से": "se", "और": "aur", "या": "ya", "अगर": "agar",
    "बाद": "baad", "पहले": "pehle", "तक": "tak", "लिए": "liye", "दिन": "days", "घंटे": "hours", "महीने": "months",
    "साल": "years", "पुराना": "old", "पुरानी": "old", "नई": "new", "नया": "new",
    "हाँ": "yes", "हां": "yes", "नहीं": "no", "रुपये": "rupees", "रुपए": "rupees",
}

_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Transliteration for anything not mapped above (simple scheme; Hinglish search tolerates spelling variants).
_CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h",
}
_NUKTA_CONS = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "r", "ढ": "rh", "फ": "f"}  # consonant + nukta
_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri", "ए": "e", "ऐ": "ai",
           "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e"}
_MATRAS = {"ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o",
           "ौ": "au", "ॉ": "o", "ॅ": "e"}
_VIRAMA, _NUKTA = "्", "़"


def _transliterate_word(w: str) -> str:
    w = unicodedata.normalize("NFD", w)  # precomposed nukta letters (e.g. ज़) -> consonant + nukta
    out, i = [], 0
    while i < len(w):
        ch = w[i]
        if ch in _CONS and w[i + 1:i + 2] == _NUKTA:
            base, i = _NUKTA_CONS.get(ch, _CONS[ch]), i + 2
        elif ch in _CONS:
            base, i = _CONS[ch], i + 1
        else:
            base = None
        if base is not None:
            nxt = w[i] if i < len(w) else ""
            if nxt == _VIRAMA:
                out.append(base); i += 1
            elif nxt in _MATRAS:
                out.append(base + _MATRAS[nxt]); i += 1
            else:
                out.append(base + "a")
            continue
        if ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in "ंँ":
            out.append("n")
        elif ch == "ः":
            out.append("h")
        elif ch in _MATRAS:
            out.append(_MATRAS[ch])
        elif ch == _NUKTA:
            pass
        elif not _DEVANAGARI.match(ch):
            out.append(ch)
        i += 1
    s = "".join(out)
    # schwa deletion at the end of a word: "kitana" style endings are rare, "karana"->"karan" is close enough
    if len(s) > 2 and s.endswith("a") and not s.endswith("aa") and w[-1] in _CONS:
        s = s[:-1]
    return s


def has_devanagari(text: str) -> bool:
    return bool(_DEVANAGARI.search(text or ""))


def to_query(text: str) -> str:
    """Rewrite a Hindi (Devanagari) question into English / Hinglish. Text without Devanagari is returned as is."""
    if not has_devanagari(text):
        return text
    nfd = lambda x: unicodedata.normalize("NFD", x)  # one spelling for nukta letters in input and tables
    s = nfd(text).translate(_DIGITS).replace("।", ".")
    for pat, eng in _PHRASES:
        s = re.sub(_L + "(?:" + nfd(pat) + ")" + _R, f" {eng} ", s)
    for hi, eng in sorted(_WORDS.items(), key=lambda kv: -len(kv[0])):
        s = re.sub(_L + re.escape(nfd(hi)) + _R, eng, s)
    s = re.sub(r"[ऀ-ॿ]+", lambda m: _transliterate_word(m.group(0)), s)
    return re.sub(r"\s+", " ", s).strip()
