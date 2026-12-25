"""
ALTA Backend - Auth Dependency & Routes
Endpoints:
  POST /api/auth/signup  - Register a new student account (Day 1 honest state)
  POST /api/auth/login   - Sign in and receive a signed Bearer token
  GET  /api/auth/me      - Return the currently authenticated user profile
"""

from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status

from config import settings
from database import db_session, new_id, utc_now_iso
from models import LoginRequest, SignupRequest
from services.security_service import (
    create_auth_token,
    hash_password,
    verify_auth_token,
    verify_password,
)
import supabase_store

router = APIRouter(prefix="/api/auth", tags=["Auth"])


def get_optional_user(authorization: Optional[str] = Header(default=None)) -> Optional[dict]:
    """Extracts user payload from Bearer token if provided; returns None otherwise."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    return verify_auth_token(token)


def require_user(user: Optional[dict] = Depends(get_optional_user)) -> dict:
    """Strictly requires a valid Bearer token."""
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in first.",
        )
    return user


def _public_profile(row) -> dict:
    return {
        "id": row["id"],
        "email": row["email"],
        "username": row["username"],
        "fullName": row["full_name"],
        "role": row["role"],
        "preferredLanguage": row["preferred_language"],
        "level": row["level"],
        "currentXp": row["current_xp"],
        "currentStreak": row["current_streak"],
        "longestStreak": row["longest_streak"],
        "createdAt": row["created_at"],
    }


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest):
    email = payload.email.strip().lower()
    base_username = (payload.username or email.split("@")[0]).strip().lower().replace(" ", "_")
    full_name = payload.full_name.strip()
    now = utc_now_iso()

    # Permanent cloud account via Supabase Auth when enabled
    if settings.supabase_enabled:
        try:
            sb_user = supabase_store.auth_signup(email, payload.password, full_name, payload.preferred_language)
            user_id = sb_user["id"]
        except supabase_store.SupabaseError as exc:
            if "already" in str(exc).lower() or "422" in str(exc):
                raise HTTPException(status_code=409, detail="An account with this email already exists.")
            raise HTTPException(status_code=502, detail=f"Cloud signup failed: {exc}")

        with db_session() as conn:
            # Fetch rows created automatically by handle_new_user() trigger in Supabase
            sb_profiles = supabase_store.select_rows("profiles", f"id=eq.{user_id}&select=*")
            username = sb_profiles[0]["username"] if sb_profiles else f"{base_username}_{user_id[:6]}"
            conn.execute(
                """
                INSERT OR REPLACE INTO profiles
                (id, email, username, full_name, password_hash, preferred_language, created_at, updated_at)
                VALUES (?, ?, ?, ?, '__SUPABASE_AUTH__', ?, ?, ?)
                """,
                (user_id, email, username, full_name, payload.preferred_language, now, now),
            )
            conn.execute(
                "INSERT OR IGNORE INTO token_wallets (user_id, balance, lifetime_earned, updated_at) VALUES (?, 0, 0, ?)",
                (user_id, now),
            )
            sb_enroll = supabase_store.select_rows("challenge_90_enrollments", f"user_id=eq.{user_id}&select=*")
            enroll_id = sb_enroll[0]["id"] if sb_enroll else new_id()
            enroll_start = str(sb_enroll[0].get("start_date") or "") if sb_enroll else ""
            conn.execute(
                "INSERT OR IGNORE INTO challenge_90_enrollments (id, user_id, start_date, created_at) VALUES (?, ?, COALESCE(NULLIF(?, ''), date('now')), ?)",
                (enroll_id, user_id, enroll_start, now),
            )
            row = conn.execute("SELECT * FROM profiles WHERE id = ?", (user_id,)).fetchone()
            supabase_store.sync_user_cloud_state(conn, user_id)

        token = create_auth_token(user_id, email)
        return {"user": _public_profile(row), "token": token, "error": None}

    user_id = new_id()
    pw_hash = hash_password(payload.password)

    with db_session() as conn:
        if conn.execute("SELECT 1 FROM profiles WHERE email = ?", (email,)).fetchone():
            raise HTTPException(status_code=409, detail="An account with this email already exists.")

        username = base_username
        suffix = 1
        while conn.execute("SELECT 1 FROM profiles WHERE username = ?", (username,)).fetchone():
            suffix += 1
            username = f"{base_username}{suffix}"

        conn.execute(
            """
            INSERT INTO profiles
            (id, email, username, full_name, password_hash, preferred_language, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, email, username, full_name, pw_hash, payload.preferred_language, now, now),
        )
        # Day-1 honest wallet and 90-day enrollment
        conn.execute(
            "INSERT INTO token_wallets (user_id, balance, lifetime_earned, updated_at) VALUES (?, 0, 0, ?)",
            (user_id, now),
        )
        conn.execute(
            """
            INSERT INTO challenge_90_enrollments
            (id, user_id, start_date, created_at)
            VALUES (?, ?, date('now'), ?)
            """,
            (new_id(), user_id, now),
        )
        row = conn.execute("SELECT * FROM profiles WHERE id = ?", (user_id,)).fetchone()

    token = create_auth_token(user_id, email)
    return {"user": _public_profile(row), "token": token, "error": None}


@router.post("/login")
def login(payload: LoginRequest):
    email = payload.email.strip().lower()

    if settings.supabase_enabled:
        try:
            sb_res = supabase_store.auth_login(email, payload.password)
            sb_user = sb_res.get("user") or {}
            user_id = sb_user["id"]
        except supabase_store.SupabaseError:
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        now = utc_now_iso()
        with db_session() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE id = ?", (user_id,)).fetchone()
            if not row:
                sb_profiles = supabase_store.select_rows("profiles", f"id=eq.{user_id}&select=*")
                sp = sb_profiles[0] if sb_profiles else {}
                conn.execute(
                    """
                    INSERT OR REPLACE INTO profiles
                    (id, email, username, full_name, password_hash, preferred_language, level, current_xp, current_streak, longest_streak, created_at, updated_at)
                    VALUES (?, ?, ?, ?, '__SUPABASE_AUTH__', ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id, email, sp.get("username", f"user_{user_id[:6]}"),
                        sp.get("full_name", email.split("@")[0]),
                        sp.get("preferred_language", "python"),
                        int(sp.get("level") or 1), int(sp.get("current_xp") or 0),
                        int(sp.get("current_streak") or 0), int(sp.get("longest_streak") or 0),
                        sp.get("created_at") or now, now,
                    ),
                )
                row = conn.execute("SELECT * FROM profiles WHERE id = ?", (user_id,)).fetchone()

        token = create_auth_token(row["id"], row["email"])
        return {"user": _public_profile(row), "token": token, "error": None}

    with db_session() as conn:
        row = conn.execute("SELECT * FROM profiles WHERE email = ?", (email,)).fetchone()

    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = create_auth_token(row["id"], row["email"])
    return {"user": _public_profile(row), "token": token, "error": None}


@router.get("/me")
def me(current: dict = Depends(require_user)):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM profiles WHERE id = ?", (current["sub"],)).fetchone()
        wallet = conn.execute("SELECT balance, lifetime_earned FROM token_wallets WHERE user_id = ?", (current["sub"],)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    return {
        "user": _public_profile(row),
        "wallet": {
            "balance": int(wallet["balance"]) if wallet else 0,
            "lifetimeEarned": int(wallet["lifetime_earned"]) if wallet else 0,
        },
    }
