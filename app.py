"""Colne Kicks: a small online shop for trainers.

A fictional business, made for an AI workshop. Run it with:
    python app.py
then open http://127.0.0.1:5000 in a browser.
"""

import os
from datetime import datetime

from flask import Flask, abort, g, redirect, render_template, request, session, url_for

from countries import COUNTRIES, EU_SIZES, UK, format_money, local_price, shoe_size, translate
from db import DB_PATH, connect, init_db, is_empty
from seed import seed
from shoes import condition_label, condition_note, shoe_look

app = Flask(__name__)
app.config["DATABASE"] = DB_PATH
app.secret_key = "colne-kicks-dev-key"

VAT_RATE = UK.vat_percent / 100   # UK VAT is 20%. Our UK prices already include it.
DROP_LIMIT = 1    # limited releases: one pair per customer


class CheckoutError(Exception):
    """Something stopped the order, e.g. not enough stock.

    It keeps the English text and its values apart, so the page can show
    the message in the customer's language.
    """

    def __init__(self, text, **values):
        super().__init__(text.format(**values))
        self.text = text
        self.values = values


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


# --- the customer's country (see countries.py) ----------------------------

STAFF_PAGES = {"staff_login", "staff_logout", "dashboard"}


@app.before_request
def find_country():
    """Customers see the shop for the country they chose. Staff pages are always UK English."""
    code = "GB" if request.endpoint in STAFF_PAGES else session.get("country", "GB")
    g.country = COUNTRIES[code]


@app.route("/country/<code>")
def choose_country(code):
    """The UK FR DE IT switch at the top of every page."""
    code = code.upper()
    if code not in COUNTRIES:
        abort(404)
    session["country"] = code
    return redirect(page_on_this_site(request.args.get("next", "")))


def page_on_this_site(path):
    """The page to go back to, if it is a page on this site. Otherwise the home page.

    Refuses anything a browser could read as another site: "//host", "/\\host",
    "https://host", and any space or control character, which browsers drop
    from an address before reading it (so "/<tab>/host" would become "//host").
    """
    if (not path.startswith("/") or path[1:2] in ("/", "\\")
            or any(ch.isspace() or not ch.isprintable() for ch in path)):
        return url_for("home")
    return path


def country_paid_in():
    """The country of the page the customer pressed Pay on, so they pay what they saw."""
    code = request.form.get("country", "GB")
    if code not in COUNTRIES:
        abort(400)
    return COUNTRIES[code]


def _(text, **values):
    """The text in the customer's language. Pages call it as _(text, values)."""
    return translate(text, g.country, **values)


# --- how money and sizes are shown ----------------------------------------

@app.template_filter("money")
def money(amount, currency=None):
    """An amount in pence or cents, written the customer's way. Currency: the customer's."""
    return format_money(amount, currency or g.country.currency, g.country.lang)


@app.template_filter("price")
def price(price_pence):
    """A pair's UK price, shown in the customer's currency."""
    return money(local_price(price_pence, g.country))


@app.template_filter("size")
def size(value):
    return f"{value:g}"


def size_label(pair):
    """'UK 8' in the UK. 'EU 42,5 (UK 8)' in France, Germany and Italy."""
    return shoe_size(pair["brand"], pair["uk_size"], g.country)


def eu_size(pair):
    return EU_SIZES[pair["brand"]][pair["uk_size"]]


# --- how each pair looks (see shoes.py) -----------------------------------

app.jinja_env.globals.update(_=_, shoe_look=shoe_look, size_label=size_label, eu_size=eu_size)
app.jinja_env.filters["condition"] = condition_label
app.jinja_env.filters["condition_note"] = condition_note


@app.context_processor
def shop_details():
    return {
        "drop_limit": DROP_LIMIT,
        "country": g.country,
        "countries": COUNTRIES.values(),
        # Where the country switch brings the customer back to.
        "back_to": request.path if request.method == "GET" else url_for("home"),
    }


# --- shop rules -----------------------------------------------------------

def has_stock(product, quantity):
    """Do we have enough pairs to sell this many?"""
    return product["stock"] >= quantity


def order_totals(lines, vat_rate=VAT_RATE):
    """Work out the order total and the VAT inside it.

    lines is a list of (price, quantity), in pence or euro cents. Prices
    already include VAT, so the VAT is the part of the total that goes to the tax office.
    """
    subtotal = sum(price * quantity for price, quantity in lines)
    total = subtotal
    vat = round(total * vat_rate / (1 + vat_rate))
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


def place_order(conn, name, email, basket, country=UK):
    """Turn a basket {product_id: quantity} into a paid order. Returns the order id.

    The customer pays in their country's currency, with their country's VAT included.
    """
    if not basket:
        raise CheckoutError("Your basket is empty.")

    lines = []
    for product_id, quantity in basket.items():
        product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            raise CheckoutError("One of the trainers in your basket no longer exists.")
        if not has_stock(product, quantity):
            raise CheckoutError(
                "Sorry, we only have {stock} of the {model} in {size}.",
                stock=product["stock"],
                model=product["model"],
                size=shoe_size(product["brand"], product["uk_size"], country),
            )
        lines.append((product, quantity, local_price(product["price_pence"], country)))

    total, vat = order_totals([(unit, quantity) for product, quantity, unit in lines], country.vat_percent / 100)
    customer_id = find_or_create_customer(conn, name, email)
    cur = conn.execute(
        "INSERT INTO orders (customer_id, created_at, total_pence, vat_pence, status, country, currency)"
        " VALUES (?, ?, ?, ?, 'Paid', ?, ?)",
        (customer_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), total, vat, country.code, country.currency),
    )
    order_id = cur.lastrowid
    for product, quantity, unit in lines:
        conn.execute(
            "INSERT INTO order_items (order_id, product_id, quantity, price_pence) VALUES (?, ?, ?, ?)",
            (order_id, product["id"], quantity, unit),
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


def place_drop_order(conn, name, email, product_id, country=UK):
    """Buy one pair from a limited release."""
    if drop_pairs_bought(conn, email) >= DROP_LIMIT:
        raise CheckoutError("Sorry, this drop is limited to one pair per customer.")
    return place_order(conn, name, email, {product_id: 1}, country)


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
        return render_template("message.html", title=_("Not found"), message=_("We could not find that pair.")), 404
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
            items.append((product, quantity, local_price(product["price_pence"], g.country)))
    total, vat = order_totals([(unit, quantity) for product, quantity, unit in items], g.country.vat_percent / 100)
    return render_template("basket.html", items=items, total=total, vat=vat)


@app.route("/checkout", methods=["POST"])
def checkout():
    basket = {int(k): v for k, v in session.get("basket", {}).items()}
    try:
        order_id = place_order(get_db(), request.form["name"], request.form["email"], basket, country_paid_in())
    except CheckoutError as problem:
        return render_template("message.html", title=_("Checkout problem"), message=_(problem.text, **problem.values)), 400
    session.pop("basket", None)
    return redirect(url_for("order_page", order_id=order_id))


@app.route("/order/<int:order_id>")
def order_page(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if order is None:
        return render_template("message.html", title=_("Not found"), message=_("We could not find that order.")), 404
    items = db.execute(
        """SELECT p.brand, p.model, p.colourway, p.uk_size, oi.quantity, oi.price_pence
           FROM order_items oi JOIN products p ON p.id = oi.product_id
           WHERE oi.order_id = ?""",
        (order_id,),
    ).fetchall()
    vat_percent = COUNTRIES[order["country"]].vat_percent
    return render_template("order.html", order=order, items=items, vat_percent=vat_percent)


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
    try:
        order_id = place_drop_order(
            get_db(), request.form["name"], request.form["email"], int(request.form["product_id"]), country_paid_in()
        )
    except CheckoutError as problem:
        return render_template(
            "message.html", title=_("Drop checkout problem"), message=_(problem.text, **problem.values)
        ), 400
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
        """SELECT o.id, o.created_at, o.total_pence, o.currency, o.status, c.name
           FROM orders o JOIN customers c ON c.id = o.customer_id
           ORDER BY o.created_at DESC LIMIT 15"""
    ).fetchall()
    stats = db.execute(
        "SELECT COUNT(*) AS orders FROM orders WHERE created_at >= datetime('now', 'localtime', '-30 days')"
    ).fetchone()
    # Pounds and euros are added up separately. They cannot go in one total.
    revenue = db.execute(
        """SELECT currency, SUM(total_pence) AS total, COUNT(*) AS orders
           FROM orders WHERE created_at >= datetime('now', 'localtime', '-30 days')
           GROUP BY currency ORDER BY currency DESC"""
    ).fetchall()
    stock = db.execute("SELECT * FROM products ORDER BY brand, model, uk_size").fetchall()
    queue = db.execute("SELECT * FROM products WHERE authenticated = 0 ORDER BY id").fetchall()
    return render_template(
        "dashboard.html", orders=orders, stats=stats, revenue=revenue, stock=stock, queue=queue
    )


if __name__ == "__main__":
    setup_database()
    app.run(port=int(os.environ.get("PORT", 5000)), debug=True)
