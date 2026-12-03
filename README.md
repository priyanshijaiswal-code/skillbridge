# SkillBridge

**Live App:** https://skillbridge-production-25469108.up.railway.app  
**API Docs (Swagger):** https://skillbridge-production-25469108.up.railway.app/docs

SkillBridge is a resume-to-job-description competency gap analyzer. It extracts text from a PDF resume, compares it with a target role using Groq LLMs, and returns evidence-based skill matches, gaps, weak areas, and a transparent match score.

The project is designed to avoid simple keyword stuffing: skills need concrete work or project evidence before they are classified as strong matches.

## Why it matters

Job seekers often know they are not a perfect fit, but not what to improve next. SkillBridge turns a resume and job description into a focused plan:

- Skills clearly supported by the resume
- Important requirements not yet demonstrated
- Skills that need stronger evidence
- A consistent score with an explainable 70/20/10 breakdown
- Specific improvement suggestions

## Highlights

- FastAPI backend with asynchronous PostgreSQL access
- React user interface with authentication, history, and personal metrics
- PDF extraction with `pdfplumber`
- Groq JSON-mode responses validated with Pydantic before persistence
- Transparent scoring: required skills (70), preferred skills (20), relevant experience depth (10)
- PostgreSQL JSONB results and indexed analysis history
- JWT-protected user history, deletion, and dashboard routes
- PostgreSQL-backed per-user analysis lock and hourly quota
- Alembic migrations for schema evolution
- Eight synthetic test cases covering messy resumes, career changes, international formatting, and more

## Architecture

```text
React UI → FastAPI → pdfplumber → Groq Llama 3.3 70B
                  ↘ PostgreSQL (users, analyses, JSONB results)
```

## Tech stack

- Frontend: React + Vite
- Backend: Python 3.11+, FastAPI, SQLAlchemy async
- Database: PostgreSQL + asyncpg
- LLM: Groq API, `llama-3.3-70b-versatile`, JSON object mode
- Document parsing: pdfplumber
- Authentication: JWT + bcrypt

## Run locally

### 1. Configure the backend

Create `skillbridge/.env` from `.env.example` and provide your own values. Never commit or share this file.

```env
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/skillbridge
GROQ_API_KEY=your_groq_key
GROQ_MODEL=llama-3.3-70b-versatile
JWT_SECRET_KEY=generate_a_long_random_value
```

Install dependencies and apply migrations:

```powershell
cd skillbridge
python -m pip install -r requirements.txt
alembic upgrade head
python -m uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000/docs`.

### 2. Start the frontend

```powershell
cd skillbridge/frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

## API example

Register a user, then use the returned token for protected routes.

```http
POST /auth/register
Content-Type: application/json

{"user_id":"candidate_01","password":"use-a-strong-password"}
```

```http
POST /analyze
Authorization: Bearer <token>
Content-Type: multipart/form-data

job_description: <target job description>
resume: <resume.pdf>
```

Example response shape:

```json
{
  "analysis_id": "uuid",
  "resume_filename": "resume.pdf",
  "result": {
    "matched_skills": ["Python", "FastAPI"],
    "missing_skills": ["Kubernetes"],
    "weak_skills": [{"skill": "AWS", "reasoning": "Only coursework evidence was found."}],
    "overall_match_score": 68,
    "score_breakdown": {
      "required_skills_points": 49,
      "preferred_skills_points": 12,
      "experience_depth_points": 7
    },
    "improvement_suggestions": ["Build and deploy a containerized service on Kubernetes."]
  }
}
```

## Testing data, unit tests, and evaluation

Run the automated backend unit and API tests (uses in-memory fakes so no external API key or Postgres instance is required):

```powershell
python -m pytest -v
```

`test_data.json` contains eight synthetic resume/JD scenarios. Generate uploadable PDFs with:

```powershell
python scripts/generate_test_pdfs.py
```

The `training/` utilities can sanitize an allowed Kaggle dataset, generate a review queue, and evaluate prompt behavior against held-out records. They evaluate the Groq-hosted model; they do not fine-tune it.

## Deploy to production (Railway / Render / Docker)

SkillBridge is deployed on **Railway** using the multi-stage [Dockerfile](Dockerfile) (which builds the React frontend and serves both the API and SPA from FastAPI) and managed PostgreSQL, and also includes a [render.yaml](render.yaml) Blueprint:

- **Live production URL:** https://skillbridge-production-25469108.up.railway.app
- **Health check:** `GET /health`
- **Container startup:** runs `alembic upgrade head` and launches `uvicorn app.main:app`

To deploy your own instance:

1. Push this repository to GitHub.
2. Deploy via **Railway** (connect the GitHub repo + add a PostgreSQL service, setting `DATABASE_URL=${{Postgres.DATABASE_URL}}`, `GROQ_API_KEY`, `JWT_SECRET_KEY`, `SESSION_COOKIE_SECURE=true`, `FRONTEND_URL`, and `CORS_ORIGINS`), or in **Render** choose **New + -> Blueprint** with [render.yaml](render.yaml).
3. Set `GROQ_API_KEY` (and `FRONTEND_URL` / `CORS_ORIGINS` to your deployed `https://...` URL).

## Data handling

- Resume text is not stored by default; set `STORE_RESUME_TEXT=true` only when required.
- Analyses can be permanently deleted through `DELETE /history/{user_id}` by the authenticated owner.
- Use only resumes and datasets you are authorized to process.
