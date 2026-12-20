"""Authenticated profile and head-to-head checks on a disposable MySQL schema."""

import os
import unittest

from fastapi.testclient import TestClient

from backend.api import app
from backend.database import db, one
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
        self.assertEqual(
            set(data["profile"]), {"username", "country", "ratings", "photo"}
        )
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

    def test_filtered_pages_keep_totals_and_exclude_other_players(self):
        ids = []
        for i in range(22):
            settings = {"mode": "friend", "timeControl": "3+3", "rated": i != 21}
            invitation = self.client.post("/v1/games", headers=self.a[2], json=settings)
            self.assertEqual(invitation.status_code, 200)
            game = self.client.post(
                "/v1/games",
                headers=self.b[2],
                json={**settings, "code": invitation.json()["code"]},
            ).json()
            self.assertEqual(game["state"], "playing")
            gid = game["id"]
            done = self.client.post(
                f"/v1/games/{gid}/leave", headers=self.b[2], json={}
            )
            self.assertEqual(done.json()["result"], "1-0")
            if settings["rated"]:
                ids.append(gid)
        query = {
            "opponent": self.b[1],
            "rated": "true",
            "speed": "Blitz",
            "mode": "friend",
        }

        def page(who, **extra):
            response = self.client.get(
                "/v1/me/history", headers=who[2], params={**query, **extra}
            )
            self.assertEqual(response.status_code, 200)
            return response.json()

        first = page(self.a)
        self.assertEqual(len(first["items"]), 20)
        self.assertEqual(first["record"], dict(win=21, loss=0, draw=0))
        second = page(self.a, before=first["next"])
        self.assertEqual(second["record"], first["record"])
        self.assertIsNone(second["next"])
        self.assertEqual([x["id"] for x in first["items"] + second["items"]], ids[::-1])
        self.assertEqual(len(page(self.a, rated="false")["items"]), 1)
        self.assertEqual(page(self.a, mode="random")["items"], [])
        outsider = self.account()
        self.assertEqual(page(outsider)["items"], [])
        self.assertEqual(
            self.client.get(
                f"/v1/games/{ids[0]}/moves", headers=outsider[2]
            ).status_code,
            404,
        )
