import os
import unittest

from fastapi.testclient import TestClient
from backend.api import app
from backend.auth import new_session
from backend.database import db, one
from tests.live_smoke import create_player


@unittest.skipUnless(
    os.getenv("MYSQL_DATABASE", "").endswith("_test"), "Test schema required"
)
class FriendChatTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.headers = [
            {"Authorization": "Bearer " + create_player()} for _ in range(3)
        ]
        self.names = [
            self.client.get("/v1/me", headers=h).json()["name"] for h in self.headers
        ]
        self.social(0, 1, "request")
        self.social(1, 0, "accept")

    def social(self, a, b, action):
        r = self.client.post(
            "/v1/social",
            headers=self.headers[a],
            json={"username": self.names[b], "action": action},
        )
        self.assertEqual(r.status_code, 200, r.text)

    def url(self, i):
        return "/v1/messages/" + self.names[i]

    def test_persistence_unread_and_receipt_scope(self):
        r = self.client.post(
            self.url(1), json={"body": "  سلام ♟  "}, headers=self.headers[0]
        )
        mid = r.json()["id"]
        with db() as c:
            uid = one(
                c, "SELECT user_id FROM users WHERE username=%s", (self.names[1],)
            )["user_id"]
            h = {"Authorization": "Bearer " + new_session(c, uid)["token"]}

        def unread():
            return self.client.get("/v1/social", headers=h).json()["friends"][0][
                "unread"
            ]

        self.assertEqual(unread(), 1)
        self.assertEqual(
            self.client.get(self.url(0), headers=h).json()["items"][0]["body"], "سلام ♟"
        )
        for a, b, updated in [(self.headers[0], 1, 0), (h, 0, 1), (h, 0, 0)]:
            receipt = self.client.post(
                self.url(b) + "/read", json={"ids": [mid]}, headers=a
            )
            self.assertEqual(receipt.json()["updated"], updated)
        self.assertEqual(unread(), 0)
        seen = self.client.get(
            self.url(1), headers=self.headers[0], params={"after": mid}
        ).json()
        self.assertEqual(seen, {"items": [], "more": False, "seen": [mid]})

    def test_visibility_and_revocation(self):
        self.assertEqual(self.client.get(self.url(0)).status_code, 401)
        self.assertEqual(
            self.client.post(
                self.url(1), headers=self.headers[0], json={"body": " "}
            ).status_code,
            422,
        )
        self.social(0, 2, "request")
        self.assertEqual(
            self.client.get(self.url(0), headers=self.headers[2]).status_code, 403
        )
        self.social(1, 0, "remove")
        self.assertEqual(
            self.client.get(self.url(0), headers=self.headers[1]).status_code, 403
        )
        self.social(0, 1, "request")
        self.social(1, 0, "accept")
        self.social(0, 1, "block")
        for a, b in [(0, 1), (1, 0)]:
            self.assertEqual(
                self.client.post(
                    self.url(b), headers=self.headers[a], json={"body": "no"}
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.get(self.url(b), headers=self.headers[a]).status_code, 403
            )

    def test_pages_do_not_skip_or_duplicate(self):
        h = self.headers[0]
        ids = [
            self.client.post(self.url(1), headers=h, json={"body": str(i)}).json()["id"]
            for i in range(43)
        ]

        def page(**query):
            return self.client.get(self.url(1), headers=h, params=query).json()

        self.assertTrue(page()["more"])
        self.assertEqual([r["id"] for r in page()["items"]], ids[-40:])
        self.assertEqual([r["id"] for r in page(before=ids[3])["items"]], ids[:3])
        self.assertEqual([r["id"] for r in page(after=ids[40])["items"]], ids[41:])
