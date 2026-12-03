"""Remove personally identifying and protected-attribute information before the LLM scores a candidate.

This reduces bias in AI-assisted screening (EU AI Act treats hiring AI as high-risk;
NYC Local Law 144 requires bias audits). Rule-based redaction is a baseline; add an NER model
for stronger coverage in production.
"""
import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# Broad phone-like pattern; matches are only treated as phones if they contain 10-13 digits,
# so date ranges such as "2019-2023" are left alone.
_PHONE_LIKE = re.compile(r"(?<![\w])\+?\(?\d[\d\s().-]{8,18}\d(?![\w])")


def _is_phone(s: str) -> bool:
    return 10 <= sum(ch.isdigit() for ch in s) <= 13


def _redact_phones(text: str) -> str:
    return _PHONE_LIKE.sub(lambda m: "[PHONE]" if _is_phone(m.group(0)) else m.group(0), text)


_URL =re.compile(r"https?://\S+|www\.\S+|linkedin\.com/\S+|github\.com/\S+", re.IGNORECASE)
_PROTECTED = re.compile(
    r"\b(?:date of birth|dob|age|gender|sex|marital status|married|single|religion|caste|nationality|"
    r"father'?s name|mother'?s name|husband|wife)\s*[:\-]\s*[^\n]*",
    re.IGNORECASE,
)
_GENDER_WORDS = re.compile(r"\b(?:he|she|him|her|his|hers)\b", re.IGNORECASE)
_TITLES = re.compile(r"\b(?:Mr|Mrs|Ms|Miss)\.?\s+(?=[A-Z\[])")


def anonymize(text: str, full_name: str | None = None) -> str:
    out = _EMAIL.sub("[EMAIL]", text)
    out = _URL.sub("[URL]", out)
    out = _PROTECTED.sub("[REDACTED]", out)
    out = _redact_phones(out)
    if full_name:
        for part in sorted({full_name, *full_name.split()}, key=len, reverse=True):
            if len(part) > 1:
                out = re.sub(rf"\b{re.escape(part)}\b", "[CANDIDATE]", out, flags=re.IGNORECASE)
    out = _TITLES.sub("", out)
    out = _GENDER_WORDS.sub("they", out)
    return out


def guess_contact_details(text: str) -> dict:
    """Best-effort contact extraction from the top of a resume (name, email, phone)."""
    email = _EMAIL.search(text)
    phone = next((m for m in _PHONE_LIKE.finditer(text) if _is_phone(m.group(0))), None)
    name = None
    for line in text.splitlines()[:5]:
        line = line.strip()
        if 2 <= len(line.split()) <= 4 and not any(ch.isdigit() for ch in line) and "@" not in line:
            name = line.title() if line.isupper() else line
            break
    return {
        "full_name": name,
        "email": email.group(0) if email else None,
        "phone": phone.group(0).strip() if phone else None,
    }
