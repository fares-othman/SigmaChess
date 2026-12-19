"""Self-service details. Immutable identifiers are output-only."""

import base64
import binascii
from datetime import date
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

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


def avatar(data):
    if not data:
        return None
    try:
        raw = base64.b64decode(data, validate=True)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError()
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG"]) as image:
            if image.width * image.height > 16000000 or getattr(
                image, "is_animated", False
            ):
                raise ValueError()
            image.thumbnail((512, 512))
            clean = ImageOps.fit(
                ImageOps.exif_transpose(image).convert("RGB"), (256, 256)
            )
            clean.info.clear()
            buffer = BytesIO()
            clean.save(buffer, "JPEG", quality=85)
            return buffer.getvalue()
    except (
        ValueError,
        OSError,
        SyntaxError,
        binascii.Error,
        Image.DecompressionBombError,
    ):
        raise HTTPException(422, "Invalid profile photo.") from None


def encoded(photo):
    return base64.b64encode(photo).decode("ascii") if photo else None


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
