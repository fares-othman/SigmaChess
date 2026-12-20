"""Email accounts, proof codes and opaque, revocable MySQL sessions."""

from datetime import date
from email.message import EmailMessage
import hashlib
import hmac
import os
import secrets
import smtplib
import ssl
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, EmailStr, Field, SecretStr
from pymysql.err import IntegrityError

from .database import db, one
from .photos import avatar

router = APIRouter(prefix="/v1/auth")
hasher = PasswordHasher()
DUMMY = hasher.hash(secrets.token_hex(24))
CATEGORIES = ("Rapid", "Blitz", "Bullet", "Rapid_AI", "Blitz_AI", "Bullet_AI")


class Registration(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,32}$")
    email: EmailStr
    password: SecretStr = Field(min_length=10, max_length=128)
    firstName: str = Field(min_length=1, max_length=60)
    lastName: str = Field(min_length=1, max_length=60)
    birthDate: date
    country: str = Field(min_length=2, max_length=80)
    photo: str | None = Field(None, max_length=2796204)


class Credentials(BaseModel):
    login: str = Field(min_length=1, max_length=254)
    password: SecretStr = Field(max_length=128)


class Resend(BaseModel):
    email: EmailStr
    purpose: Literal["verify", "reset"] = "verify"


class Proof(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^[0-9]{6}$")


class Reset(Proof):
    password: SecretStr = Field(min_length=10, max_length=128)


def digest(text):
    return hashlib.sha256(text.encode()).digest()


def code_hash(uid, purpose, code):
    key = os.getenv("CODE_SECRET", "")
    if len(key) < 32:
        raise HTTPException(503, "Email verification not configured.")
    return hmac.new(
        key.encode(), f"{uid}:{purpose}:{code}".encode(), "sha256"
    ).hexdigest()


def deliver(email, code, purpose):
    msg = EmailMessage()
    msg["Subject"] = (
        "Sigma Chess password reset"
        if purpose in ("reset", "password_change")
        else "Verify Sigma Chess"
    )
    msg["To"] = email
    msg.set_content(f"Your single-use code is {code}. It expires in 10 minutes.")
    try:
        msg["From"] = os.environ["SMTP_FROM"]
        with smtplib.SMTP(
            os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=10
        ) as mail:
            mail.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                mail.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            mail.send_message(msg)
    except (KeyError, OSError, smtplib.SMTPException) as exc:
        raise HTTPException(503, "Email service unavailable.") from exc


def issue(c, uid, purpose):
    # Caller owns the account row lock, including for concurrent resends.
    if one(
        c,
        """SELECT code_id FROM email_codes WHERE user_id=%s AND purpose=%s
            AND created_at > NOW(3)-INTERVAL 60 SECOND LIMIT 1""",
        (uid, purpose),
    ):
        return None
    c.execute(
        """UPDATE email_codes SET used_at=NOW(3) WHERE user_id=%s
                 AND purpose=%s AND used_at IS NULL""",
        (uid, purpose),
    )
    code = f"{secrets.randbelow(1000000):06d}"
    c.execute(
        """INSERT INTO email_codes(user_id,code_hash,purpose,expires_at)
                 VALUES(%s,%s,%s,NOW(3)+INTERVAL 10 MINUTE)""",
        (uid, code_hash(uid, purpose, code), purpose),
    )
    return code


def new_session(c, uid):
    token = secrets.token_urlsafe(32)
    c.execute(
        """INSERT INTO sessions(user_id,token_hash,expires_at)
                 VALUES(%s,%s,NOW(3)+INTERVAL 7 DAY)""",
        (uid, digest(token)),
    )
    return {"token": token, "userId": uid}


def viewer(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please sign in.")
    with db() as c:
        row = one(
            c,
            """SELECT user_id FROM sessions WHERE token_hash=%s
                  AND revoked_at IS NULL AND expires_at>NOW(3)""",
            (digest(authorization[7:]),),
        )
    if not row:
        raise HTTPException(401, "Please sign in.")
    return row["user_id"]


@router.post("/register", status_code=201)
def register_email(req: Registration):
    return register(req)


def register(req: Registration, *, google_subject=None):
    names = [s.strip() for s in (req.firstName, req.lastName, req.country)]
    if not all(names) or req.birthDate >= date.today() or req.birthDate.year < 1000:
        raise HTTPException(422, "Check profile fields.")
    photo = avatar(req.photo)
    password = hasher.hash(req.password.get_secret_value())
    try:
        with db() as c:
            c.execute(
                """INSERT INTO users(username,email,password_hash,first_name,last_name,birth_date,country,google_subject,avatar)
                         VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    req.username,
                    req.email,
                    password,
                    *names[:2],
                    req.birthDate,
                    names[2],
                    google_subject,
                    photo,
                ),
            )
            uid = c.lastrowid
            c.executemany(
                "INSERT INTO ratings(user_id,category) VALUES(%s,%s)",
                [(uid, k) for k in CATEGORIES],
            )
            code = issue(c, uid, "verify")
            deliver(req.email, code, "verify")
    except IntegrityError as exc:
        if exc.args[0] != 1062:
            raise
        raise HTTPException(409, "Username or email already registered.") from exc
    return {"verificationRequired": True}


@router.post("/resend")
def resend(req: Resend):
    with db() as c:
        u = one(
            c,
            "SELECT user_id,verified_at FROM users WHERE email=%s FOR UPDATE",
            (req.email,),
        )
        if u and bool(u["verified_at"]) == (req.purpose == "reset"):
            code = issue(c, u["user_id"], req.purpose)
            if code:
                deliver(req.email, code, req.purpose)
    return {"accepted": True}


def account_notice(c, uid, title, body):
    c.execute(
        """INSERT INTO notifications(user_id,title,body,created_at)
                 VALUES(%s,%s,%s,NOW(3))""",
        (uid, title, body),
    )


def replace_password(c, uid, password):
    c.execute(
        """UPDATE email_codes SET used_at=NOW(3) WHERE user_id=%s
               AND purpose IN ('reset','password_change','password_grant') AND used_at IS NULL""",
        (uid,),
    )
    c.execute(
        """UPDATE users SET password_hash=%s,login_failures=0,locked_until=NULL
                 WHERE user_id=%s""",
        (hasher.hash(password.get_secret_value()), uid),
    )
    c.execute(
        "UPDATE sessions SET revoked_at=NOW(3) WHERE user_id=%s AND revoked_at IS NULL",
        (uid,),
    )
    account_notice(c, uid, "Account update", "Your password was changed.")
    return {"changed": True}


def redeem(req, purpose):
    with db() as c:
        u = one(
            c,
            "SELECT user_id,verified_at FROM users WHERE email=%s FOR UPDATE",
            (req.email,),
        )
        if u and bool(u["verified_at"]) == (purpose == "reset"):
            uid = u["user_id"]
            row = one(
                c,
                """SELECT * FROM email_codes WHERE user_id=%s AND purpose=%s
                     AND used_at IS NULL AND expires_at>NOW(3) AND attempts<5
                     ORDER BY code_id DESC LIMIT 1 FOR UPDATE""",
                (uid, purpose),
            )
            if row and hmac.compare_digest(
                row["code_hash"], code_hash(uid, purpose, req.code)
            ):
                c.execute(
                    "UPDATE email_codes SET used_at=NOW(3) WHERE code_id=%s",
                    (row["code_id"],),
                )
                if purpose == "verify":
                    c.execute(
                        "UPDATE users SET verified_at=NOW(3) WHERE user_id=%s", (uid,)
                    )
                    account_notice(
                        c,
                        uid,
                        "Welcome to Sigma Chess",
                        "Your account is ready. Play your first game or find a friend.",
                    )
                    return new_session(c, uid)
                return replace_password(c, uid, req.password)
            if row:
                c.execute(
                    "UPDATE email_codes SET attempts=attempts+1 WHERE code_id=%s",
                    (row["code_id"],),
                )
    # Commit failed attempts before rejecting the request.
    raise HTTPException(400, "Invalid or expired code.")


@router.post("/verify")
def verify(req: Proof):
    return redeem(req, "verify")


@router.post("/reset")
def reset(req: Reset):
    return redeem(req, "reset")


@router.post("/login")
def login(req: Credentials):
    with db() as c:
        uid = check_credentials(c, req)
        if uid is not None:
            return new_session(c, uid)
    raise HTTPException(401, "Invalid credentials or unverified account.")


def check_credentials(c, req: Credentials):
    u = one(
        c,
        """SELECT *,locked_until>NOW(3) AS blocked FROM users
               WHERE username=%s OR email=%s FOR UPDATE""",
        (req.login, req.login),
    )
    if u and u["blocked"]:
        raise HTTPException(429, "Try again later.")
    try:
        hasher.verify(
            u["password_hash"] if u else DUMMY, req.password.get_secret_value()
        )
    except VerifyMismatchError:
        if u:
            c.execute(
                """UPDATE users SET login_failures=login_failures+1,
                      locked_until=IF(login_failures>=5,NOW(3)+INTERVAL 5 MINUTE,NULL)
                      WHERE user_id=%s""",
                (u["user_id"],),
            )
    else:
        if u and u["verified_at"]:
            c.execute(
                "UPDATE users SET login_failures=0,locked_until=NULL WHERE user_id=%s",
                (u["user_id"],),
            )
            return u["user_id"]
    return None


@router.post("/logout")
def logout(authorization: str = Header(default="")):
    if authorization.startswith("Bearer "):
        with db() as c:
            c.execute(
                "UPDATE sessions SET revoked_at=NOW(3) WHERE token_hash=%s",
                (digest(authorization[7:]),),
            )
    return {"signedOut": True}
