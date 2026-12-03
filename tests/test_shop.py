import pytest

from app import CheckoutError, order_totals, place_drop_order, place_order


def make_product(conn, price_pence=12000, stock=5, is_drop=0):
    cur = conn.execute(
        "INSERT INTO products (brand, model, colourway, uk_size, condition, price_pence, stock, authenticated, is_drop)"
        " VALUES ('Nike', 'Test Runner', 'White', 9, 'New', ?, ?, 1, ?)",
        (price_pence, stock, is_drop),
    )
    conn.commit()
    return cur.lastrowid


def stock_of(conn, product_id):
    return conn.execute("SELECT stock FROM products WHERE id = ?", (product_id,)).fetchone()[0]


# --- pages ----------------------------------------------------------------

@pytest.mark.parametrize("path", ["/", "/product/1", "/basket", "/drops", "/staff/login"])
def test_customer_pages_load(client, path):
    assert client.get(path).status_code == 200


def test_catalogue_shows_trainers(client):
    page = client.get("/shop").get_data(as_text=True)
    assert "Air Max 90" in page
    assert "UK " in page


def test_seed_data_is_the_right_size(conn):
    assert conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] >= 40
    assert conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 25
    assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 120


# --- money ----------------------------------------------------------------

def test_prices_already_include_vat(client):
    # One pair at £120.00. The customer pays £120.00, of which £20.00 is VAT.
    total, vat = order_totals([(12000, 1)])
    assert total == 12000
    assert vat == 2000


def test_checkout_through_the_website(client, conn):
    product_id = make_product(conn)
    client.post(f"/basket/add/{product_id}")
    response = client.post("/checkout", data={"name": "Test Buyer", "email": "buyer@example.com"})
    assert response.status_code == 302
    assert stock_of(conn, product_id) == 4


# --- stock ----------------------------------------------------------------

def test_order_reduces_stock(conn):
    product_id = make_product(conn, stock=3)
    place_order(conn, "Test Buyer", "buyer@example.com", {product_id: 2})
    assert stock_of(conn, product_id) == 1


def test_cannot_buy_more_pairs_than_we_have(conn):
    product_id = make_product(conn, stock=1)
    with pytest.raises(CheckoutError):
        place_order(conn, "Test Buyer", "buyer@example.com", {product_id: 2})
    assert stock_of(conn, product_id) == 1


def test_cannot_buy_sold_out_pair(conn):
    product_id = make_product(conn, stock=0)
    with pytest.raises(CheckoutError):
        place_order(conn, "Test Buyer", "buyer@example.com", {product_id: 1})


# --- drops ----------------------------------------------------------------

def test_drop_is_one_pair_per_customer(conn):
    product_id = make_product(conn, stock=10, is_drop=1)
    place_drop_order(conn, "Fan", "fan@example.com", product_id)
    with pytest.raises(CheckoutError):
        place_drop_order(conn, "Fan", "fan@example.com", product_id)


def test_different_customers_can_each_buy_a_drop_pair(conn):
    product_id = make_product(conn, stock=10, is_drop=1)
    place_drop_order(conn, "Fan One", "one@example.com", product_id)
    place_drop_order(conn, "Fan Two", "two@example.com", product_id)
    assert stock_of(conn, product_id) == 8


# --- staff ----------------------------------------------------------------

def test_dashboard_needs_login(client):
    response = client.get("/staff")
    assert response.status_code == 302
    assert "/staff/login" in response.headers["Location"]


def test_staff_can_log_in(client):
    response = client.post("/staff/login", data={"username": "admin", "password": "admin123"})
    assert response.status_code == 302
    assert client.get("/staff").status_code == 200


def test_wrong_password_is_refused(client):
    response = client.post("/staff/login", data={"username": "admin", "password": "guess"})
    assert "Wrong username or password" in response.get_data(as_text=True)
