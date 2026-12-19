"""Private system notices, separate from player conversations."""

from fastapi import APIRouter, Depends, HTTPException, Query

from .auth import viewer
from .database import db, one

router = APIRouter(prefix="/v1/notifications")


def unread_count(c, uid):
    return one(
        c,
        "SELECT COUNT(*) AS n FROM notifications WHERE user_id=%s AND read_at IS NULL",
        (uid,),
    )["n"]


@router.get("")
def inbox(before: int | None = Query(None, gt=0), uid=Depends(viewer)):
    with db() as c:
        c.execute(
            """SELECT notification_id AS id, title, body, created_at, read_at
               FROM notifications WHERE user_id=%s
               AND (%s IS NULL OR notification_id<%s)
               ORDER BY notification_id DESC LIMIT 21""",
            (uid, before, before),
        )
        rows = c.fetchall()
        return {
            "items": rows[:20],
            "more": len(rows) > 20,
            "unread": unread_count(c, uid),
        }


@router.post("/{notice_id}/read")
def acknowledge(notice_id: int, uid=Depends(viewer)):
    with db() as c:
        row = one(
            c,
            """SELECT read_at FROM notifications WHERE notification_id=%s
                        AND user_id=%s FOR UPDATE""",
            (notice_id, uid),
        )
        if not row:
            raise HTTPException(404, "Message unavailable.")
        if row["read_at"] is None:
            c.execute(
                """UPDATE notifications SET read_at=NOW(3)
                         WHERE notification_id=%s AND user_id=%s""",
                (notice_id, uid),
            )
        return {"unread": unread_count(c, uid)}
