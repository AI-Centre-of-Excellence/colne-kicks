"""The shop in France, Germany and Italy (issue #16).

Expected prices, sizes and amounts below are written out by hand, not worked
out from the code under test, so a wrong rule or table makes a test fail.
"""

import glob
import os
import re
from html.parser import HTMLParser

import pytest

from app import place_order
from countries import CATALOGUES, COUNTRIES, EU_SIZES, euro_price, format_money, shoe_size
from db import connect, init_db
from seed import DROP, DROP_SIZES, SIZES, TRAINERS
from shoes import CONDITIONS
from test_shop import make_product

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FR, DE, IT, UK = (COUNTRIES[code] for code in ("FR", "DE", "IT", "GB"))
LANGS = ["fr", "de", "it"]


def choose(client, code):
    client.get(f"/country/{code}")


def buy_on_website(client, product_id, code):
    """Put one pair in the bag and pay, on the shop for this country."""
    choose(client, code)
    client.post(f"/basket/add/{product_id}")
    response = client.post(
        "/checkout", data={"name": "Test Buyer", "email": "buyer@example.com", "country": code.upper()}
    )
    assert response.status_code == 302
    return response.headers["Location"]


def last_order(conn):
    return conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 1").fetchone()


# --- every text has a translation -------------------------------------------

def english_texts():
    """Every piece of customer text the shop can show, in English."""
    texts = set()
    for path in glob.glob(os.path.join(ROOT, "templates", "*.html")) + [os.path.join(ROOT, "app.py")]:
        with open(path, encoding="utf-8") as file:
            source = file.read()
        texts.update(re.findall(r'\b_\(\s*"([^"]+)"', source))
        texts.update(re.findall(r'CheckoutError\(\s*"([^"]+)"', source))
    for label, note in CONDITIONS.values():  # shown through the condition filters
        texts.update([label, note])
    texts.update(["Paid", "Dispatched"])      # order statuses written by app.py and seed.py
    return texts


@pytest.mark.parametrize("lang", LANGS)
def test_every_text_has_a_translation(lang):
    catalogue = CATALOGUES[lang]
    assert sorted(english_texts() - catalogue.keys()) == [], "missing translations"
    assert sorted(catalogue.keys() - english_texts()) == [], "translations nothing uses"


@pytest.mark.parametrize("lang", LANGS)
def test_translations_fill_in_the_same_values(lang):
    # A translation may name the EU sizes instead of the UK sizes. Nothing else may change.
    for english, translated in CATALOGUES[lang].items():
        wanted = set(re.findall(r"{(\w+)}", english))
        found = set(re.findall(r"{(\w+)}", translated))
        if "first_eu" in found:
            wanted = (wanted - {"first", "last"}) | {"first_eu", "last_eu"}
        assert found == wanted, english


# --- prices -------------------------------------------------------------------

@pytest.mark.parametrize("pence, cents", [
    (12000, 14000),   # £120 x 1.15 = €138, up to €140
    (8500, 10000),    # £85 = €97.75, up to €100
    (21000, 24500),   # £210 = €241.50, up to €245
    (13000, 15000),   # £130 = €149.50, up to €150
    (5500, 6500),     # £55 = €63.25, up to €65
    (10000, 11500),   # £100 = exactly €115, which stays €115
])
def test_euro_price(pence, cents):
    assert euro_price(pence) == cents


@pytest.mark.parametrize("amount, currency, lang, shown", [
    (123456, "GBP", "en-GB", "£1,234.56"),
    (14000, "GBP", "en-GB", "£140.00"),
    (14000, "EUR", "en-GB", "€140.00"),
    (123456, "EUR", "fr", "1\u202f234,56\u00a0€"),
    (123456, "EUR", "de", "1.234,56\u00a0€"),
    (123456, "EUR", "it", "1.234,56\u00a0€"),
    (14000, "EUR", "fr", "140,00\u00a0€"),
])
def test_money_is_written_the_local_way(amount, currency, lang, shown):
    assert format_money(amount, currency, lang) == shown


# --- sizes --------------------------------------------------------------------

@pytest.mark.parametrize("brand, uk, country, shown", [
    ("Nike", 8, UK, "UK 8"),
    ("Nike", 8.5, UK, "UK 8.5"),
    ("Nike", 8, FR, "EU 42,5 (UK 8)"),
    ("Adidas", 8, DE, "EU 42 (UK 8)"),
    ("Adidas", 6, IT, "EU 39 ⅓ (UK 6)"),
    ("New Balance", 9.5, FR, "EU 44 (UK 9,5)"),
    ("Asics", 10.5, DE, "EU 46 (UK 10,5)"),
    ("Asics", 12, IT, "EU 48 (UK 12)"),
])
def test_shoe_sizes(brand, uk, country, shown):
    assert shoe_size(brand, uk, country).replace("\u00a0", " ") == shown


def test_eu_size_labels_only_wrap_before_the_bracket():
    assert shoe_size("Nike", 8, FR) == "EU\u00a042,5 (UK\u00a08)"


# Each brand's men's size chart, written out by hand for UK 6, 6.5, 7 ... 11.5, 12.
UK_SIZES = [6, 6.5, 7, 7.5, 8, 8.5, 9, 9.5, 10, 10.5, 11, 11.5, 12]
BRAND_CHARTS = {
    "Nike": ["40", "40,5", "41", "42", "42,5", "43", "44", "44,5", "45", "45,5", "46", "47", "47,5"],
    "Adidas": ["39 ⅓", "40", "40 ⅔", "41 ⅓", "42", "42 ⅔", "43 ⅓", "44", "44 ⅔", "45 ⅓", "46", "46 ⅔", "47 ⅓"],
    "New Balance": ["39,5", "40", "40,5", "41,5", "42", "42,5", "43", "44", "44,5", "45", "45,5", "46,5", "47"],
    "Asics": ["40", "40,5", "41,5", "42", "42,5", "43,5", "44", "44,5", "45", "46", "46,5", "47", "48"],
}


@pytest.mark.parametrize("brand", BRAND_CHARTS)
def test_eu_size_tables_match_the_brand_charts(brand):
    table = {uk: eu.replace("\u00a0", " ") for uk, eu in EU_SIZES[brand].items()}
    assert table == dict(zip(UK_SIZES, BRAND_CHARTS[brand]))


def test_every_brand_and_size_we_sell_has_an_eu_size():
    brands = {trainer[0] for trainer in TRAINERS} | {DROP[0]}
    for brand in brands:
        for uk in SIZES + DROP_SIZES:
            assert uk in EU_SIZES[brand], f"{brand} UK {uk}"


# --- choosing a country -------------------------------------------------------

@pytest.mark.parametrize("code, lang", [("fr", "fr"), ("de", "de"), ("it", "it"), ("gb", "en-GB")])
def test_pages_are_in_the_chosen_language(client, code, lang):
    choose(client, code)
    for path in ["/", "/shop", "/product/1", "/basket", "/drops"]:
        assert f'<html lang="{lang}">' in client.get(path).get_data(as_text=True), path


def test_the_uk_shop_is_the_default(client):
    page = client.get("/shop").get_data(as_text=True)
    assert '<html lang="en-GB">' in page
    assert "£" in page and "€" not in page


def test_the_switch_returns_to_the_same_page(client):
    response = client.get("/country/fr?next=/shop")
    assert response.headers["Location"] == "/shop"


@pytest.mark.parametrize("next_page", [
    "//evil.example.com", "https://evil.example.com", "/\\evil.example.com", "",
    "/\t/evil.example.com", "/\n/evil.example.com", "/\r\nSet-Cookie: x=1", "/ /evil.example.com",
])
def test_the_switch_only_returns_to_this_shop(client, next_page):
    response = client.get("/country/fr", query_string={"next": next_page})
    assert response.headers["Location"] == "/"


def test_unknown_country_is_refused(client):
    assert client.get("/country/xx").status_code == 404
    page = client.get("/").get_data(as_text=True)
    assert '<html lang="en-GB">' in page


def test_staff_pages_stay_in_english(client):
    client.post("/staff/login", data={"username": "admin", "password": "admin123"})
    choose(client, "de")
    assert '<html lang="en-GB">' in client.get("/staff").get_data(as_text=True)


# --- what customers see and pay -----------------------------------------------

def test_product_page_in_italy(client, conn):
    product_id = make_product(conn)  # Nike, UK 9, £120.00
    choose(client, "it")
    page = client.get(f"/product/{product_id}").get_data(as_text=True)
    assert "140,00\u00a0€" in page
    assert "EU\u00a044 (UK\u00a09)" in page
    assert "IVA inclusa" in page


@pytest.mark.parametrize("code, vat_cents, vat_line", [
    ("fr", 2333, "Dont TVA à 20\u00a0%"),        # 14000 x 20/120 = 2333.33
    ("de", 2235, "Inkl. 19\u00a0% MwSt."),       # 14000 x 19/119 = 2235.29
    ("it", 2525, "Di cui IVA al 22%"),           # 14000 x 22/122 = 2524.59
])
def test_bag_shows_the_countrys_vat(client, conn, code, vat_cents, vat_line):
    product_id = make_product(conn)
    choose(client, code)
    client.post(f"/basket/add/{product_id}")
    page = client.get("/basket").get_data(as_text=True)
    assert vat_line in page
    assert format_money(vat_cents, "EUR", code) in page
    assert format_money(14000, "EUR", code) in page


@pytest.mark.parametrize("code, vat_cents", [("fr", 2333), ("de", 2235), ("it", 2525)])
def test_euro_order_is_recorded_in_euros(client, conn, code, vat_cents):
    product_id = make_product(conn)
    buy_on_website(client, product_id, code)
    order = last_order(conn)
    assert (order["country"], order["currency"]) == (code.upper(), "EUR")
    assert (order["total_pence"], order["vat_pence"]) == (14000, vat_cents)
    item = conn.execute("SELECT price_pence FROM order_items WHERE order_id = ?", (order["id"],)).fetchone()
    assert item["price_pence"] == 14000


def test_uk_order_is_unchanged(conn):
    product_id = make_product(conn)
    place_order(conn, "Test Buyer", "buyer@example.com", {product_id: 1})
    order = last_order(conn)
    assert (order["country"], order["currency"], order["total_pence"], order["vat_pence"]) == ("GB", "GBP", 12000, 2000)


def test_customer_pays_in_the_currency_of_the_page_they_paid_on(client, conn):
    # The bag was shown in euros, then the country changed in another tab.
    product_id = make_product(conn)
    choose(client, "fr")
    client.post(f"/basket/add/{product_id}")
    choose(client, "gb")
    client.post("/checkout", data={"name": "Test Buyer", "email": "buyer@example.com", "country": "FR"})
    order = last_order(conn)
    assert (order["currency"], order["total_pence"]) == ("EUR", 14000)


def test_checkout_refuses_an_unknown_country(client, conn):
    product_id = make_product(conn)
    client.post(f"/basket/add/{product_id}")
    response = client.post("/checkout", data={"name": "Test Buyer", "email": "buyer@example.com", "country": "XX"})
    assert response.status_code == 400
    assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 120  # only the seeded orders


def test_order_page_shows_the_money_it_was_paid_in(client, conn):
    product_id = make_product(conn)
    order_page = buy_on_website(client, product_id, "de")
    choose(client, "gb")  # the customer later looks at it on the UK shop
    page = client.get(order_page).get_data(as_text=True)
    assert "€140.00" in page and "£" not in page.split("<main>")[1]
    assert "Includes VAT at 19%" in page


def test_checkout_problem_is_explained_in_the_customers_language(client, conn):
    drop_id = make_product(conn, stock=10, is_drop=1)
    choose(client, "fr")
    form = {"name": "Fan", "email": "fan@example.com", "product_id": drop_id, "country": "FR"}
    client.post("/drops/checkout", data=form)
    page = client.post("/drops/checkout", data=form).get_data(as_text=True)
    assert "Désolé, ce drop est limité à une paire par client." in page


def test_euro_drop_order_is_recorded_in_euros(client, conn):
    drop_id = make_product(conn, price_pence=14000, stock=10, is_drop=1)
    choose(client, "it")
    form = {"name": "Fan", "email": "fan@example.com", "product_id": drop_id, "country": "IT"}
    assert client.post("/drops/checkout", data=form).status_code == 302
    order = last_order(conn)
    # £140 x 1.15 = €161, up to €165. VAT: 16500 x 22/122 = 2975.41.
    assert (order["country"], order["currency"], order["total_pence"], order["vat_pence"]) == ("IT", "EUR", 16500, 2975)


def test_dashboard_keeps_pounds_and_euros_apart(client, conn):
    product_id = make_product(conn)
    buy_on_website(client, product_id, "it")
    client.post("/staff/login", data={"username": "admin", "password": "admin123"})
    page = client.get("/staff").get_data(as_text=True)
    # The one euro order is €140.00 in three places: revenue, average order, and its own row.
    assert page.count("€140.00") == 3
    uk_revenue, uk_orders = conn.execute(
        "SELECT SUM(total_pence), COUNT(*) FROM orders WHERE currency = 'GBP'"
        " AND created_at >= datetime('now', 'localtime', '-30 days')"
    ).fetchone()
    assert format_money(uk_revenue, "GBP", "en-GB") in page
    assert format_money(uk_revenue // uk_orders, "GBP", "en-GB") in page


def test_old_database_gains_country_and_currency(tmp_path):
    # The orders table as it was before the shop sold abroad, with one UK order in it.
    conn = connect(str(tmp_path / "old.db"))
    conn.executescript(
        """CREATE TABLE orders (
               id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, created_at TEXT NOT NULL,
               total_pence INTEGER NOT NULL, vat_pence INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Paid');
           INSERT INTO orders (customer_id, created_at, total_pence, vat_pence)
               VALUES (1, '2026-11-28 10:00:00', 12000, 2000);"""
    )
    init_db(conn)
    init_db(conn)  # running it again changes nothing
    old = conn.execute("SELECT country, currency, total_pence FROM orders WHERE id = 1").fetchone()
    assert tuple(old) == ("GB", "GBP", 12000)
    product_id = make_product(conn)
    place_order(conn, "Test Buyer", "buyer@example.com", {product_id: 1}, DE)
    new = last_order(conn)
    assert (new["country"], new["currency"], new["total_pence"]) == ("DE", "EUR", 14000)
    conn.close()


# --- no English left on the translated pages ----------------------------------

class TextOnPage(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.texts = set()
        self.feed(html)

    def handle_data(self, data):
        text = " ".join(data.split())
        if text:
            self.texts.add(text)


def customer_pages(client, conn, code):
    """Every customer page, with a pair in the bag and an order placed on this shop."""
    product_id = make_product(conn)
    order_page = buy_on_website(client, product_id, code)
    client.post(f"/basket/add/{product_id}")
    paths = {
        "home": "/", "shop": "/shop", "product": f"/product/{product_id}", "bag": "/basket",
        "drops": "/drops", "order": order_page, "not found": "/product/9999",
    }
    return {name: client.get(path).get_data(as_text=True) for name, path in paths.items()}


@pytest.mark.parametrize("lang", LANGS)
def test_no_english_left(client, conn, lang):
    english = customer_pages(client, conn, "gb")
    translated = customer_pages(client, conn, lang)
    # Words that are the same in every language: brands, models, colourways, the shop's
    # name, the country switch, and words this language borrows from English (e.g. "Drops").
    same = {"Colne Kicks", "Colne", "Kicks", "hello@colnekicks.example.com", "UK", "FR", "DE", "IT"}
    for row in conn.execute("SELECT brand, model, colourway FROM products"):
        same.update([row["brand"], row["model"], row["colourway"], row["colourway"].replace(" (Limited)", "")])
    same.update(key for key, value in CATALOGUES[lang].items() if key == value)
    for name, page in translated.items():
        for text in TextOnPage(page).texts & TextOnPage(english[name]).texts:
            for word in sorted(same, key=len, reverse=True):
                text = text.replace(word, "")
            assert not re.search(r"[A-Za-z]", text), f"{name} page: English text left: {text!r}"
