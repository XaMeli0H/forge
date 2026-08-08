import asyncio

from fastapi import APIRouter, Depends, HTTPException, Response

from app.auth import COOKIE_NAME, MAX_AGE_SECONDS, require_user, sign_session, verify_password
from app.config import settings
from app.schemas import LoginIn

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
async def login(body: LoginIn, response: Response):
    ok = body.user == settings.app_user and verify_password(body.password, settings.app_password_hash)
    if not ok:
        await asyncio.sleep(0.3)
        raise HTTPException(401, "неверный логин или пароль")
    response.set_cookie(
        COOKIE_NAME,
        sign_session(body.user),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=MAX_AGE_SECONDS,
    )
    return {"ok": True}


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
async def me(user: str = Depends(require_user)):
    return {"user": user}
