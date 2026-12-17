"""Authentication routes: register, login, logout and the current user."""

import time

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse

from app.core.auth import AuthenticatedUser
from app.dependencies import get_current_user
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest
from app.services import auth_service
from app.services.auth_service import AuthError, AuthRateLimitError, Session

router = APIRouter()

DEFAULT_EXPIRES_IN_SECONDS = 3600


def _auth_response(session: Session) -> AuthResponse:
    expires_in = (
        max(0, int(session.expires_at - time.time())) if session.expires_at is not None else DEFAULT_EXPIRES_IN_SECONDS
    )
    return AuthResponse(
        access_token=session.access_token,
        token_type="bearer",
        user_id=session.user_id,
        email=session.email,
        expires_in=expires_in,
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(request: RegisterRequest):
    """
    Register a new user. Returns an access token when email confirmation is
    disabled; otherwise `requires_confirmation` and a message to check email.
    """
    try:
        session = await auth_service.sign_up(request.email, request.password)
    except AuthRateLimitError as e:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(e)) from e
    except AuthError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e

    if session is None:
        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content={"requires_confirmation": True, "message": "Check your email to confirm your account."},
        )
    return _auth_response(session)


@router.post("/login", response_model=AuthResponse)
async def login(request: LoginRequest):
    """Sign in and return a Supabase access token, used as the API's bearer token."""
    try:
        session = await auth_service.sign_in(request.email, request.password)
    except AuthRateLimitError as e:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(e)) from e
    except AuthError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e)) from e
    return _auth_response(session)


@router.post("/logout")
async def logout(user: AuthenticatedUser = Depends(get_current_user)):
    """End the current session."""
    await auth_service.sign_out(user.token)
    return {"message": "Successfully logged out", "status": "success"}


@router.get("/me")
async def get_current_user_info(user: AuthenticatedUser = Depends(get_current_user)):
    """The authenticated user's id and email."""
    return {"user_id": str(user.id), "email": user.email}
