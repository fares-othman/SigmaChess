"""Starter regressions. Run from the repo root with python -m unittest tests.test_phase01."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import chess

from ai.engine import Engine, MODEL, MATE
from ai.position_models import PositionModels
from ai.compare import compare
from tests.test_pso import request

TRAP = "6k1/8/4p3/3p4/8/8/8/3Q2K1 w - - 0 1"
FREE = "6k1/8/8/3p4/8/8/8/3Q2K1 w - - 0 1"
CASTLE = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
EP = "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2"
PROMO = "1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1"


class PhaseOne(TestCase):
    def test_white_relative_material_without_turn_bias(self):
        engine = Engine(1)
        for fen in (chess.STARTING_FEN, TRAP, FREE):
            board = chess.Board(fen)
            score = engine.score(board)
            self.assertEqual(score, -engine.score(board.mirror()))
            board.turn = not board.turn
            self.assertEqual(engine.score(board), score)
            if fen != chess.STARTING_FEN:
                self.assertGreater(score, 500)

    def test_safe_capture_and_poisoned_pawn(self):
        for fen in (TRAP, FREE):
            board = chess.Board(fen)
            for side, capture in ((board, "d1d5"), (board.mirror(), "d8d4")):
                with self.subTest(fen=side.fen()):
                    result = Engine(1).compare(side)
                    self.assertTrue(result["agreement"])
                    move = result["alpha_beta"].move
                    self.assertEqual(move.uci() == capture, fen == FREE)
                    self.assertIn(move, side.legal_moves)

    def test_complete_root_and_replies(self):
        for fen in (CASTLE, EP, PROMO, TRAP):
            board = chess.Board(fen)
            for b in (board, board.mirror()):
                before = b.fen()
                edges = set()
                engine = Engine(2)
                original = engine.priority

                def record(position, move):
                    if len(position.move_stack) == 1:
                        edges.add((position.peek(), move))
                    return original(position, move)

                with patch.object(engine, "priority", record):
                    full = engine.analyze(b, "minimax")
                expected = set()
                for m in list(b.legal_moves):
                    b.push(m)
                    if not b.is_game_over():
                        expected.update((m, reply) for reply in b.legal_moves)
                    b.pop()
                self.assertEqual(edges, expected)
                ab = engine.analyze(b)
                self.assertEqual((ab.score, ab.move), (full.score, full.move))
                self.assertLessEqual(ab.nodes, full.nodes)
                self.assertEqual((b.fen(), b.move_stack), (before, []))

    def test_zero_budget_fallback(self):
        b = chess.Board()
        for board in (b, b.mirror()):
            report = Engine(3).analyze(board, time_ms=0)
            self.assertTrue(report.timed_out)
            self.assertIsNone(report.score)
            self.assertEqual(report.move.uci(), min(m.uci() for m in board.legal_moves))

    def test_corrupt_starter_and_missing_file(self):
        valid = json.loads(MODEL.read_text())
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "weights.json"
            with patch("ai.engine.MODEL", path):
                self.assertIsNone(Engine(1).model)
                for payload in (
                    "{",
                    "{}",
                    json.dumps(valid | {"order": [1]}),
                    json.dumps(valid | {"intercept": float("nan")}),
                ):
                    with self.subTest(payload=payload[:12]):
                        path.write_text(payload)
                        with self.assertWarns(RuntimeWarning):
                            engine = Engine(1)
                        self.assertIsNone(engine.model)
                        self.assertIn(
                            engine.reply(chess.Board()), chess.Board().legal_moves
                        )
            with self.assertRaisesRegex(ValueError, "checksum"):
                PositionModels(path, expected_sha256="0" * 64)
        self.assertIsNotNone(Engine().model)

    def test_castling_requires_standard_uci(self):
        for move in ("e1h1", "e1a1"):
            with self.assertRaises(ValueError):
                request(startFen=CASTLE, seed=42, movesUci=[move]).position()
            with self.assertRaises(ValueError):
                request(startFen=CASTLE, task="review", playedMove=move).position()
        self.assertEqual(
            request(startFen=CASTLE, movesUci=["e1g1"]).position().king(True), chess.G1
        )

    def test_mate_precedes_automatic_draw(self):
        b = chess.Board("7k/5K2/6Q1/8/8/8/8/8 w - - 149 75")
        for board in (b, b.mirror()):
            result = compare(request(startFen=board.fen(), seed=42, depthPlies=1))
            self.assertTrue(result["agreement"])
            run = result["alphaBeta"]
            self.assertEqual(run["mate"]["plies"], 1)
            board.push_uci(run["bestMove"])
            self.assertTrue(board.is_checkmate())
            self.assertEqual(abs(Engine().score(board)), MATE)

    def test_illegal_pinned_recapture_is_excluded(self):
        board = chess.Board("4k3/8/4p3/3p4/8/8/8/3QR1K1 w - - 0 1")
        self.assertTrue(board.is_valid())
        for side, capture in ((board, "d1d5"), (board.mirror(), "d8d4")):
            self.assertEqual(Engine(1).reply(side).uci(), capture)

    def test_timeout_in_recapture_restores_history(self):
        from ai.search import _Expired

        board = chess.Board(TRAP)
        engine = Engine(1)
        evaluate = engine._static

        def expire_on_reply(b):
            if len(b.move_stack) == 2:
                raise _Expired()
            return evaluate(b)

        with patch.object(engine, "_static", expire_on_reply):
            run = engine.analyze(board, time_ms=2000)
        self.assertTrue(run.timed_out)
        self.assertEqual((run.score, run.completed_depth), (None, 0))
        self.assertEqual((board.fen(), board.move_stack), (TRAP, []))


if __name__ == "__main__":
    # Run this file with -m for a timing sample, or use unittest for assertions.
    from statistics import median

    for fen in (chess.STARTING_FEN, TRAP, FREE, CASTLE, EP, PROMO):
        original = chess.Board(fen)
        for position in (original, original.mirror()):
            engine = Engine(2)
            runs = [engine.analyze(position) for _ in range(5)]
            print(
                position.fen(),
                runs[0].move,
                runs[0].nodes,
                round(median(r.elapsed_ms for r in runs), 3),
                engine.score(position),
                Engine(1).reply(position),
            )
