"""Market insights aggregated from both sides of the platform (no LLM cost)."""
from collections import Counter
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Candidate, Job
from app.services.taxonomy import normalize_skills


def market_insights(db: Session, top: int = 15) -> dict:
    jobs = db.execute(select(Job).where(Job.status == "ready", Job.is_open.is_(True))).scalars().all()
    cands = db.execute(select(Candidate).where(Candidate.status == "ready")).scalars().all()

    demand = Counter(s for j in jobs for s in normalize_skills(j.requirements.get("required_skills", [])))
    supply = Counter(s for c in cands for s in normalize_skills(c.profile.get("skills", [])))

    shortage = []
    for skill, d in demand.most_common():
        s = supply.get(skill, 0)
        shortage.append({"skill": skill, "open_jobs": d, "candidates": s, "demand_supply_ratio": round(d / max(s, 1), 2)})
    shortage.sort(key=lambda x: (-x["demand_supply_ratio"], -x["open_jobs"]))

    salaries: dict[str, list[float]] = {}
    for j in jobs:
        r = j.requirements
        if r.get("salary_max") and r.get("salary_currency"):
            key = f"{r.get('seniority', 'unknown')} ({r['salary_currency']}/{r.get('salary_period', 'year')})"
            low = r.get("salary_min") or r["salary_max"]
            salaries.setdefault(key, []).append((low + r["salary_max"]) / 2)

    return {
        "open_jobs": len(jobs),
        "candidates": len(cands),
        "top_demanded_skills": [{"skill": s, "open_jobs": n} for s, n in demand.most_common(top)],
        "top_candidate_skills": [{"skill": s, "candidates": n} for s, n in supply.most_common(top)],
        "skill_shortages": shortage[:top],
        "remote_policy_mix": dict(Counter(j.requirements.get("remote_policy", "unspecified") for j in jobs)),
        "job_locations": dict(Counter((j.requirements.get("location") or "unspecified") for j in jobs).most_common(top)),
        "median_salary_midpoint": {k: round(median(v)) for k, v in salaries.items()},
    }
