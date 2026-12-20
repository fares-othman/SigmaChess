from unittest import TestCase
from unittest.mock import patch

from server.inference import Request, infer
from tests.test_hybrid import Sample
from tests.test_pso import request


def query(**kw):
    return Request(
        **(request().model_dump() | {"version": 7, "mode": "play", "timeMs": 2000} | kw)
    )


class ServiceTest(TestCase):
    def test_envelope_and_review(self):
        r = infer(query(), Sample())
        self.assertEqual((r.version, r.ply, r.status), (7, 0, "ok"))
        self.assertNotIn("stages", r.model_dump())
        r = infer(query(task="review", mode="review", playedMove="a2a3"), Sample())
        self.assertGreaterEqual(r.lossCp, 0)
        self.assertEqual(r.playedMove, "a2a3")

    def test_limits(self):
        with self.assertRaises(ValueError):
            query(timeMs=2001)
        with self.assertRaises(ValueError):
            infer(query(mode="review"), Sample())
        with self.assertRaises(ValueError):
            infer(query(movesUci=["e2e5"]), Sample())
        with patch("server.inference.recommend") as run:
            self.assertEqual(infer(query(timeMs=0), Sample()).status, "timeout")
            run.assert_not_called()

    def test_deadline_and_terminal(self):
        with patch("server.inference.perf_counter", side_effect=[0, 0, 3]):
            r = infer(query(), Sample())
            self.assertEqual(r.status, "timeout")
            self.assertIsNone(r.bestMove)
        r = infer(query(movesUci=["f2f3", "e7e5", "g2g4", "d8h4"]), Sample())
        self.assertEqual(r.status, "terminal")
        self.assertEqual(r.mate.winner, "black")

    def test_stale_or_corrupt_reply_is_discarded(self):
        from server.inference import checked_reply

        req = query()
        board = req.position()
        result = infer(req, Sample())
        for field, value in [
            ("requestId", "old"),
            ("version", 6),
            ("ply", 1),
            ("modelSha256", "wrong"),
            ("modelVersion", "old"),
            ("bestMove", "e2e5"),
            ("bestMove", "bad"),
            ("status", "timeout"),
            ("elapsedMs", 2300),
        ]:
            with (
                self.subTest(field=field),
                patch(
                    "server.inference.infer",
                    return_value=result.model_copy(update={field: value}),
                ),
            ):
                self.assertIsNone(checked_reply(req, Sample(), board))
        with patch("server.inference.infer", side_effect=TimeoutError):
            self.assertIsNone(checked_reply(req, Sample(), board))
        self.assertEqual(board.ply(), 0)
        self.assertEqual(checked_reply(req, Sample(), board), result.bestMove)
