import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import chess

from server.engine import Engine, MATE


class SearchTest(unittest.TestCase):
    def test_minimax_and_alpha_beta_agree(self):
        positions = [
            chess.Board(),
            chess.Board("1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1"),
            chess.Board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2"),
            chess.Board("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1"),
        ]
        for board in positions:
            before = board.fen()
            engine = Engine(depth=2)
            result = engine.compare(board)
            self.assertTrue(result["agreement"])
            full, ab = result["minimax"], result["alpha_beta"]
            self.assertIn(ab.move, board.legal_moves)
            self.assertEqual(full.cutoffs, 0)
            self.assertEqual(full.skipped_moves, 0)
            self.assertEqual(ab.completed_depth, 2)
            self.assertLessEqual(ab.nodes, full.nodes)
            self.assertAlmostEqual(
                result["pruning_percent"], 100 * (1 - ab.nodes / full.nodes)
            )
            if board.fen() == chess.STARTING_FEN:
                self.assertEqual(full.nodes, 421)
                self.assertGreater(ab.cutoffs, 0)
                self.assertEqual(ab.nodes + ab.skipped_moves, full.nodes)
            self.assertEqual(board.fen(), before)

    def test_terminal_white_perspective_and_mate_distance(self):
        engine = Engine(2)
        board = chess.Board()
        for move in ["f2f3", "e7e5", "g2g4"]:
            board.push_uci(move)
        for color, position in [(-1, board), (1, board.mirror())]:
            result = engine.compare(position)
            self.assertTrue(result["agreement"])
            report = result["alpha_beta"]
            self.assertEqual(report.score, color * (MATE - 1))
            position.push(report.move)
            self.assertTrue(position.is_checkmate())
            self.assertEqual(engine.score(position), color * MATE)
            self.assertIsNone(engine.reply(position))
            self.assertEqual(engine.analyze(position, time_ms=0).score, color * MATE)
        for fen in [
            "7k/5K2/6Q1/8/8/8/8/8 b - - 0 1",
            "4k3/8/8/8/8/8/8/4K3 w - - 0 1",
            "4k3/8/8/8/8/8/8/R3K3 w - - 150 80",
        ]:
            self.assertEqual(engine.score(chess.Board(fen)), 0)

    def test_deadline_keeps_only_completed_iteration_and_restores_stack(self):
        e = Engine(3)
        board = chess.Board()
        board.push_uci("e2e4")
        before = (board.fen(), list(board.move_stack))
        depth_one = Engine(1).analyze(board)
        # Start, root, 20 leaves and completion check, next root, then timeout inside a push.
        ticks = iter([0.0] * 24)
        with patch("server.search.perf_counter", side_effect=lambda: next(ticks, 1.0)):
            partial = e.analyze(board, time_ms=100)
        self.assertTrue(partial.timed_out)
        self.assertEqual(partial.completed_depth, 1)
        self.assertEqual(
            (partial.move, partial.score), (depth_one.move, depth_one.score)
        )
        self.assertEqual((board.fen(), board.move_stack), before)
        no_time = e.compare(board, time_ms=0)
        self.assertIsNone(no_time["agreement"])
        self.assertIsNone(no_time["pruning_percent"])
        self.assertIsNone(no_time["minimax"].score)
        self.assertIn(no_time["alpha_beta"].move, board.legal_moves)

    def test_parallel_calls_and_errors(self):
        e = Engine(2)
        with ThreadPoolExecutor(2) as pool:
            a, b = pool.map(lambda _: e.analyze(chess.Board()), range(2))
        self.assertEqual((a.nodes, a.move, a.score), (b.nodes, b.move, b.score))
        board = chess.Board()
        with patch.object(e, "_static", side_effect=RuntimeError("evaluation failed")):
            with self.assertRaises(RuntimeError):
                e.reply(board)
        self.assertEqual(board.fen(), chess.STARTING_FEN)
        self.assertEqual(board.move_stack, [])
        for args in (
            {"time_ms": -1},
            {"time_ms": float("nan")},
            {"algorithm": "unknown"},
        ):
            with self.assertRaises(ValueError):
                e.analyze(board, **args)

    def test_developer_request_keeps_pre_move_position_and_validates_history(self):
        from server.compare import SearchRequest, compare

        req = SearchRequest(
            requestId="review-2",
            mode="developer",
            task="review",
            startFen=chess.STARTING_FEN,
            movesUci=["a2a3"],
            playedMove="a7a6",
            depthPlies=2,
            timeMs=5000,
            seed=7,
        )
        before = req.position()
        self.assertEqual(before.ply(), 1)
        data = compare(req)
        self.assertTrue(data["agreement"])
        self.assertEqual(
            data["savedNodes"], data["minimax"]["nodes"] - data["alphaBeta"]["nodes"]
        )
        self.assertIn(
            chess.Move.from_uci(data["alphaBeta"]["bestMove"]), before.legal_moves
        )
        for changes in (
            {"playedMove": "a2a3"},
            {"movesUci": ["e2e5"]},
            {"task": "play"},
            {"startFen": "8/8/8/8/8/8/8/8 w - - 0 1"},
        ):
            with self.assertRaises(ValueError):
                compare(req.model_copy(update=changes))
        partial = compare(req.model_copy(update={"timeMs": 0}))
        self.assertEqual(partial["status"], "partial")
        self.assertIsNone(partial["savedNodes"])
        self.assertIsNone(partial["alphaBeta"]["bestMove"])
        mate = compare(
            req.model_copy(
                update={"movesUci": ["f2f3", "e7e5", "g2g4"], "playedMove": "d8h4"}
            )
        )
        self.assertIsNone(mate["minimax"]["scoreCpWhite"])
        self.assertEqual(mate["minimax"]["mate"], {"winner": "black", "plies": 1})

    def test_ties_and_automatic_repetition(self):
        engine = Engine(2)
        board = chess.Board()
        with (
            patch.object(engine, "_static", return_value=0),
            patch.object(engine, "priority", return_value=0),
        ):
            result = engine.compare(board)
            self.assertTrue(result["agreement"])
            self.assertEqual(result["alpha_beta"].move, next(iter(board.legal_moves)))
        for _ in range(4):
            for move in ("g1f3", "g8f6", "f3g1", "f6g8"):
                board.push_uci(move)
        self.assertTrue(board.is_fivefold_repetition())
        self.assertEqual(engine.score(board), 0)
        self.assertIsNone(engine.reply(board))
