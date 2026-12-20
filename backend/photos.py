"""Normalize account uploads before storing them in MySQL."""

import base64
import binascii
from io import BytesIO
from fastapi import HTTPException
from PIL import Image, ImageOps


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
