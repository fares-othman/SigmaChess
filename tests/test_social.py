"""Run only against disposable MySQL test schemas."""

import os
import unittest
from fastapi.testclient import TestClient
from server.api import app
from server.database import db, one
from tests.live_smoke import create_player


@unittest.skipUnless(
    os.getenv("MYSQL_DATABASE", "").endswith("_test"), "Test schema required"
)
class SocialTest(unittest.TestCase):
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

    def change(self, actor, target, action, code=200, reason=""):
        return self.post(
            actor,
            "social",
            dict(action=action, username=self.names[target], reason=reason),
            code,
        )

    def listing(self, who, q=""):
        return self.client.get(
            "/v1/social", headers=self.headers[who], params={"q": q}
        ).json()

    def connect(self):
        self.change(0, 1, "request")
        self.change(1, 0, "accept")

    def test_relationship_permissions(self):
        self.assertEqual(self.client.get("/v1/social").status_code, 401)
        self.assertEqual(
            self.listing(0, self.names[1])["matches"],
            [{"username": self.names[1], "country": "EG"}],
        )
        self.change(0, 0, "request", 404)
        self.change(0, 1, "request")
        self.change(1, 0, "request", 409)
        self.change(0, 1, "accept", 409)
        self.change(1, 0, "cancel", 409)
        self.change(2, 1, "accept", 409)
        self.assertEqual(self.listing(1)["incoming"][0]["username"], self.names[0])
        self.change(0, 1, "cancel")
        self.change(0, 1, "request")
        self.change(1, 0, "decline")
        self.connect()
        self.assertEqual(self.listing(1)["friends"][0]["username"], self.names[0])
        self.change(0, 1, "remove")
        self.assertFalse(self.listing(1)["friends"])

    def test_block_and_report(self):
        self.connect()
        self.change(0, 1, "block")
        self.change(0, 1, "block")
        self.assertFalse(self.listing(0)["friends"])
        self.assertFalse(self.listing(1, self.names[0])["matches"])
        self.change(1, 0, "unblock")
        self.change(1, 0, "request", 404)
        self.change(0, 1, "report", 422, " ")
        self.change(0, 1, "report", reason="  إساءة  ")
        with db() as c:
            row = one(
                c,
                "SELECT reason,status FROM reports r JOIN users u ON u.user_id=r.reporter_id WHERE u.username=%s",
                (self.names[0],),
            )
            self.assertEqual(row, dict(reason="إساءة", status="pending"))
        self.change(0, 1, "unblock")
        self.assertFalse(self.listing(1)["friends"])
        self.change(1, 0, "request")

    def test_block_excludes_codes_and_random_pairing(self):
        self.change(1, 0, "block")
        a = self.post(0, "games", {"mode": "friend"})
        self.post(1, "games", {"mode": "friend", "code": a["code"]}, 404)
        self.post(0, "games/" + a["id"] + "/leave", {"cancelOnly": True})
        options = {"mode": "random", "timeControl": "2+1.5", "rated": False}
        a, b = [self.post(i, "games", options) for i in (0, 1)]
        self.assertEqual((a["state"], b["state"]), ("waiting", "waiting"))
        for i, g in enumerate((a, b)):
            self.post(i, "games/" + g["id"] + "/leave", {"cancelOnly": True})
