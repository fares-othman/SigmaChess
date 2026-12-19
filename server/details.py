"""Self-service details. Immutable identifiers are output-only."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .photos import avatar, encoded
from .auth import account_notice, viewer
from .database import db, one

router = APIRouter(prefix="/v1/account")


class Details(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    firstName: str = Field(min_length=1, max_length=60)
    lastName: str = Field(min_length=1, max_length=60)
    birthDate: date
    country: str = Field(min_length=2, max_length=80)
    photo: str | None = Field(None, max_length=2796204)


@router.get("")
def details(uid=Depends(viewer)):
    with db() as c:
        row = one(
            c,
            """SELECT username,email,first_name AS firstName,last_name AS lastName,
                birth_date AS birthDate,country,avatar AS photo FROM users WHERE user_id=%s""",
            (uid,),
        )
        row["photo"] = encoded(row["photo"])
        return row


@router.post("")
def save(req: Details, uid=Depends(viewer)):
    if req.birthDate >= date.today() or req.birthDate.year < 1000:
        raise HTTPException(422, "Check profile fields.")
    changed_photo = "photo" in req.model_fields_set
    photo = avatar(req.photo) if changed_photo else None
    with db() as c:
        c.execute(
            """UPDATE users SET first_name=%s,last_name=%s,birth_date=%s,country=%s,
                  avatar=IF(%s,%s,avatar),photo_url=IF(%s,NULL,photo_url) WHERE user_id=%s""",
            (
                req.firstName,
                req.lastName,
                req.birthDate,
                req.country,
                changed_photo,
                photo,
                changed_photo,
                uid,
            ),
        )
        changed = bool(c.rowcount)
        if changed:
            account_notice(
                c,
                uid,
                "Account update",
                "Your account details were successfully updated.",
            )
        return {"changed": changed}
