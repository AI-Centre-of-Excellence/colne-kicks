"""Database helpers for Colne Kicks.

The shop keeps everything in one SQLite file. SQLite is a small database
that lives in a single file, so there is no database server to install.
"""

import os
import sqlite3

DB_PATH = os.environ.get("COLNE_KICKS_DB", os.path.join(os.path.dirname(__file__), "colne_kicks.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id            INTEGER PRIMARY KEY,
    brand         TEXT    NOT NULL,          -- Nike, Adidas, New Balance, Asics
    model         TEXT    NOT NULL,          -- e.g. Air Max 90
    colourway     TEXT    NOT NULL,          -- e.g. Triple White
    uk_size       REAL    NOT NULL,          -- UK size, e.g. 9.5
    condition     TEXT    NOT NULL,          -- New, Like new, Used
    price_pence   INTEGER NOT NULL,          -- price INCLUDING 20% VAT, in pence
    stock         INTEGER NOT NULL,          -- pairs we have right now
    authenticated INTEGER NOT NULL DEFAULT 0,-- 1 = checked as genuine by staff
    is_drop       INTEGER NOT NULL DEFAULT 0 -- 1 = limited release, one pair each
);

CREATE TABLE IF NOT EXISTS customers (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    email      TEXT NOT NULL UNIQUE,
    town       TEXT,
    created_at TEXT NOT NULL                 -- ISO date and time
);

CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    created_at  TEXT    NOT NULL,            -- ISO date and time
    total_pence INTEGER NOT NULL,            -- what the customer paid, VAT included
    vat_pence   INTEGER NOT NULL,            -- the VAT part of the total
    status      TEXT    NOT NULL DEFAULT 'Paid'
);

CREATE TABLE IF NOT EXISTS order_items (
    id          INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders(id),
    product_id  INTEGER NOT NULL REFERENCES products(id),
    quantity    INTEGER NOT NULL,
    price_pence INTEGER NOT NULL             -- price of one pair when it was sold
);

CREATE TABLE IF NOT EXISTS staff (
    id       INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL                   -- stored as plain text (see README)
);
"""


def connect(path=None):
    """Open the database and return rows that behave like dictionaries."""
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn):
    """Create the tables if they do not exist yet."""
    conn.executescript(SCHEMA)
    conn.commit()


def is_empty(conn):
    return conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0
