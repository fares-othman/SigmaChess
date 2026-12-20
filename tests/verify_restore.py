"""Compare disposable sigma_test and sigma_restore_test in the same MySQL instance."""

import os
from backend.database import db, one


def verify():
    if os.environ.get("MYSQL_DATABASE") != "sigma_test":
        raise RuntimeError("Set MYSQL_DATABASE=sigma_test for the restore drill.")
    with db() as c:
        c.execute("""SELECT table_name AS name FROM information_schema.tables
                     WHERE table_schema=database() AND table_type='BASE TABLE'""")
        tables = c.fetchall()
        if len(tables) != 25:
            raise RuntimeError("Expected 25 source tables")
        for table in tables:
            name = table["name"].replace("`", "``")
            c.execute(
                f"CHECKSUM TABLE sigma_test.`{name}`, sigma_restore_test.`{name}` EXTENDED"
            )
            a, b = c.fetchall()
            if a["Checksum"] is None or a["Checksum"] != b["Checksum"]:
                raise RuntimeError(f"Restore mismatch in {name}")
        for what, col, num in [
            ("views", "table_schema", 10),
            ("triggers", "trigger_schema", 4),
        ]:
            for schema in ("sigma_test", "sigma_restore_test"):
                count = one(
                    c,
                    f"SELECT COUNT(*) n FROM information_schema.{what} WHERE {col}=%s",
                    (schema,),
                )["n"]
                if count != num:
                    raise RuntimeError(f"Expected {num} {what} in {schema}")
        print("Restore OK. 25 matching checksums, 10 views, 4 triggers.")


if __name__ == "__main__":
    verify()
