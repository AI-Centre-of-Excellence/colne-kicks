"""Colne Kicks: a small online shop for trainers.

A fictional business, made for an AI workshop. Run it with:
    python app.py
then open http://127.0.0.1:5000 in a browser.
"""

import os
import time
from collections import defaultdict
from datetime import datetime

from flask import Flask, g, redirect, render_template, request, session, url_for

from db import DB_PATH, connect, init_db, is_empty
from seed import seed
from shoes import condition_label, condition_note, shoe_look

app = Flask(__name__)
app.config["DATABASE"] = DB_PATH
app.secret_key = "colne-kicks-dev-key"

VAT_RATE = 0.20   # UK VAT is 20%. Our prices already include it.
DROP_LIMIT = 1    # limited releases: one pair per customer
DROP_CHECKOUT_RATE_LIMIT = 5
DROP_CHECKOUT_WINDOW_SECS = 60
_drop_checkout_attempts: dict[str, list[float]] = defaultdict(list)


def _is_drop_checkout_rate_limited(ip: str, now: float | None = None) -> bool:
    """Return True when `ip` has exceeded DROP_CHECKOUT_RATE_LIMIT in the last minute."""
    now = time.monotonic() if now is None else now
    cutoff = now - DROP_CHECKOUT_WINDOW_SECS
    recent = [t for t in _drop_checkout_attempts[ip] if t > cutoff]
    if len(recent) >= DROP_CHECKOUT_RATE_LIMIT:
        _drop_checkout_attempts[ip] = recent
        return True
    recent.append(now)
    _drop_checkout_attempts[ip] = recent
    return False


class CheckoutError(Exception):
    """Something stopped the order, e.g. not enough stock."""


# --- database -------------------------------------------------------------

def get_db():
    if "db" not in g:
        g.db = connect(app.config["DATABASE"])
    return g.db


@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def setup_database():
    """Create the tables, and add the fake shop data the first time."""
    conn = connect(app.config["DATABASE"])
    init_db(conn)
    if is_empty(conn):
        seed(conn)
    conn.close()


# --- how money and sizes are shown ----------------------------------------

@app.template_filter("money")
def money(pence):
    return f"£{pence / 100:,.2f}"


@app.template_filter("size")
def size(value):
    return f"{value:g}"


# --- how each pair looks (see shoes.py) -----------------------------------

app.jinja_env.globals["shoe_look"] = shoe_look
app.jinja_env.filters["condition"] = condition_label
app.jinja_env.filters["condition_note"] = condition_note


@app.context_processor
def shop_details():
    return {"drop_limit": DROP_LIMIT}


# --- shop rules -----------------------------------------------------------

def has_stock(product, quantity):
    """Do we have enough pairs to sell this many?"""
    return product["stock"] >= quantity


def order_totals(lines):
    """Work out the order total and the VAT inside it.

    lines is a list of (price_pence, quantity). Prices already include VAT,
    so the VAT is the part of the total that goes to HMRC.
    """
    subtotal = sum(price * quantity for price, quantity in lines)
    total = subtotal
    vat = round(total * VAT_RATE / (1 + VAT_RATE))
    return total, vat


def find_or_create_customer(conn, name, email):
    row = conn.execute("SELECT id FROM customers WHERE email = ?", (email,)).fetchone()
    if row:
        return row["id"]
    cur = conn.execute(
        "INSERT INTO customers (name, email, created_at) VALUES (?, ?, ?)",
        (name, email, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    return cur.lastrowid


def place_order(conn, name, email, basket):
    """Turn a basket {product_id: quantity} into a paid order. Returns the order id."""
    if not basket:
        raise CheckoutError("Your basket is empty.")

    lines = []
    for product_id, quantity in basket.items():
        product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            raise CheckoutError("One of the trainers in your basket no longer exists.")
        if not has_stock(product, quantity):
            raise CheckoutError(
                f"Sorry, we only have {product['stock']} of the {product['model']} "
                f"in UK {product['uk_size']:g}."
            )
        lines.append((product, quantity))

    total, vat = order_totals([(product["price_pence"], quantity) for product, quantity in lines])
    customer_id = find_or_create_customer(conn, name, email)
    cur = conn.execute(
        "INSERT INTO orders (customer_id, created_at, total_pence, vat_pence, status) VALUES (?, ?, ?, ?, 'Paid')",
        (customer_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), total, vat),
    )
    order_id = cur.lastrowid
    for product, quantity in lines:
        conn.execute(
            "INSERT INTO order_items (order_id, product_id, quantity, price_pence) VALUES (?, ?, ?, ?)",
            (order_id, product["id"], quantity, product["price_pence"]),
        )
        conn.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (quantity, product["id"]))
    conn.commit()
    return order_id


def drop_pairs_bought(conn, email):
    """How many limited-release pairs has this customer already bought?"""
    row = conn.execute(
        """SELECT COALESCE(SUM(oi.quantity), 0) AS pairs
           FROM order_items oi
           JOIN orders o    ON o.id = oi.order_id
           JOIN customers c ON c.id = o.customer_id
           JOIN products p  ON p.id = oi.product_id
           WHERE p.is_drop = 1 AND c.email = ?""",
        (email,),
    ).fetchone()
    return row["pairs"]


def place_drop_order(conn, name, email, product_id):
    """Buy one pair from a limited release."""
    if drop_pairs_bought(conn, email) >= DROP_LIMIT:
        raise CheckoutError("Sorry, this drop is limited to one pair per customer.")
    return place_order(conn, name, email, {product_id: 1})


# --- customer pages -------------------------------------------------------

@app.route("/")
def home():
    db = get_db()
    new_in = db.execute(
        "SELECT * FROM products WHERE is_drop = 0 AND stock > 0 ORDER BY id DESC LIMIT 4"
    ).fetchall()
    trending = db.execute(
        """SELECT p.*, SUM(oi.quantity) AS sold
           FROM order_items oi
           JOIN orders o   ON o.id = oi.order_id
           JOIN products p ON p.id = oi.product_id
           WHERE p.is_drop = 0 AND p.stock > 0
             AND o.created_at >= datetime('now', 'localtime', '-7 days')
           GROUP BY p.id
           ORDER BY sold DESC, p.id
           LIMIT 4"""
    ).fetchall()
    return render_template("home.html", drop=drop_summary(db), new_in=new_in, trending=trending)


@app.route("/shop")
def catalogue():
    products = get_db().execute(
        "SELECT * FROM products WHERE is_drop = 0 ORDER BY brand, model, uk_size"
    ).fetchall()
    return render_template("catalogue.html", products=products)


@app.route("/product/<int:product_id>")
def product_page(product_id):
    product = get_db().execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if product is None:
        return render_template("message.html", title="Not found", message="We could not find that pair."), 404
    return render_template("product.html", product=product)


@app.route("/basket/add/<int:product_id>", methods=["POST"])
def add_to_basket(product_id):
    basket = session.get("basket", {})
    key = str(product_id)
    basket[key] = basket.get(key, 0) + 1
    session["basket"] = basket
    return redirect(url_for("view_basket"))


@app.route("/basket")
def view_basket():
    db = get_db()
    items = []
    for product_id, quantity in session.get("basket", {}).items():
        product = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product:
            items.append((product, quantity))
    total, vat = order_totals([(p["price_pence"], q) for p, q in items])
    return render_template("basket.html", items=items, total=total, vat=vat)


@app.route("/checkout", methods=["POST"])
def checkout():
    basket = {int(k): v for k, v in session.get("basket", {}).items()}
    try:
        order_id = place_order(get_db(), request.form["name"], request.form["email"], basket)
    except CheckoutError as problem:
        return render_template("message.html", title="Checkout problem", message=str(problem)), 400
    session.pop("basket", None)
    return redirect(url_for("order_page", order_id=order_id))


@app.route("/order/<int:order_id>")
def order_page(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if order is None:
        return render_template("message.html", title="Not found", message="We could not find that order."), 404
    items = db.execute(
        """SELECT p.brand, p.model, p.colourway, p.uk_size, oi.quantity, oi.price_pence
           FROM order_items oi JOIN products p ON p.id = oi.product_id
           WHERE oi.order_id = ?""",
        (order_id,),
    ).fetchall()
    return render_template("order.html", order=order, items=items)


def drop_summary(conn):
    """The current limited release: its sizes, and how many pairs are left and sold."""
    pairs = conn.execute("SELECT * FROM products WHERE is_drop = 1 ORDER BY uk_size").fetchall()
    if not pairs:
        return None
    sold = conn.execute(
        """SELECT COALESCE(SUM(oi.quantity), 0)
           FROM order_items oi JOIN products p ON p.id = oi.product_id
           WHERE p.is_drop = 1"""
    ).fetchone()[0]
    left = sum(p["stock"] for p in pairs)
    return {"pair": pairs[0], "pairs": pairs, "left": left, "sold": sold, "total": left + sold}


@app.route("/drops")
def drops():
    return render_template("drops.html", drop=drop_summary(get_db()))


@app.route("/drops/checkout", methods=["POST"])
def drop_checkout():
    client_ip = request.remote_addr or "unknown"
    if _is_drop_checkout_rate_limited(client_ip):
        return (
            render_template(
                "message.html",
                title="Too many requests",
                message="Too many drop checkout attempts. Please wait a minute and try again.",
            ),
            429,
        )
    try:
        order_id = place_drop_order(
            get_db(), request.form["name"], request.form["email"], int(request.form["product_id"])
        )
    except CheckoutError as problem:
        return render_template("message.html", title="Drop checkout problem", message=str(problem)), 400
    return redirect(url_for("order_page", order_id=order_id))


# --- staff pages ----------------------------------------------------------
# WARNING: this login is deliberately weak, for the security session.
# Do not copy it into a real project.

@app.route("/staff/login", methods=["GET", "POST"])
def staff_login():
    error = None
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        query = f"SELECT * FROM staff WHERE username = '{username}' AND password = '{password}'"
        user = get_db().execute(query).fetchone()
        if user:
            session["staff"] = user["username"]
            return redirect(url_for("dashboard"))
        error = "Wrong username or password."
    return render_template("staff_login.html", error=error)


@app.route("/staff/logout")
def staff_logout():
    session.pop("staff", None)
    return redirect(url_for("catalogue"))


@app.route("/staff")
def dashboard():
    if "staff" not in session:
        return redirect(url_for("staff_login"))
    db = get_db()
    orders = db.execute(
        """SELECT o.id, o.created_at, o.total_pence, o.status, c.name
           FROM orders o JOIN customers c ON c.id = o.customer_id
           ORDER BY o.created_at DESC LIMIT 15"""
    ).fetchall()
    stats = db.execute(
        """SELECT COUNT(*) AS orders, COALESCE(SUM(total_pence), 0) AS revenue
           FROM orders WHERE created_at >= datetime('now', 'localtime', '-30 days')"""
    ).fetchone()
    stock = db.execute("SELECT * FROM products ORDER BY brand, model, uk_size").fetchall()
    queue = db.execute("SELECT * FROM products WHERE authenticated = 0 ORDER BY id").fetchall()
    return render_template("dashboard.html", orders=orders, stats=stats, stock=stock, queue=queue)


if __name__ == "__main__":
    setup_database()
    app.run(port=int(os.environ.get("PORT", 5000)), debug=True)
