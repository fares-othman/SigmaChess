"""Optional Google OIDC browser handoff. No provider token is persisted."""

import hmac
import os
import secrets

from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, JSONResponse
from pydantic import BaseModel, Field, SecretStr
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

from .auth import (
    Credentials,
    Registration,
    digest,
    check_credentials,
    new_session,
    register,
)
from .database import db, one

router = APIRouter(prefix="/v1/auth/google")


class Exchange(BaseModel):
    verifier: str = Field(pattern=r"^[a-f0-9]{64}$")
    proof: str = Field(pattern=r"^[a-f0-9]{16}$")
    password: SecretStr | None = Field(default=None, max_length=128)
    profile: Registration | None = None


def configure(app: FastAPI):
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    secret = os.getenv("GOOGLE_CLIENT_SECRET")
    url = os.getenv("GOOGLE_REDIRECT_URI", "")
    signing = os.getenv("GOOGLE_COOKIE_SECRET", "")
    app.state.google = None
    if (
        client_id
        and secret
        and len(signing) >= 32
        and url.startswith("https://")
        and url.endswith("/v1/auth/google/callback")
    ):
        app.add_middleware(
            SessionMiddleware,
            secret_key=signing,
            session_cookie="__Host-sigma-google",
            max_age=600,
            same_site="lax",
            https_only=True,
        )
        app.state.google = OAuth().register(
            "google",
            client_id=client_id,
            client_secret=secret,
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope": "openid email", "code_challenge_method": "S256"},
        )
    app.include_router(router)


def provider(request):
    if request.app.state.google is None:
        raise HTTPException(503, "Google sign-in is not configured.")
    return request.app.state.google


@router.get("/start")
async def start(request: Request, challenge: str = Query(pattern=r"^[a-f0-9]{64}$")):
    google = provider(request)
    request.session.clear()
    request.session["challenge"] = challenge
    return await google.authorize_redirect(request, os.environ["GOOGLE_REDIRECT_URI"])


def save_identity(challenge, claims):
    if (
        not claims
        or claims.get("email_verified") is not True
        or not claims.get("email")
        or not claims.get("sub")
    ):
        raise HTTPException(403, "A verified Google address is required.")
    proof = secrets.token_hex(8)
    with db() as c:
        c.execute("DELETE FROM google_handoffs WHERE expires_at<=NOW(3) LIMIT 200")
        c.execute(
            """INSERT INTO google_handoffs(challenge,proof_hash,google_subject,email,expires_at)
                     VALUES(%s,%s,%s,%s,NOW(3)+INTERVAL 5 MINUTE)""",
            (bytes.fromhex(challenge), digest(proof), claims["sub"], claims["email"]),
        )
    return proof


@router.get("/callback")
async def callback(request: Request):
    google = provider(request)
    challenge = request.session.get("challenge")
    if not challenge:
        raise HTTPException(400, "Restart Google sign-in.")
    try:
        # Authlib validates OAuth state, the OIDC nonce and the signed ID token.
        token = await google.authorize_access_token(request)
    except Exception as exc:
        raise HTTPException(400, "Google sign-in failed. Please retry.") from exc
    finally:
        request.session.clear()
    proof = await run_in_threadpool(save_identity, challenge, token.get("userinfo"))
    return PlainTextResponse(
        f"Sigma Chess\n\nReturn to the app and enter this one-time code within five minutes.\n\n{proof}\n\nDo not share it.",
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@router.post("/exchange")
def exchange(req: Exchange, request: Request):
    provider(request)
    challenge = digest(req.verifier)
    with db() as c:
        row = one(
            c,
            """SELECT * FROM google_handoffs WHERE challenge=%s
                    AND expires_at>NOW(3) FOR UPDATE""",
            (challenge,),
        )
        if not row or not hmac.compare_digest(digest(req.proof), row["proof_hash"]):
            raise HTTPException(400, "Invalid or expired sign-in code.")
        subject, email = row["google_subject"], row["email"]
        user = one(
            c,
            "SELECT user_id,verified_at,email FROM users WHERE google_subject=%s FOR UPDATE",
            (subject,),
        )
        if user:
            if not user["verified_at"]:
                return {"verificationRequired": True, "email": user["email"]}
            result = new_session(c, user["user_id"])
        else:
            existing = one(
                c, "SELECT user_id,google_subject FROM users WHERE email=%s", (email,)
            )
            if existing:
                if existing["google_subject"] is not None:
                    raise HTTPException(
                        409, "Account is linked to a different identity."
                    )
                if not req.password:
                    return {"passwordRequired": True, "email": email}
                # Require proof of the existing Sigma account before first link.
                uid = check_credentials(
                    c, Credentials(login=email, password=req.password)
                )
                if uid is None:
                    # Keep the failed-attempt counter and leave the proof unconsumed.
                    return JSONResponse(
                        {"detail": "Invalid credentials or unverified account."},
                        status_code=401,
                    )
                if uid != existing["user_id"]:
                    raise HTTPException(409, "Account changed.")
                c.execute(
                    "UPDATE users SET google_subject=%s WHERE user_id=%s AND google_subject IS NULL",
                    (subject, uid),
                )
                if c.rowcount != 1:
                    raise HTTPException(409, "Account already linked.")
                result = new_session(c, uid)
            else:
                if not req.profile:
                    return {"profileRequired": True, "email": email}
                if str(req.profile.email).casefold() != email.casefold():
                    raise HTTPException(400, "Use the verified address.")
                result = register(req.profile, google_subject=subject)
        c.execute("DELETE FROM google_handoffs WHERE challenge=%s", (challenge,))
        return result


@router.get("/available")
def available(request: Request):
    return {"enabled": request.app.state.google is not None}
