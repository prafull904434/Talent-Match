# TalentMatch

I built TalentMatch as a two-sided hiring app. Companies can post jobs and review ranked candidates. Candidates can upload a resume, see job matches, and compare companies.

The app uses document search and optional LLMs to help with matching. It is a demo project: AI results are suggestions, and people make the final hiring decisions.

The frontend is React with Vite. The backend is FastAPI, and SQLite is the default database for local runs.

## Screenshots

These screenshots show the demo flows. Personal account details have been hidden.

| Candidate sign-up | Company sign-up |
|---|---|
| <img src="screenshots/01-candidate-signup.png" width="320" height="195" alt="Candidate sign-up"> | <img src="screenshots/11-company-signup.png" width="320" height="195" alt="Company sign-up"> |

| Empty candidate profile | Candidate profile with resume |
|---|---|
| <img src="screenshots/02-candidate-profile-empty.png" width="320" height="195" alt="Empty candidate profile"> | <img src="screenshots/03-candidate-profile-resume.png" width="320" height="195" alt="Candidate profile with an uploaded resume"> |

| Job matches | Skill gap |
|---|---|
| <img src="screenshots/04-job-matches.png" width="320" height="195" alt="Candidate job matches"> | <img src="screenshots/05-skill-gap.png" width="320" height="195" alt="Candidate skill gap"> |

| Compare companies | Browse jobs |
|---|---|
| <img src="screenshots/06-company-comparison.png" width="320" height="195" alt="Company comparison"> | <img src="screenshots/07-job-search.png" width="320" height="195" alt="Browse and search jobs"> |

| Career assistant | Market insights |
|---|---|
| <img src="screenshots/08-career-assistant.png" width="320" height="195" alt="Career assistant chat"> | <img src="screenshots/09-market-insights-overview.png" width="320" height="195" alt="Market insights overview"> |

| Market insights details | Company profile |
|---|---|
| <img src="screenshots/10-market-insights-details.png" width="320" height="195" alt="Market insights details"> | <img src="screenshots/12-company-profile.png" width="320" height="195" alt="Company profile"> |

| Company jobs | Talent pool |
|---|---|
| <img src="screenshots/13-company-jobs.png" width="320" height="195" alt="Company jobs page"> | <img src="screenshots/14-talent-pool.png" width="320" height="195" alt="Company talent pool"> |

| Audit log |
|---|
| <img src="screenshots/15-audit-log.png" width="320" height="195" alt="Audit log"> |

## What it can do

- Read resumes and job descriptions in PDF, DOCX, and text formats.
- Find candidate and job matches using text search, skill checks, and optional LLM scoring.
- Show candidates why a job matched and which skills may help them qualify for more roles.
- Let companies compare candidates, upload resumes, and review an audit log.
- Run in mock mode without an AI key, or connect Gemini or Claude through `.env`.
- Hide personal details during scoring by default.

## Run it locally

You will need Python 3.10 or newer and Node.js 18 or newer.

```powershell
git clone https://github.com/prafull904434/Talent-Match.git
cd Talent-Match

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env

cd frontend
npm install
npm run build
cd ..

uvicorn app.main:app --reload
```

Open [http://localhost:8000](http://localhost:8000). The API docs are at [http://localhost:8000/docs](http://localhost:8000/docs), and the health check is at [http://localhost:8000/health](http://localhost:8000/health).

The default provider is `mock`, so you can try the app without an API key. Before using it beyond a local demo, set a private `JWT_SECRET` in `.env`.

### Load the sample data

With the server running, open a second terminal in the project folder, activate `.venv`, and run:

```powershell
python scripts/seed_demo.py
```

The demo accounts use `password123`. Company accounts are `hr@finedge.demo` and `hr@learnloop.demo`. Candidate accounts use the matching resume name, for example `aarav_mehta@candidate.demo`.

### Use a real LLM (optional)

Add your key to `.env` and set `LLM_PROVIDER` to `gemini` or `anthropic`. For example:

```ini
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key
```

Restart the server after changing `.env`. Never commit that file or share your API keys.

## For development

To work on the frontend without rebuilding it after every change, run the backend and Vite in separate terminals:

```powershell
# Terminal 1, from the project folder
uvicorn app.main:app --reload
```

```powershell
# Terminal 2
cd frontend
npm run dev
```

Use the local URL printed by Vite. Run `npm run build` in `frontend` when you want to test the production build served by FastAPI.

## Project layout

```text
app/                  FastAPI app, routes, data models, and services
frontend/             React app built with Vite
sample_data/          Example resumes, jobs, and company descriptions
scripts/seed_demo.py  Adds sample data through the API
screenshots/          Demo screenshots used above
```

The matching and LLM code lives in `app/services/`. The API routes are in `app/routers/`.
