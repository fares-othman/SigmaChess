"""Account relationships. Serialize changes with matchmaking in MySQL."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .auth import viewer
from .database import db, one
from .rules import CONTROLS

router = APIRouter(prefix="/v1/social")


def lock_lobby(c):
    # Shared with pairing so an invitation cannot race a block.
    one(
        c,
        "SELECT time_control_id FROM time_controls WHERE time_control_id=1 FOR UPDATE",
    )


def blocked(c, uid, other):
    return one(
        c,
        """SELECT 1 FROM blocks WHERE
        (blocker_id=%s AND blocked_id=%s) OR (blocker_id=%s AND blocked_id=%s)""",
        (uid, other, other, uid),
    )


def relationship(c, uid, other):
    return one(
        c,
        """SELECT friendship_id,requester_id,status FROM friendships
       WHERE (requester_id=%s AND addressee_id=%s)
          OR (requester_id=%s AND addressee_id=%s)""",
        (uid, other, other, uid),
    )


def player(c, uid, username):
    row = one(
        c,
        "SELECT user_id FROM users WHERE username=%s AND verified_at IS NOT NULL",
        (username,),
    )
    if not row or row["user_id"] == uid:
        raise HTTPException(404, "Player unavailable.")
    return row["user_id"]


@router.get("")
def directory(q: str = Query("", max_length=32), uid=Depends(viewer)):
    with db() as c:
        c.execute(
            """SELECT u.username, u.country, f.status, f.requester_id
        FROM friendships f JOIN users u ON u.user_id=IF(f.requester_id=%s,f.addressee_id,f.requester_id)
        WHERE (f.requester_id=%s OR f.addressee_id=%s) AND u.verified_at IS NOT NULL
        AND NOT EXISTS(SELECT 1 FROM blocks WHERE
          (blocker_id=%s AND blocked_id=u.user_id) OR (blocker_id=u.user_id AND blocked_id=%s))
        ORDER BY u.username""",
            (uid, uid, uid, uid, uid),
        )
        result = {"friends": [], "incoming": [], "outgoing": [], "matches": []}
        for row in c.fetchall():
            sender = row.pop("requester_id")
            status = row.pop("status")
            if status == "accepted":
                result["friends"].append(row)
            elif status == "pending":
                result["outgoing" if sender == uid else "incoming"].append(row)
        c.execute(
            """SELECT u.username FROM blocks b JOIN users u ON u.user_id=b.blocked_id
                     WHERE blocker_id=%s ORDER BY u.username""",
            (uid,),
        )
        result["blocked"] = c.fetchall()
        c.execute(
            """SELECT u.username,COUNT(*) AS n FROM messages m
                     JOIN users u ON u.user_id=m.sender_id
                     WHERE m.recipient_id=%s AND m.read_at IS NULL
                     GROUP BY u.username""",
            (uid,),
        )
        counts = {row["username"]: row["n"] for row in c.fetchall()}
        for row in result["friends"]:
            row["unread"] = counts.get(row["username"], 0)
        if q.strip():
            c.execute(
                """SELECT u.username,u.country FROM users u
              WHERE u.verified_at IS NOT NULL AND u.user_id<>%s AND LOCATE(%s,u.username)>0
              AND NOT EXISTS(SELECT 1 FROM blocks WHERE (blocker_id=%s AND blocked_id=u.user_id)
                 OR (blocked_id=%s AND blocker_id=u.user_id))
              AND NOT EXISTS(SELECT 1 FROM friendships WHERE
                 (requester_id=%s AND addressee_id=u.user_id) OR (addressee_id=%s AND requester_id=u.user_id))
              ORDER BY (u.username=%s) DESC,u.username LIMIT 20""",
                (uid, q.strip(), uid, uid, uid, uid, q.strip()),
            )
            result["matches"] = c.fetchall()
        c.execute(
            """SELECT ch.challenge_id AS id,u.username,ch.sender_id,ch.time_control_id,ch.rated,
                   CEIL(TIMESTAMPDIFF(MICROSECOND,NOW(3),ch.expires_at)/1000000) AS remaining
                   FROM challenges ch JOIN users u
                     ON u.user_id=IF(ch.sender_id=%s,ch.recipient_id,ch.sender_id)
                   WHERE (ch.sender_id=%s OR ch.recipient_id=%s)
                   AND ch.status='pending' AND ch.expires_at>NOW(3)
                   ORDER BY ch.challenge_id DESC""",
            (uid, uid, uid),
        )
        result["challenges"] = []
        for row in c.fetchall():
            row["sent"] = row.pop("sender_id") == uid
            row["rated"] = bool(row["rated"])
            row["timeControl"] = CONTROLS[row.pop("time_control_id") - 1]["id"]
            result["challenges"].append(row)
        result["playing"] = bool(
            one(
                c,
                """SELECT 1 FROM game_seats s JOIN games g USING(game_id)
                            WHERE s.user_id=%s AND g.state='playing' LIMIT 1""",
                (uid,),
            )
        )
        return result


class Action(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,32}$")
    action: Literal[
        "request", "accept", "decline", "cancel", "remove", "block", "unblock", "report"
    ]
    reason: str = Field(default="", max_length=500)


@router.post("")
def change(req: Action, uid=Depends(viewer)):
    action = req.action
    with db() as c:
        lock_lobby(c)
        other = player(c, uid, req.username)
        rel = relationship(c, uid, other)
        if action == "report":
            if not req.reason.strip():
                raise HTTPException(422, "Enter a reason.")
            c.execute(
                """INSERT INTO reports(reporter_id,target_id,reason,status)
                VALUES(%s,%s,%s,'pending')""",
                (uid, other, req.reason.strip()),
            )
        elif action == "unblock":
            c.execute(
                "DELETE FROM blocks WHERE blocker_id=%s AND blocked_id=%s", (uid, other)
            )
        elif action == "block":
            c.execute(
                """INSERT INTO blocks(blocker_id,blocked_id) VALUES(%s,%s)
                       ON DUPLICATE KEY UPDATE blocker_id=blocker_id""",
                (uid, other),
            )
            if rel:
                c.execute(
                    "DELETE FROM friendships WHERE friendship_id=%s",
                    (rel["friendship_id"],),
                )
            cancel_pair(c, uid, other)
        elif blocked(c, uid, other):
            raise HTTPException(404, "Player unavailable.")
        elif action == "request" and not rel:
            c.execute(
                """INSERT INTO friendships(requester_id,addressee_id,status,updated_at)
                VALUES(%s,%s,'pending',NOW(3))""",
                (uid, other),
            )
        elif (
            rel
            and rel["status"] == "pending"
            and action == "accept"
            and rel["requester_id"] == other
        ):
            c.execute(
                "UPDATE friendships SET status='accepted',updated_at=NOW(3) WHERE friendship_id=%s",
                (rel["friendship_id"],),
            )
        elif rel and (
            (rel["status"] == "accepted" and action == "remove")
            or (
                rel["status"] == "pending"
                and action == ("cancel" if rel["requester_id"] == uid else "decline")
            )
        ):
            c.execute(
                "DELETE FROM friendships WHERE friendship_id=%s",
                (rel["friendship_id"],),
            )
            cancel_pair(c, uid, other)
        else:
            raise HTTPException(409, "Relationship changed. Refresh and retry.")
    return {"ok": True}


def cancel_pair(c, uid, other):
    c.execute(
        """UPDATE challenges SET status='cancelled' WHERE status='pending' AND
              ((sender_id=%s AND recipient_id=%s) OR (sender_id=%s AND recipient_id=%s))""",
        (uid, other, other, uid),
    )
