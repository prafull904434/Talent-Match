"""Deterministic, explainable fit signals.

These run on every retrieved candidate (cheap), give the LLM grounded hints, and make the system
usable even without an LLM. The LLM is only called for the top-K after this stage (cost control).
"""
from app.services.taxonomy import extract_skills_from_text, normalize_skills

def _contains_place(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    a, b = a.lower(), b.lower()
    return a in b or b in a or bool(set(a.replace(",", " ").split()) & set(b.replace(",", " ").split()))


def candidate_skill_set(profile: dict, text: str = "") -> set[str]:
    skills = set(normalize_skills(profile.get("skills", [])))
    if text:
        skills |= set(extract_skills_from_text(text))
    return skills


def candidate_job_signals(job_req: dict, cand_profile: dict, cand_text: str = "") -> dict:
    """How well does the candidate meet the job's requirements? (company's perspective)"""
    cand_skills = candidate_skill_set(cand_profile, cand_text)
    required = normalize_skills(job_req.get("required_skills", []))
    nice = normalize_skills(job_req.get("nice_to_have_skills", []))

    matched_req = [s for s in required if s in cand_skills]
    missing_req = [s for s in required if s not in cand_skills]
    matched_nice = [s for s in nice if s in cand_skills]
    skill_cov = len(matched_req) / len(required) if required else 1.0
    nice_cov = len(matched_nice) / len(nice) if nice else 0.5

    exp = float(cand_profile.get("total_experience_years") or 0.0)
    min_exp, max_exp = job_req.get("min_experience_years"), job_req.get("max_experience_years")
    if min_exp:
        exp_fit = 1.0 if exp >= min_exp else max(0.0, exp / min_exp)
    else:
        exp_fit = 1.0
    if max_exp and exp > max_exp + 3:
        exp_fit = min(exp_fit, 0.8)  # likely overqualified for the band

    remote = job_req.get("remote_policy", "unspecified")
    job_loc = job_req.get("location")
    if remote == "remote" or not job_loc:
        loc_fit = 1.0
    elif _contains_place(cand_profile.get("location"), job_loc):
        loc_fit = 1.0
    elif not cand_profile.get("location"):
        loc_fit = 0.7
    else:
        loc_fit = 0.6 if remote == "hybrid" else 0.4

    rule_score = 100 * (0.55 * skill_cov + 0.15 * nice_cov + 0.20 * exp_fit + 0.10 * loc_fit)
    return {
        "rule_score": round(rule_score, 1),
        "required_skill_coverage": round(skill_cov, 2),
        "matched_required_skills": matched_req,
        "missing_required_skills": missing_req,
        "matched_nice_to_have": matched_nice,
        "candidate_experience_years": exp,
        "experience_fit": round(exp_fit, 2),
        "location_fit": round(loc_fit, 2),
    }


def job_preference_signals(prefs: dict, job_req: dict, company_profile: dict, cand_profile: dict,
                           cand_text: str = "") -> dict:
    """How well does the job/company match what the candidate wants? (candidate's perspective)"""
    checks: dict[str, float] = {}
    notes: list[str] = []

    pref_locs = prefs.get("locations") or []
    if pref_locs:
        job_locs = [job_req.get("location")] + list(company_profile.get("locations", []))
        ok = job_req.get("remote_policy") == "remote" or any(
            _contains_place(p, j) for p in pref_locs for j in job_locs if j)
        checks["location"] = 1.0 if ok else 0.2
        if not ok:
            notes.append("location not in preferred list")

    remote_pref = prefs.get("remote_preference", "any")
    if remote_pref and remote_pref != "any":
        policy = job_req.get("remote_policy") or company_profile.get("remote_policy", "unspecified")
        if policy == "unspecified":
            checks["remote"] = 0.6
        else:
            rank = {"onsite": 0, "hybrid": 1, "remote": 2}
            checks["remote"] = 1.0 if rank.get(policy, 1) >= rank.get(remote_pref, 1) else 0.3
            if checks["remote"] < 1:
                notes.append(f"job is {policy}, candidate prefers {remote_pref}")

    min_salary = prefs.get("min_salary")
    if min_salary:
        job_max = job_req.get("salary_max") or job_req.get("salary_min")
        if job_max is None:
            checks["salary"] = 0.6  # unknown
        else:
            checks["salary"] = 1.0 if job_max >= min_salary else max(0.0, job_max / min_salary - 0.2)
            if checks["salary"] < 1:
                notes.append("salary below expectation")

    sizes = prefs.get("company_sizes") or []
    if sizes:
        checks["company_size"] = 1.0 if company_profile.get("size") in sizes else 0.5

    industries = [i.lower() for i in prefs.get("industries") or []]
    if industries:
        ind = f"{company_profile.get('industry', '')} {job_req.get('domain') or ''}".lower()
        checks["industry"] = 1.0 if any(i in ind for i in industries) else 0.4

    interests = normalize_skills(prefs.get("tech_interests") or [])
    stack = set(normalize_skills(company_profile.get("tech_stack", []))) | set(
        normalize_skills(job_req.get("required_skills", []) + job_req.get("nice_to_have_skills", [])))
    if interests:
        overlap = [t for t in interests if t in stack]
        checks["tech_interest"] = len(overlap) / len(interests)

    preference_score = 100 * (sum(checks.values()) / len(checks)) if checks else 70.0

    cand_skills = candidate_skill_set(cand_profile, cand_text)
    required = normalize_skills(job_req.get("required_skills", []))
    missing = [s for s in required if s not in cand_skills]
    can_qualify = 1 - (len(missing) / len(required)) if required else 1.0

    return {
        "preference_score": round(preference_score, 1),
        "preference_checks": {k: round(v, 2) for k, v in checks.items()},
        "preference_notes": notes,
        "qualification_coverage": round(can_qualify, 2),
        "skills_to_learn": missing,
        # what the candidate sees: wants it AND can realistically get it
        "rule_score": round(0.6 * preference_score + 40 * can_qualify, 1),
    }


def harmonic(a: float, b: float) -> float:
    """Mutual score: high only when BOTH sides fit."""
    if a <= 0 or b <= 0:
        return 0.0
    return round(2 * a * b / (a + b), 1)


def skill_gap_summary(jobs_reqs: list[dict], cand_profile: dict, cand_text: str = "") -> list[dict]:
    """Aggregate missing skills across many target jobs: what to learn to unlock the most roles."""
    cand_skills = candidate_skill_set(cand_profile, cand_text)
    counts: dict[str, int] = {}
    for req in jobs_reqs:
        for s in normalize_skills(req.get("required_skills", [])):
            if s not in cand_skills:
                counts[s] = counts.get(s, 0) + 1
    return [{"skill": s, "unlocks_jobs": n} for s, n in sorted(counts.items(), key=lambda kv: -kv[1])]
