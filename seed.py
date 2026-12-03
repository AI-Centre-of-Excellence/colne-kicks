"""Fill the database with fake data for the workshop.

Everything here is made up: the trainers, the customers and the orders.
Order dates are worked out from today, so "yesterday" always has sales.

Run on its own to start again with fresh data:
    python seed.py
"""

import os
import random
from datetime import datetime, timedelta

from db import DB_PATH, connect, init_db

# brand, model, colourway, price in pounds (VAT included)
TRAINERS = [
    ("Nike", "Air Max 90", "Triple White", 130),
    ("Nike", "Air Max 1", "Anniversary Red", 145),
    ("Nike", "Air Force 1", "White on White", 110),
    ("Nike", "Dunk Low", "Panda", 120),
    ("Nike", "Dunk Low", "Grey Fog", 125),
    ("Nike", "Air Jordan 1 Mid", "Chicago Black Toe", 160),
    ("Nike", "Blazer Mid '77", "Vintage White", 90),
    ("Adidas", "Samba OG", "Cloud White", 100),
    ("Adidas", "Gazelle", "Collegiate Green", 95),
    ("Adidas", "Campus 00s", "Core Black", 105),
    ("Adidas", "Forum Low", "Blue Thread", 90),
    ("Adidas", "Stan Smith", "Green Heel", 85),
    ("Adidas", "Ultraboost 1.0", "Core Black", 170),
    ("New Balance", "550", "White Green", 120),
    ("New Balance", "2002R", "Protection Pack Rain Cloud", 150),
    ("New Balance", "990v6", "Grey", 210),
    ("New Balance", "9060", "Sea Salt", 155),
    ("New Balance", "530", "Silver Navy", 95),
    ("Asics", "Gel-Kayano 14", "Cream Pure Silver", 140),
    ("Asics", "Gel-1130", "White Clay Canyon", 110),
    ("Asics", "Gel-NYC", "Graphite Grey", 135),
    ("Asics", "GT-2160", "Oyster Grey", 125),
]

SIZES = [6, 6.5, 7, 7.5, 8, 8.5, 9, 9.5, 10, 10.5, 11, 12]
CONDITIONS = ["New", "New", "New", "Like new", "Used"]

# The next limited release. One pair per customer.
DROP = ("Nike", "Dunk Low", "Colne Blue (Limited)", 140)
DROP_SIZES = [7, 8, 9, 10]

CUSTOMERS = [
    ("Amira Hassan", "Colchester"), ("Ben Carter", "Colchester"), ("Chloe Evans", "Wivenhoe"),
    ("Daniel Osei", "Colchester"), ("Ella Thompson", "Tiptree"), ("Finn O'Brien", "Colchester"),
    ("Grace Liu", "Witham"), ("Harry Patel", "Colchester"), ("Isla Morgan", "Brightlingsea"),
    ("Jade Okafor", "Colchester"), ("Kai Robinson", "Ipswich"), ("Lily Walsh", "Colchester"),
    ("Mason Clarke", "Clacton-on-Sea"), ("Nia Williams", "Colchester"), ("Oscar Reid", "Halstead"),
    ("Priya Shah", "Colchester"), ("Reuben Ali", "Chelmsford"), ("Sophie Turner", "Colchester"),
    ("Theo Barnes", "Manningtree"), ("Uma Nowak", "Colchester"), ("Victor Mensah", "Coggeshall"),
    ("Willow Hughes", "Colchester"), ("Yusuf Khan", "Harwich"), ("Zara Bennett", "Colchester"),
    ("Leo Fraser", "Frinton-on-Sea"),
]

STAFF = [
    ("admin", "admin123"),
    ("sam", "kicks2026"),
]

ORDER_DAYS = 30
ORDERS_PER_DAY = 4  # 30 days x 4 = 120 orders


def email_for(name):
    first, last = name.lower().replace("'", "").split(" ", 1)
    return f"{first}.{last.replace(' ', '')}@example.com"


def vat_of(total_pence):
    """Prices include 20% VAT, so the VAT part is one sixth of the price."""
    return round(total_pence / 6)


def seed(conn, today=None):
    rng = random.Random(2026)  # same "random" data every time
    now = today or datetime.now()

    # --- products: about 40 listings, one row per size -------------------
    products = []
    for i, (brand, model, colourway, pounds) in enumerate(TRAINERS):
        sizes_listed = 1 if i % 3 == 2 else 2
        for size in sorted(rng.sample(SIZES, sizes_listed)):
            products.append((brand, model, colourway, size, pounds))
    for size in DROP_SIZES:
        products.append((*DROP[:3], size, DROP[3]))

    for i, (brand, model, colourway, size, pounds) in enumerate(products):
        is_drop = 1 if colourway == DROP[2] else 0
        condition = "New" if is_drop else rng.choice(CONDITIONS)
        stock = 6 if is_drop else rng.choice([0, 1, 1, 2, 3, 4, 5])
        price = pounds * 100 if condition == "New" else (pounds - rng.choice([10, 20, 30])) * 100
        authenticated = 1 if (is_drop or i % 7 != 3) else 0  # a few still waiting for a check
        conn.execute(
            "INSERT INTO products (brand, model, colourway, uk_size, condition, price_pence,"
            " stock, authenticated, is_drop) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (brand, model, colourway, size, condition, price, stock, authenticated, is_drop),
        )

    # --- customers -------------------------------------------------------
    for i, (name, town) in enumerate(CUSTOMERS):
        joined = now - timedelta(days=60 + i * 7)
        conn.execute(
            "INSERT INTO customers (name, email, town, created_at) VALUES (?, ?, ?, ?)",
            (name, email_for(name), town, joined.strftime("%Y-%m-%d %H:%M:%S")),
        )

    # --- orders: about 120 over the last 30 days -------------------------
    product_rows = conn.execute("SELECT id, price_pence, model FROM products WHERE is_drop = 0").fetchall()
    customer_ids = [row[0] for row in conn.execute("SELECT id FROM customers")]
    # Some customers shop far more often than others.
    weights = [8 if i < 4 else 3 if i < 10 else 1 for i in range(len(customer_ids))]

    # Yesterday has one clear best seller: 3 pairs of one listing, 1 pair of three other models.
    star = rng.choice(product_rows)
    others = []
    for row in rng.sample(product_rows, len(product_rows)):
        if row[2] != star[2] and row[2] not in [o[2] for o in others]:
            others.append(row)
    yesterday_baskets = [[star, others[0]], [star], [star, others[1]], [others[2]]]

    for days_ago in range(ORDER_DAYS - 1, -1, -1):  # the last 30 days, including today
        day = (now - timedelta(days=days_ago)).date()
        day_start = datetime(day.year, day.month, day.day)
        for n in range(ORDERS_PER_DAY):
            when = datetime(day.year, day.month, day.day, rng.randint(9, 19), rng.randint(0, 59), rng.randint(0, 59))
            # No orders in the future, and each order stays on its own day.
            when = max(day_start, min(when, now - timedelta(minutes=rng.randint(1, 30))))
            customer_id = rng.choices(customer_ids, weights)[0]
            if days_ago == 1:
                items = yesterday_baskets[n]
            else:
                items = rng.sample(product_rows, rng.choice([1, 1, 1, 2]))
            total = sum(price for _, price, _ in items)
            cur = conn.execute(
                "INSERT INTO orders (customer_id, created_at, total_pence, vat_pence, status)"
                " VALUES (?, ?, ?, ?, ?)",
                (customer_id, when.strftime("%Y-%m-%d %H:%M:%S"), total, vat_of(total),
                 "Dispatched" if days_ago > 2 else "Paid"),
            )
            for product_id, price, _ in items:
                conn.execute(
                    "INSERT INTO order_items (order_id, product_id, quantity, price_pence) VALUES (?, ?, 1, ?)",
                    (cur.lastrowid, product_id, price),
                )

    # --- staff (deliberately weak: plain-text passwords) -----------------
    conn.executemany("INSERT INTO staff (username, password) VALUES (?, ?)", STAFF)
    conn.commit()


if __name__ == "__main__":
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = connect()
    init_db(conn)
    seed(conn)
    print(f"Seeded {DB_PATH}")
