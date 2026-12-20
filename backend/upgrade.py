"""Apply the additive upgrades to an existing Sigma Chess MySQL schema."""

import logging
from pathlib import Path

from pymysql import MySQLError

from .database import db, one

LOG = logging.getLogger("uvicorn.error")
MIGRATIONS = Path(__file__).resolve().parents[1] / "database" / "migrations"
BASE = {
    "challenges": {
        "challenge_id",
        "sender_id",
        "recipient_id",
        "time_control_id",
        "status",
        "game_id",
    },
    "users": {"username", "user_id"},
    "games": {"game_id", "state"},
    "game_seats": {"game_id", "user_id"},
    "match_queue": {"user_id"},
    "notifications": {"user_id", "notification_id", "title", "body", "read_at"},
}


def pending(c):
    c.execute("""SELECT TABLE_NAME AS tbl, COLUMN_NAME AS col, DATA_TYPE AS kind,
                 IS_NULLABLE AS nullable, DATETIME_PRECISION AS precision_value
                 FROM information_schema.columns WHERE table_schema=DATABASE()
                 AND table_name IN ('challenges','users','games','game_seats',
                                    'match_queue','google_handoffs','game_messages','notifications')""")
    tables = {}
    for row in c.fetchall():
        tables.setdefault(row["tbl"], {})[row["col"]] = row
    for table, required in BASE.items():
        if not required.issubset(tables.get(table, {})):
            raise RuntimeError(
                "Expected a Sigma Chess database. Check MYSQL_DATABASE and initialize empty schemas with database/schema.sql."
            )
    steps = []
    if "google_handoffs" not in tables:
        steps.append("002_google_handoff.sql")
    elif not {
        "challenge",
        "proof_hash",
        "google_subject",
        "email",
        "expires_at",
    }.issubset(tables["google_handoffs"]):
        raise RuntimeError(
            "Incompatible google_handoffs table. Review 002 before starting."
        )
    for name, kind in (("rated", "tinyint"), ("expires_at", "datetime")):
        row = tables["challenges"].get(name)
        if row and (
            row["kind"] != kind
            or row["nullable"] != "NO"
            or (name == "expires_at" and row["precision_value"] != 3)
        ):
            raise RuntimeError(
                f"Incompatible challenges.{name}. Review 003 before starting."
            )
    if not {"rated", "expires_at"}.issubset(tables["challenges"]):
        steps.append("003_direct_challenges.sql")
    if "game_messages" not in tables:
        steps.append("004_game_chat.sql")
    elif not {"message_id", "game_id", "sender_id", "body", "sent_at"}.issubset(
        tables["game_messages"]
    ):
        raise RuntimeError(
            "Incompatible game_messages table. Review 004 before starting."
        )
    stamp = tables["notifications"].get("created_at")
    if not stamp:
        steps.append("005_notification_time.sql")
    elif stamp["kind"] != "datetime" or stamp["precision_value"] != 3:
        raise RuntimeError(
            "Incompatible notifications.created_at. Review 005 before starting."
        )
    avatar = tables["users"].get("avatar")
    if not avatar:
        steps.append("006_avatar.sql")
    elif avatar["kind"] != "mediumblob" or avatar["nullable"] != "YES":
        raise RuntimeError("Incompatible users.avatar. Review 006 before starting.")
    return steps


def apply_file(c, name):
    # Only these versioned scripts use simple semicolon-terminated statements.
    # Never feed schema.sql (triggers and DELIMITER directives) to this reader.
    lines = (MIGRATIONS / name).read_text(encoding="utf-8").splitlines()
    sql = "\n".join(line for line in lines if not line.lstrip().startswith("--"))
    for statement in sql.split(";"):
        if statement.strip():
            c.execute(statement.strip())


def upgrade():
    with db() as c:
        if not pending(c):
            return []
        # Named locks survive implicit DDL commits. Recheck after waiting for peers.
        name = one(c, "SELECT SHA2(CONCAT('sigma-upgrade:', DATABASE()),256) AS k")["k"]
        if one(c, "SELECT GET_LOCK(%s, 60) AS acquired", (name,))["acquired"] != 1:
            raise RuntimeError("Timed out waiting for the Sigma Chess schema upgrade.")
        try:
            steps = pending(c)
            for script in steps:
                LOG.info("Applying MySQL upgrade %s", script)
                try:
                    apply_file(c, script)
                except MySQLError as exc:
                    raise RuntimeError(
                        f"MySQL upgrade {script} failed. Run python -m backend.upgrade with the migration account before restarting."
                    ) from exc
            if pending(c):
                raise RuntimeError("Incomplete MySQL upgrade. Refusing to start.")
            return steps
        finally:
            c.execute("SELECT RELEASE_LOCK(%s)", (name,))


if __name__ == "__main__":
    applied = upgrade()
    print(
        "Applied " + ", ".join(applied)
        if applied
        else "MySQL schema is current through 006."
    )
