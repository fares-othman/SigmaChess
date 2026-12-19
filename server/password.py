"""Signed-in email confirmation followed by one password change."""

import hmac
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from . import auth
from .database import db, one

router = APIRouter(prefix="/v1/account/password")
PURPOSE = "password_change"
GRANT = "password_grant"


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^[0-9]{6}$")


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grant: SecretStr = Field(min_length=40, max_length=100)
    password: SecretStr = Field(min_length=10, max_length=128)


def lock(c, uid, authorization):
    user = one(
        c,
        "SELECT email FROM users WHERE user_id=%s AND verified_at IS NOT NULL FOR UPDATE",
        (uid,),
    )
    session = one(
        c,
        """SELECT session_id FROM sessions WHERE token_hash=%s AND user_id=%s
                AND revoked_at IS NULL AND expires_at>NOW(3) FOR UPDATE""",
        (auth.digest(authorization[7:]), uid),
    )
    if not user or not session:
        raise HTTPException(401, "Please sign in.")
    return user["email"], session["session_id"]


@router.post("/send")
def send(authorization: str = Header(default=""), uid=Depends(auth.viewer)):
    with db() as c:
        email, _ = lock(c, uid, authorization)
        code = auth.issue(c, uid, PURPOSE)
        if code:
            c.execute(
                "UPDATE email_codes SET used_at=NOW(3) WHERE user_id=%s AND purpose=%s AND used_at IS NULL",
                (uid, GRANT),
            )
            auth.deliver(email, code, PURPOSE)
        local, domain = email.rsplit("@", 1)
        return {"sent": bool(code), "email": local[0] + "•••@" + domain}


@router.post("/verify")
def verify(
    req: Confirm, authorization: str = Header(default=""), uid=Depends(auth.viewer)
):
    with db() as c:
        _, sid = lock(c, uid, authorization)
        row = one(
            c,
            """SELECT code_id,code_hash FROM email_codes WHERE user_id=%s AND purpose=%s
                     AND used_at IS NULL AND expires_at>NOW(3) AND attempts<5
                     ORDER BY code_id DESC LIMIT 1 FOR UPDATE""",
            (uid, PURPOSE),
        )
        if row and hmac.compare_digest(
            row["code_hash"], auth.code_hash(uid, PURPOSE, req.code)
        ):
            grant = secrets.token_urlsafe(32)
            c.execute(
                "UPDATE email_codes SET used_at=NOW(3) WHERE code_id=%s",
                (row["code_id"],),
            )
            c.execute(
                """INSERT INTO email_codes(user_id,code_hash,purpose,expires_at)
                         VALUES(%s,%s,%s,NOW(3)+INTERVAL 5 MINUTE)""",
                (uid, auth.code_hash(uid, GRANT, f"{sid}:{grant}"), GRANT),
            )
            return {"grant": grant}
        if row:
            c.execute(
                "UPDATE email_codes SET attempts=attempts+1 WHERE code_id=%s",
                (row["code_id"],),
            )
    raise HTTPException(400, "Invalid or expired code.")


@router.post("/change")
def change(
    req: Change, authorization: str = Header(default=""), uid=Depends(auth.viewer)
):
    with db() as c:
        _, sid = lock(c, uid, authorization)
        token = auth.code_hash(uid, GRANT, f"{sid}:{req.grant.get_secret_value()}")
        row = one(
            c,
            """SELECT code_hash FROM email_codes WHERE user_id=%s AND purpose=%s
                   AND used_at IS NULL AND expires_at>NOW(3)
                   ORDER BY code_id DESC LIMIT 1 FOR UPDATE""",
            (uid, GRANT),
        )
        if not row or not hmac.compare_digest(row["code_hash"], token):
            raise HTTPException(400, "Verify your email again.")
        return auth.replace_password(c, uid, req.password)
