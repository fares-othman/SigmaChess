"""Private messages between current friends, backed by the existing MySQL table."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .auth import viewer
from .database import db, one
from .social import blocked, player

router = APIRouter(prefix="/v1/messages")


class Message(BaseModel):
    body: str = Field(min_length=1, max_length=1000)

    def content(self):
        value = self.body.strip()
        if not value:
            raise HTTPException(422, "Enter a message.")
        return value


class Receipt(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=40)


def friend(c, uid, username):
    other = player(c, uid, username)
    # Removing or blocking a friend deletes this row in the same transaction.
    relation = one(
        c,
        """SELECT status FROM friendships WHERE
        (requester_id=%s AND addressee_id=%s) OR
        (requester_id=%s AND addressee_id=%s) FOR UPDATE""",
        (uid, other, other, uid),
    )
    if not relation or relation["status"] != "accepted" or blocked(c, uid, other):
        raise HTTPException(403, "Chat unavailable.")
    return other


@router.get("/{username}")
def thread(
    username: str,
    before: int | None = Query(None, gt=0),
    after: int | None = Query(None, gt=0),
    uid=Depends(viewer),
):
    if before and after:
        raise HTTPException(422, "Use one cursor.")
    with db() as c:
        other = friend(c, uid, username)
        order = "ASC" if after else "DESC"
        c.execute(
            """SELECT message_id AS id,sender_id,body,sent_at,read_at
            FROM messages WHERE ((sender_id=%s AND recipient_id=%s)
              OR (sender_id=%s AND recipient_id=%s))
              AND (%s IS NULL OR message_id<%s) AND message_id>%s
            ORDER BY message_id """
            + order
            + " LIMIT 41",
            (uid, other, other, uid, before, before, after or 0),
        )
        rows = c.fetchall()
        items = list(rows[:40])
        if not after:
            items.reverse()
        for item in items:
            item["mine"] = item.pop("sender_id") == uid
        c.execute(
            """SELECT message_id FROM messages WHERE sender_id=%s
            AND recipient_id=%s AND read_at IS NOT NULL
            ORDER BY message_id DESC LIMIT 40""",
            (uid, other),
        )
        return {
            "items": items,
            "more": len(rows) > 40,
            "seen": [r["message_id"] for r in c.fetchall()],
        }


@router.post("/{username}")
def send(username: str, req: Message, uid=Depends(viewer)):
    body = req.content()
    with db() as c:
        other = friend(c, uid, username)
        c.execute(
            """INSERT INTO messages(sender_id,recipient_id,body,sent_at)
                     VALUES(%s,%s,%s,NOW(3))""",
            (uid, other, body),
        )
        return {"id": c.lastrowid}


@router.post("/{username}/read")
def acknowledge(username: str, req: Receipt, uid=Depends(viewer)):
    with db() as c:
        other = friend(c, uid, username)
        c.execute(
            """UPDATE messages SET read_at=NOW(3) WHERE sender_id=%s
            AND recipient_id=%s AND read_at IS NULL AND message_id IN %s""",
            (other, uid, tuple(req.ids)),
        )
        return {"updated": c.rowcount}
