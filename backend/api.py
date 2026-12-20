"""Sigma Chess REST service. MySQL owns identities, clocks and game history."""

import asyncio
import hashlib
import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid4

import chess
from fastapi import WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .auth import digest, router, viewer
from .chat import Message, router as chat_router
from .contracts import MoveCommand
from .database import db, one
from .details import router as details_router
from .photos import encoded
from ai.engine import Engine
from ai import inference
from .google_login import configure
from .social import blocked, lock_lobby, player, relationship, router as social_router
from .rules import CONTROLS, apply_move, material, claim_reason, claim_moves

from .inbox import router as inbox_router, unread_count
from .password import router as password_router
from .upgrade import upgrade


@asynccontextmanager
async def lifespan(app: FastAPI):
    await run_in_threadpool(upgrade)
    yield


app = FastAPI(title="Sigma Chess", lifespan=lifespan)
app.include_router(router)
app.include_router(social_router)
app.include_router(chat_router)
app.include_router(inbox_router)
app.include_router(details_router)
app.include_router(password_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("WEB_ORIGINS", "http://localhost:8080").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
configure(app)
engine = Engine(depth=3)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # Never echo a submitted password, code or token.
    fields = sorted({str(e["loc"][-1]) for e in exc.errors()})
    return JSONResponse(
        status_code=422, content={"detail": "Check fields: " + ", ".join(fields)}
    )


class Start(BaseModel):
    mode: Literal["random", "friend", "ai", "local"]
    code: str = Field(default="", max_length=12)
    timeControl: str = "10+5"
    rated: bool | None = None
    guest: str = Field(default="Guest", min_length=1, max_length=60)


class LeaveRequest(BaseModel):
    cancelOnly: bool = False


class LocalEnd(BaseModel):
    outcome: Literal["white-resigns", "black-resigns", "draw"]


def now(c):
    return one(c, "SELECT NOW(3) AS stamp")["stamp"]


def waiting(q):
    return dict(
        id=q["id"],
        mode=q["mode"],
        state="waiting",
        code=q["code"],
        moves=[],
        fen=chess.STARTING_FEN,
        white=q["username"],
        black="Opponent",
        legal=[],
        myWhite=True,
        version=0,
        rated=bool(q["rated"]),
        timeControl=CONTROLS[q["time_control_id"] - 1]["id"],
    )


def queued(c, uid):
    return one(
        c,
        """SELECT q.*,u.username FROM match_queue q JOIN users u USING(user_id)
                    WHERE q.user_id=%s""",
        (uid,),
    )


def record(c, g, event, actor, payload):
    c.execute(
        """INSERT INTO game_events(game_id,actor_color,event_type,created_at,version,payload)
                 VALUES(%s,%s,%s,NOW(3),%s,%s)""",
        (g["game_id"], actor, event, g["version"], json.dumps(payload)),
    )


def load(c, gid, uid):
    g = one(c, "SELECT * FROM games WHERE game_id=%s FOR UPDATE", (gid,))
    if not g:
        raise HTTPException(404, "Game unavailable.")
    c.execute(
        """SELECT s.*,COALESCE(u.username,s.local_name,'Sigma') AS name
                 FROM game_seats s LEFT JOIN users u USING(user_id) WHERE s.game_id=%s""",
        (gid,),
    )
    seats = {r["color"]: r for r in c.fetchall()}
    if not any(s["user_id"] == uid for s in seats.values()):
        raise HTTPException(404, "Game unavailable.")
    last = one(
        c,
        "SELECT actor_color,event_type FROM game_events WHERE game_id=%s ORDER BY version DESC LIMIT 1",
        (gid,),
    )
    g["drawBy"] = (
        last["actor_color"] if last and last["event_type"] == "draw.offer" else None
    )
    b = chess.Board(g["initial_fen"])
    c.execute("SELECT uci FROM moves WHERE game_id=%s ORDER BY ply", (gid,))
    for m in c.fetchall():
        b.push_uci(m["uci"])
    return g, seats, b


def color(b):
    return "white" if b.turn else "black"


def category(g):
    return CONTROLS[g["time_control_id"] - 1]["category"] + (
        "_AI" if g["mode"] == "ai" else ""
    )


def snapshot(g, seats, b, uid, stamp):
    key = g["game_id"]
    playing = g["state"] == "playing"
    clocks = {k: v["clock_ms"] for k, v in seats.items()}
    if playing:
        clocks[color(b)] = max(0, round((g["deadline"] - stamp).total_seconds() * 1000))
    can_request = playing and (
        g["mode"] == "local" or seats[color(b)]["user_id"] == uid
    )
    current_claim = can_request and claim_reason(b) is not None
    return dict(
        drawBy=g["drawBy"] if playing else None,
        canClaim=current_claim,
        claimMoves=claim_moves(b) if can_request and not current_claim else [],
        id=key,
        material=material(b),
        gameId=key,
        mode=g["mode"],
        state=g["state"],
        code=None,
        rated=bool(g["rated"]),
        timeControl=CONTROLS[g["time_control_id"] - 1]["id"],
        version=g["version"],
        ply=len(b.move_stack),
        moves=[m.uci() for m in b.move_stack],
        checkedKing=chess.square_name(b.king(b.turn)) if b.is_check() else None,
        fen=b.fen(),
        result=None if g["result"] == "*" else g["result"],
        reason=g["end_reason"],
        white=seats["white"]["name"],
        black=seats["black"]["name"],
        whiteMs=clocks["white"],
        blackMs=clocks["black"],
        myWhite=uid == seats["white"]["user_id"],
        legal=[m.uci() for m in b.legal_moves] if playing else [],
    )


def finish(c, g, seats, result, reason, stamp):
    if g["state"] != "playing":
        return
    g.update(
        state="finished", result=result, end_reason=reason, version=g["version"] + 1
    )
    c.execute(
        """UPDATE games SET state='finished',result=%s,end_reason=%s,ended_at=%s,version=%s
                 WHERE game_id=%s""",
        (result, reason, stamp, g["version"], g["game_id"]),
    )
    c.execute("DELETE FROM game_messages WHERE game_id=%s", (g["game_id"],))
    if g["rated"]:
        group = category(g)
        before = {}
        for side in sorted(seats, key=lambda s: seats[s]["user_id"] or 0):
            uid = seats[side]["user_id"]
            before[side] = (
                one(
                    c,
                    "SELECT rating FROM ratings WHERE user_id=%s AND category=%s FOR UPDATE",
                    (uid, group),
                )["rating"]
                if uid
                else 1000
            )
        score = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[result]
        delta = round(
            24 * (score - 1 / (1 + 10 ** ((before["black"] - before["white"]) / 400)))
        )
        for side, change in [("white", delta), ("black", -delta)]:
            uid = seats[side]["user_id"]
            if uid:
                c.execute(
                    "UPDATE ratings SET rating=rating+%s WHERE user_id=%s AND category=%s",
                    (change, uid, group),
                )
                c.execute(
                    """UPDATE game_seats SET rating_before=%s,rating_after=%s
                             WHERE game_id=%s AND color=%s""",
                    (before[side], before[side] + change, g["game_id"], side),
                )
    record(c, g, "game.finished", "system", {"result": result, "reason": reason})


def freeze(c, g, seats, b, stamp):
    side = color(b)
    remaining = max(0, round((g["deadline"] - stamp).total_seconds() * 1000))
    seats[side]["clock_ms"] = remaining
    c.execute(
        "UPDATE game_seats SET clock_ms=%s WHERE game_id=%s AND color=%s",
        (remaining, g["game_id"], side),
    )


def expire(c, g, seats, b, stamp):
    if g["state"] == "playing" and stamp >= g["deadline"]:
        freeze(c, g, seats, b, stamp)
        result = (
            "1/2-1/2"
            if b.has_insufficient_material(not b.turn)
            else ("0-1" if b.turn else "1-0")
        )
        finish(c, g, seats, result, "timeout", stamp)
        return True
    return False


def play(c, g, seats, b, uci, stamp, *, fallback=False):
    side = color(b)
    elapsed = round((stamp - g["turn_started_at"]).total_seconds() * 1000)
    control = CONTROLS[g["time_control_id"] - 1]
    try:
        b, row = apply_move(
            b, b.turn, uci, seats[side]["clock_ms"], elapsed, control["incrementMs"]
        )
    except ValueError as exc:
        raise HTTPException(400, "Illegal move.") from exc
    gid = g["game_id"]
    seats[side]["clock_ms"] = row["clockAfterMs"]
    c.execute(
        """INSERT INTO moves(game_id,ply,uci,san,fen_after,clock_after_ms)
                 VALUES(%s,%s,%s,%s,%s,%s)""",
        (gid, row["ply"], uci, row["san"], row["fenAfter"], row["clockAfterMs"]),
    )
    c.execute(
        "UPDATE game_seats SET clock_ms=%s WHERE game_id=%s AND color=%s",
        (row["clockAfterMs"], gid, side),
    )
    deadline = stamp + timedelta(milliseconds=seats[color(b)]["clock_ms"])
    g.update(version=g["version"] + 1, turn_started_at=stamp, deadline=deadline)
    c.execute(
        "UPDATE games SET version=%s,turn_started_at=%s,deadline=%s WHERE game_id=%s",
        (g["version"], stamp, deadline, gid),
    )
    g["drawBy"] = None
    if fallback:
        row["engineFallback"] = True
    record(c, g, "move.accepted", side, row)
    outcome = b.outcome()
    if outcome:
        finish(c, g, seats, b.result(), outcome.termination.name.lower(), stamp)
    return b


def sigma(c, g, seats, b):
    if g["state"] == "playing" and seats[color(b)]["seat_type"] == "ai":
        remaining = (g["deadline"] - now(c)).total_seconds() * 1000
        # Reserve a small margin for committing the move. expire() remains authoritative.
        budget = max(0, min(2000, remaining - 75))
        seat = seats[color(b)]
        if seat["model_id"] == 1:
            move = engine.reply(b.copy(), time_ms=budget)
            uci = move.uci() if move and move in b.legal_moves else None
        else:
            model = one(
                c,
                "SELECT version FROM ai_models WHERE model_id=%s",
                (seat["model_id"],),
            )
            models = inference.configured()
            if models is None or model["version"] != inference.HYBRID_VERSION:
                raise HTTPException(503, "Game model unavailable.")
            req = inference.play_request(g, b, budget)
            uci = inference.checked_reply(req, models, b)
        stamp = now(c)
        if not expire(c, g, seats, b, stamp):
            fallback = uci is None
            if fallback:
                # A rejected reply must not strand a live game on the AI turn.
                uci = min(m.uci() for m in b.legal_moves)
            return play(c, g, seats, b, uci, stamp, fallback=fallback)
    return b


def current(c, uid):
    q = queued(c, uid)
    if q:
        return waiting(q)
    active = one(
        c,
        """SELECT g.game_id FROM game_seats s JOIN games g USING(game_id)
                   WHERE s.user_id=%s AND g.state='playing' LIMIT 1""",
        (uid,),
    )
    if active:
        g, seats, b = load(c, active["game_id"], uid)
        stamp = now(c)
        expire(c, g, seats, b, stamp)
        if g["state"] == "playing":
            return snapshot(g, seats, b, uid, stamp)
    return None


@app.get("/v1/time-controls")
def time_controls():
    return {"items": CONTROLS}


@app.get("/me")
@app.get("/v1/me")
def me(uid=Depends(viewer)):
    with db() as c:
        p = one(
            c,
            "SELECT username AS name,first_name,last_name,country,avatar FROM users WHERE user_id=%s",
            (uid,),
        )
        p["photo"] = encoded(p.pop("avatar"))
        p["unreadNotifications"] = unread_count(c, uid)
        p["game"] = current(c, uid)
        c.execute("SELECT category,rating FROM ratings WHERE user_id=%s", (uid,))
        p["ratings"] = {r["category"]: r["rating"] for r in c.fetchall()}
        p["rating"] = p["ratings"]["Rapid"]
        return p


def activate(c, gid, idx, rated, white, black, mode, guest):
    if white or black:
        c.execute(
            """UPDATE challenges SET status='cancelled' WHERE status='pending'
                    AND (sender_id IN (%s,%s) OR recipient_id IN (%s,%s))""",
            (white, black, white, black),
        )
    stamp = now(c)
    ms = CONTROLS[idx - 1]["initialMs"]
    c.execute(
        """INSERT INTO games(game_id,time_control_id,mode,rated,initial_fen,started_at,result,
               turn_started_at,deadline) VALUES(%s,%s,%s,%s,%s,%s,'*',%s,%s)""",
        (
            gid,
            idx,
            mode,
            rated,
            chess.STARTING_FEN,
            stamp,
            stamp,
            stamp + timedelta(milliseconds=ms),
        ),
    )
    model_id = 1
    if mode == "ai" and inference.configured() is not None:
        model_id = inference.register_model(c)
    for side, player in [("white", white), ("black", black)]:
        kind = "account" if player else ("ai" if mode == "ai" else "guest")
        c.execute(
            """INSERT INTO game_seats(game_id,color,seat_type,user_id,model_id,local_name,clock_ms)
                   VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            (
                gid,
                side,
                kind,
                player,
                model_id if kind == "ai" else None,
                guest.strip() if kind == "guest" else None,
                ms,
            ),
        )
    c.execute("UPDATE games SET state='playing' WHERE game_id=%s", (gid,))
    g, seats, b = load(c, gid, white or black)
    record(c, g, "game.started", "system", {"mode": mode})


class DirectChallenge(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,32}$")
    timeControl: str
    rated: bool = False


def require_friend(c, uid, other):
    rel = relationship(c, uid, other)
    if not rel or rel["status"] != "accepted" or blocked(c, uid, other):
        raise HTTPException(403, "Friend required.")


@app.post("/v1/challenges")
def challenge(req: DirectChallenge, uid=Depends(viewer)):
    idx = next(
        (i for i, t in enumerate(CONTROLS, 1) if t["id"] == req.timeControl), None
    )
    if not idx:
        raise HTTPException(422, "Check time or guest name.")
    with db() as c:
        lock_lobby(c)
        other = player(c, uid, req.username)
        require_friend(c, uid, other)
        if current(c, uid) or current(c, other):
            raise HTTPException(409, "Player busy.")
        if one(
            c,
            """SELECT challenge_id FROM challenges WHERE status='pending'
                   AND expires_at>NOW(3) AND ((sender_id=%s AND recipient_id=%s)
                   OR (sender_id=%s AND recipient_id=%s))""",
            (uid, other, other, uid),
        ):
            raise HTTPException(409, "Challenge already pending.")
        c.execute(
            """INSERT INTO challenges(sender_id,recipient_id,time_control_id,rated,status,expires_at)
                    VALUES(%s,%s,%s,%s,'pending',NOW(3)+INTERVAL 5 MINUTE)""",
            (uid, other, idx, req.rated),
        )
        return {"id": c.lastrowid, "expiresIn": 300}


@app.post("/v1/challenges/{cid}/{action}")
def answer_challenge(
    cid: int, action: Literal["accept", "decline", "cancel"], uid=Depends(viewer)
):
    with db() as c:
        lock_lobby(c)
        row = one(
            c,
            """SELECT * FROM challenges WHERE challenge_id=%s AND status='pending'
                    AND expires_at>NOW(3) FOR UPDATE""",
            (cid,),
        )
        if not row or row["sender_id" if action == "cancel" else "recipient_id"] != uid:
            raise HTTPException(404, "Invitation unavailable.")
        if action != "accept":
            c.execute(
                "UPDATE challenges SET status=%s WHERE challenge_id=%s",
                ("declined" if action == "decline" else "cancelled", cid),
            )
            return {"ok": True}
        sender = row["sender_id"]
        require_friend(c, uid, sender)
        if current(c, uid) or current(c, sender):
            raise HTTPException(409, "Player busy.")
        gid = str(uuid4())
        activate(
            c, gid, row["time_control_id"], row["rated"], sender, uid, "friend", ""
        )
        c.execute(
            "UPDATE challenges SET status='accepted',game_id=%s WHERE challenge_id=%s",
            (gid, cid),
        )
    return read_game(UUID(gid), uid)


@app.post("/games")
@app.post("/v1/games")
def start(req: Start, uid=Depends(viewer)):
    idx = next(
        (i for i, t in enumerate(CONTROLS, 1) if t["id"] == req.timeControl), None
    )
    if not idx or not req.guest.strip():
        raise HTTPException(422, "Check time or guest name.")
    rated = (
        req.mode == "random" if req.rated is None else req.rated and req.mode != "local"
    )
    gid = str(uuid4())
    with db() as c:
        lock_lobby(c)
        active = current(c, uid)
        if active:
            return active
        white, black = uid, None
        if req.mode in ("random", "friend"):
            pending = None
            if req.mode == "random":
                pending = one(
                    c,
                    """SELECT * FROM match_queue WHERE mode='random' AND time_control_id=%s
                             AND rated=%s AND NOT EXISTS(
                                SELECT 1 FROM blocks b WHERE
                                (b.blocker_id=%s AND b.blocked_id=match_queue.user_id)
                                OR (b.blocked_id=%s AND b.blocker_id=match_queue.user_id))
                             ORDER BY queued_at LIMIT 1 FOR UPDATE""",
                    (idx, rated, uid, uid),
                )
            elif req.code:
                pending = one(
                    c,
                    "SELECT * FROM match_queue WHERE code=%s FOR UPDATE",
                    (req.code.strip().upper(),),
                )
                if not pending or blocked(c, uid, pending["user_id"]):
                    raise HTTPException(404, "Invitation unavailable.")
                if (idx, rated) != (pending["time_control_id"], bool(pending["rated"])):
                    raise HTTPException(
                        409, "Match the invitation time and rating settings."
                    )
            if not pending:
                code = secrets.token_hex(6).upper() if req.mode == "friend" else None
                c.execute(
                    """INSERT INTO match_queue(id,user_id,mode,code,time_control_id,rated)
                             VALUES(%s,%s,%s,%s,%s,%s)""",
                    (gid, uid, req.mode, code, idx, rated),
                )
                return waiting(queued(c, uid))
            gid, white, black = pending["id"], pending["user_id"], uid
            c.execute("DELETE FROM match_queue WHERE id=%s", (gid,))
        elif req.mode == "ai" and secrets.randbelow(2):
            white, black = None, uid
        activate(c, gid, idx, rated, white, black, req.mode, req.guest)
    # Release the lobby lock before the engine thinks.
    return read_game(UUID(gid), uid)


def game_thread(gid, uid, before=None, after=None, body=None):
    if before and after:
        raise HTTPException(422, "Use one cursor.")
    with db() as c:
        # Serialize sends with finish() so they cannot recreate an ended thread.
        g, seats, board = load(c, str(gid), uid)
        if g["mode"] not in ("friend", "random"):
            raise HTTPException(403, "Chat unavailable.")
        if expire(c, g, seats, board, now(c)) or g["state"] != "playing":
            # Return normally to commit the timeout, rating and message deletion.
            return JSONResponse({"detail": "Game chat ended."}, status_code=410)
        if blocked(c, seats["white"]["user_id"], seats["black"]["user_id"]):
            raise HTTPException(403, "Chat unavailable.")
        if body is not None:
            c.execute(
                """INSERT INTO game_messages(game_id,sender_id,body,sent_at)
                         VALUES(%s,%s,%s,NOW(3))""",
                (str(gid), uid, body),
            )
            return {"id": c.lastrowid}
        order = "ASC" if after else "DESC"
        c.execute(
            """SELECT message_id AS id,body,sender_id,sent_at FROM game_messages
            WHERE game_id=%s AND (%s IS NULL OR message_id<%s) AND message_id>%s
            ORDER BY message_id """
            + order
            + " LIMIT 41",
            (str(gid), before, before, after or 0),
        )
        rows = c.fetchall()
        items = list(rows[:40])
        if not after:
            items.reverse()
        for item in items:
            item["mine"] = item.pop("sender_id") == uid
        return {"items": items, "more": len(rows) > 40}


@app.get("/v1/games/{gid}/chat")
def read_game_chat(
    gid: UUID,
    before: int | None = Query(None, gt=0),
    after: int | None = Query(None, gt=0),
    uid=Depends(viewer),
):
    return game_thread(gid, uid, before, after)


@app.post("/v1/games/{gid}/chat")
def write_game_chat(gid: UUID, req: Message, uid=Depends(viewer)):
    return game_thread(gid, uid, body=req.content())


@app.get("/games/{gid}")
@app.get("/v1/games/{gid}")
def read_game(gid: UUID, uid=Depends(viewer)):
    with db() as c:
        q = queued(c, uid)
        if q and q["id"] == str(gid):
            return waiting(q)
        g, seats, b = load(c, str(gid), uid)
        expire(c, g, seats, b, now(c))
        b = sigma(c, g, seats, b)
        return snapshot(g, seats, b, uid, now(c))


@app.post("/v1/games/{gid}/moves")
def move(gid: UUID, req: MoveCommand, uid=Depends(viewer)):
    gid = str(gid)
    fingerprint = hashlib.sha256(req.model_dump_json().encode()).digest()
    with db() as c:
        g, seats, b = load(c, gid, uid)
        old = one(
            c,
            """SELECT request_hash,response FROM command_receipts
                 WHERE game_id=%s AND user_id=%s AND command_id=%s""",
            (gid, uid, req.commandId),
        )
        if old and old["request_hash"] == fingerprint:
            return json.loads(old["response"])
        if expire(c, g, seats, b, now(c)):
            return snapshot(g, seats, b, uid, now(c))
        code = None
        if old:
            code = "COMMAND_REUSED"
        elif g["version"] != req.expectedVersion or g["state"] != "playing":
            code = "STALE_VERSION"
        elif req.expectedPly != len(b.move_stack):
            code = "STALE_PLY"
        if code:
            return JSONResponse(
                status_code=409,
                content={
                    "code": code,
                    "currentVersion": g["version"],
                    "requestId": req.commandId,
                },
            )
        if g["mode"] != "local" and seats[color(b)]["user_id"] != uid:
            raise HTTPException(409, "Wrong turn.")
        stamp = now(c)
        if not expire(c, g, seats, b, stamp):
            b = play(c, g, seats, b, req.uci, stamp)
            b = sigma(c, g, seats, b)
        result = snapshot(g, seats, b, uid, now(c))
        c.execute(
            """INSERT INTO command_receipts(game_id,user_id,command_id,request_hash,response)
                     VALUES(%s,%s,%s,%s,%s)""",
            (gid, uid, req.commandId, fingerprint, json.dumps(result)),
        )
        return result


@app.post("/games/{gid}/leave")
@app.post("/v1/games/{gid}/leave")
def leave(gid: UUID, req: LeaveRequest | None = None, uid=Depends(viewer)):
    with db() as c:
        lock_lobby(c)
        q = queued(c, uid)
        if q and q["id"] == str(gid):
            c.execute("DELETE FROM match_queue WHERE id=%s", (str(gid),))
            return waiting(q) | {"state": "cancelled", "code": None}
        g, seats, b = load(c, str(gid), uid)
        if req and req.cancelOnly:
            raise HTTPException(409, "A player joined. Refresh before resigning.")
        stamp = now(c)
        if g["state"] == "playing" and not expire(c, g, seats, b, stamp):
            if g["mode"] == "local":
                raise HTTPException(409, "Choose which local seat resigns.")
            freeze(c, g, seats, b, stamp)
            finish(
                c,
                g,
                seats,
                "0-1" if seats["white"]["user_id"] == uid else "1-0",
                "resign",
                stamp,
            )
        return snapshot(g, seats, b, uid, stamp)


@app.post("/v1/games/{gid}/local-finish")
def local_end(gid: UUID, req: LocalEnd, uid=Depends(viewer)):
    with db() as c:
        g, seats, b = load(c, str(gid), uid)
        if g["mode"] != "local":
            raise HTTPException(403, "Shared board required.")
        stamp = now(c)
        if g["state"] == "playing" and not expire(c, g, seats, b, stamp):
            freeze(c, g, seats, b, stamp)
            result = {
                "draw": "1/2-1/2",
                "white-resigns": "0-1",
                "black-resigns": "1-0",
            }[req.outcome]
            finish(
                c,
                g,
                seats,
                result,
                "agreement" if req.outcome == "draw" else "resign",
                stamp,
            )
        return snapshot(g, seats, b, uid, stamp)


class DrawRequest(BaseModel):
    intendedMove: str | None = Field(default=None, max_length=5)
    expectedVersion: int = Field(ge=0)
    action: Literal["offer", "accept", "decline", "claim"]


@app.post("/v1/games/{gid}/draw")
def draw(gid: UUID, req: DrawRequest, uid=Depends(viewer)):
    with db() as c:
        g, seats, b = load(c, str(gid), uid)
        stamp = now(c)
        if expire(c, g, seats, b, stamp):
            return snapshot(g, seats, b, uid, stamp)
        if g["state"] != "playing" or req.expectedVersion != g["version"]:
            raise HTTPException(409, "Position changed.")
        actor = "white" if uid == seats["white"]["user_id"] else "black"
        if req.intendedMove is not None and req.action != "claim":
            raise HTTPException(422, "Use an intended move only for a claim.")
        if req.action == "claim":
            if g["mode"] != "local" and actor != color(b):
                raise HTTPException(409, "Claim on your turn.")
            reason = claim_reason(b, req.intendedMove)
            if not reason:
                raise HTTPException(409, "This position does not support a draw claim.")
            freeze(c, g, seats, b, stamp)
            finish(c, g, seats, "1/2-1/2", reason, stamp)
        else:
            if g["mode"] not in ("random", "friend"):
                raise HTTPException(409, "Requires an online human opponent.")
            if req.action == "offer":
                if g["drawBy"]:
                    raise HTTPException(409, "An offer is already pending.")
                g["drawBy"] = actor
            else:
                if not g["drawBy"] or g["drawBy"] == actor:
                    raise HTTPException(409, "No opponent offer to answer.")
                g["drawBy"] = None
            g["version"] += 1
            c.execute(
                "UPDATE games SET version=%s WHERE game_id=%s", (g["version"], str(gid))
            )
            record(c, g, "draw." + req.action, actor, {})
            if req.action == "accept":
                freeze(c, g, seats, b, stamp)
                finish(c, g, seats, "1/2-1/2", "agreement", stamp)
        return snapshot(g, seats, b, uid, stamp)


@app.get("/v1/me/history")
def history(
    before: int | None = None,
    uid=Depends(viewer),
    *,
    opponent: str | None = None,
    speed: Literal["Rapid", "Blitz", "Bullet"] | None = None,
    mode: Literal["random", "friend", "local", "ai"] | None = None,
    rated: bool | None = None,
    outcome: Literal["win", "loss", "draw"] | None = None,
):
    # Every page and aggregate is anchored to the authenticated player's seat.
    source = """ FROM game_events e JOIN games g USING(game_id)
        JOIN game_seats s ON s.game_id=g.game_id AND s.user_id=%s
        JOIN game_seats o ON o.game_id=g.game_id AND o.color<>s.color
        LEFT JOIN users u ON u.user_id=o.user_id
        JOIN time_controls t ON t.time_control_id=g.time_control_id
        WHERE e.event_type='game.finished'"""
    params = [uid]
    result = """CASE WHEN g.result='1/2-1/2' THEN 'draw'
        WHEN (s.color='white' AND g.result='1-0')
          OR (s.color='black' AND g.result='0-1') THEN 'win'
        ELSE 'loss' END"""
    extra = {}
    with db() as c:
        if opponent is not None:
            if not (
                3 <= len(opponent) <= 32
                and opponent.isascii()
                and opponent.replace("_", "a").isalnum()
            ):
                raise HTTPException(422, "Check the username.")
            player = one(
                c,
                """SELECT user_id,username,country,avatar FROM users u
                WHERE username=%s AND verified_at IS NOT NULL AND NOT EXISTS(
                  SELECT 1 FROM blocks b
                  WHERE (b.blocker_id=%s AND b.blocked_id=u.user_id)
                     OR (b.blocked_id=%s AND b.blocker_id=u.user_id))""",
                (opponent, uid, uid),
            )
            if not player:
                raise HTTPException(404, "Player unavailable.")
            oid = player.pop("user_id")
            c.execute("SELECT category,rating FROM ratings WHERE user_id=%s", (oid,))
            player["ratings"] = {r["category"]: r["rating"] for r in c.fetchall()}
            player["photo"] = encoded(player.pop("avatar"))
            extra["profile"] = player
            source += " AND o.user_id=%s"
            params.append(oid)
        for column, value in (
            ("t.category", speed),
            ("g.mode", mode),
            ("g.rated", rated),
        ):
            if value is not None:
                source += " AND " + column + "=%s"
                params.append(value)
        # A result filter or page cursor must not change the head-to-head totals.
        if opponent is not None:
            c.execute(
                "SELECT "
                + result
                + " AS outcome,COUNT(*) AS total"
                + source
                + " GROUP BY outcome",
                tuple(params),
            )
            counts = dict(win=0, draw=0, loss=0)
            for row in c.fetchall():
                counts[row["outcome"]] = row["total"]
            extra["record"] = counts
        if outcome is not None:
            source += " AND (" + result + ")=%s"
            params.append(outcome)
        if before is not None:
            source += " AND e.event_id<%s"
            params.append(before)
        c.execute(
            """SELECT e.event_id AS cursor_id,g.game_id AS id,g.mode,g.rated,
            g.result,g.end_reason,g.ended_at,s.color,s.rating_before,s.rating_after,
            COALESCE(u.username,o.local_name,'Sigma') AS opponent,t.category,"""
            + result
            + " AS outcome"
            + source
            + " ORDER BY e.event_id DESC LIMIT 21",
            tuple(params),
        )
        rows = c.fetchall()
        return {
            "items": rows[:20],
            "next": rows[19]["cursor_id"] if len(rows) > 20 else None,
            **extra,
        }


@app.get("/v1/games/{gid}/moves")
def positions(gid: UUID, uid=Depends(viewer)):
    with db() as c:
        g, _, _ = load(c, str(gid), uid)
        c.execute(
            """SELECT ply,uci,san,fen_after AS fen,clock_after_ms FROM moves
                     WHERE game_id=%s ORDER BY ply""",
            (str(gid),),
        )
        return {
            "initialFen": g["initial_fen"],
            "items": c.fetchall(),
            "version": g["version"],
        }


def stream_state(gid, token, previous):
    # Query a compact version first. The game lock is only needed for the full snapshot.
    with db() as c:
        session = one(
            c,
            """SELECT user_id FROM sessions WHERE token_hash=%s
                          AND expires_at>NOW(3) AND revoked_at IS NULL""",
            (digest(token),),
        )
        if not session:
            raise HTTPException(401)
        uid = session["user_id"]
        state = one(
            c,
            """SELECT g.version,g.state,g.deadline<=NOW(3) AS due
                    FROM games g JOIN game_seats s USING(game_id)
                    WHERE g.game_id=%s AND s.user_id=%s""",
            (str(gid), uid),
        )
        if not state:
            q = queued(c, uid)
            if not q or q["id"] != str(gid):
                # Matching can commit between the two reads. Recheck through read_game.
                state = {"version": -1, "state": "changed", "due": 1}
            elif previous != ("waiting", 0):
                return waiting(q)
            else:
                return None
        if (state["state"], state["version"]) == previous and not state["due"]:
            return None
    return read_game(gid, uid)


@app.websocket("/v1/games/{gid}/live")
async def live(socket: WebSocket, gid: UUID):
    origin = socket.headers.get("origin")
    if origin and origin not in os.getenv("WEB_ORIGINS", "http://localhost:8080").split(
        ","
    ):
        await socket.close(code=1008)
        return
    await socket.accept()
    try:
        auth = await asyncio.wait_for(socket.receive_json(), timeout=8)
        if (
            not isinstance(auth, dict)
            or not isinstance(auth.get("token"), str)
            or not 1 <= len(auth["token"]) <= 128
        ):
            raise HTTPException(401)
        previous = None
        while True:
            data = await run_in_threadpool(stream_state, gid, auth["token"], previous)
            if data:
                previous = (data["state"], data["version"])
                await socket.send_json({"type": "snapshot", "game": data})
                if data["state"] == "finished":
                    await socket.close()
                    return
            try:
                msg = await asyncio.wait_for(socket.receive_text(), timeout=0.5)
                if msg != "ping":
                    raise HTTPException(400)
                await socket.send_text("pong")
                await asyncio.sleep(0.25)
            except asyncio.TimeoutError:
                continue
    except WebSocketDisconnect:
        return
    except (HTTPException, ValueError, KeyError, asyncio.TimeoutError):
        await socket.close(code=1008)


@app.post("/v1/games/{gid}/review")
def request_review(gid: UUID, uid=Depends(viewer)):
    from .reviews import enqueue

    with db() as c:
        g, _, board = load(c, str(gid), uid)
        if g["state"] != "finished":
            raise HTTPException(409, "Finish the game before review.")
        if inference.configured() is None:
            raise HTTPException(503, "Review model unavailable.")
        return enqueue(c, str(gid), len(board.move_stack)) | {
            "plies": len(board.move_stack)
        }
