# ALTA — AI-Powered Logic & Thinking Academy

ALTA ek **logic-building coding platform** hai jo beginners ko seedha solution copy karne se bachata hai. Isme AI pehle Socratic discussion se samajhta hai ki student kaha atak raha hai, phir chhote foundational tasks deta hai, aur sab clear hone par hi original problem unlock karta hai.

## Project Structure

- `index.html`, `css/`, `js/` — Frontend UI (Landing Page, Dashboard, AI Studio, Game Zone)
- `services/api-client.js` — Unified API client (auto-connects to local FastAPI backend, with offline fallback)
- `backend/` — Modular **Python FastAPI** backend (Auth, Problems, Gemini AI, Judge0/Simulated Runner, Unlock Guard, Tokens, Certificates)
- `database/schema.sql` — Full 18-module Supabase/PostgreSQL schema for cloud deployment
- `server/` — Original Node.js reference architecture blueprints
- `INTEGRATION_PLAN.md` — Phased cloud integration guide

## Quick Start (Backend)

```powershell
python -m pip install -r backend\requirements.txt
python -m uvicorn main:app --app-dir backend --reload --port 8000
```

Interactive API docs: `http://127.0.0.1:8000/docs`

Details aur folder guide ke liye [backend/README.md](backend/README.md) dekho.
