# ALTA Backend (`backend/`)

Ye ALTA ka **alag, clean aur samajhne me easy** Python FastAPI backend hai.

## Folder Structure (Kaunsi file kya karti hai)

- `config.py` — Root `.env` file load karta hai aur check karta hai kaunsi services live hain (`GEMINI_API_KEY`, `JUDGE0_API_KEY`, `SUPABASE`, etc.).
- `database.py` — Local SQLite database (`alta.db`) create karta hai aur starter coding problems (`Two Sum`, `Valid Palindrome`, `Best Time to Buy and Sell Stock`) + badges seed karta hai.
- `models.py` — Request/response validation schemas (Pydantic).
- `main.py` — FastAPI server entrypoint (CORS + routes + `/api/health`).
- `services/`
  - `gemini_service.py` — Real **Gemini AI** integration (Socratic diagnostic Q&A, atomic task generation + validation, 5-tier hints). Offline/error hone par safe fallback deta hai.
  - `judge0_service.py` — **Judge0 CE** isolated code execution. Jab tak `JUDGE0_API_KEY` nahi hai, safe `ast.parse()` based simulation chalata hai (`executionMode: "simulated"`). Untrusted code host par kabhi `exec()` nahi hota.
  - `security_service.py` — PBKDF2 password hashing, HMAC signed login tokens, server-side unlock guard, idempotent token rewards, aur SHA-256 certificate signing.
- `routes/`
  - `auth.py` — `/api/auth/signup`, `/api/auth/login`, `/api/auth/me`
  - `problems.py` — `/api/problems`, `/api/problems/{id}`, `/api/sessions`, `/api/sessions/{id}`
  - `ai.py` — `/api/ai/diagnostic`, `/api/ai/tasks`, `/api/ai/hint`
  - `code_runner.py` — `/api/code/execute`
  - `gamification.py` — `/api/unlock/verify`, `/api/gamification/award`, `/api/tokens`, `/api/leaderboard`, `/api/progress`
  - `certificates.py` — `/api/certificates/check`, `/api/certificates/issue`, `/api/certificates/verify/{cert_number}`

## Kaise Chalayein

Project root (`ALTA/`) se:

```powershell
python -m pip install -r backend\requirements.txt
python -m uvicorn main:app --app-dir backend --reload --port 8000
```

Phir browser me kholo:
- Health check: `http://127.0.0.1:8000/api/health`
- Interactive Swagger Docs (test karne ke liye): `http://127.0.0.1:8000/docs`

## Live Keys Setup (Root `.env`)

- `GEMINI_API_KEY` — Live AI diagnostic, tasks & hints ke liye
- `JUDGE0_API_KEY` — Real sandboxed code execution ke liye (optional abhi)
- `CERTIFICATE_SIGNING_SECRET` — Persistent auth tokens & SHA-256 certificates ke liye
- `VITE_SUPABASE_URL` / `VITE_SUPABASE_ANON_KEY` — Future cloud PostgreSQL migration ke liye (`database/schema.sql`)
