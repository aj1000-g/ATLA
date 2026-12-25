"""
ALTA Backend - AI Engine Routes (Fail-Closed)
Endpoints:
  POST /api/ai/diagnostic      - Soft ~5-min Socratic logic discussion
  POST /api/ai/practice-round  - Generate 4 unique related questions for weak points
  POST /api/ai/hint            - Stages 1–4 via Gemini; Stage 5 strictly requires >=60%
"""

import json
from fastapi import APIRouter, Depends, HTTPException, status

from database import db_session, new_id, utc_now_iso
from models import DiagnosticRequest, HintRequest, PracticeRoundRequest
from routes.auth import require_user
from services.gemini_service import (
    GeminiServiceError,
    generate_diagnostic,
    generate_progressive_hint,
)
from services.scoring_service import create_next_practice_round, get_or_create_problem_state
from services.security_service import is_solution_unlocked
import supabase_store

router = APIRouter(prefix="/api/ai", tags=["AI Engine"])


def _get_problem_or_404(conn, problem_id: str) -> dict:
    row = conn.execute(
        "SELECT * FROM coding_problems WHERE (id = ? OR slug = ?) AND is_active = 1",
        (problem_id, problem_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Problem not found.")
    return dict(row)


@router.post("/diagnostic")
def diagnostic(payload: DiagnosticRequest, current: dict = Depends(require_user)):
    with db_session() as conn:
        problem = _get_problem_or_404(conn, payload.problemId)

    history = [m.model_dump() for m in payload.userHistory]
    try:
        result = generate_diagnostic(
            problem_title=problem["title"],
            problem_description=problem["description"],
            user_history=history,
            step=payload.step,
            finalize=payload.finalize,
        )
    except GeminiServiceError as exc:
        # Fail-closed: nothing unlocks on Gemini error
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"AI discussion is temporarily unavailable. Please retry. ({exc})",
        )

    now = utc_now_iso()
    with db_session() as conn:
        state = get_or_create_problem_state(conn, current["sub"], problem["id"], payload.sessionId)
        merged_weak_points = list(
            dict.fromkeys(json.loads(state["weak_points"] or "[]") + result.get("weakPoints", []))
        )[:8]
        summary = result.get("chatSummary") or state["chat_summary"]

        conn.execute(
            """
            UPDATE user_problem_states
            SET chat_summary = ?, weak_points = ?, updated_at = ?
            WHERE id = ?
            """,
            (summary, json.dumps(merged_weak_points), now, state["id"]),
        )

        if payload.sessionId:
            owns = conn.execute(
                "SELECT 1 FROM learning_sessions WHERE id = ? AND user_id = ?",
                (payload.sessionId, current["sub"]),
            ).fetchone()
            if owns:
                if history and history[-1]["sender"] == "user":
                    conn.execute(
                        """
                        INSERT INTO ai_conversations
                        (id, session_id, sender, message_content, diagnostic_step, created_at)
                        VALUES (?, ?, 'user', ?, ?, ?)
                        """,
                        (new_id(), payload.sessionId, history[-1]["message"], payload.step, now),
                    )
                conn.execute(
                    """
                    INSERT INTO ai_conversations
                    (id, session_id, sender, message_content, diagnostic_step, detected_cognitive_gap, created_at)
                    VALUES (?, ?, 'ai', ?, ?, ?, ?)
                    """,
                    (
                        new_id(),
                        payload.sessionId,
                        result["aiPrompt"],
                        payload.step,
                        result.get("detectedCognitiveGap"),
                        now,
                    ),
                )
        supabase_store.sync_user_cloud_state(conn, current["sub"])

    result["weakPoints"] = merged_weak_points
    return result


@router.post("/practice-round")
def practice_round(payload: PracticeRoundRequest, current: dict = Depends(require_user)):
    """Generates and persists a new round of 4 unique related questions (fail-closed)."""
    with db_session() as conn:
        problem = _get_problem_or_404(conn, payload.problemId)
        state = get_or_create_problem_state(conn, current["sub"], problem["id"], payload.sessionId)
        session_id = payload.sessionId or state["session_id"]
        if not session_id:
            session_id = new_id()
            conn.execute(
                "INSERT INTO learning_sessions (id, user_id, problem_id, initial_level, started_at) VALUES (?, ?, ?, 'beginner', ?)",
                (session_id, current["sub"], problem["id"], utc_now_iso()),
            )
            conn.execute(
                "UPDATE user_problem_states SET session_id = ? WHERE id = ?",
                (session_id, state["id"]),
            )

        weak_points = payload.weakPoints or json.loads(state["weak_points"] or "[]")
        try:
            round_data = create_next_practice_round(
                conn=conn,
                user_id=current["sub"],
                problem=problem,
                session_id=session_id,
                weak_points=weak_points,
                language=payload.language,
            )
        except GeminiServiceError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Could not generate 4 unique practice questions. Please retry. ({exc})",
            )
        supabase_store.sync_user_cloud_state(conn, current["sub"])

    round_data["sessionId"] = session_id
    return round_data


@router.post("/hint")
def hint(payload: HintRequest, current: dict = Depends(require_user)):
    with db_session() as conn:
        problem = _get_problem_or_404(conn, payload.problemId)

        # STRICT LOCK: Stage 5 (Full Solution) returns 403 before 60% score
        if payload.stage == 5:
            if not is_solution_unlocked(conn, current["sub"], problem["id"]):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Hint Stage 5 (Full Solution) is locked until you score at least 60% on the original problem.",
                )
            spec = conn.execute(
                "SELECT reference_solution FROM problem_scoring_specs WHERE problem_id = ?",
                (problem["id"],),
            ).fetchone()
            solutions = json.loads(spec["reference_solution"]) if spec else {}
            content = solutions.get("python", "")
            result = {
                "stage": 5,
                "type": "Full Solution",
                "guidance": "Unlocked after scoring >= 60%.",
                "content": content,
                "source": "server_locked_spec",
            }
        else:
            try:
                result = generate_progressive_hint(problem["title"], payload.stage, payload.codeAttempt)
            except GeminiServiceError as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Hint generation unavailable right now. Please retry. ({exc})",
                )

        conn.execute(
            """
            INSERT INTO hint_usages
            (id, user_id, session_id, problem_id, stage, hint_type, hint_content, unlocked_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id(),
                current["sub"],
                payload.sessionId,
                problem["id"],
                result["stage"],
                result["type"],
                result["content"],
                utc_now_iso(),
            ),
        )
    return result
