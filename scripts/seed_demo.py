"""Load the sample data into a running server through the HTTP API and print example results.

Usage:
    uvicorn app.main:app            # in one terminal
    python scripts/seed_demo.py     # in another (optionally: --base-url http://host:8000)
"""
import argparse
import sys
import time
from pathlib import Path

import httpx

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"
PASSWORD = "password123"


def auth(client: httpx.Client, email: str, role: str, name: str) -> dict:
    r = client.post("/auth/register", json={"email": email, "password": PASSWORD, "role": role, "name": name})
    if r.status_code == 409:  # already seeded -> log in
        r = client.post("/auth/login", data={"username": email, "password": PASSWORD})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def wait_ready(client: httpx.Client, url: str, headers: dict, timeout: float = 600) -> dict:
    start = time.time()
    while True:
        data = client.get(url, headers=headers).json()
        if data.get("status") in ("ready", "failed"):
            return data
        if time.time() - start > timeout:
            sys.exit(f"Timed out waiting for {url}")
        time.sleep(1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    args = parser.parse_args()
    c = httpx.Client(base_url=args.base_url, timeout=600)

    companies = {
        "finedge": (auth(c, "hr@finedge.demo", "company", "FinEdge"), ["senior_python_backend", "ml_engineer_llm"]),
        "learnloop": (auth(c, "hr@learnloop.demo", "company", "LearnLoop"), ["frontend_react", "devops_cloud"]),
    }
    jobs = {}
    for name, (headers, job_files) in companies.items():
        c.put("/companies/me", headers=headers,
              json={"description": (SAMPLES / "companies" / f"{name}.txt").read_text()}).raise_for_status()
        existing = {j["title"]: j["id"] for j in c.get("/jobs/mine", headers=headers).json()}
        for f in job_files:
            text = (SAMPLES / "jobs" / f"{f}.txt").read_text()
            title = text.splitlines()[0]
            if title in existing:
                jobs[f] = existing[title]
                continue
            r = c.post("/jobs", headers=headers, json={"title": title, "description": text})
            r.raise_for_status()
            jobs[f] = r.json()["id"]
    finedge = companies["finedge"][0]

    candidates = {}
    for f in sorted((SAMPLES / "resumes").glob("*.txt")):
        name = f.stem.replace("_", " ").title()
        headers = auth(c, f"{f.stem}@candidate.demo", "candidate", name)
        c.post("/candidates/me/resume", headers=headers,
               files={"file": (f.name, f.read_bytes(), "text/plain")}).raise_for_status()
        candidates[f.stem] = headers
    c.put("/candidates/me/preferences", headers=candidates["aarav_mehta"], json={
        "locations": ["Pune", "Bangalore"], "remote_preference": "hybrid", "min_salary": 3500000,
        "industries": ["fintech"], "tech_interests": ["python", "kafka", "go"]}).raise_for_status()

    print("Waiting for LLM extraction + indexing ...")
    for f, jid in jobs.items():
        job = wait_ready(c, f"/jobs/{jid}", finedge)
        print(f"  job {jid:>3} {job['status']:<6} {job['title']}: required={job['requirements'].get('required_skills')}")
    for stem, headers in candidates.items():
        me = wait_ready(c, "/candidates/me", headers)
        print(f"  candidate {me['id']:>3} {me['status']:<6} {me['profile'].get('headline', me.get('error'))}")

    job_id = jobs["senior_python_backend"]
    print(f"\n=== Company view: shortlist for job {job_id} (Senior Python Backend Engineer) ===")
    for r in c.get(f"/jobs/{job_id}/shortlist?limit=5", headers=finedge).json()["results"]:
        print(f"  {r['display_name']:<14} final={r['final_score']:>5}  llm={r['llm_score']}  rules={r['rule_score']}"
              f"  mutual={r['mutual_score']}  missing={r['signals']['missing_required_skills']}")

    print("\n=== Candidate view: recommendations for Aarav ===")
    for r in c.get("/candidates/me/recommendations?limit=4", headers=candidates["aarav_mehta"]).json()["results"]:
        print(f"  {r['title']:<42} @ {r['company']:<10} for_you={r['fit_for_you']:>5}"
              f"  for_them={r['your_fit_for_them']:>5}  mutual={r['mutual_score']:>5}")

    print("\n=== Recruiter chat ===")
    chat = c.post("/chat", headers=finedge, json={"question": "Who has Kafka experience in Pune with 5+ years?"}).json()
    print(chat["answer"][:800])

    print(f"\nDone. Open {args.base_url}/docs to explore. Demo logins use password '{PASSWORD}':")
    print("  companies: hr@finedge.demo, hr@learnloop.demo | candidates: <resume_file_stem>@candidate.demo")


if __name__ == "__main__":
    main()
