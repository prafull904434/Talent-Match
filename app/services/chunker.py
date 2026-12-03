"""Section-aware chunking.

Resumes and job descriptions have natural sections (Experience, Skills, Requirements...).
Splitting on those keeps each chunk about one topic, which makes retrieval evidence precise.
"""
import re

SECTION_HEADINGS = [
    "summary", "profile", "objective", "about", "about us", "experience", "work experience",
    "professional experience", "employment", "projects", "skills", "technical skills", "education",
    "certifications", "achievements", "responsibilities", "requirements", "qualifications",
    "nice to have", "preferred", "benefits", "perks", "culture", "tech stack", "what you'll do",
    "who you are", "about the role", "compensation", "location",
]
_HEADING_RE = re.compile(
    r"^\s*(?:#+\s*)?(" + "|".join(re.escape(h) for h in SECTION_HEADINGS) + r")\s*:?\s*$",
    re.IGNORECASE | re.MULTILINE,
)


def split_sections(text: str) -> list[tuple[str, str]]:
    matches = list(_HEADING_RE.finditer(text))
    if not matches:
        return [("body", text)]
    sections: list[tuple[str, str]] = []
    if matches[0].start() > 0 and text[: matches[0].start()].strip():
        sections.append(("header", text[: matches[0].start()].strip()))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end():end].strip()
        if body:
            sections.append((m.group(1).lower(), body))
    return sections


def chunk_text(text: str, max_chars: int = 1200, overlap: int = 150) -> list[tuple[str, str]]:
    """Return (section, chunk_text) pairs. Long sections are split on paragraph boundaries with overlap."""
    chunks: list[tuple[str, str]] = []
    for section, body in split_sections(text):
        if len(body) <= max_chars:
            chunks.append((section, body))
            continue
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n(?=[•\-*])", body) if p.strip()]
        current = ""
        for para in paragraphs:
            while len(para) > max_chars:  # a single huge paragraph
                if current:
                    chunks.append((section, current))
                    current = ""
                chunks.append((section, para[:max_chars]))
                para = para[max_chars - overlap:]
            if len(current) + len(para) + 1 > max_chars and current:
                chunks.append((section, current))
                current = current[-overlap:] + "\n" + para
            else:
                current = f"{current}\n{para}" if current else para
        if current:
            chunks.append((section, current))
    return chunks
