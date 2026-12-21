import chess, unittest, io, json
from unittest.mock import patch
from ai.repertoire import Book, lookup, local, key


class RepertoireTests(unittest.TestCase):
    def test_train_only_and_fallback(self):
        b = chess.Board()
        games = {
            k: dict(split=s, moves=[m])
            for k, s, m in [
                ("a", "train", "d2d4"),
                ("b", "test", "e2e4"),
                ("c", "validation", "c2c4"),
            ]
        }
        book = Book.build(games, 1)
        self.assertEqual(book.counts[key(b)], {"d2d4": 1})
        self.assertEqual(lookup(b, book).move.uci(), "d2d4")
        self.assertEqual(lookup(b, Book()).source, "manual")
        b.push_san("h4")
        self.assertIsNone(lookup(b, book))

    def test_local_mate_first(self):
        class Tables:
            def probe_wdl(self, b):
                return -2

            def probe_dtz(self, b):
                return -8

        b = chess.Board("7k/8/5KQ1/8/8/8/8/8 w - - 0 1")
        hit = local(b, Tables())
        self.assertEqual(hit.dtz, 1)
        b.push(hit.move)
        self.assertTrue(b.is_checkmate())
        self.assertIsNone(lookup(b))

    def test_legal_and_offline(self):
        b = chess.Board("8/8/8/2p5/2P5/2K5/4Q2p/7k w - - 0 1")
        with patch("ai.repertoire.urlopen") as fetch:
            self.assertIsNone(lookup(b))
            fetch.assert_not_called()
            for move in ["a1a2", "e2f1"]:
                fetch.return_value = io.BytesIO(
                    json.dumps(
                        dict(
                            category="win",
                            dtz=1,
                            moves=[dict(uci=move, category="loss")],
                        )
                    ).encode()
                )
                hit = lookup(b, allow_online=True)
                self.assertEqual(hit is None, move == "a1a2")
            fetch.side_effect = TimeoutError
            self.assertIsNone(lookup(b, allow_online=True))

    def test_missing_tables(self):
        b = chess.Board("8/8/8/8/8/2K5/4Q3/7k w - - 0 1")
        self.assertIsNone(lookup(b, tables="/unavailable/syzygy"))
