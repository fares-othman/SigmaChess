from pathlib import Path
import sqlite3
import unittest
import chess
from server.rules import CONTROLS, apply_move
from server.engine import Engine


class Baseline(unittest.TestCase):
    def test_clocks(self):
        self.assertEqual(len({c["id"] for c in CONTROLS}), 10)
        for key, start, end in [("10+5",600000,601800),("2+1.5",120000,118300)]:
            c = next(t for t in CONTROLS if t["id"]==key)
            b = chess.Board()
            _, row = apply_move(b, True, "e2e4", start, 3200, c["incrementMs"])
            self.assertEqual(row["clockAfterMs"], end)
            self.assertEqual(b.ply(),0)

    def test_reject(self):
        for side, move in [(False,"e2e4"),(True,"0000"),(True,"e2e5"),(True,"e1h1")]:
            with self.assertRaises(ValueError):
                apply_move(chess.Board(),side,move,100,0,0)
        with self.assertRaises(TimeoutError):
            apply_move(chess.Board(),True,"e2e4",100,100,1500)

    def test_special(self):
        for fen, moves, san in [
            (chess.STARTING_FEN,"e2e4 d7d5 e4d5","exd5"),
            (chess.STARTING_FEN,"e2e4 a7a6 e4e5 d7d5 e5d6","exd6"),
            ("4k3/8/8/8/8/8/8/4K2R w K - 0 1","e1g1","O-O"),
            ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1","a7a8q","a8=Q+"),
            (chess.STARTING_FEN,"f2f3 e7e5 g2g4 d8h4","Qh4#")]:
            b = chess.Board(fen)
            for m in moves.split():
                b, row = apply_move(b,b.turn,m,100,2,0)
            self.assertEqual(row["san"],san)
        with self.assertRaisesRegex(ValueError,"FINISHED"):
            apply_move(b,b.turn,"e2e4",100,2,0)

    def test_ai(self):
        b = chess.Board()
        for _ in range(2):
            before = b.fen()
            m = Engine(depth=2).reply(b)
            self.assertEqual(b.fen(),before)
            self.assertIn(m,b.legal_moves)
            b.push(m)

    def test_reference(self):
        db = sqlite3.connect(":memory:")
        for name in ("schema","queries"):
            db.executescript(Path(f"db/reference/sigma_{name}.sql").read_text())
        self.assertEqual(len(db.execute("select name from sqlite_master where type='table'").fetchall()),20)
        self.assertEqual(db.execute("pragma foreign_key_check").fetchall(),[])
        db.close()

    def test_http(self):
        from fastapi.testclient import TestClient
        from server.api import app
        with TestClient(app) as client:
            self.assertEqual(client.get('/v1/time-controls').json(),{'items':CONTROLS})

    def test_king(self):
        from server.api import snapshot
        from unittest.mock import MagicMock
        g = dict(id=1, mode='random', state='finished', code=None,
                 moves='f2f3 e7e5 g2g4 d8h4'.split(),result='0-1',white_id=1,black_id=2)
        c = MagicMock()
        c.execute.return_value.fetchall.return_value=[dict(id=1,name='A'),dict(id=2,name='B')]
        self.assertEqual(snapshot(c,g,1)['checkedKing'],'e1')
