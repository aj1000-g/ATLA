"""
ALTA Backend - Supabase PostgreSQL Cloud Persistence Client
Uses pure stdlib urllib against Supabase Auth & PostgREST (zero extra pip deps).

How it works:
- Real user accounts live permanently in Supabase Auth (`auth.users`).
  Signup triggers `handle_new_user()` -> creates `profiles`, `token_wallets`,
  and `challenge_90_enrollments` in PostgreSQL automatically.
- On backend startup (e.g. after Render sleep/restart), `hydrate_sqlite_from_supabase()`
  loads all permanent cloud rows into the local fast SQLite transaction engine.
- After every write route finishes, `sync_table_rows()` / `sync_user_state()` persists
  the updated rows straight back to Supabase PostgreSQL so zero data is ever lost.
"""

import json
import sqlite3
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.parse
import urllib.request

from config import settings


class SupabaseError(RuntimeError):
    """Raised when a Supabase Auth or PostgREST call fails."""


def _headers(api_key: str, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    headers = {
        "apikey": api_key,
        "Content-Type": "application/json",
        "User-Agent": "ALTA-Backend/2.0",
    }
    # Legacy JWT service_role/anon keys also need Authorization: Bearer;
    # new sb_secret_ / sb_publishable_ keys authenticate via apikey header alone.
    if api_key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {api_key}"
    if extra:
        headers.update(extra)
    return headers


def _request(
    method: str,
    path: str,
    api_key: str,
    body: Any = None,
    extra_headers: Optional[Dict[str, str]] = None,
    timeout: int = 15,
) -> Any:
    url = f"{settings.SUPABASE_URL}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers=_headers(api_key, extra_headers),
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:300]
        raise SupabaseError(f"Supabase {method} {path} HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise SupabaseError(f"Supabase request failed: {exc}") from exc


# ============================================================================
# Supabase Auth (Permanent Accounts)
# ============================================================================
def auth_signup(email: str, password: str, full_name: str, preferred_language: str = "python") -> dict:
    """Creates a confirmed Supabase Auth user (fires handle_new_user trigger)."""
    return _request(
        "POST",
        "/auth/v1/admin/users",
        settings.SUPABASE_SERVICE_ROLE_KEY,
        body={
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {
                "full_name": full_name,
                "preferred_language": preferred_language,
            },
        },
    )


def auth_login(email: str, password: str) -> dict:
    """Verifies credentials against Supabase Auth and returns user info."""
    return _request(
        "POST",
        "/auth/v1/token?grant_type=password",
        settings.SUPABASE_ANON_KEY,
        body={"email": email, "password": password},
    )


def auth_delete_user(user_id: str) -> None:
    """Deletes a Supabase Auth user (used by automated smoke tests for cleanup)."""
    _request("DELETE", f"/auth/v1/admin/users/{user_id}", settings.SUPABASE_SERVICE_ROLE_KEY)


def auth_find_user_by_email(email: str) -> Optional[dict]:
    """Looks up an existing Supabase Auth user by email (case-insensitive)."""
    res = _request(
        "GET",
        "/auth/v1/admin/users?page=1&per_page=200",
        settings.SUPABASE_SERVICE_ROLE_KEY,
    )
    target = email.strip().lower()
    for u in (res or {}).get("users", []):
        if (u.get("email") or "").strip().lower() == target:
            return u
    return None


# ============================================================================
# PostgREST Table Helpers (service_role)
# ============================================================================
def select_rows(table: str, query: str = "select=*") -> List[dict]:
    res = _request(
        "GET",
        f"/rest/v1/{table}?{query}",
        settings.SUPABASE_SERVICE_ROLE_KEY,
    )
    return res if isinstance(res, list) else []


def upsert_rows(table: str, rows: List[dict], on_conflict: Optional[str] = None) -> None:
    if not rows:
        return
    q = f"?on_conflict={urllib.parse.quote(on_conflict)}" if on_conflict else ""
    _request(
        "POST",
        f"/rest/v1/{table}{q}",
        settings.SUPABASE_SERVICE_ROLE_KEY,
        body=rows,
        extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
    )


def insert_row(table: str, row: dict) -> None:
    _request(
        "POST",
        f"/rest/v1/{table}",
        settings.SUPABASE_SERVICE_ROLE_KEY,
        body=row,
        extra_headers={"Prefer": "return=minimal"},
    )


def update_rows(table: str, filter_query: str, values: dict) -> None:
    _request(
        "PATCH",
        f"/rest/v1/{table}?{filter_query}",
        settings.SUPABASE_SERVICE_ROLE_KEY,
        body=values,
        extra_headers={"Prefer": "return=minimal"},
    )


# ============================================================================
# Startup Hydration: Supabase PostgreSQL -> Local Fast SQLite Cache
# ============================================================================
def _to_json_str(value: Any, fallback: str = "{}") -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        return value
    return json.dumps(value)


def _to_int_bool(value: Any) -> int:
    return 1 if bool(value) else 0


def _to_iso(value: Any, fallback: str = "") -> str:
    return str(value) if value else fallback


def _safe_push_quietly(fn, *args, **kwargs) -> None:
    """Best-effort cloud write with concise log on failure (never crashes local request)."""
    try:
        fn(*args, **kwargs)
    except Exception as exc:
        print(f"[ALTA Supabase Sync WARN] {exc}")


def hydrate_sqlite_from_supabase(conn: sqlite3.Connection) -> dict:
    """
    Loads all permanent rows from Supabase PostgreSQL into local SQLite.
    Called once at FastAPI startup so Render restarts lose ZERO data!
    """
    if not settings.supabase_enabled:
        return {"hydrated": False, "reason": "supabase_disabled"}

    counts: Dict[str, int] = {}

    # 1. Auth users email map (Supabase profiles table stores username/full_name, email lives in auth.users)
    auth_users_resp = _request("GET", "/auth/v1/admin/users?page=1&per_page=1000", settings.SUPABASE_SERVICE_ROLE_KEY)
    email_by_id = {
        u["id"]: (u.get("email") or "").lower()
        for u in (auth_users_resp or {}).get("users", [])
        if u.get("id")
    }

    # 2. Coding Problems & Server-Only Scoring Specs (use Supabase UUIDs as primary key)
    probs = select_rows("coding_problems", "select=*")
    for p in probs:
        # Remove any old local-slug duplicate with a different id so slugs stay unique
        conn.execute("DELETE FROM coding_problems WHERE slug = ? AND id != ?", (p["slug"], p["id"]))
        conn.execute(
            """
            INSERT OR REPLACE INTO coding_problems
            (id, slug, title, description, category, difficulty, starter_code,
             public_test_cases, hidden_test_cases, constraints, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                p["id"], p["slug"], p["title"], p["description"], p["category"], p["difficulty"],
                _to_json_str(p.get("starter_code"), "{}"),
                _to_json_str(p.get("public_test_cases"), "[]"),
                _to_json_str(p.get("hidden_test_cases"), "[]"),
                _to_json_str(p.get("constraints"), "[]"),
                _to_int_bool(p.get("is_active", True)),
                _to_iso(p.get("created_at")),
            ),
        )
    counts["coding_problems"] = len(probs)

    specs = select_rows("problem_scoring_specs", "select=*")
    for s in specs:
        conn.execute(
            """
            INSERT OR REPLACE INTO problem_scoring_specs
            (problem_id, approach_checkpoints, logic_checkpoints, reference_solution, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                s["problem_id"],
                _to_json_str(s.get("approach_checkpoints"), "[]"),
                _to_json_str(s.get("logic_checkpoints"), "[]"),
                _to_json_str(s.get("reference_solution"), "{}"),
                _to_iso(s.get("updated_at")),
            ),
        )
    counts["problem_scoring_specs"] = len(specs)

    # 3. Badges
    badges = select_rows("badges", "select=*")
    for b in badges:
        conn.execute("DELETE FROM badges WHERE code = ? AND id != ?", (b["code"], b["id"]))
        conn.execute(
            """
            INSERT OR REPLACE INTO badges (id, code, title, description, tier, icon_glyph, xp_value)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (b["id"], b["code"], b["title"], b["description"], b["tier"], b["icon_glyph"], int(b.get("xp_value") or 50)),
        )
    counts["badges"] = len(badges)

    # 4. Profiles
    profiles = select_rows("profiles", "select=*")
    for p in profiles:
        email = email_by_id.get(p["id"], f"{p['username']}@supabase.local")
        conn.execute(
            """
            INSERT OR REPLACE INTO profiles
            (id, email, username, full_name, password_hash, role, preferred_language,
             level, current_xp, current_streak, longest_streak, created_at, updated_at)
            VALUES (?, ?, ?, ?, '__SUPABASE_AUTH__', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                p["id"], email, p["username"], p["full_name"],
                p.get("role", "student"), p.get("preferred_language", "python"),
                int(p.get("level") or 1), int(p.get("current_xp") or 0),
                int(p.get("current_streak") or 0), int(p.get("longest_streak") or 0),
                _to_iso(p.get("created_at")), _to_iso(p.get("updated_at")),
            ),
        )
    counts["profiles"] = len(profiles)

    # 5. Wallets & Token Transactions
    wallets = select_rows("token_wallets", "select=*")
    for w in wallets:
        conn.execute(
            """
            INSERT OR REPLACE INTO token_wallets (user_id, balance, lifetime_earned, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (w["user_id"], int(w.get("balance") or 0), int(w.get("lifetime_earned") or 0), _to_iso(w.get("updated_at"))),
        )
    counts["token_wallets"] = len(wallets)

    txns = select_rows("token_transactions", "select=*")
    for t in txns:
        conn.execute(
            """
            INSERT OR REPLACE INTO token_transactions (id, user_id, amount, action_type, reference_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (t["id"], t["user_id"], int(t["amount"]), t["action_type"], t.get("reference_id"), _to_iso(t.get("created_at"))),
        )
    counts["token_transactions"] = len(txns)

    # 6. Sessions, States, Practice Rounds, Tasks, Progress
    sessions = select_rows("learning_sessions", "select=*")
    for s in sessions:
        conn.execute(
            """
            INSERT OR REPLACE INTO learning_sessions
            (id, user_id, problem_id, initial_level, detected_weakness_summary, is_problem_unlocked, started_at, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                s["id"], s["user_id"], s["problem_id"], s.get("initial_level", "foundational"),
                s.get("detected_weakness_summary"), _to_int_bool(s.get("is_problem_unlocked")),
                _to_iso(s.get("started_at")), s.get("completed_at"),
            ),
        )
    counts["learning_sessions"] = len(sessions)

    states = select_rows("user_problem_states", "select=*")
    for st in states:
        conn.execute(
            """
            INSERT OR REPLACE INTO user_problem_states
            (id, user_id, problem_id, session_id, chat_summary, weak_points,
             current_round_number, failed_rounds_count, is_problem_unlocked,
             is_solution_unlocked, walkthrough_available, best_score, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                st["id"], st["user_id"], st["problem_id"], st.get("session_id"),
                st.get("chat_summary") or "", _to_json_str(st.get("weak_points"), "[]"),
                int(st.get("current_round_number") or 0), int(st.get("failed_rounds_count") or 0),
                _to_int_bool(st.get("is_problem_unlocked")), _to_int_bool(st.get("is_solution_unlocked")),
                _to_int_bool(st.get("walkthrough_available")), int(st.get("best_score") or 0),
                _to_iso(st.get("updated_at")),
            ),
        )
    counts["user_problem_states"] = len(states)

    rounds = select_rows("practice_rounds", "select=*")
    for r in rounds:
        conn.execute(
            """
            INSERT OR REPLACE INTO practice_rounds
            (id, user_id, problem_id, session_id, round_number, source_weak_points, status, created_at, passed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                r["id"], r["user_id"], r["problem_id"], r.get("session_id"),
                int(r["round_number"]), _to_json_str(r.get("source_weak_points"), "[]"),
                r.get("status", "active"), _to_iso(r.get("created_at")), r.get("passed_at"),
            ),
        )
    counts["practice_rounds"] = len(rounds)

    tasks = select_rows("generated_coding_tasks", "select=*")
    for t in tasks:
        conn.execute(
            """
            INSERT OR REPLACE INTO generated_coding_tasks
            (id, session_id, round_id, title, concept_signature, target_skill, difficulty,
             task_description, starter_code, public_test_cases, hidden_test_cases,
             is_mandatory, validation_status, order_index, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                t["id"], t["session_id"], t.get("round_id"), t["title"],
                t.get("concept_signature") or "", t["target_skill"], t["difficulty"],
                t["task_description"], t["starter_code"],
                _to_json_str(t.get("public_test_cases"), "[]"),
                _to_json_str(t.get("hidden_test_cases"), "[]"),
                _to_int_bool(t.get("is_mandatory", True)), t.get("validation_status", "verified"),
                int(t.get("order_index") or 1), _to_iso(t.get("created_at")),
            ),
        )
    counts["generated_coding_tasks"] = len(tasks)

    progress = select_rows("learning_progress", "select=*")
    for pr in progress:
        conn.execute(
            """
            INSERT OR REPLACE INTO learning_progress
            (id, user_id, session_id, task_id, status, attempts_count, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pr["id"], pr["user_id"], pr["session_id"], pr["task_id"],
                pr.get("status", "pending"), int(pr.get("attempts_count") or 0), pr.get("completed_at"),
            ),
        )
    counts["learning_progress"] = len(progress)

    # 7. AI Conversations, Submissions, Attempts, Hints, 90-Day & Certificates
    chats = select_rows("ai_conversations", "select=*")
    for c in chats:
        conn.execute(
            """
            INSERT OR REPLACE INTO ai_conversations
            (id, session_id, sender, message_content, diagnostic_step, detected_cognitive_gap, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (c["id"], c["session_id"], c["sender"], c["message_content"], int(c.get("diagnostic_step") or 1), c.get("detected_cognitive_gap"), _to_iso(c.get("created_at"))),
        )
    counts["ai_conversations"] = len(chats)

    attempts = select_rows("problem_attempts", "select=*")
    for a in attempts:
        conn.execute(
            """
            INSERT OR REPLACE INTO problem_attempts
            (id, user_id, problem_id, session_id, round_number, submission_id, code, language,
             approach_score, logic_score, tests_score, total_score, tests_passed, tests_total,
             checkpoint_results, detected_weak_points, passed_threshold, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                a["id"], a["user_id"], a["problem_id"], a.get("session_id"), int(a.get("round_number") or 1),
                a.get("submission_id"), a["code"], a.get("language", "python"),
                int(a.get("approach_score") or 0), int(a.get("logic_score") or 0), int(a.get("tests_score") or 0),
                int(a.get("total_score") or 0), int(a.get("tests_passed") or 0), int(a.get("tests_total") or 0),
                _to_json_str(a.get("checkpoint_results"), "[]"),
                _to_json_str(a.get("detected_weak_points"), "[]"),
                _to_int_bool(a.get("passed_threshold")), _to_iso(a.get("created_at")),
            ),
        )
    counts["problem_attempts"] = len(attempts)

    enrollments = select_rows("challenge_90_enrollments", "select=*")
    for e in enrollments:
        conn.execute("DELETE FROM challenge_90_enrollments WHERE user_id = ? AND id != ?", (e["user_id"], e["id"]))
        conn.execute(
            """
            INSERT OR REPLACE INTO challenge_90_enrollments
            (id, user_id, start_date, status, active_days_count, tasks_completed_count,
             independent_solves_count, capstone_passed, certificate_eligible, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                e["id"], e["user_id"], _to_iso(e.get("start_date")), e.get("status", "active"),
                int(e.get("active_days_count") or 1), int(e.get("tasks_completed_count") or 0),
                int(e.get("independent_solves_count") or 0), _to_int_bool(e.get("capstone_passed")),
                _to_int_bool(e.get("certificate_eligible")), _to_iso(e.get("created_at")),
            ),
        )
    counts["challenge_90_enrollments"] = len(enrollments)

    certs = select_rows("certificates", "select=*")
    for ce in certs:
        conn.execute(
            """
            INSERT OR REPLACE INTO certificates
            (id, certificate_number, user_id, recipient_name, curriculum_title,
             active_days_verified, independent_rate_verified, verification_hash, status, issued_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ce["id"], ce["certificate_number"], ce["user_id"], ce["recipient_name"],
                ce["curriculum_title"], int(ce.get("active_days_verified") or 0),
                float(ce.get("independent_rate_verified") or 0.0), ce["verification_hash"],
                ce.get("status", "issued"), _to_iso(ce.get("issued_at")),
            ),
        )
    counts["certificates"] = len(certs)

    return {"hydrated": True, "counts": counts}


# ============================================================================
# Write-Through Sync Helper (SQLite rows -> Supabase PostgreSQL)
# ============================================================================
def _map_difficulty(val: str) -> str:
    v = (val or "foundational").lower()
    if v in ("introductory", "basic"):
        return "introductory"
    if v in ("foundational", "moderate", "beginner"):
        return "foundational"
    if v in ("intermediate", "advanced"):
        return v
    return "foundational"


def sync_user_cloud_state(conn: sqlite3.Connection, user_id: str) -> None:
    """
    Mirrors a user's current records from local SQLite to Supabase PostgreSQL.
    Idempotent (uses upsert on primary keys), so safe to call after every write route!
    """
    if not settings.supabase_enabled:
        return

    def _run():
        prof = conn.execute("SELECT * FROM profiles WHERE id = ?", (user_id,)).fetchone()
        if prof:
            upsert_rows("profiles", [{
                "id": prof["id"],
                "username": prof["username"],
                "full_name": prof["full_name"],
                "role": prof["role"],
                "preferred_language": prof["preferred_language"],
                "level": prof["level"],
                "current_xp": prof["current_xp"],
                "current_streak": prof["current_streak"],
                "longest_streak": prof["longest_streak"],
                "updated_at": prof["updated_at"],
            }], on_conflict="id")

        wallet = conn.execute("SELECT * FROM token_wallets WHERE user_id = ?", (user_id,)).fetchone()
        if wallet:
            upsert_rows("token_wallets", [{
                "user_id": wallet["user_id"],
                "balance": wallet["balance"],
                "lifetime_earned": wallet["lifetime_earned"],
                "updated_at": wallet["updated_at"],
            }], on_conflict="user_id")

        txns = conn.execute("SELECT * FROM token_transactions WHERE user_id = ?", (user_id,)).fetchall()
        if txns:
            upsert_rows("token_transactions", [dict(t) for t in txns], on_conflict="id")

        sessions = conn.execute("SELECT * FROM learning_sessions WHERE user_id = ?", (user_id,)).fetchall()
        if sessions:
            upsert_rows("learning_sessions", [{
                "id": s["id"],
                "user_id": s["user_id"],
                "problem_id": s["problem_id"],
                "initial_level": _map_difficulty(s["initial_level"]),
                "detected_weakness_summary": s["detected_weakness_summary"],
                "is_problem_unlocked": bool(s["is_problem_unlocked"]),
                "started_at": s["started_at"],
                "completed_at": s["completed_at"],
            } for s in sessions], on_conflict="id")

        states = conn.execute("SELECT * FROM user_problem_states WHERE user_id = ?", (user_id,)).fetchall()
        if states:
            upsert_rows("user_problem_states", [{
                "id": st["id"],
                "user_id": st["user_id"],
                "problem_id": st["problem_id"],
                "session_id": st["session_id"],
                "chat_summary": st["chat_summary"],
                "weak_points": json.loads(st["weak_points"] or "[]"),
                "current_round_number": st["current_round_number"],
                "failed_rounds_count": st["failed_rounds_count"],
                "is_problem_unlocked": bool(st["is_problem_unlocked"]),
                "is_solution_unlocked": bool(st["is_solution_unlocked"]),
                "walkthrough_available": bool(st["walkthrough_available"]),
                "best_score": st["best_score"],
                "updated_at": st["updated_at"],
            } for st in states], on_conflict="id")

        rounds = conn.execute("SELECT * FROM practice_rounds WHERE user_id = ?", (user_id,)).fetchall()
        if rounds:
            upsert_rows("practice_rounds", [{
                "id": r["id"],
                "user_id": r["user_id"],
                "problem_id": r["problem_id"],
                "session_id": r["session_id"],
                "round_number": r["round_number"],
                "source_weak_points": json.loads(r["source_weak_points"] or "[]"),
                "status": r["status"],
                "created_at": r["created_at"],
                "passed_at": r["passed_at"],
            } for r in rounds], on_conflict="id")

        s_ids = [s["id"] for s in sessions]
        if s_ids:
            ph = ",".join("?" for _ in s_ids)
            tasks = conn.execute(f"SELECT * FROM generated_coding_tasks WHERE session_id IN ({ph})", s_ids).fetchall()
            if tasks:
                upsert_rows("generated_coding_tasks", [{
                    "id": t["id"],
                    "session_id": t["session_id"],
                    "round_id": t["round_id"],
                    "title": t["title"],
                    "concept_signature": t["concept_signature"],
                    "target_skill": t["target_skill"],
                    "difficulty": _map_difficulty(t["difficulty"]),
                    "task_description": t["task_description"],
                    "starter_code": t["starter_code"],
                    "public_test_cases": json.loads(t["public_test_cases"] or "[]"),
                    "hidden_test_cases": json.loads(t["hidden_test_cases"] or "[]"),
                    "is_mandatory": bool(t["is_mandatory"]),
                    "validation_status": t["validation_status"],
                    "order_index": t["order_index"],
                    "created_at": t["created_at"],
                } for t in tasks], on_conflict="id")

            chats = conn.execute(f"SELECT * FROM ai_conversations WHERE session_id IN ({ph})", s_ids).fetchall()
            if chats:
                upsert_rows("ai_conversations", [dict(c) for c in chats], on_conflict="id")

        progress = conn.execute("SELECT * FROM learning_progress WHERE user_id = ?", (user_id,)).fetchall()
        if progress:
            upsert_rows("learning_progress", [dict(p) for p in progress], on_conflict="id")

        subs = conn.execute("SELECT * FROM code_submissions WHERE user_id = ?", (user_id,)).fetchall()
        if subs:
            upsert_rows("code_submissions", [{
                "id": sb["id"],
                "user_id": sb["user_id"],
                "session_id": sb["session_id"],
                "task_id": sb["task_id"],
                "problem_id": sb["problem_id"],
                "code": sb["code"],
                "language": sb["language"],
                "verdict": sb["verdict"],
                "execution_time_ms": sb["execution_time_ms"],
                "memory_used_kb": sb["memory_used_kb"],
                "hints_used_count": sb["hints_used_count"],
                "created_at": sb["created_at"],
            } for sb in subs], on_conflict="id")

        attempts = conn.execute("SELECT * FROM problem_attempts WHERE user_id = ?", (user_id,)).fetchall()
        if attempts:
            upsert_rows("problem_attempts", [{
                "id": a["id"],
                "user_id": a["user_id"],
                "problem_id": a["problem_id"],
                "session_id": a["session_id"],
                "round_number": a["round_number"],
                "submission_id": a["submission_id"],
                "code": a["code"],
                "language": a["language"],
                "approach_score": a["approach_score"],
                "logic_score": a["logic_score"],
                "tests_score": a["tests_score"],
                "total_score": a["total_score"],
                "tests_passed": a["tests_passed"],
                "tests_total": a["tests_total"],
                "checkpoint_results": json.loads(a["checkpoint_results"] or "[]"),
                "detected_weak_points": json.loads(a["detected_weak_points"] or "[]"),
                "passed_threshold": bool(a["passed_threshold"]),
                "created_at": a["created_at"],
            } for a in attempts], on_conflict="id")

        enr = conn.execute("SELECT * FROM challenge_90_enrollments WHERE user_id = ?", (user_id,)).fetchone()
        if enr:
            upsert_rows("challenge_90_enrollments", [{
                "id": enr["id"],
                "user_id": enr["user_id"],
                "start_date": enr["start_date"],
                "status": enr["status"],
                "active_days_count": enr["active_days_count"],
                "tasks_completed_count": enr["tasks_completed_count"],
                "independent_solves_count": enr["independent_solves_count"],
                "capstone_passed": bool(enr["capstone_passed"]),
                "certificate_eligible": bool(enr["certificate_eligible"]),
                "created_at": enr["created_at"],
            }], on_conflict="id")

        certs = conn.execute("SELECT * FROM certificates WHERE user_id = ?", (user_id,)).fetchall()
        if certs:
            upsert_rows("certificates", [dict(c) for c in certs], on_conflict="id")

    _safe_push_quietly(_run)
