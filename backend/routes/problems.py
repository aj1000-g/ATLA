"""
ALTA Backend - Problems, Sessions, State, Solution & Walkthrough Routes
Hidden test cases, checkpoints, and reference solutions are strictly server-only.
"""

import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from database import db_session, new_id, utc_now_iso
from models import CreateSessionRequest
from routes.auth import get_optional_user, require_user
from services.gemini_service import GeminiServiceError, generate_walkthrough
from services.scoring_service import get_full_problem_state, get_or_create_problem_state
from services.security_service import is_solution_unlocked
import supabase_store

router = APIRouter(prefix="/api", tags=["Problems & Sessions"])


def _resolve_problem(conn, problem_id: str):
    row = conn.execute(
        "SELECT * FROM coding_problems WHERE (id = ? OR slug = ?) AND is_active = 1",
        (problem_id, problem_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Problem not found.")
    return row


@router.get("/problems")
def list_problems(q: Optional[str] = Query(default=None, max_length=120)):
    with db_session() as conn:
        if q and q.strip():
            like = f"%{q.strip().lower()}%"
            rows = conn.execute(
                """
                SELECT id, slug, title, description, category, difficulty, constraints
                FROM coding_problems
                WHERE is_active = 1
                  AND (LOWER(title) LIKE ? OR LOWER(description) LIKE ? OR LOWER(category) LIKE ?)
                ORDER BY title ASC
                """,
                (like, like, like),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, slug, title, description, category, difficulty, constraints
                FROM coding_problems
                WHERE is_active = 1
                ORDER BY title ASC
                """
            ).fetchall()
    return {
        "problems": [
            {
                "id": r["id"],
                "slug": r["slug"],
                "title": r["title"],
                "description": r["description"],
                "category": r["category"],
                "difficulty": r["difficulty"],
                "constraints": json.loads(r["constraints"]),
            }
            for r in rows
        ]
    }


@router.get("/problems/{problem_id}")
def get_problem(problem_id: str, current: Optional[dict] = Depends(get_optional_user)):
    with db_session() as conn:
        row = _resolve_problem(conn, problem_id)
        user_state = (
            get_full_problem_state(conn, current["sub"], row["id"]) if current else None
        )
    return {
        "id": row["id"],
        "slug": row["slug"],
        "title": row["title"],
        "description": row["description"],
        "category": row["category"],
        "difficulty": row["difficulty"],
        "starterCode": json.loads(row["starter_code"]),
        "publicTestCases": json.loads(row["public_test_cases"]),
        "constraints": json.loads(row["constraints"]),
        "state": user_state,
        # hidden_test_cases, checkpoints, and reference_solution intentionally omitted
    }


@router.get("/problems/{problem_id}/state")
def get_problem_state(problem_id: str, current: dict = Depends(require_user)):
    with db_session() as conn:
        row = _resolve_problem(conn, problem_id)
        return get_full_problem_state(conn, current["sub"], row["id"])


@router.get("/problems/{problem_id}/solution")
def get_problem_solution(
    problem_id: str,
    language: str = Query(default="python"),
    current: dict = Depends(require_user),
):
    """STRICT LOCK: Returns 403 until the user scores >= 60% on the original problem."""
    with db_session() as conn:
        row = _resolve_problem(conn, problem_id)
        if not is_solution_unlocked(conn, current["sub"], row["id"]):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Reference solution is locked until you score at least 60% on the original problem.",
            )
        spec = conn.execute(
            "SELECT reference_solution FROM problem_scoring_specs WHERE problem_id = ?",
            (row["id"],),
        ).fetchone()
        if not spec:
            raise HTTPException(status_code=404, detail="Reference solution not configured.")
        solutions = json.loads(spec["reference_solution"])
        lang_key = language.lower()
        code = solutions.get(lang_key) or solutions.get("python") or ""
        return {
            "problemId": row["id"],
            "language": lang_key if lang_key in solutions else "python",
            "referenceSolution": code,
        }


@router.get("/problems/{problem_id}/walkthrough")
def get_guided_walkthrough(problem_id: str, current: dict = Depends(require_user)):
    """Available ONLY after 3 failed rounds (with NO full code). Solution stays locked."""
    with db_session() as conn:
        row = _resolve_problem(conn, problem_id)
        state = get_or_create_problem_state(conn, current["sub"], row["id"])
        if int(state["failed_rounds_count"]) < 3:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Guided walkthrough unlocks after 3 failed rounds ({state['failed_rounds_count']}/3).",
            )
        weak_points = json.loads(state["weak_points"] or "[]")
        latest = conn.execute(
            """
            SELECT code FROM problem_attempts
            WHERE user_id = ? AND problem_id = ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (current["sub"], row["id"]),
        ).fetchone()

    try:
        walkthrough = generate_walkthrough(
            problem_title=row["title"],
            problem_description=row["description"],
            weak_points=weak_points,
            latest_attempt_code=latest["code"] if latest else "",
        )
    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Could not generate walkthrough right now. Please retry. ({exc})",
        )

    walkthrough["solutionStillLocked"] = not bool(state["is_solution_unlocked"])
    return walkthrough


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_session(payload: CreateSessionRequest, current: dict = Depends(require_user)):
    with db_session() as conn:
        problem = _resolve_problem(conn, payload.problem_id)
        session_id = new_id()
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO learning_sessions (id, user_id, problem_id, initial_level, started_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, current["sub"], problem["id"], payload.initial_level, now),
        )
        state = get_or_create_problem_state(conn, current["sub"], problem["id"], session_id)
        conn.execute(
            "UPDATE user_problem_states SET session_id = ?, updated_at = ? WHERE id = ?",
            (session_id, now, state["id"]),
        )
        full_state = get_full_problem_state(conn, current["sub"], problem["id"])
        supabase_store.sync_user_cloud_state(conn, current["sub"])

    return {
        "sessionId": session_id,
        "problemId": problem["id"],
        "problemTitle": problem["title"],
        "initialLevel": payload.initial_level,
        "state": full_state,
        "startedAt": now,
    }


@router.get("/sessions/{session_id}")
def get_session(session_id: str, current: dict = Depends(require_user)):
    with db_session() as conn:
        session = conn.execute(
            "SELECT * FROM learning_sessions WHERE id = ? AND user_id = ?",
            (session_id, current["sub"]),
        ).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found.")
        state = get_full_problem_state(conn, current["sub"], session["problem_id"])
        history = conn.execute(
            """
            SELECT sender, message_content, diagnostic_step, detected_cognitive_gap, created_at
            FROM ai_conversations
            WHERE session_id = ?
            ORDER BY created_at ASC
            """,
            (session_id,),
        ).fetchall()

    return {
        "session": {
            "id": session["id"],
            "problemId": session["problem_id"],
            "initialLevel": session["initial_level"],
            "startedAt": session["started_at"],
            "completedAt": session["completed_at"],
        },
        "state": state,
        "conversations": [dict(h) for h in history],
    }
