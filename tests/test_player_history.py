"""Authenticated profile and head-to-head checks on a disposable MySQL schema."""

import os
import unittest

from fastapi.testclient import TestClient

from server.api import app
from server.database import db, one
from tests.live_smoke import create_player


@unittest.skipUnless(
    os.getenv("MYSQL_DATABASE", "").endswith("_test"), "Test schema required"
)
class PlayerHistoryTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.a, self.b = (self.account() for _ in range(2))

    def account(self):
        headers = {"Authorization": "Bearer " + create_player()}
        name = self.client.get("/v1/me", headers=headers).json()["name"]
        with db() as c:
            uid = one(c, "SELECT user_id FROM users WHERE username=%s", (name,))[
                "user_id"
            ]
        return uid, name, headers

    def lookup(self, viewer, name):
        return self.client.get(
            "/v1/me/history", params={"opponent": name}, headers=viewer[2]
        )

    def test_public_fields_only_and_no_private_games(self):
        self.assertEqual(self.client.get("/v1/me/history").status_code, 401)
        data = self.lookup(self.a, self.b[1]).json()
        self.assertEqual(set(data["profile"]), {"username", "country", "ratings"})
        self.assertEqual(len(data["profile"]["ratings"]), 6)
        self.assertEqual(data["items"], [])
        self.assertEqual(data["record"], {"win": 0, "loss": 0, "draw": 0})
        self.assertEqual(self.lookup(self.a, "ab").status_code, 422)
        self.assertEqual(self.lookup(self.a, "invalid name").status_code, 422)
        with db() as c:
            c.execute(
                "UPDATE users SET verified_at=NULL WHERE user_id=%s", (self.b[0],)
            )
        self.assertEqual(self.lookup(self.a, self.b[1]).status_code, 404)

    def test_block_hides_both_profiles(self):
        with db() as c:
            c.execute(
                "INSERT INTO blocks(blocker_id,blocked_id) VALUES(%s,%s)",
                (self.a[0], self.b[0]),
            )
        for viewer, target in [(self.a, self.b), (self.b, self.a)]:
            result = self.lookup(viewer, target[1])
            self.assertEqual(result.status_code, 404)
            self.assertEqual(result.json(), {"detail": "Player unavailable."})
