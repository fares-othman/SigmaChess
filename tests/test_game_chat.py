"""Run only against disposable MySQL test schemas."""

import os
import unittest
from fastapi.testclient import TestClient
from backend.api import app
from backend.database import db, one
from tests.live_smoke import create_player


@unittest.skipUnless(
    os.getenv("MYSQL_DATABASE", "").endswith("_test"), "Test schema required"
)
class GameChatTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.headers = [
            {"Authorization": "Bearer " + create_player()} for _ in range(3)
        ]
        self.names = [
            self.client.get("/v1/me", headers=h).json()["name"] for h in self.headers
        ]

    def post(self, who, path, body, code=200):
        r = self.client.post("/v1/" + path, headers=self.headers[who], json=body)
        self.assertEqual(r.status_code, code, r.text)
        return r.json()

    def start(self):
        invitation = self.post(0, "games", {"mode": "friend"})
        game = self.post(1, "games", {"mode": "friend", "code": invitation["code"]})
        self.gid = game["id"]
        self.path = f"games/{self.gid}/chat"

    def read(self, i, code=200, **params):
        r = self.client.get("/v1/" + self.path, headers=self.headers[i], params=params)
        self.assertEqual(r.status_code, code, r.text)
        return r.json()

    def assert_erased(self):
        with db() as c:
            self.assertIsNone(
                one(c, "SELECT 1 FROM game_messages WHERE game_id=%s", (self.gid,))
            )
            self.assertEqual(
                one(c, "SELECT state FROM games WHERE game_id=%s", (self.gid,))[
                    "state"
                ],
                "finished",
            )
        self.read(0, 410)
        self.post(1, self.path, {"body": "after"}, 410)

    def test_only_seated_humans_and_unblocked_players(self):
        self.start()
        self.read(2, 404)
        self.post(2, self.path, {"body": "third party"}, 404)
        self.post(0, self.path, {"body": "   "}, 422)
        mid = self.post(0, self.path, {"body": "  مرحبا ♟  "})["id"]
        self.assertTrue(self.read(0)["items"][0]["mine"])
        r = self.read(1)["items"][0]
        self.assertFalse(r["mine"])
        self.assertEqual(r["body"], "مرحبا ♟")
        self.assertEqual(self.read(0, after=mid)["items"], [])
        self.read(0, 422, before=mid, after=mid)
        self.post(1, "social", {"action": "block", "username": self.names[0]})
        for i in (0, 1):
            self.read(i, 403)
            self.post(i, self.path, {"body": "blocked"}, 403)
        self.post(0, f"games/{self.gid}/leave", {})
        self.assert_erased()

    def test_timeout_during_send_commits_cleanup(self):
        self.start()
        self.post(1, self.path, {"body": "before timeout"})
        with db() as c:
            c.execute("UPDATE games SET deadline=NOW(3) WHERE game_id=%s", (self.gid,))
        self.post(0, self.path, {"body": "too late"}, 410)
        self.assert_erased()

    def test_ai_has_no_chat(self):
        gid = self.post(0, "games", {"mode": "ai"})["id"]
        self.post(0, f"games/{gid}/chat", {"body": "ai"}, 403)
        self.post(0, f"games/{gid}/leave", {})

    def test_separate_friend_history_survives_draw(self):
        for i, action in enumerate(["request", "accept"]):
            self.post(i, "social", {"action": action, "username": self.names[1 - i]})
        self.post(0, "messages/" + self.names[1], {"body": "permanent"})
        self.start()
        self.post(0, self.path, {"body": "temporary"})
        for i, action in enumerate(["offer", "accept"]):
            self.post(
                i,
                f"games/{self.gid}/draw",
                {
                    "action": action,
                    "expectedVersion": self.client.get(
                        f"/v1/games/{self.gid}", headers=self.headers[i]
                    ).json()["version"],
                },
            )
        self.assert_erased()
        r = self.client.get("/v1/messages/" + self.names[0], headers=self.headers[1])
        self.assertEqual([m["body"] for m in r.json()["items"]], ["permanent"])

    def test_random_concurrent_send_cannot_restore_resigned_thread(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        options = {"mode": "random", "timeControl": "3+3", "rated": False}
        self.gid = self.post(0, "games", options)["id"]
        self.assertEqual(self.post(1, "games", options)["id"], self.gid)
        self.path = f"games/{self.gid}/chat"
        self.post(0, self.path, {"body": "ready"})
        self.assertEqual(self.read(1)["items"][0]["body"], "ready")
        gate = Barrier(2, timeout=10)

        def race(i):
            gate.wait()
            path, body = ("chat", {"body": "last"}) if i else ("leave", {})
            return self.client.post(
                f"/v1/games/{self.gid}/{path}", headers=self.headers[i], json=body
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            leave, send = pool.map(race, [0, 1])
        self.assertEqual(leave, 200)
        self.assertIn(send, [200, 410])
        self.assert_erased()

    def test_worker_rollback_then_offline_cleanup(self):
        from unittest.mock import patch
        from backend.deadlines import settle_due

        self.start()
        self.post(0, self.path, {"body": "still playing"})
        with db() as c:
            c.execute("UPDATE games SET deadline=NOW(3) WHERE game_id=%s", (self.gid,))
        with patch("backend.api.record", side_effect=RuntimeError("event failed")):
            with self.assertRaisesRegex(RuntimeError, "event failed"):
                settle_due()
        with db() as c:
            row = one(
                c,
                """SELECT state,body FROM games JOIN game_messages USING(game_id)
                   WHERE game_id=%s""",
                (self.gid,),
            )
            self.assertEqual(row, {"state": "playing", "body": "still playing"})
        self.assertGreaterEqual(settle_due(), 1)
        self.assert_erased()
