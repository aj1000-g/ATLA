"""
ALTA Backend - Security, Auth, Unlock & Certificate Rules
1. Password hashing using PBKDF2-HMAC-SHA256 with random per-user salt.
2. Stateless HMAC-SHA256 bearer tokens (no extra JWT library required).
3. Server-side unlock verification (ALL 4 questions in current active round must pass).
4. Idempotent token crediting (prevents duplicate reward claims).
5. SHA-256 digital certificate signing and verification.
"""

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import secrets
import sqlite3
from typing import Optional

from config import settings
from database import new_id, utc_now_iso


# --- Password Hashing ---
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(actual.hex(), expected_hex)


# --- Auth Tokens (HMAC signed JSON) ---
def create_auth_token(user_id: str, email: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "iat": int(datetime.now(timezone.utc).timestamp()),
        "exp": int(datetime.now(timezone.utc).timestamp()) + (7 * 24 * 3600),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(
        settings.CERTIFICATE_SIGNING_SECRET.encode("utf-8"),
        b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{b64}.{sig}"


def verify_auth_token(token: str) -> Optional[dict]:
    try:
        b64, sig = token.split(".", 1)
    except ValueError:
        return None
    expected_sig = hmac.new(
        settings.CERTIFICATE_SIGNING_SECRET.encode("utf-8"),
        b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    padded = b64 + "=" * (-len(b64) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    except (ValueError, json.JSONDecodeError):
        return None
    if payload.get("exp", 0) < int(datetime.now(timezone.utc).timestamp()):
        return None
    return payload


# --- Unlock Guard (STRICT: all 4 questions in the current round must pass) ---
def verify_problem_unlock(
    conn: sqlite3.Connection,
    user_id: str,
    session_id: Optional[str],
    problem_id: str,
) -> dict:
    """
    Original problem stays locked until ALL 4 questions in the user's current
    Practice Round have status = 'completed' (public + hidden tests passed).
    """
    latest_round = conn.execute(
        """
        SELECT * FROM practice_rounds
        WHERE user_id = ? AND problem_id = ? AND status IN ('active', 'passed')
        ORDER BY round_number DESC
        LIMIT 1
        """,
        (user_id, problem_id),
    ).fetchone()

    if not latest_round:
        return {
            "unlocked": False,
            "completedTasks": 0,
            "totalRequired": 4,
            "roundNumber": 0,
            "reason": "Complete the logic discussion and generate your 4-question Practice Round first.",
        }

    counts = conn.execute(
        """
        SELECT
            COUNT(g.id) AS total_required,
            SUM(CASE WHEN lp.status = 'completed' THEN 1 ELSE 0 END) AS completed_count
        FROM generated_coding_tasks g
        LEFT JOIN learning_progress lp
            ON lp.task_id = g.id AND lp.user_id = ?
        WHERE g.round_id = ?
        """,
        (user_id, latest_round["id"]),
    ).fetchone()

    total = int(counts["total_required"] or 0)
    completed = int(counts["completed_count"] or 0)

    if total < 4 or completed < total:
        return {
            "unlocked": False,
            "completedTasks": completed,
            "totalRequired": max(total, 4),
            "roundNumber": latest_round["round_number"],
            "reason": f"Pass all 4 Practice Round questions first ({completed}/{max(total, 4)} passed).",
        }

    now = utc_now_iso()
    conn.execute(
        "UPDATE practice_rounds SET status = 'passed', passed_at = COALESCE(passed_at, ?) WHERE id = ?",
        (now, latest_round["id"]),
    )
    conn.execute(
        "UPDATE user_problem_states SET is_problem_unlocked = 1, updated_at = ? WHERE user_id = ? AND problem_id = ?",
        (now, user_id, problem_id),
    )
    if session_id:
        conn.execute(
            "UPDATE learning_sessions SET is_problem_unlocked = 1 WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        )
    return {
        "unlocked": True,
        "problemId": problem_id,
        "roundNumber": latest_round["round_number"],
        "completedTasks": completed,
        "totalRequired": total,
        "unlockedAt": now,
    }


def is_solution_unlocked(conn: sqlite3.Connection, user_id: str, problem_id: str) -> bool:
    row = conn.execute(
        "SELECT is_solution_unlocked FROM user_problem_states WHERE user_id = ? AND problem_id = ?",
        (user_id, problem_id),
    ).fetchone()
    return bool(row and row["is_solution_unlocked"])


# --- Idempotent Token Economy (UNCHANGED) ---
def award_tokens_for_solve(
    conn: sqlite3.Connection, user_id: str, problem_id: str, hints_used: int = 0
) -> dict:
    existing = conn.execute(
        """
        SELECT id, amount FROM token_transactions
        WHERE user_id = ? AND reference_id = ?
          AND action_type IN ('problem_solve_hint_free', 'problem_solve_independent')
        """,
        (user_id, problem_id),
    ).fetchone()

    wallet = conn.execute("SELECT balance FROM token_wallets WHERE user_id = ?", (user_id,)).fetchone()
    current_balance = int(wallet["balance"]) if wallet else 0

    if existing:
        return {
            "success": True,
            "alreadyAwarded": True,
            "tokensAwarded": 0,
            "newBalance": current_balance,
        }

    amount = 75 if hints_used == 0 else max(30, 50 - (hints_used * 5))
    action_type = "problem_solve_hint_free" if hints_used == 0 else "problem_solve_independent"
    now = utc_now_iso()

    conn.execute(
        """
        INSERT INTO token_transactions (id, user_id, amount, action_type, reference_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (new_id(), user_id, amount, action_type, problem_id, now),
    )
    conn.execute(
        """
        UPDATE token_wallets
        SET balance = balance + ?, lifetime_earned = lifetime_earned + ?, updated_at = ?
        WHERE user_id = ?
        """,
        (amount, amount, now, user_id),
    )
    conn.execute(
        "UPDATE profiles SET current_xp = current_xp + ?, updated_at = ? WHERE id = ?",
        (amount, now, user_id),
    )

    return {
        "success": True,
        "alreadyAwarded": False,
        "tokensAwarded": amount,
        "actionType": action_type,
        "newBalance": current_balance + amount,
    }


# --- 90-Day Certificate Eligibility & Signing (UNCHANGED) ---
def evaluate_certificate_eligibility(conn: sqlite3.Connection, user_id: str) -> dict:
    enrollment = conn.execute(
        "SELECT * FROM challenge_90_enrollments WHERE user_id = ?", (user_id,)
    ).fetchone()

    active_days = int(enrollment["active_days_count"]) if enrollment else 0
    tasks_completed = int(enrollment["tasks_completed_count"]) if enrollment else 0
    capstone_passed = bool(enrollment["capstone_passed"]) if enrollment else False

    solves_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_solves,
            SUM(CASE WHEN hints_used_count = 0 THEN 1 ELSE 0 END) AS hint_free_solves
        FROM code_submissions
        WHERE user_id = ? AND verdict = 'accepted'
        """,
        (user_id,),
    ).fetchone()
    total_solves = int(solves_row["total_solves"] or 0)
    hint_free = int(solves_row["hint_free_solves"] or 0)
    independent_rate = round((hint_free / total_solves) * 100.0, 1) if total_solves > 0 else 0.0

    eligible = (
        active_days >= 75
        and tasks_completed >= 60
        and independent_rate >= 70.0
        and capstone_passed
    )
    return {
        "eligible": eligible,
        "status": "eligible" if eligible else "in_progress",
        "activeDays": active_days,
        "independentRate": independent_rate,
        "requirements": {
            "activeDays": {"current": active_days, "required": 75, "passed": active_days >= 75},
            "tasksCompleted": {"current": tasks_completed, "required": 60, "passed": tasks_completed >= 60},
            "independentRate": {"current": independent_rate, "required": 70.0, "passed": independent_rate >= 70.0},
            "capstone": {"passed": capstone_passed},
        },
    }


def sign_certificate_hash(cert_number: str, user_id: str, recipient_name: str, issued_at: str) -> str:
    payload = f"{cert_number}|{user_id}|{recipient_name}|{issued_at}|ALTA-HONORS"
    return hmac.new(
        settings.CERTIFICATE_SIGNING_SECRET.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
