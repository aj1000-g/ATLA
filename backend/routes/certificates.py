"""
ALTA Backend - Certificates Routes
Endpoints:
  GET  /api/certificates/check                 - Evaluate 90-day challenge eligibility
  POST /api/certificates/issue                 - Issue a SHA-256 signed certificate (if eligible)
  GET  /api/certificates/verify/{cert_number}  - Public verification endpoint
"""

import secrets
from fastapi import APIRouter, Depends, HTTPException

from database import db_session, new_id, utc_now_iso
from models import IssueCertificateRequest
from routes.auth import require_user
from services.security_service import (
    evaluate_certificate_eligibility,
    sign_certificate_hash,
)
import supabase_store

router = APIRouter(prefix="/api/certificates", tags=["Certificates"])


@router.get("/check")
def check_eligibility(current: dict = Depends(require_user)):
    with db_session() as conn:
        return evaluate_certificate_eligibility(conn, current["sub"])


@router.post("/issue")
def issue_certificate(payload: IssueCertificateRequest, current: dict = Depends(require_user)):
    with db_session() as conn:
        eligibility = evaluate_certificate_eligibility(conn, current["sub"])
        if not eligibility["eligible"]:
            raise HTTPException(
                status_code=403,
                detail="Not yet eligible for the 90-Day Challenge certificate.",
            )

        existing = conn.execute(
            "SELECT * FROM certificates WHERE user_id = ? AND status = 'issued'",
            (current["sub"],),
        ).fetchone()
        if existing:
            return dict(existing)

        user_row = conn.execute(
            "SELECT full_name FROM profiles WHERE id = ?", (current["sub"],)
        ).fetchone()
        recipient = (payload.recipientName or (user_row["full_name"] if user_row else "ALTA Scholar")).strip()
        cert_number = f"ALTA-2026-90D-{100000 + secrets.randbelow(900000)}"
        issued_at = utc_now_iso()
        curriculum = "Algorithmic Logic & Thinking Architecture (90-Day Challenge)"
        verification_hash = sign_certificate_hash(cert_number, current["sub"], recipient, issued_at)

        conn.execute(
            """
            INSERT INTO certificates
            (id, certificate_number, user_id, recipient_name, curriculum_title,
             active_days_verified, independent_rate_verified, verification_hash, status, issued_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'issued', ?)
            """,
            (
                new_id(),
                cert_number,
                current["sub"],
                recipient,
                curriculum,
                eligibility["activeDays"],
                eligibility["independentRate"],
                verification_hash,
                issued_at,
            ),
        )
        supabase_store.sync_user_cloud_state(conn, current["sub"])

    return {
        "certificateNumber": cert_number,
        "recipientName": recipient,
        "curriculum": curriculum,
        "activeDaysVerified": eligibility["activeDays"],
        "independentRateVerified": eligibility["independentRate"],
        "verificationHash": verification_hash,
        "issuedAt": issued_at,
    }


@router.get("/verify/{cert_number}")
def verify_certificate(cert_number: str):
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM certificates WHERE certificate_number = ? AND status = 'issued'",
            (cert_number,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Certificate not found or revoked.")

    return {
        "valid": True,
        "certificateNumber": row["certificate_number"],
        "recipient": row["recipient_name"],
        "curriculum": row["curriculum_title"],
        "activeDaysVerified": row["active_days_verified"],
        "independentRateVerified": row["independent_rate_verified"],
        "issueDate": row["issued_at"],
        "hash": row["verification_hash"],
    }
