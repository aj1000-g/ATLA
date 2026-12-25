"""
ALTA Backend - Auth Dependency & Routes
Endpoints:
  POST /api/auth/signup  - Register a new student account (Day 1 honest state)
  POST /api/auth/login   - Sign in and receive a signed Bearer token
  GET  /api/auth/me      - Return the currently authenticated user profile
"""

from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status

from database import db_session, new_id, utc_now_iso
from models import LoginRequest, SignupRequest
from services.security_service import (
    create_auth_token,
    hash_password,
    verify_auth_token,
    verify_password,
)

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
    now = utc_now_iso()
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
            (user_id, email, username, payload.full_name.strip(), pw_hash, payload.preferred_language, now, now),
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
