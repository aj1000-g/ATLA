"""
ALTA Backend - Pydantic Request & Response Models
"""

from typing import List, Optional
from pydantic import BaseModel, Field


# --- Auth ---
class SignupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    username: Optional[str] = Field(None, min_length=2, max_length=40)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)
    preferred_language: str = Field("python", max_length=20)


class LoginRequest(BaseModel):
    email: str
    password: str


# --- Sessions & Problems ---
class CreateSessionRequest(BaseModel):
    problem_id: str
    initial_level: str = Field("beginner", pattern="^(beginner|introductory|foundational|intermediate|advanced)$")


# --- AI Engine ---
class DiagnosticMessage(BaseModel):
    sender: str = Field(..., pattern="^(user|ai)$")
    message: str


class DiagnosticRequest(BaseModel):
    problemId: str = Field(..., min_length=1)
    userHistory: List[DiagnosticMessage] = Field(default_factory=list)
    sessionId: Optional[str] = None
    step: int = Field(1, ge=1, le=20)
    finalize: bool = False


class PracticeRoundRequest(BaseModel):
    problemId: str = Field(..., min_length=1)
    sessionId: Optional[str] = None
    language: str = Field("python", pattern="^(python|javascript|cpp|java)$")
    weakPoints: List[str] = Field(default_factory=list)


class HintRequest(BaseModel):
    problemId: str = Field(..., min_length=1)
    stage: int = Field(1, ge=1, le=5)
    codeAttempt: str = ""
    sessionId: Optional[str] = None


# --- Code Runner ---
class CodeExecuteRequest(BaseModel):
    code: str = Field(..., min_length=1)
    language: str = Field("python", pattern="^(python|javascript|cpp|java)$")
    taskId: Optional[str] = None
    problemId: Optional[str] = None
    sessionId: Optional[str] = None
    isOriginalProblem: bool = False
    hintsUsedCount: int = Field(0, ge=0)


# --- Unlock & Gamification ---
class UnlockVerifyRequest(BaseModel):
    sessionId: Optional[str] = None
    problemId: str


class AwardTokensRequest(BaseModel):
    submissionId: Optional[str] = None
    problemId: str
    hintsUsed: int = Field(0, ge=0)


# --- Certificates ---
class IssueCertificateRequest(BaseModel):
    recipientName: Optional[str] = None
