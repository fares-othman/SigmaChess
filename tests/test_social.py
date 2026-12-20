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

    def invite(self, code=200):
        return self.post(
            0,
            "challenges",
            dict(username=self.names[1], rated=True, timeControl="2+1.5"),
            code,
        )

    def test_challenge_accept_once(self):
        self.invite(403)
        self.connect()
        cid = self.invite()["id"]
        self.invite(409)
        path = f"challenges/{cid}/accept"
        self.post(0, path, {}, 404)
        self.post(2, path, {}, 404)
        self.post(1, f"challenges/{cid}/cancel", {}, 404)
        self.assertTrue(self.listing(0)["challenges"][0]["sent"])
        self.assertFalse(self.listing(1)["challenges"][0]["sent"])
        game = self.post(1, path, {})
        self.assertEqual(game["white"], self.names[0])
        self.assertEqual(game["black"], self.names[1])
        self.assertEqual(game["timeControl"], "2+1.5")
        self.assertTrue(game["rated"])
        self.assertEqual(self.listing(0)["challenges"], [])
        self.assertTrue(self.listing(0)["playing"])
        self.post(1, path, {}, 404)
        self.invite(409)
        self.post(0, "games/" + game["id"] + "/leave", {})

    def test_challenge_decline_cancel_expire_and_block(self):
        self.connect()
        for actor, action in [(1, "decline"), (0, "cancel")]:
            cid = self.invite()["id"]
            self.post(actor, f"challenges/{cid}/{action}", {})
            self.post(1, f"challenges/{cid}/accept", {}, 404)
        cid = self.invite()["id"]
        with db() as c:
            c.execute(
                "UPDATE challenges SET expires_at=NOW(3) WHERE challenge_id=%s", (cid,)
            )
        self.post(1, f"challenges/{cid}/accept", {}, 404)
        self.assertEqual(self.listing(0)["challenges"], [])
        for action in ["remove", "block"]:
            cid = self.invite()["id"]
            self.change(0, 1, action)
            self.post(1, f"challenges/{cid}/accept", {}, 404)
            self.assertEqual(self.listing(1)["challenges"], [])
            if action == "remove":
                self.connect()

    def test_simultaneous_accepts_create_one_game(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        self.connect()
        cid = self.invite()["id"]
        gate = Barrier(2)

        def accept():
            with TestClient(app) as client:
                gate.wait(timeout=10)
                return client.post(
                    f"/v1/challenges/{cid}/accept", headers=self.headers[1]
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: accept(), range(2)))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 404])
        game = next(r.json() for r in responses if r.status_code == 200)
        for h in self.headers[:2]:
            view = self.client.get("/v1/me", headers=h).json()["game"]
            self.assertEqual(view["id"], game["id"])
        self.post(1, "games/" + game["id"] + "/leave", {})

    def test_queue_cannot_be_bypassed_by_a_challenge(self):
        self.connect()
        cid = self.invite()["id"]
        pending = self.post(0, "games", {"mode": "friend"})
        self.post(1, f"challenges/{cid}/accept", {}, 409)
        self.post(0, "games/" + pending["id"] + "/leave", {"cancelOnly": True})
        accepted = self.post(1, f"challenges/{cid}/accept", {})
        self.post(0, "games/" + accepted["id"] + "/leave", {})
