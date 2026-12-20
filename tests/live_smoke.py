"""Drive the actual Dart transport against a temporary loopback Uvicorn process."""

import json
import os
import secrets
import socket
import subprocess
from threading import Thread
from time import sleep

import uvicorn
from backend.api import app
from backend.auth import new_session, CATEGORIES
from backend.database import db


def create_player():
    name = "smoke" + secrets.token_hex(6)
    with db() as c:
        from backend.auth import hasher

        c.execute(
            """INSERT INTO users(username,email,password_hash,first_name,last_name,
                     birth_date,country,verified_at) VALUES(%s,%s,%s,'Dart','Test','2000-01-01','EG',NOW())""",
            (name, name + "@example.org", hasher.hash(secrets.token_hex(32))),
        )
        uid = c.lastrowid
        c.executemany(
            "INSERT INTO ratings(user_id,category) VALUES(%s,%s)",
            [(uid, k) for k in CATEGORIES],
        )
        return new_session(c, uid)["token"]


def run():
    if not os.getenv("MYSQL_DATABASE", "").endswith("_test"):
        raise RuntimeError("Run only on a disposable _test schema")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(app, log_level="warning", ws="websockets-sansio")
        )
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                sleep(0.05)
            if not server.started:
                raise RuntimeError("No API listener")
            subprocess.run(
                ["dart", f"-DAPI_URL=http://127.0.0.1:{port}", "tool/live_smoke.dart"],
                input=json.dumps([create_player(), create_player()]),
                text=True,
                cwd="frontend",
                check=True,
                timeout=50,
            )
        finally:
            server.should_exit = True
            thread.join(5)


if __name__ == "__main__":
    run()
