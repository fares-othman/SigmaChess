"""Migration tests use unique disposable schemas on the configured MySQL test server."""

import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import app
from backend.database import db, one
from backend.upgrade import upgrade


@unittest.skipUnless(
    os.getenv("MYSQL_DATABASE", "").endswith("_test"), "Test schema required"
)
class UpgradeTest(unittest.TestCase):
    def setUp(self):
        self.name = "sigma_upgrade_" + secrets.token_hex(8) + "_test"
        with db() as c:
            c.execute(f"CREATE DATABASE `{self.name}` CHARACTER SET utf8mb4")
        self.addCleanup(self.remove_schema)
        env = patch.dict(os.environ, MYSQL_DATABASE=self.name)
        env.start()
        self.addCleanup(env.stop)

    def remove_schema(self):
        with db() as c:
            c.execute(f"DROP DATABASE `{self.name}`")

    def legacy(self):
        with db() as c:
            for name, cols in {
                "users": "username VARCHAR(32),user_id BIGINT",
                "games": "game_id CHAR(36),state VARCHAR(16)",
                "game_seats": "game_id CHAR(36),user_id BIGINT,UNIQUE(game_id,user_id)",
                "notifications": "notification_id BIGINT,user_id BIGINT,title VARCHAR(255),body TEXT,read_at DATETIME(3)",
                "match_queue": "user_id BIGINT",
                "challenges": "challenge_id BIGINT,sender_id BIGINT,recipient_id BIGINT,time_control_id BIGINT,status VARCHAR(20),game_id CHAR(36)",
            }.items():
                c.execute(f"CREATE TABLE {name} ({cols})")
            c.execute("INSERT INTO challenges VALUES (7,1,2,3,'pending',NULL)")

    def test_boot_preserves_rows_and_repeat_needs_no_ddl(self):
        self.legacy()
        with db() as c:
            c.execute("INSERT INTO notifications VALUES(1,2,'Old','Saved',NULL)")
        with TestClient(app) as client:
            self.assertEqual(client.get("/v1/time-controls").status_code, 200)
        with db() as c:
            self.assertEqual(
                one(c, "SELECT body,created_at FROM notifications"),
                {"body": "Saved", "created_at": None},
            )
            row = one(
                c,
                "SELECT challenge_id,rated,expires_at<=NOW(3) AS expired FROM challenges",
            )
            self.assertEqual(row, dict(challenge_id=7, rated=0, expired=1))
            c.execute("UPDATE challenges SET rated=1,expires_at=NOW(3)+INTERVAL 1 DAY")
        with patch("backend.upgrade.apply_file", side_effect=AssertionError):
            self.assertEqual(upgrade(), [])
        with db() as c:
            self.assertEqual(
                one(c, "SELECT rated,expires_at>NOW(3) AS active FROM challenges"),
                dict(rated=1, active=1),
            )

    def test_two_workers_resume_interrupted_003(self):
        self.legacy()
        with db() as c:
            c.execute(
                "ALTER TABLE challenges ADD COLUMN rated BOOLEAN NOT NULL DEFAULT FALSE"
            )
            c.execute("UPDATE challenges SET rated=1")
        with ThreadPoolExecutor(max_workers=2) as pool:
            applied = list(pool.map(lambda _: upgrade(), range(2)))
        self.assertCountEqual(
            applied,
            [
                [],
                [
                    "002_google_handoff.sql",
                    "003_direct_challenges.sql",
                    "004_game_chat.sql",
                    "005_notification_time.sql",
                    "006_avatar.sql",
                ],
            ],
        )
        with db() as c:
            self.assertEqual(one(c, "SELECT rated FROM challenges")["rated"], 1)

    def test_unrelated_schema_is_not_bootstrapped(self):
        with self.assertRaisesRegex(RuntimeError, "Expected a Sigma"):
            upgrade()
        with db() as c:
            c.execute("SHOW TABLES")
            self.assertFalse(c.fetchall())

    def test_incompatible_column_stops_startup(self):
        self.legacy()
        with db() as c:
            c.execute("ALTER TABLE challenges ADD rated TEXT")
        with self.assertRaisesRegex(RuntimeError, "Incompatible challenges.rated"):
            with TestClient(app):
                self.fail("Unexpected startup")
