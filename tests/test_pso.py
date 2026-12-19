from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch

import chess

from server.classic import evaluateBoard
from server.compare import SearchRequest
from server.pso import recommend
from server.search import _Expired


def request(**changes):
    data = {
        "requestId": "pilot",
        "mode": "developer",
        "task": "play",
        "startFen": chess.STARTING_FEN,
        "movesUci": [],
        "depthPlies": 2,
        "timeMs": 5000,
        "seed": 7,
    }
    return SearchRequest(**(data | changes))


class SwarmTest(TestCase):
    def test_concurrent_reproducibility_and_legality(self):
        req = request()
        with ThreadPoolExecutor(2) as pool:
            a, b = pool.map(recommend, [req, req])
        for r in (a, b):
            self.assertGreaterEqual(r.pop("elapsedMs"), 0)
        self.assertEqual(a, b)
        self.assertEqual(a["status"], "ok")
        self.assertEqual(a["depthPlies"], 2)
        self.assertGreater(a["evaluatedMoves"], 8)
        moves = [row["move"] for row in a["candidates"]]
        self.assertEqual(len(set(moves)), 5)
        self.assertEqual(moves[0], a["bestMove"])
        for uci in moves:
            self.assertIn(chess.Move.from_uci(uci), req.position().legal_moves)

    def test_both_colors_and_review_inclusion(self):
        for moves, played in [([], "a2a3"), (["a2a3"], "a7a6")]:
            req = request(
                task="review", playedMove=played, movesUci=moves, depthPlies=1
            )
            rows = recommend(req, 1)["candidates"]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[-1]["move"], played)
            sign = 1 if req.position().turn else -1
            self.assertGreater(
                sign * rows[0]["scoreCpWhite"], sign * rows[1]["scoreCpWhite"]
            )
            for row in rows:
                b = req.position()
                b.push_uci(row["move"])
                self.assertEqual(row["scoreCpWhite"], evaluateBoard(b))
        with self.assertRaises(ValueError):
            recommend(request(task="review", playedMove="e2e5"))

    def test_mate_and_terminal_draw(self):
        moves = ["f2f3", "e7e5", "g2g4"]
        result = recommend(request(movesUci=moves))
        self.assertEqual(result["bestMove"], "d8h4")
        self.assertEqual(result["mate"], {"winner": "black", "plies": 1})
        self.assertIsNone(result["scoreCpWhite"])
        finished = recommend(request(movesUci=moves + ["d8h4"]))
        self.assertEqual(finished["reason"], "checkmate")
        self.assertIsNone(finished["bestMove"])
        self.assertEqual(finished["mate"]["plies"], 0)
        drawn = recommend(request(startFen="4k3/8/8/8/8/8/8/4K3 w - - 0 1"))
        self.assertEqual(drawn["scoreCpWhite"], 0)
        self.assertEqual(drawn["candidates"], [])

    def test_timeout_does_not_publish_incomplete_generation(self):
        empty = recommend(request(timeMs=0))
        self.assertIsNone(empty["bestMove"])
        self.assertEqual(empty["status"], "partial")
        values = [0] * 8 + [10000, _Expired()]
        with patch("server.pso.evaluateBoard", side_effect=values):
            result = recommend(request(depthPlies=1))
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["scoreCpWhite"], 0)
        self.assertEqual(result["evaluatedMoves"], 8)
        self.assertEqual(result["generations"], 1)

    def test_promotion_and_en_passant(self):
        for fen, move in [
            ("1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7b8q"),
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2", "e5d6"),
        ]:
            result = recommend(
                request(startFen=fen, task="review", playedMove=move, depthPlies=1)
            )
            self.assertIn(move, [c["move"] for c in result["candidates"]])
