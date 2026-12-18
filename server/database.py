"""One MySQL transaction per unit of work. All dates use UTC."""

from contextlib import contextmanager
import os

import pymysql
from pymysql.cursors import DictCursor


@contextmanager
def db():
    options = {}
    if os.getenv("MYSQL_SSL_CA"):
        options.update(
            ssl_ca=os.environ["MYSQL_SSL_CA"],
            ssl_verify_cert=True,
            ssl_verify_identity=True,
        )
    connection = pymysql.connect(
        host=os.environ.get("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
        cursorclass=DictCursor,
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=5,
        init_command="SET time_zone='+00:00'",
        **options,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            yield cursor
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def one(cursor, sql, params=()):
    cursor.execute(sql, params)
    return cursor.fetchone()
