import io
import unittest

from training.corpus import partition, select


class CorpusTests(unittest.TestCase):
    def test_reproducible_game_splits(self):
        ids = [f"game-{i}" for i in range(15)]
        groups = partition(ids)
        self.assertEqual(groups, partition(list(reversed(ids)) + [ids[2]]))
        self.assertNotEqual(groups, partition(ids, seed=1))
        self.assertEqual([len(g) for g in groups.values()], [9, 3, 3])
        self.assertCountEqual(sum(groups.values(), []), ids)
        with self.assertRaises(ValueError):
            partition(ids[:2])

    def test_titles_standard_games_mainline_and_duplicate_filter(self):
        sample = """[WhiteTitle "GM"]
[BlackTitle "GM"]
[White "Do not store"]
[Black "Another"]
[Result "1-0"]

1. e4 {comment} e5 2. Nf3 (2. Bc4 Nc6) Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 8. c3 O-O 9. h3 Nb8 10. d4 Nbd7 1-0

"""
        variants = [
            sample,
            sample.replace("Another", "Alias"),
            sample.replace("GM", "IM", 1),
            sample.replace('[Result "1-0"]', '[Result "*"]'),
            sample.replace("1. e4", "1. e5"),
            sample.replace("[WhiteTitle", '[Variant "Atomic"]\n[WhiteTitle'),
        ]
        games, counts = select(io.StringIO("".join(variants)))
        self.assertEqual(counts["entries"], 6)
        self.assertEqual(counts["bothGM"], 5)
        self.assertEqual(counts["duplicate"], 1)
        self.assertEqual(len(games), 1)
        game = next(iter(games.values()))
        self.assertEqual(set(game), {"moves", "result"})
        self.assertEqual(len(game["moves"]), 20)
        self.assertEqual(game["moves"][2], "g1f3")

    def test_position_sampling_and_split_integrity(self):
        import random
        import chess
        from training.dataset import positions
        from training.corpus import stable_id

        rng = random.Random(1)
        games = {}
        for _ in range(8):
            b = chess.Board()
            for _ in range(24):
                b.push(rng.choice(list(b.legal_moves)))
            moves = [m.uci() for m in b.move_stack]
            games[stable_id(moves)] = {"moves": moves}
        data = dict(games=games, seed=42, splits=partition(games))
        samples = list(positions(data))
        self.assertEqual(len(samples), 8)
        self.assertEqual(len({b.fen() for *_, b in samples}), 8)
        self.assertEqual(samples, list(positions(data)))
        data["splits"]["test"].append(data["splits"]["train"][0])
        with self.assertRaises(ValueError):
            list(positions(data))

    def test_teacher_coverage_and_white_scores(self):
        import chess
        import chess.engine
        from unittest.mock import Mock
        from training.dataset import rows

        board = chess.Board()
        board.push_uci("e2e4")
        before = board.fen()
        lines = [
            dict(
                pv=[m],
                score=chess.engine.PovScore(chess.engine.Cp(90 - i), chess.BLACK),
            )
            for i, m in enumerate(board.legal_moves)
        ]
        teacher = Mock()
        teacher.analyse.return_value = lines
        labelled = rows(teacher, board, 4)
        self.assertEqual(len(labelled), 20)
        self.assertEqual(sum(row[-1] for row in labelled), 1)
        self.assertEqual(labelled[0][-2:], [-90, 1])
        self.assertEqual(board.fen(), before)
        lines[0]["score"] = chess.engine.PovScore(chess.engine.Mate(1), chess.BLACK)
        self.assertEqual(rows(teacher, board, 4), [])
        lines.pop()
        with self.assertRaises(ValueError):
            rows(teacher, board, 4)
