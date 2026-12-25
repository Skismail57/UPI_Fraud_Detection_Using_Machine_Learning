"""Rule/regex-based scam-text detector for SMS, payment notes and messages.

Detects the classic UPI fraud playbooks (digital arrest / authority
impersonation, KYC-update, refund & lottery bait, OTP theft, "scan to receive"
requests and shortened/unknown links) across English, Hindi (Devanagari) and
Hinglish (romanised Hindi) text. Purely deterministic — no external calls.
"""

from __future__ import annotations

import re

# --------------------------------------------------------------------------- #
# Lexicons
# --------------------------------------------------------------------------- #
# Authority-impersonation phrases (English / Hinglish).
_AUTHORITY = [
    "digital arrest",
    "cbi",
    "police",
    "customs",
    "income tax",
    "it department",
    "enforcement directorate",
    "ed officer",
    "court",
    "summons",
    "fir",
    "arrest",
    "cyber cell",
    "narcotics",
    "trai",
    "at your doorstep",
]
# Authority phrases in Devanagari.
_AUTHORITY_HI = ["पुलिस", "सीबीआई", "अदालत", "गिरफ्तार", "कस्टम", "नोटिस", "एफआईआर", "प्रवर्तन"]

# Financial-bait / credential-harvest phrases.
_FINANCIAL = [
    "kyc",
    "kyc update",
    "otp",
    "refund",
    "lottery",
    "prize",
    "winner",
    "winnings",
    "reward",
    "cashback",
    "claim",
    "redeem",
    "gift",
    "voucher",
    "lucky draw",
    "blocked",
    "block",
    "suspend",
    "freeze",
    "deactivate",
    "verify your account",
    "update your account",
    "aadhaar",
    "pan card",
    "rewards points",
]
_FINANCIAL_HI = ["केवाईसी", "लॉटरी", "ओटीपी", "इनाम", "रिफंड", "खाता", "जीत", "ब्लॉक", "सम्मान"]

# Urgency / pressure phrasing.
_URGENCY = [
    "urgent",
    "immediately",
    "within 24 hours",
    "last chance",
    "act now",
    "hurry",
    "final notice",
    "expires today",
    "limited time",
    "turant",
    "jaldi",
    "abhi",
    "turant karo",
]
_URGENCY_HI = ["तुरंत", "जल्दी", "अभी", "फौरन"]

# Unknown-requester / money-request phrasing (asking the victim to send money).
_REQUEST = [
    "scan to receive",
    "scan this qr",
    "pay to receive",
    "pay to claim",
    "send money",
    "transfer to",
    "pay processing fee",
    "advance payment",
    "security deposit",
    "google pay",
    "gpay",
    "phonepe",
    "paytm",
    "anydesk",
    "teamviewer",
    "quick support",
    "remote access",
    "screen share",
    "paise wapas",
    "paise bhejo",
    "paisa bhejo",
]
_REQUEST_HI = ["पैसे भेजो", "पैसे वापस", "भुगतान करें"]

# Devanagari block and markers.
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_URL = re.compile(r"(https?://\S+|www\.\S+|\b\w+\.(?:xyz|tk|top|club|in|co|info|online)\b)", re.I)
_SHORT_LINK = re.compile(r"(bit\.ly|tinyurl|t\.co|goo\.gl|is\.gd|cutt\.ly|rb\.gy|shorturl)", re.I)
_AMOUNT = re.compile(r"(?:rs\.?|inr|₹)\s?[\d,]+", re.I)
_PHONE = re.compile(r"\b(?:\+?91[-\s]?)?[6-9]\d{9}\b")

# Signal weights (summed, then clamped to 1.0).
_WEIGHTS = {
    "authority_impersonation": 0.42,
    "financial_bait": 0.34,
    "credential_request": 0.30,
    "urgency": 0.18,
    "money_request": 0.30,
    "shortened_link": 0.22,
    "suspicious_link": 0.16,
    "amount_demand": 0.14,
    "unknown_requester": 0.16,
    "remote_access": 0.30,
}
_SIGNAL_LABELS = {
    "authority_impersonation": "Impersonates police / CBI / customs authority",
    "financial_bait": "KYC / refund / lottery bait",
    "credential_request": "Asks for OTP / PIN / credentials",
    "urgency": "Creates urgency / pressure",
    "money_request": "Asks the victim to pay or send money",
    "shortened_link": "Contains a shortened link",
    "suspicious_link": "Contains a link / URL",
    "amount_demand": "Mentions a specific amount",
    "unknown_requester": "From an unknown requester",
    "remote_access": "Requests remote-access / screen sharing",
}


def _hits(text: str, needles: list[str]) -> list[str]:
    found: list[str] = []
    for needle in needles:
        if needle and needle in text:
            found.append(needle)
    return found


def detect_language(text: str) -> str:
    """Detect ``hi`` (Devanagari), ``hinglish`` (romanised Hindi) or ``en``."""
    if _DEVANAGARI.search(text):
        return "hi"
    roman_hindi = [
        "turant",
        "jaldi",
        "paise",
        "bhejo",
        "wapas",
        "karo",
        "abhi",
        "aapka",
        "khata",
        "band",
    ]
    if any(word in text.lower() for word in roman_hindi):
        return "hinglish"
    return "en"


def analyze_text(text: str) -> dict:
    """Analyse scam text and return risk, verdict, signals and matches."""
    raw = text or ""
    lowered = raw.lower()

    matched: list[str] = []
    signal_codes: list[str] = []

    authority = _hits(lowered, _AUTHORITY) + _hits(raw, _AUTHORITY_HI)
    if authority:
        signal_codes.append("authority_impersonation")
        matched.extend(authority)

    financial = _hits(lowered, _FINANCIAL) + _hits(raw, _FINANCIAL_HI)
    if financial:
        signal_codes.append("financial_bait")
        matched.extend(financial)

    if any(token in lowered for token in ("otp", "cvv", "pin number", "upi pin")) or "ओटीपी" in raw:
        signal_codes.append("credential_request")
        matched.append("otp")

    urgency = _hits(lowered, _URGENCY) + _hits(raw, _URGENCY_HI)
    if urgency:
        signal_codes.append("urgency")
        matched.extend(urgency)

    request = _hits(lowered, _REQUEST) + _hits(raw, _REQUEST_HI)
    if request:
        signal_codes.append("money_request")
        matched.extend(request)

    if any(token in lowered for token in ("anydesk", "teamviewer", "remote access", "quick support", "screen share")):
        signal_codes.append("remote_access")

    if _SHORT_LINK.search(raw):
        signal_codes.append("shortened_link")
        matched.append(_SHORT_LINK.search(raw).group(0))
    elif _URL.search(raw):
        signal_codes.append("suspicious_link")
        matched.append(_URL.search(raw).group(0))

    if _AMOUNT.search(raw):
        signal_codes.append("amount_demand")

    if _PHONE.search(raw):
        # An unknown requester nudging you to move money is itself a signal.
        if "money_request" in signal_codes or "financial_bait" in signal_codes:
            signal_codes.append("unknown_requester")

    # De-duplicate while preserving order.
    seen: set[str] = set()
    unique_signals: list[str] = []
    for code in signal_codes:
        if code not in seen:
            seen.add(code)
            unique_signals.append(code)

    risk = 0.0
    for code in unique_signals:
        risk += _WEIGHTS.get(code, 0.1)
    # Authority + money request together is the "digital arrest" hallmark.
    if "authority_impersonation" in seen and ("money_request" in seen or "financial_bait" in seen):
        risk += 0.15
    risk = round(min(1.0, risk), 4)

    if risk >= 0.7:
        verdict = "scam"
    elif risk >= 0.35:
        verdict = "suspicious"
    else:
        verdict = "safe"

    dedup_matched: list[str] = []
    seen_m: set[str] = set()
    for token in matched:
        key = token.lower()
        if key and key not in seen_m:
            seen_m.add(key)
            dedup_matched.append(token)

    return {
        "risk": risk,
        "verdict": verdict,
        "signals": [
            {"code": code, "label": _SIGNAL_LABELS.get(code, code)} for code in unique_signals
        ],
        "matched": dedup_matched,
        "language": detect_language(raw),
    }
