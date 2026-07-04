import sqlite3
from pathlib import Path
from flask import g

DB_PATH = Path(__file__).parent / "erp.db"


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_app(app):
    app.teardown_appcontext(close_db)


def get_business_profile(conn):
    return conn.execute("SELECT * FROM business_profile WHERE id = 1").fetchone()
