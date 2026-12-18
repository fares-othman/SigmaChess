"""Transport models for the proposed v1 match protocol."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field

Nonnegative = Annotated[int, Field(ge=0)]
Token = Annotated[str, Field(min_length=1, max_length=96, pattern=r'^[a-zA-Z0-9_-]+$')]
UCI = Annotated[str, Field(pattern=r'^[a-h][1-8][a-h][1-8][qrbn]?$')]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class MoveCommand(Contract):
    commandId: Token
    expectedVersion: Nonnegative
    expectedPly: Nonnegative
    uci: UCI


class Snapshot(Contract):
    gameId: Token
    version: Nonnegative
    ply: Nonnegative
    fen: str
    whiteMs: Nonnegative
    blackMs: Nonnegative
    result: Literal["*", "1-0", "0-1", "1/2-1/2"]
    checkedKing: Annotated[str, Field(pattern=r'^[a-h][1-8]$')] | None
    legal: list[UCI]


class MoveEvent(Contract):
    eventId: Token
    type: Literal["move.accepted"]
    gameId: Token
    version: Nonnegative
    payload: Snapshot


class Conflict(Contract):
    code: Literal["STALE_VERSION", "STALE_PLY", "COMMAND_REUSED"]
    currentVersion: Nonnegative
    requestId: Token
