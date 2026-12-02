"""
Authentication endpoints for the High School Management System API
"""

import secrets
import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..database import teachers_collection, verify_password

router = APIRouter(
    prefix="/auth",
    tags=["auth"]
)

_SESSION_LIFETIME_SECONDS = 12 * 60 * 60
_sessions: Dict[str, tuple[str, float]] = {}
_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_teacher(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme)
) -> Dict[str, Any]:
    """Return the teacher associated with a valid server-side session token."""
    if not credentials:
        raise HTTPException(
            status_code=401,
            detail="Authentication required for this action",
            headers={"WWW-Authenticate": "Bearer"}
        )

    token = credentials.credentials
    session = _sessions.get(token)
    if not session:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"}
        )

    username, expires_at = session
    if expires_at <= time.time():
        _sessions.pop(token, None)
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"}
        )

    teacher = teachers_collection.find_one({"_id": username})
    if not teacher:
        _sessions.pop(token, None)
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"}
        )

    return {
        "username": teacher["username"],
        "display_name": teacher["display_name"],
        "role": teacher["role"]
    }


@router.post("/login")
def login(username: str, password: str) -> Dict[str, Any]:
    """Login a teacher account"""
    # Find the teacher in the database
    teacher = teachers_collection.find_one({"_id": username})

    # Verify password using Argon2 verifier from database.py
    if not teacher or not verify_password(teacher.get("password", ""), password):
        raise HTTPException(
            status_code=401, detail="Invalid username or password")

    now = time.time()
    for token, (_, expires_at) in list(_sessions.items()):
        if expires_at <= now:
            _sessions.pop(token, None)

    access_token = secrets.token_urlsafe(32)
    _sessions[access_token] = (teacher["username"], now + _SESSION_LIFETIME_SECONDS)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "username": teacher["username"],
        "display_name": teacher["display_name"],
        "role": teacher["role"]
    }


@router.get("/check-session")
def check_session(
    teacher: Dict[str, Any] = Depends(get_current_teacher)
) -> Dict[str, Any]:
    """Return the teacher associated with the authenticated session."""
    return teacher


@router.post("/logout")
def logout(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    _teacher: Dict[str, Any] = Depends(get_current_teacher)
) -> Dict[str, str]:
    """Revoke the authenticated session."""
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    _sessions.pop(credentials.credentials, None)
    return {"message": "Logged out"}
