"""Offline, rule-based stand-in for the LLM (LLM_PROVIDER=mock).

Same interface and output schemas as the Claude provider, so the whole API works end to end without
an API key: for local development, CI tests and demos. Quality is far below the real LLM.
"""
import re
from datetime import date

from app.services.llm import LLMProvider
from app.services.llm_schemas import (
    CandidateSearchPlan,
    CompanyComparison,
    CompanyComparisonRow,
    CompanyProfile,
    Evidence,
    InterviewKit,
    InterviewQuestion,
    JobRequirements,
    MatchAssessment,
    ResumeProfile,
    RoleEntry,
    TailoringPlan,
    TailoringSuggestion,
)
from app.services.chunker import split_sections
from app.services.scoring import candidate_job_signals
from app.services.taxonomy import extract_skills_from_text, normalize_skills

CITIES = [
    "bangalore", "bengaluru", "pune", "mumbai", "delhi", "new delhi", "gurgaon", "gurugram", "noida",
    "hyderabad", "chennai", "kolkata", "ahmedabad", "jaipur", "indore", "kochi", "chandigarh",
    "london", "berlin", "amsterdam", "paris", "dublin", "new york", "san francisco", "seattle", "austin",
    "boston", "toronto", "singapore", "dubai", "sydney", "remote",
]
INDUSTRIES = [
    "fintech", "healthcare", "healthtech", "e-commerce", "ecommerce", "edtech", "saas", "banking",
    "insurance", "logistics", "gaming", "media", "telecom", "automotive", "retail", "cybersecurity",
    "ai", "travel", "real estate", "manufacturing", "consulting",
]
CULTURE_WORDS = [
    "ownership", "work-life balance", "flexible hours", "learning", "mentorship", "diversity", "inclusion",
    "fast-paced", "collaborative", "transparency", "innovation", "customer-first", "remote-first",
]
_YEAR_RANGE = re.compile(
    r"((?:19|20)\d{2})\s*(?:-|–|—|to)\s*((?:19|20)\d{2}|present|current|now|till date)", re.IGNORECASE)
_EXPLICIT_YEARS = re.compile(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b(?:\s+of)?(?:\s+\w+){0,2}\s+experience",
                             re.IGNORECASE)
_EXP_RANGE = re.compile(r"(\d{1,2})\s*(?:\+|(?:-|–|to)\s*(\d{1,2}))?\s*(?:years?|yrs?)", re.IGNORECASE)


def _find_city(text: str) -> str | None:
    m = re.search(r"location\s*[:\-]\s*([^\n|,]+)", text, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    lowered = text.lower()
    for city in CITIES:
        if city != "remote" and re.search(rf"\b{re.escape(city)}\b", lowered):
            return city.title()
    return None


def _experience_years(text: str) -> float:
    explicit = [float(x) for x in _EXPLICIT_YEARS.findall(text)]
    if explicit:
        return max(explicit)
    this_year = date.today().year
    intervals = []
    for start, end in _YEAR_RANGE.findall(text):
        s = int(start)
        e = this_year if not end[:1].isdigit() else int(end)
        if s <= e <= this_year + 1:
            intervals.append((s, e))
    intervals.sort()
    total, cur_s, cur_e = 0, None, None
    for s, e in intervals:  # merge overlaps
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return float(total)


def _seniority(years: float) -> str:
    if years < 1:
        return "intern" if years == 0 else "junior"
    if years < 3:
        return "junior"
    if years < 6:
        return "mid"
    if years < 10:
        return "senior"
    return "lead"


def _sentence_with(text: str, term: str) -> str | None:
    for line in re.split(r"[\n.]", text):
        if term.lower() in line.lower() and len(line.strip()) > 3:
            return line.strip()[:200]
    return None


def _remote_policy(text: str) -> str:
    t = text.lower()
    if "hybrid" in t:
        return "hybrid"
    if re.search(r"\bremote\b|work from home|wfh", t):
        return "remote"
    if re.search(r"on-?site|in-office|work from office", t):
        return "onsite"
    return "unspecified"


class MockLLM(LLMProvider):
    name = "mock:rules"

    def extract_resume(self, text: str) -> ResumeProfile:
        years = _experience_years(text)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        headline = next((ln for ln in lines[1:6] if "@" not in ln and len(ln) < 120 and not re.search(r"\d{6,}", ln)),
                        lines[0] if lines else "Candidate")
        notice = None
        m = re.search(r"notice period\s*[:\-]?\s*(\d+)\s*(day|week|month)", text, re.IGNORECASE)
        if m:
            notice = int(m.group(1)) * {"day": 1, "week": 7, "month": 30}[m.group(2).lower()]
        elif re.search(r"immediate(ly)? (joiner|available)|available immediately", text, re.IGNORECASE):
            notice = 0
        roles = []
        for sec, body in split_sections(text):
            if "experience" in sec or sec == "employment":
                for ln in body.splitlines():
                    rm = re.match(r"\s*(.+?)\s+(?:at|@|-|,|\|)\s+(.+?)\s*[(|,]\s*((?:19|20)\d{2}.*?)\)?\s*$", ln)
                    if rm:
                        roles.append(RoleEntry(title=rm.group(1).strip("•-* "), company=rm.group(2).strip(),
                                               years=_experience_years(rm.group(3)) or None, highlights=[]))
        education = [ln for ln in lines if re.search(r"\b(b\.?tech|b\.?e\.?|m\.?tech|mba|b\.?sc|m\.?sc|bachelor|master|ph\.?d)\b", ln, re.I)][:3]
        certs = [ln for ln in lines if re.search(r"certified|certification", ln, re.I)][:5]
        domains = [d for d in INDUSTRIES if re.search(rf"\b{re.escape(d)}\b", text.lower())]
        return ResumeProfile(
            headline=headline[:120],
            summary=" ".join(ln for ln in lines[1:6] if "@" not in ln and not re.search(r"\d{5,}", ln)
                             and not ln.lower().startswith(("location", "notice")))[:300],
            skills=extract_skills_from_text(text),
            total_experience_years=years,
            roles=roles[:8],
            education=education,
            certifications=certs,
            location=_find_city(text),
            notice_period_days=notice,
            domains=domains,
            seniority=_seniority(years),
            red_flags=[],
        )

    def extract_job(self, title: str, text: str) -> JobRequirements:
        required, nice = [], []
        for sec, body in split_sections(text):
            skills = extract_skills_from_text(body)
            if sec in ("nice to have", "preferred"):
                nice += skills
            elif sec in ("requirements", "qualifications", "who you are", "skills", "tech stack"):
                required += skills
        if not required:
            required = [s for s in extract_skills_from_text(text) if s not in nice]
        nice = [s for s in normalize_skills(nice) if s not in required]

        min_exp = max_exp = None
        m = _EXP_RANGE.search(text)
        if m:
            min_exp = float(m.group(1))
            max_exp = float(m.group(2)) if m.group(2) else None

        sal_min = sal_max = currency = None
        period = "unspecified"
        for line in text.splitlines():
            if re.search(r"salary|ctc|compensation|lpa|pay\b", line, re.IGNORECASE):
                sm = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*(lpa|lakhs?|l\b|k\b)?", line, re.I)
                if sm:
                    unit = (sm.group(3) or "").lower()
                    mult = 100000 if unit.startswith(("lpa", "lakh", "l")) else 1000 if unit == "k" else 1
                    sal_min, sal_max = float(sm.group(1)) * mult, float(sm.group(2)) * mult
                    currency = "INR" if unit.startswith(("lpa", "lakh", "l")) or "₹" in line or "inr" in line.lower() else (
                        "USD" if "$" in line or "usd" in line.lower() else None)
                    period = "year"
                    break
        years_req = min_exp or 0
        return JobRequirements(
            title=title, seniority=_seniority(years_req + 1 if years_req else 3),
            required_skills=normalize_skills(required), nice_to_have_skills=nice,
            min_experience_years=min_exp, max_experience_years=max_exp,
            location=_find_city(text), remote_policy=_remote_policy(text),
            salary_min=sal_min, salary_max=sal_max, salary_currency=currency, salary_period=period,
            domain=next((d for d in INDUSTRIES if re.search(rf"\b{re.escape(d)}\b", text.lower())), None),
            responsibilities=[ln.strip("•-* ").strip() for sec, body in split_sections(text)
                              if sec in ("responsibilities", "what you'll do") for ln in body.splitlines()
                              if ln.strip()][:6],
            summary=" ".join(text.split()[:40]),
        )

    def extract_company(self, name: str, text: str) -> CompanyProfile:
        lowered = text.lower()
        size = "unknown"
        m = re.search(r"(\d[\d,]*)\s*\+?\s*(?:employees|people|team members)", lowered)
        if m:
            n = int(m.group(1).replace(",", ""))
            size = "startup" if n < 50 else "small" if n < 200 else "mid" if n < 1000 else "large" if n < 10000 else "enterprise"
        elif "startup" in lowered:
            size = "startup"
        locations = [c.title() for c in CITIES if c != "remote" and re.search(rf"\b{re.escape(c)}\b", lowered)]
        return CompanyProfile(
            industry=next((d for d in INDUSTRIES if re.search(rf"\b{re.escape(d)}\b", lowered)), "unknown"),
            size=size,
            tech_stack=extract_skills_from_text(text),
            culture=[w for w in CULTURE_WORDS if w in lowered],
            locations=locations,
            remote_policy=_remote_policy(text),
            benefits=[ln.strip("•-* ").strip() for sec, body in split_sections(text)
                      if sec in ("benefits", "perks") for ln in body.splitlines() if ln.strip()][:8],
            summary=" ".join(text.split()[:40]),
        )

    def assess_candidate_for_job(self, job, candidate_text, candidate_profile, signals) -> MatchAssessment:
        score = int(round(signals.get("rule_score", 50)))
        evidence = []
        for skill in signals.get("matched_required_skills", [])[:4]:
            quote = _sentence_with(candidate_text, skill)
            if quote:
                evidence.append(Evidence(claim=f"Has {skill}", quote=quote))
        for skill in signals.get("missing_required_skills", [])[:3]:
            evidence.append(Evidence(claim=f"Missing {skill}", quote="(not mentioned in resume)"))
        strengths = [f"Required skill: {s}" for s in signals.get("matched_required_skills", [])]
        if signals.get("experience_fit", 0) >= 1:
            strengths.append(f"{signals.get('candidate_experience_years')} years experience meets requirement")
        gaps = [f"No evidence of {s}" for s in signals.get("missing_required_skills", [])]
        if signals.get("experience_fit", 1) < 1:
            gaps.append("Less experience than required")
        return MatchAssessment(
            score=score, recommendation=self._rec(score), strengths=strengths, gaps=gaps, evidence=evidence,
            summary=f"[mock] Covers {int(signals.get('required_skill_coverage', 0) * 100)}% of required skills.",
        )

    def assess_job_for_candidate(self, candidate_profile, preferences, job, company, signals) -> MatchAssessment:
        score = int(round(signals.get("rule_score", 50)))
        strengths = [f"Matches preference: {k}" for k, v in signals.get("preference_checks", {}).items() if v >= 1]
        gaps = list(signals.get("skills_to_learn", []))
        evidence = [Evidence(claim="Job requires", quote=", ".join(job.get("required_skills", [])[:8]) or "-")]
        return MatchAssessment(
            score=score, recommendation=self._rec(score), strengths=strengths,
            gaps=gaps + signals.get("preference_notes", []), evidence=evidence,
            summary=f"[mock] Preference fit {signals.get('preference_score')}; you meet "
                    f"{int(signals.get('qualification_coverage', 0) * 100)}% of required skills.",
        )

    def interview_kit(self, job, candidate_text, assessment) -> InterviewKit:
        questions = []
        for gap in assessment.get("gaps", [])[:3]:
            questions.append(InterviewQuestion(
                question=f"The role needs this: {gap}. Tell us about any related work you have done.",
                probes=gap, good_answer_signals=["concrete example", "explains trade-offs"]))
        for strength in assessment.get("strengths", [])[:3]:
            questions.append(InterviewQuestion(
                question=f"Walk us through a project that shows: {strength}. What was your exact role?",
                probes=strength, good_answer_signals=["measurable outcome", "personal contribution clear"]))
        questions.append(InterviewQuestion(
            question=f"How would you approach the first 90 days as {job.get('title', 'this role')}?",
            probes="role understanding", good_answer_signals=["asks about context", "prioritises"]))
        return InterviewKit(focus_areas=assessment.get("gaps", [])[:3], questions=questions)

    def tailor_resume(self, job, resume_text) -> TailoringPlan:
        sig = candidate_job_signals(job, {"skills": []}, resume_text)
        missing = sig["missing_required_skills"]
        suggestions = [TailoringSuggestion(
            section="experience", suggestion=f"Mention where you used {s}, with a measurable outcome",
            reason="matched requirement - make it visible") for s in sig["matched_required_skills"][:4]]
        suggestions.append(TailoringSuggestion(
            section="summary", suggestion=f"Open with a headline targeting '{job.get('title', 'the role')}'",
            reason="recruiters skim the first lines"))
        return TailoringPlan(
            overall_advice="[mock] Put your most relevant experience first and quantify results.",
            keywords_to_add_if_true=missing, suggestions=suggestions, missing_requirements=missing)

    def compare_companies(self, candidate_profile, preferences, companies) -> CompanyComparison:
        interests = set(normalize_skills((preferences or {}).get("tech_interests", []) + candidate_profile.get("skills", [])))
        rows = []
        for c in companies:
            stack = set(normalize_skills(c.get("tech_stack", [])))
            overlap = interests & stack
            score = int(40 + 60 * (len(overlap) / max(1, len(stack))))
            rows.append(CompanyComparisonRow(
                company=c.get("name", "?"), fit_score=min(score, 100),
                pros=[f"Uses {', '.join(sorted(overlap))}"] if overlap else [],
                cons=[] if overlap else ["Little overlap with your skills"]))
        best = max(rows, key=lambda r: r.fit_score).company if rows else "-"
        return CompanyComparison(rows=rows, recommendation=f"[mock] {best} looks like the best fit.")

    def plan_candidate_search(self, question: str) -> CandidateSearchPlan:
        min_exp = max_exp = None
        m = _EXP_RANGE.search(question)
        if m:
            min_exp = float(m.group(1))
            max_exp = float(m.group(2)) if m.group(2) else None
        notice = None
        nm = re.search(r"(?:join|notice)[^\d]{0,20}(\d+)\s*days", question, re.IGNORECASE)
        if nm:
            notice = int(nm.group(1))
        elif re.search(r"immediate", question, re.IGNORECASE):
            notice = 0
        loc = next((c.title() for c in CITIES if c != "remote" and re.search(rf"\b{c}\b", question.lower())), None)
        return CandidateSearchPlan(semantic_query=question, required_skills=extract_skills_from_text(question),
                                   min_experience_years=min_exp, max_experience_years=max_exp, location=loc,
                                   max_notice_period_days=notice)

    def answer(self, question, role, contexts) -> str:
        if not contexts:
            return "[mock] I could not find relevant documents for that question."
        lines = [f"[mock answer - set LLM_PROVIDER=anthropic or gemini for real answers] Most relevant sources for: {question}"]
        for ref, text in contexts[:5]:
            lines.append(f"- [{ref}] {' '.join(text.split())[:180]}")
        return "\n".join(lines)

    @staticmethod
    def _rec(score: int) -> str:
        return "strong_yes" if score >= 85 else "yes" if score >= 70 else "maybe" if score >= 50 else "no"
