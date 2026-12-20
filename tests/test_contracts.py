import unittest
import chess
from pydantic import ValidationError
from backend.contracts import Conflict, MoveCommand, MoveEvent, Snapshot
from backend.rules import apply_move


class Protocol(unittest.TestCase):
    def test_invalid_payloads(self):
        base = dict(commandId="m17", expectedVersion=2, expectedPly=2, uci="e4d5")
        for extra in [
            dict(userId="fake"),
            dict(expectedPly=-1),
            dict(expectedVersion=True),
            dict(uci="0000"),
            dict(uci="e2e4k"),
            dict(commandId=""),
        ]:
            with self.assertRaises(ValidationError):
                MoveCommand(**(base | extra))

    def test_capture(self):
        board = chess.Board()
        board.push_uci("e2e4")
        board.push_uci("d7d5")
        cmd = MoveCommand(commandId="m17", expectedVersion=2, expectedPly=2, uci="e4d5")
        after, row = apply_move(board, chess.WHITE, cmd.uci, 600000, 3200, 5000)
        snap = Snapshot(
            gameId="g42",
            version=3,
            ply=row["ply"],
            fen=row["fenAfter"],
            whiteMs=row["clockAfterMs"],
            blackMs=600000,
            result=after.result(),
            checkedKing=None,
            legal=[m.uci() for m in after.legal_moves],
        )
        event = MoveEvent(
            eventId="ev3", type="move.accepted", gameId="g42", version=3, payload=snap
        )
        self.assertEqual(MoveEvent.model_validate_json(event.model_dump_json()), event)
        self.assertEqual((snap.ply, snap.whiteMs, row["san"]), (3, 601800, "exd5"))
        self.assertEqual(
            Conflict(
                code="STALE_VERSION", currentVersion=3, requestId="q19"
            ).currentVersion,
            3,
        )
