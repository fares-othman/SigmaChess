import random
import unittest

import chess

from ai.core import Position, legal_moves, perft, zobrist
from tests.test_pso import request

KIWI = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
END = "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1"
EP = "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2"
PIN = "k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 2"
PROMO = "1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1"
CASTLE = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"


def snapshot(p):
    return p.board.fen(en_passant="fen"), p.key, tuple(p.board.move_stack)


class CoreTests(unittest.TestCase):
    def test_perft(self):
        for fen, counts in [
            (chess.STARTING_FEN, [1, 20, 400, 8902, 197281]),
            (KIWI, [1, 48, 2039, 97862]),
            (END, [1, 14, 191, 2812, 43238]),
        ]:
            p = Position(fen)
            before = snapshot(p)
            for depth, count in enumerate(counts):
                self.assertEqual(perft(p, depth), count)
                self.assertEqual(snapshot(p), before)
        for bad in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                perft(p, bad)

    def test_special_moves_and_masks(self):
        for fen in (CASTLE, EP, PIN, PROMO, KIWI, END):
            for board in (chess.Board(fen), chess.Board(fen).mirror()):
                p = Position(board.fen(en_passant="fen"))
                before = snapshot(p)
                self.assertCountEqual(legal_moves(p.board), board.legal_moves)
                for move in list(board.legal_moves):
                    p.make(move.uci())
                    board.push(move)
                    self.assertEqual(p.key, zobrist(board))
                    self.assertEqual(p.board.fen(), board.fen())
                    self.assertEqual(p.undo(), board.pop())
                    self.assertEqual(snapshot(p), before)

    def test_key_semantics(self):
        for fen, equal in [(EP, False), (PIN, True)]:
            self.assertEqual(
                Position(fen).key == Position(fen.replace(" d6 ", " - ")).key, equal
            )
        self.assertNotEqual(
            Position(CASTLE).key, Position(CASTLE.replace("KQkq", "KQk")).key
        )
        self.assertNotEqual(
            Position(CASTLE).key, Position(CASTLE.replace(" w ", " b ")).key
        )
        self.assertEqual(
            Position(CASTLE).key, Position(CASTLE.replace("0 1", "50 26")).key
        )
        keys = []
        for sequence in ("g1f3 g8f6 b1c3 b8c6", "b1c3 b8c6 g1f3 g8f6"):
            state = Position()
            for move in sequence.split():
                state.make(move)
            keys.append(state.key)
        self.assertEqual(*keys)

    def test_rejected_moves_do_not_change_state(self):
        for fen, move in [
            (PIN, "e5d6"),
            (CASTLE, "e1h1"),
            (PROMO, "a7a8"),
            (chess.STARTING_FEN, "0000"),
            (chess.STARTING_FEN, "e2e5"),
            (chess.STARTING_FEN, "Q@e4"),
        ]:
            p = Position(fen)
            before = snapshot(p)
            with self.assertRaises(ValueError):
                p.make(move)
            with self.assertRaises(IndexError):
                p.undo()
            self.assertEqual(snapshot(p), before)
        with self.assertRaises(ValueError):
            Position("8/8/8/8/8/8/8/8 w - - 0 1")

    def test_history_survives_request(self):
        moves = "g1f3 g8f6 f3g1 f6g8".split() * 4
        self.assertTrue(request(movesUci=moves).position().is_fivefold_repetition())
        with self.assertRaises(ValueError):
            request(movesUci=moves + ["e2e4"]).position()

    def test_seeded_walks(self):
        rng = random.Random(42)
        for i in range(8):
            p = Position()
            reference = chess.Board()
            history = []
            for _ in range(80):
                self.assertCountEqual(legal_moves(p.board), reference.legal_moves)
                if reference.is_game_over():
                    break
                move = rng.choice(list(reference.legal_moves))
                history.append(snapshot(p))
                p.make(move.uci())
                reference.push(move)
                self.assertEqual(p.key, zobrist(reference))
                self.assertEqual(p.board.fen(), reference.fen())
            for previous in reversed(history):
                p.undo()
                self.assertEqual(snapshot(p), previous)
