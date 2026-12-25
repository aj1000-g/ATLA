"""
ALTA Backend - Gamification, Unlock & Progress Routes
Endpoints:
  POST /api/unlock/verify        - Server-enforced prerequisite unlock check
  POST /api/gamification/award   - Idempotent token awarding
  GET  /api/leaderboard          - Live ranking from local DB
  GET  /api/tokens               - Current user's wallet & transactions
  GET  /api/progress             - Current user's stats & 90-day progress
"""

from fastapi import APIRouter, Depends

from database import db_session
from models import AwardTokensRequest, UnlockVerifyRequest
from routes.auth import require_user
from services.security_service import (
    award_tokens_for_solve,
    evaluate_certificate_eligibility,
    verify_problem_unlock,
)
import supabase_store

router = APIRouter(prefix="/api", tags=["Gamification & Progress"])


@router.post("/unlock/verify")
def unlock_verify(payload: UnlockVerifyRequest, current: dict = Depends(require_user)):
    with db_session() as conn:
        res = verify_problem_unlock(conn, current["sub"], payload.sessionId, payload.problemId)
        supabase_store.sync_user_cloud_state(conn, current["sub"])
        return res


@router.post("/gamification/award")
def award_tokens(payload: AwardTokensRequest, current: dict = Depends(require_user)):
    with db_session() as conn:
        res = award_tokens_for_solve(conn, current["sub"], payload.problemId, hints_used=payload.hintsUsed)
        supabase_store.sync_user_cloud_state(conn, current["sub"])
        return res


@router.get("/tokens")
def get_tokens(current: dict = Depends(require_user)):
    with db_session() as conn:
        wallet = conn.execute(
            "SELECT balance, lifetime_earned, updated_at FROM token_wallets WHERE user_id = ?",
            (current["sub"],),
        ).fetchone()
        txns = conn.execute(
            """
            SELECT id, amount, action_type, reference_id, created_at
            FROM token_transactions
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 50
            """,
            (current["sub"],),
        ).fetchall()
    return {
        "balance": int(wallet["balance"]) if wallet else 0,
        "lifetimeEarned": int(wallet["lifetime_earned"]) if wallet else 0,
        "transactions": [dict(t) for t in txns],
    }


@router.get("/leaderboard")
def leaderboard():
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT p.username, p.full_name, p.level, p.current_xp, p.current_streak,
                   COALESCE(w.balance, 0) AS total_tokens
            FROM profiles p
            LEFT JOIN token_wallets w ON w.user_id = p.id
            ORDER BY total_tokens DESC, p.current_xp DESC
            LIMIT 50
            """
        ).fetchall()
    return {
        "entries": [
            {
                "rank": idx,
                "username": r["username"],
                "fullName": r["full_name"],
                "level": r["level"],
                "xp": r["current_xp"],
                "streak": r["current_streak"],
                "tokens": r["total_tokens"],
            }
            for idx, r in enumerate(rows, start=1)
        ]
    }


@router.get("/progress")
def progress(current: dict = Depends(require_user)):
    with db_session() as conn:
        eligibility = evaluate_certificate_eligibility(conn, current["sub"])
        submissions = conn.execute(
            "SELECT COUNT(*) AS total, SUM(CASE WHEN verdict = 'accepted' THEN 1 ELSE 0 END) AS accepted FROM code_submissions WHERE user_id = ?",
            (current["sub"],),
        ).fetchone()
        badges = conn.execute(
            """
            SELECT b.code, b.title, b.description, b.tier, b.icon_glyph, ub.unlocked_at
            FROM user_badges ub
            JOIN badges b ON b.id = ub.badge_id
            WHERE ub.user_id = ?
            """,
            (current["sub"],),
        ).fetchall()
    return {
        "totalSubmissions": int(submissions["total"] or 0),
        "acceptedSubmissions": int(submissions["accepted"] or 0),
        "challenge90": eligibility,
        "unlockedBadges": [dict(b) for b in badges],
    }
