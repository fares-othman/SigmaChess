"""Run on a disposable, initialized schema ending in _test."""

from concurrent.futures import ThreadPoolExecutor
import os
import secrets
from unittest import TestCase, skipUnless
from unittest.mock import patch

from fastapi.testclient import TestClient
import pymysql

from server.api import app
from server.database import db, one
from server.rules import CONTROLS


@skipUnless(
    os.getenv("MYSQL_DATABASE", "").endswith("_test"),
    "Requires dedicated MySQL _test database",
)
class MySQLIntegration(TestCase):
    def setUp(self):
        self.api = TestClient(app)
        self.codes = {}
        for p in [
            patch.dict(os.environ, CODE_SECRET=secrets.token_hex(32)),
            patch(
                "server.auth.deliver",
                lambda email, code, purpose: self.codes.update({email: code}),
            ),
        ]:
            p.start()
            self.addCleanup(p.stop)
        self.suffix = secrets.token_hex(6)

    def post(self, path, payload, actor=None, status=200):
        r = self.api.post("/v1/" + path, json=payload, headers=actor or {})
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def register(self, tag, **options):
        user = tag + self.suffix
        req = dict(
            username=user,
            email=user + "@example.org",
            firstName="فارس",
            lastName="Test",
            password="only-in-test-123",
            birthDate="2005-03-07",
            country="Egypt",
            **options,
        )
        self.post("auth/register", req, status=201)
        return req

    def verify(self, req):
        email = req["email"]
        token = self.post("auth/verify", dict(email=email, code=self.codes[email]))[
            "token"
        ]
        return {"Authorization": "Bearer " + token}

    def account(self, tag):
        return self.verify(self.register(tag))

    def get(self, path, actor, status=200):
        r = self.api.get("/v1/" + path, headers=actor)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def test_database(self):
        with db() as c:
            self.assertTrue(one(c, "SELECT VERSION() AS v")["v"].startswith("8.4."))
            c.execute("SELECT * FROM time_controls ORDER BY time_control_id")
            self.assertEqual(
                [
                    (r["initial_seconds"] * 1000, int(r["increment_seconds"] * 1000))
                    for r in c.fetchall()
                ],
                [(r["initialMs"], r["incrementMs"]) for r in CONTROLS],
            )
            self.assertEqual(
                one(
                    c,
                    """SELECT COUNT(*) n FROM information_schema.tables
                WHERE table_schema=database() AND table_type='BASE TABLE'""",
                )["n"],
                25,
            )
            self.assertEqual(
                one(
                    c,
                    "SELECT COUNT(*) n FROM information_schema.views WHERE table_schema=database()",
                )["n"],
                10,
            )

    def test_credentials(self):
        req = self.register("auth")
        self.post("auth/register", req, status=409)
        login = dict(login=req["username"], password=req["password"])
        self.post("auth/login", login, status=401)
        email = req["email"]
        code = self.codes[email]
        self.post(
            "auth/verify",
            dict(email=email, code="000000" if code != "000000" else "111111"),
            status=400,
        )
        h = self.verify(req)
        self.post("auth/verify", dict(email=email, code=code), status=400)
        profile = self.get("me", h)
        self.assertEqual(profile["first_name"], "فارس")
        self.assertEqual(list(profile["ratings"].values()), [1000] * 6)
        self.post("auth/login", login)
        self.post("auth/resend", dict(email=email, purpose="reset"))
        self.post(
            "auth/reset",
            dict(email=email, code=self.codes[email], password="new-password-123"),
        )
        self.get("me", h, 401)
        self.post("auth/login", login, status=401)
        h = {
            "Authorization": "Bearer "
            + self.post("auth/login", dict(login=email, password="new-password-123"))[
                "token"
            ]
        }
        notices = self.get("notifications", h)
        self.assertEqual(notices["unread"], 2)
        self.assertEqual(notices["items"][0]["body"], "Your password was changed.")
        self.post("auth/logout", {}, h)
        self.get("me", h, 401)

    def test_system_inbox_scope_and_pagination(self):
        a, b = self.account("ia"), self.account("ib")
        self.get("notifications", None, 401)
        first = self.get("notifications", a)
        self.assertEqual(first["unread"], 1)
        welcome = first["items"][0]
        self.assertEqual(welcome["title"], "Welcome to Sigma Chess")
        self.assertTrue(welcome["created_at"])
        self.assertIsNone(welcome["read_at"])
        path = f"notifications/{welcome['id']}/read"
        self.post(path, {}, b, 404)
        self.assertEqual(self.get("me", a)["unreadNotifications"], 1)
        for _ in range(2):
            self.post(path, {}, a)
        self.assertEqual(self.get("me", a)["unreadNotifications"], 0)
        self.assertEqual(self.get("me", b)["unreadNotifications"], 1)
        with db() as c:
            c.executemany(
                """INSERT INTO notifications(user_id,title,body,created_at)
                   SELECT user_id,'Account update',%s,NOW(3) FROM notifications
                   WHERE notification_id=%s""",
                [(str(i), welcome["id"]) for i in range(21)],
            )
        page = self.get("notifications", a)
        self.assertEqual(len(page["items"]), 20)
        self.assertEqual(page["unread"], 21)
        self.assertTrue(page["more"])
        before = page["items"][-1]["id"]
        older = self.get(f"notifications?before={before}", a)
        self.assertFalse(older["more"])
        self.assertEqual(len(older["items"]), 2)
        self.assertTrue(older["items"][-1]["read_at"])
        self.assertEqual(len(self.get("notifications", b)["items"]), 1)
        self.get("notifications?before=0", a, 422)

    def test_signed_in_password(self):
        req = self.register("pro")
        a = self.verify(req)
        login = {"login": req["username"], "password": req["password"]}
        b = {"Authorization": "Bearer " + self.post("auth/login", login)["token"]}
        other = self.account("second")
        email = req["email"]
        root = "account/password/"
        self.post(root + "send", {}, None, 401)
        self.post("auth/resend", dict(email=email, purpose="reset"))
        recovery = self.codes[email]
        sent = self.post(root + "send", {}, a)
        self.assertTrue(sent["sent"])
        self.assertNotIn(req["username"], sent["email"])
        self.assertFalse(self.post(root + "send", {}, a)["sent"])
        code = self.codes[email]
        self.post(root + "verify", {"code": code}, other, 400)
        grant = self.post(root + "verify", {"code": code}, a)["grant"]
        self.post(root + "verify", {"code": code}, a, 400)
        new = {"password": "brand-new-password", "grant": grant}
        for stranger in (other, b):
            self.post(root + "change", new, stranger, 400)
        self.post(root + "change", new | {"password": "short"}, a, 422)
        self.post(root + "change", new, a)
        for session in (a, b):
            self.get("me", session, 401)
        self.post(
            "auth/reset",
            dict(email=email, code=recovery, password="old-recovery-123"),
            status=400,
        )
        self.post("auth/login", login, status=401)
        fresh = {
            "Authorization": "Bearer "
            + self.post("auth/login", login | {"password": new["password"]})["token"]
        }
        self.post(root + "change", new, fresh, 400)
        self.assertEqual(
            self.get("notifications", fresh)["items"][0]["body"],
            "Your password was changed.",
        )
        self.get("me", other)

    def test_signed_in_code_limits_and_grant_expiry(self):
        req = self.register("expiry")
        a = self.verify(req)
        root = "account/password/"
        self.post(root + "send", {}, a)
        code = self.codes[req["email"]]
        for _ in range(5):
            self.post(
                root + "verify",
                {"code": "000000" if code != "000000" else "111111"},
                a,
                400,
            )
        self.post(root + "verify", {"code": code}, a, 400)

        def advance():
            with db() as c:
                c.execute(
                    """UPDATE email_codes JOIN users USING(user_id) SET created_at=NOW(3)-INTERVAL 61 SECOND
                            WHERE email=%s AND purpose='password_change'""",
                    (req["email"],),
                )

        for reason in ("resend", "expiry"):
            advance()
            self.assertTrue(self.post(root + "send", {}, a)["sent"])
            grant = self.post(root + "verify", {"code": self.codes[req["email"]]}, a)[
                "grant"
            ]
            if reason == "resend":
                advance()
                self.post(root + "send", {}, a)
            else:
                with db() as c:
                    c.execute(
                        """UPDATE email_codes JOIN users USING(user_id) SET expires_at=NOW(3)
                               WHERE email=%s AND purpose='password_grant'""",
                        (req["email"],),
                    )
            self.post(
                root + "change", {"grant": grant, "password": "never-set-123"}, a, 400
            )
        self.get("me", a)

    def test_signup_photo(self):
        from io import BytesIO
        import base64
        from PIL import Image

        stream = BytesIO()
        Image.new("RGB", (100, 80), "blue").save(stream, "JPEG")
        req = self.register("pic", photo=base64.b64encode(stream.getvalue()).decode())
        h = self.verify(req)
        photo = self.get("account", h)["photo"]
        with Image.open(BytesIO(base64.b64decode(photo))) as image:
            self.assertEqual((image.format, image.size), ("JPEG", (256, 256)))
        req.update(
            email="bad" + self.suffix + "@example.org",
            username="bad" + self.suffix,
            photo="invalid",
        )
        self.post("auth/register", req, status=422)
        self.assertNotIn(req["email"], self.codes)
        req.pop("photo")
        self.post("auth/register", req, status=201)
        self.assertIsNone(self.get("account", self.verify(req))["photo"])

    def test_account_details_and_photo(self):
        from io import BytesIO
        from PIL import Image
        import base64

        a, b = self.account("edit"), self.account("other")
        initial = self.get("account", a)
        self.get("account", None, 401)
        body = dict(
            firstName="  علي ", lastName="Test", country="Egypt", birthDate="2004-12-01"
        )
        for invalid in [
            dict(email="new@example.org"),
            dict(username="changed"),
            dict(photo="not a photo"),
            dict(photo="dGVzdA=="),
            dict(firstName="  "),
            dict(birthDate="2999-01-01"),
        ]:
            self.post("account", body | invalid, a, 422)
        self.assertEqual(self.get("account", a), initial)
        raw = BytesIO()
        Image.new("RGB", (400, 250), "red").save(raw, "PNG")
        image = base64.b64encode(raw.getvalue()).decode()
        self.assertTrue(self.post("account", body | {"photo": image}, a)["changed"])
        current = self.get("account", a)
        self.assertEqual(current["firstName"], "علي")
        self.assertEqual(current["username"], initial["username"])
        self.assertEqual(current["email"], initial["email"])
        self.assertIsNone(self.get("account", b)["photo"])
        self.assertEqual(self.get("me", a)["photo"], current["photo"])
        public = self.get("me/history?opponent=" + initial["username"], b)["profile"]
        self.assertEqual(public["photo"], current["photo"])
        self.assertEqual(set(public), {"photo", "username", "country", "ratings"})
        with Image.open(BytesIO(base64.b64decode(current["photo"]))) as im:
            self.assertEqual((im.format, im.size), ("JPEG", (256, 256)))
        self.assertFalse(self.post("account", body, a)["changed"])
        self.assertEqual(self.get("account", a)["photo"], current["photo"])
        notices = self.get("notifications", a)
        self.assertEqual(notices["unread"], 2)
        self.assertEqual(
            notices["items"][0]["body"],
            "Your account details were successfully updated.",
        )
        self.post("account", body | {"photo": None}, a)
        self.assertIsNone(self.get("account", a)["photo"])

    def test_match(self):
        a, b, x = [self.account(t) for t in "abx"]
        payload = dict(mode="random", timeControl="2+1.5")
        q = self.post("games", payload, a)
        self.assertEqual(q["state"], "waiting")
        g = self.post("games", payload, b)
        gid = q["id"]
        path = "games/" + gid
        self.assertEqual(g["id"], gid)
        self.get(path, x, 404)
        self.post(path + "/leave", {"cancelOnly": True}, a, 409)
        self.assertEqual(self.get("me", a)["game"]["state"], "playing")
        m = dict(commandId="first", expectedPly=0, expectedVersion=0, uci="f2f3")
        self.post(path + "/moves", m, b, 409)
        self.post(path + "/moves", m | {"uci": "a1a8"}, a, 400)
        with ThreadPoolExecutor(2) as pool:
            responses = list(
                pool.map(lambda _: self.post(path + "/moves", m, a), range(2))
            )
        self.assertEqual(*responses)
        self.assertEqual(responses[0]["moves"], ["f2f3"])
        self.assertEqual(
            self.post(path + "/moves", m | {"uci": "e2e4"}, a, 409)["code"],
            "COMMAND_REUSED",
        )
        for i, uci in enumerate(["e7e5", "g2g4", "d8h4"], 1):
            cmd = dict(
                commandId="m" + str(i), expectedPly=i, expectedVersion=i, uci=uci
            )
            g = self.post(path + "/moves", cmd, b if i % 2 else a)
        self.assertEqual(
            (g["checkedKing"], g["result"], g["reason"]), ("e1", "0-1", "checkmate")
        )
        self.post(path + "/leave", {}, a)
        self.assertEqual(self.get("me", a)["ratings"]["Bullet"], 988)
        self.assertEqual(self.get("me", b)["ratings"]["Bullet"], 1012)
        with db() as c:
            self.assertEqual(
                one(c, "SELECT COUNT(*) n FROM moves WHERE game_id=%s", (gid,))["n"], 4
            )
            self.assertEqual(
                one(c, "SELECT COUNT(*) n FROM game_events WHERE game_id=%s", (gid,))[
                    "n"
                ],
                6,
            )
            with self.assertRaises(pymysql.IntegrityError):
                c.execute(
                    "INSERT INTO moves SELECT * FROM moves WHERE game_id=%s", (gid,)
                )
            with self.assertRaises(pymysql.MySQLError):
                c.execute("DELETE FROM game_seats WHERE game_id=%s", (gid,))

    def test_friend_local_ai(self):
        a, b = self.account("host"), self.account("peer")
        q = self.post("games", dict(mode="friend"), a)
        self.assertEqual(
            self.post("games", dict(mode="friend", code=q["code"]), b)["id"], q["id"]
        )
        self.post("games/" + q["id"] + "/leave", {}, a)
        self.assertEqual(self.get("me", b)["rating"], 1000)
        g = self.post("games", dict(mode="local", rated=True), a)
        self.assertFalse(g["rated"])
        path = "games/" + g["id"]
        for i, u in enumerate(["e2e4", "d7d5", "e4d5"]):
            self.post(
                path + "/moves",
                dict(uci=u, commandId=str(i), expectedPly=i, expectedVersion=i),
                a,
            )
        self.assertEqual(
            self.post(path + "/local-finish", dict(outcome="draw"), a)["result"],
            "1/2-1/2",
        )
        with patch("server.api.secrets.randbelow", return_value=1):
            g = self.post("games", dict(mode="ai"), a)
        self.assertFalse(g["myWhite"])
        self.assertEqual(g["ply"], 1)
        self.post("games/" + g["id"] + "/leave", {}, a)

    def test_hybrid_both_colors(self):
        import chess
        from tests.test_hybrid import Sample
        from server.inference import HYBRID_VERSION

        actor = self.account("pilot")
        with patch("server.inference.configured", return_value=Sample()):
            for black in (0, 1):
                with patch("server.api.secrets.randbelow", return_value=black):
                    game = self.post("games", {"mode": "ai"}, actor)
                path = "games/" + game["id"]
                self.assertEqual(game["myWhite"], not black)
                self.assertEqual(game["ply"], black)
                self.assertEqual(self.get(path, actor)["moves"], game["moves"])
                board = chess.Board()
                for m in game["moves"]:
                    board.push_uci(m)
                cmd = {
                    "expectedVersion": game["version"],
                    "expectedPly": black,
                    "commandId": "opening",
                    "uci": next(iter(board.legal_moves)).uci(),
                }
                after = self.post(path + "/moves", cmd, actor)
                self.assertEqual(after["ply"], black + 2)
                self.assertEqual(self.post(path + "/moves", cmd, actor), after)
                for m in after["moves"][black:]:
                    board.push_uci(m)
                self.assertEqual(after["fen"], board.fen())
                with db() as c:
                    row = one(
                        c,
                        "SELECT version FROM game_seats JOIN ai_models USING(model_id) WHERE game_id=%s",
                        (game["id"],),
                    )
                    self.assertEqual(row["version"], HYBRID_VERSION)
                self.post(path + "/leave", {}, actor)

    def test_rejected_opening_uses_one_recorded_fallback(self):
        from tests.test_hybrid import Sample
        from server.inference import infer

        def stale(req, models):
            return infer(req, models).model_copy(
                update={"version": req.version + 1, "bestMove": "e2e4"}
            )

        actor = self.account("stale")
        with (
            patch("server.inference.configured", return_value=Sample()),
            patch("server.api.secrets.randbelow", return_value=1),
            patch("server.inference.infer", side_effect=stale),
        ):
            g = self.post("games", {"mode": "ai"}, actor)
            path = "games/" + g["id"]
            self.assertEqual(g["moves"], ["a2a3"])
            self.assertEqual(self.get(path, actor)["ply"], 1)
            with db() as c:
                row = one(
                    c,
                    "SELECT JSON_EXTRACT(payload,'$.engineFallback') AS flag FROM game_events WHERE game_id=%s AND event_type='move.accepted'",
                    (g["id"],),
                )
                self.assertEqual(row["flag"], "true")
            self.post(path + "/leave", {}, actor)

    def test_resumable_review(self):
        from server.reviews import step
        from tests.test_hybrid import Sample

        a, b = self.account("review"), self.account("outsider")
        gid = self.post("games", {"mode": "local"}, a)["id"]
        path = "games/" + gid
        url = path + "/review"
        self.post(url, {}, a, 409)
        for i, uci in enumerate(["e2e4", "e7e5", "g1f3"]):
            self.post(
                path + "/moves",
                dict(uci=uci, commandId=str(i), expectedPly=i, expectedVersion=i),
                a,
            )
        self.post(path + "/local-finish", {"outcome": "draw"}, a)
        self.post(url, {}, b, 404)
        with patch("server.inference.configured", return_value=Sample()):
            self.assertEqual(self.post(url, {}, a)["nextPly"], 1)
            self.assertTrue(step(Sample(), gid))
            with patch("server.inference.infer", side_effect=TimeoutError):
                self.assertTrue(step(Sample(), gid))
            self.assertEqual(
                self.post(url, {}, a), {"status": "queued", "nextPly": 2, "plies": 3}
            )
            with ThreadPoolExecutor(2) as pool:
                list(pool.map(lambda _: step(Sample(), gid), range(2)))
            while step(Sample(), gid):
                pass
            self.assertEqual(self.post(url, {}, a)["status"], "done")
            self.assertFalse(step(Sample(), gid))
        with db() as c:
            c.execute(
                "SELECT position_ply FROM analysis_runs WHERE game_id=%s ORDER BY position_ply",
                (gid,),
            )
            self.assertEqual([r["position_ply"] for r in c.fetchall()], [0, 1, 2])

    def test_empty_review(self):
        from tests.test_hybrid import Sample

        a = self.account("empty")
        gid = self.post("games", {"mode": "local"}, a)["id"]
        path = "games/" + gid
        self.post(path + "/local-finish", {"outcome": "draw"}, a)
        with patch("server.inference.configured", return_value=None):
            self.post(path + "/review", {}, a, 503)
        with patch("server.inference.configured", return_value=Sample()):
            self.assertEqual(self.post(path + "/review", {}, a)["status"], "done")

    def test_timeout_and_cancel(self):
        a = self.account("timer")
        q = self.post("games", dict(mode="random"), a)
        self.assertEqual(
            self.post("games/" + q["id"] + "/leave", {}, a)["state"], "cancelled"
        )
        g = self.post("games", dict(mode="local"), a)
        with db() as c:
            c.execute("UPDATE games SET deadline=NOW(3) WHERE game_id=%s", (g["id"],))
        self.assertEqual(self.get("games/" + g["id"], a)["reason"], "timeout")

    def test_rollback(self):
        with self.assertRaises(RuntimeError):
            with db() as c:
                c.execute(
                    "INSERT INTO ai_models(name,version) VALUES('test',%s)",
                    (self.suffix,),
                )
                raise RuntimeError()
        with db() as c:
            self.assertIsNone(
                one(c, "SELECT * FROM ai_models WHERE version=%s", (self.suffix,))
            )

    def test_socket_and_history(self):
        from starlette.websockets import WebSocketDisconnect

        a, b, other = [self.account(t) for t in ("stream", "peer", "watch")]
        pending = self.post("games", dict(mode="friend"), a)
        path = "games/" + pending["id"]
        url = "/v1/" + path + "/live"

        def login(ws, h):
            ws.send_json({"token": h["Authorization"].split()[1]})
            return ws.receive_json()["game"]

        with self.api.websocket_connect(url) as ws:
            self.assertEqual(login(ws, a)["state"], "waiting")
            self.post("games", dict(mode="friend", code=pending["code"]), b)
            self.assertEqual(ws.receive_json()["game"]["state"], "playing")
            ws.send_text("ping")
            self.assertEqual(ws.receive_text(), "pong")
        with self.api.websocket_connect(url) as ws:
            with self.assertRaises(WebSocketDisconnect):
                login(ws, other)
        self.post(
            path + "/moves",
            dict(expectedPly=0, expectedVersion=0, uci="e2e4", commandId="m1"),
            a,
        )
        with self.api.websocket_connect(url) as ws:
            self.assertEqual(login(ws, b)["moves"], ["e2e4"])
            self.post(path + "/draw", dict(action="offer", expectedVersion=1), a)
            self.assertEqual(ws.receive_json()["game"]["drawBy"], "white")
            self.post(path + "/draw", dict(action="accept", expectedVersion=2), a, 409)
            self.post(path + "/draw", dict(action="accept", expectedVersion=2), b)
            self.assertEqual(ws.receive_json()["game"]["result"], "1/2-1/2")
        self.assertEqual(self.get("me/history", a)["items"][0]["id"], pending["id"])
        self.assertEqual(self.get("me/history", other)["items"], [])
        self.assertEqual(self.get(path + "/moves", a)["items"][0]["san"], "e4")
        self.get(path + "/moves", other, 404)

    def test_intended_claim_does_not_play_the_move(self):
        a = self.account("announced")
        game = self.post("games", dict(mode="local"), a)
        path = "games/" + game["id"]
        for i, uci in enumerate("g1f3 g8f6 f3g1 f6g8 g1f3 g8f6 f3g1".split()):
            game = self.post(
                path + "/moves",
                dict(expectedPly=i, expectedVersion=i, commandId=str(i), uci=uci),
                a,
            )
        self.assertFalse(game["canClaim"])
        self.assertEqual(game["claimMoves"], ["f6g8"])
        for move in ("0000", "f6f8", "a7a6"):
            self.post(
                path + "/draw",
                dict(action="claim", expectedVersion=7, intendedMove=move),
                a,
                409,
            )
        self.post(
            path + "/draw",
            dict(action="claim", expectedVersion=6, intendedMove="f6g8"),
            a,
            409,
        )
        end = self.post(
            path + "/draw",
            dict(action="claim", expectedVersion=7, intendedMove="f6g8"),
            a,
        )
        self.assertEqual(
            (end["reason"], end["ply"], end["fen"]), ("threefold", 7, game["fen"])
        )
        self.assertEqual(end["claimMoves"], [])

    def test_draw_accept_and_resign_only_finish_once(self):
        from threading import Barrier

        a, b = self.account("draw"), self.account("resign")
        g = self.post("games", dict(mode="friend"), a)
        self.post("games", dict(mode="friend", code=g["code"]), b)
        path = "games/" + g["id"]
        self.post(path + "/draw", dict(action="offer", expectedVersion=0), a)
        ready = Barrier(2)

        def run(accept):
            ready.wait(timeout=5)
            if accept:
                return self.api.post(
                    "/v1/" + path + "/draw",
                    json=dict(action="accept", expectedVersion=1),
                    headers=b,
                ).status_code
            return self.api.post(
                "/v1/" + path + "/leave", json={}, headers=a
            ).status_code

        with ThreadPoolExecutor(2) as pool:
            accept, resign = pool.map(run, [True, False])
        self.assertIn(accept, (200, 409))
        self.assertEqual(resign, 200)
        end = self.get(path, a)
        self.assertEqual(end["reason"], "agreement" if accept == 200 else "resign")
        with db() as c:
            self.assertEqual(
                one(
                    c,
                    "SELECT COUNT(*) AS n FROM game_events WHERE game_id=%s AND event_type='game.finished'",
                    (g["id"],),
                )["n"],
                1,
            )

    def test_claim(self):
        a = self.account("repeat")
        g = self.post("games", dict(mode="local"), a)
        path = "games/" + g["id"]
        for i, uci in enumerate("g1f3 g8f6 f3g1 f6g8".split() * 2):
            g = self.post(
                path + "/moves",
                dict(expectedPly=i, expectedVersion=i, uci=uci, commandId=str(i)),
                a,
            )
        self.assertTrue(g["canClaim"])
        self.assertEqual(
            self.post(path + "/draw", dict(action="claim", expectedVersion=8), a)[
                "reason"
            ],
            "threefold",
        )

    def test_code_expiry_resend_and_attempt_limit(self):
        req = self.register("resend")
        email = req["email"]
        old = self.codes[email]
        self.post("auth/resend", dict(email=email))
        self.assertEqual(old, self.codes[email])
        with db() as c:
            c.execute(
                """UPDATE email_codes ec JOIN users u USING(user_id)
                       SET ec.expires_at=NOW(3),ec.created_at=NOW(3)-INTERVAL 61 SECOND
                       WHERE u.email=%s""",
                (email,),
            )
        self.post("auth/verify", dict(email=email, code=old), status=400)
        self.post("auth/resend", dict(email=email))
        code = self.codes[email]
        for _ in range(5):
            self.post(
                "auth/verify",
                dict(email=email, code="123456" if code != "123456" else "234567"),
                status=400,
            )
        self.post("auth/verify", dict(email=email, code=code), status=400)

    def test_seat_guards(self):
        from uuid import uuid4

        gid = str(uuid4())
        with self.assertRaises(RuntimeError):
            with db() as c:
                c.execute(
                    """INSERT INTO games(game_id,time_control_id,mode,rated,initial_fen,
                          started_at,result,turn_started_at,deadline) VALUES(%s,1,'local',0,
                          'fixture',NOW(),'*',NOW(),NOW()+INTERVAL 1 MINUTE)""",
                    (gid,),
                )
                with self.assertRaises(pymysql.MySQLError):
                    c.execute(
                        "UPDATE games SET state='playing' WHERE game_id=%s", (gid,)
                    )
                with self.assertRaises(pymysql.MySQLError):
                    c.execute(
                        """INSERT INTO game_seats(game_id,color,seat_type,clock_ms)
                               VALUES(%s,'white','guest',5000)""",
                        (gid,),
                    )
                raise RuntimeError("Discard test fixture")

    def test_disconnected_timeout(self):
        from server.deadlines import settle_due

        a, b = self.account("gone"), self.account("away")
        g = self.post("games", dict(mode="random", timeControl="3+0"), a)
        self.post("games", dict(mode="random", timeControl="3+0"), b)
        with db() as c:
            c.execute("UPDATE games SET deadline=NOW(3) WHERE game_id=%s", (g["id"],))
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: settle_due(), range(2)))
        with db() as c:
            self.assertEqual(
                one(c, "SELECT result FROM games WHERE game_id=%s", (g["id"],))[
                    "result"
                ],
                "0-1",
            )
            self.assertEqual(
                one(
                    c,
                    "SELECT COUNT(*) n FROM game_events WHERE game_id=%s AND event_type='game.finished'",
                    (g["id"],),
                )["n"],
                1,
            )
        self.assertEqual(self.get("me", a)["ratings"]["Blitz"], 988)
        self.assertEqual(self.get("me", b)["ratings"]["Blitz"], 1012)

    def test_google_exchange(self):
        from server.google_login import save_identity
        from server.auth import digest
        from fastapi import HTTPException

        v = secrets.token_hex(32)
        email = "google" + self.suffix + "@example.org"
        claims = dict(sub="101" + self.suffix, email=email, email_verified=True)
        with self.assertRaises(HTTPException):
            save_identity(digest(v).hex(), claims | dict(email_verified=False))
        profile = dict(
            username="g" + self.suffix,
            email=email,
            password="strong-test-pw",
            firstName="Sigma",
            lastName="Chess",
            birthDate="2001-01-01",
            country="EG",
        )
        path = "auth/google/exchange"
        with patch.object(app.state, "google", object()):
            params = dict(verifier=v, proof=save_identity(digest(v).hex(), claims))
            self.assertTrue(self.post(path, params)["profileRequired"])
            self.post(path, params | dict(verifier=secrets.token_hex(32)), status=400)
            self.post(
                path,
                params | dict(profile=profile | dict(email="different@example.org")),
                status=400,
            )
            self.assertTrue(
                self.post(path, params | dict(profile=profile))["verificationRequired"]
            )
            self.post(path, params, status=400)
            self.verify(profile)
            v = secrets.token_hex(32)
            params = dict(verifier=v, proof=save_identity(digest(v).hex(), claims))
            self.assertIn("token", self.post(path, params))
            self.post(path, params, status=400)
            acct = self.register("existing")
            self.verify(acct)
            v = secrets.token_hex(32)
            other = claims | dict(sub="102" + self.suffix, email=acct["email"])
            params = dict(verifier=v, proof=save_identity(digest(v).hex(), other))
            self.assertTrue(self.post(path, params)["passwordRequired"])
            self.post(path, params | dict(password="wrong"), status=401)
            self.assertIn(
                "token", self.post(path, params | dict(password=acct["password"]))
            )

    def test_browser_handoff(self):
        from fastapi import FastAPI
        from fastapi.responses import RedirectResponse
        from unittest.mock import AsyncMock
        from server.google_login import configure
        from server.auth import digest
        import re

        site = FastAPI()
        with patch.dict(
            os.environ,
            GOOGLE_CLIENT_ID="test",
            GOOGLE_CLIENT_SECRET="placeholder",
            GOOGLE_REDIRECT_URI="https://example.org/v1/auth/google/callback",
            GOOGLE_COOKIE_SECRET=secrets.token_hex(32),
        ):
            configure(site)
            provider = site.state.google
            provider.authorize_redirect = AsyncMock(
                return_value=RedirectResponse("https://example.org/consent")
            )
            provider.authorize_access_token = AsyncMock(
                return_value={
                    "userinfo": dict(
                        sub="test" + self.suffix,
                        email=self.suffix + "@example.org",
                        email_verified=True,
                    )
                }
            )
            v = secrets.token_hex(32)
            with TestClient(site, base_url="https://example.org") as browser:
                prefix = "/v1/auth/google/"
                self.assertEqual(browser.get(prefix + "callback").status_code, 400)
                self.assertEqual(
                    browser.get(
                        prefix + "start?challenge=" + digest(v).hex(),
                        follow_redirects=False,
                    ).status_code,
                    307,
                )
                callback = browser.get(prefix + "callback")
                self.assertEqual(callback.headers["cache-control"], "no-store")
                code = re.search(r"[a-f0-9]{16}", callback.text).group()
                self.assertTrue(
                    browser.post(
                        prefix + "exchange", json={"verifier": v, "proof": code}
                    ).json()["profileRequired"]
                )
                self.assertEqual(browser.get(prefix + "callback").status_code, 400)
