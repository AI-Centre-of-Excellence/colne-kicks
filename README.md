# Colne Kicks

A small online shop for trainers and streetwear, used in the AI Centre of Excellence (AICOE) workshop at Colchester Institute on Friday 4 December 2026.

> **For training only.** Colne Kicks is a made-up business. Every product, customer, order and log line is fake. Do not use any of this code for a real shop.

> **The staff login is deliberately insecure.** Passwords are stored as plain text and the login query is open to SQL injection. That is on purpose, so we can find and fix it in the security session.

## What the shop does

- **Home** (`/`): the current limited drop, with how many pairs are left, plus "New in" and "Trending" rows.
- **Shop** (`/shop`): every trainer from Nike, Adidas, New Balance and Asics. Each listing shows the brand, model, colourway, UK size, condition, price (including VAT) and an "Authenticated" badge when staff have checked the pair is genuine.
- **Product page** (`/product/<id>`): one pair, with its authentication checks and an "Add to bag" button.
- **Bag and checkout** (`/basket`): prices include 20% VAT. The bag and the order page show how much of the total is VAT.
- **Drops** (`/drops`): limited releases. One pair per customer.
- **Staff** (`/staff`): log in to see orders, stock and the authentication queue.

Colne Kicks has its own made-up brand look. Brand names appear as text only, and the trainer pictures are drawings made in code, so the site works with no internet connection.

## Run it

You need Python 3.10 or newer.

```bash
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000** in your browser. The app creates `colne_kicks.db` and fills it with fake data the first time it runs.

- On a Mac, use `127.0.0.1`, not `localhost`. macOS AirPlay Receiver also listens on port 5000, and `localhost` can reach it instead of the shop.
- To use another port: `PORT=5001 python app.py`.
- To start again with fresh data: `python seed.py`.

### Demo staff login

| Username | Password |
|---|---|
| `admin` | `admin123` |
| `sam` | `kicks2026` |

## Run the tests

```bash
pytest
```

On `main`, every test passes. On the `planted-bugs` branch, three tests fail. Each one points to a bug that costs the shop money.

## How the code is organised

| File | What it does |
|---|---|
| `app.py` | The web pages and the shop rules: prices, VAT, stock, drops, staff login |
| `db.py` | The database tables and how to connect to them |
| `seed.py` | The fake trainers, customers and orders |
| `templates/` | The HTML for each page. `_shoe.html` draws the trainer pictures |
| `shoes.py` | Which picture and colours each listing gets, and the condition names shown in the shop |
| `static/style.css` | How the pages look. The colours and fonts are set at the top |
| `tests/` | Automatic checks, run with `pytest` |
| `logs/server.log` | The website log from the Saturday drop on 28 November 2026 |
| `support/ticket-1042.md` | A customer complaint about that drop |

### The database

| Table | What it holds |
|---|---|
| `products` | One row per pair listing: brand, model, colourway, `uk_size`, condition, `price_pence` (VAT included), `stock`, `authenticated`, `is_drop` |
| `customers` | Name, email, town, and when they joined |
| `orders` | Who ordered, when (`created_at`), `total_pence`, `vat_pence`, status |
| `order_items` | Which pairs were in each order, how many, and the price paid |
| `staff` | Staff usernames and passwords (plain text, on purpose) |

Money is stored in pence, so £120.00 is `12000`.

## Workshop sessions

| Time | Session | Issue | Branch and files |
|---|---|---|---|
| 10:15 | Coding agents: what does this app do? | – | `main`, whole project |
| 10:45 | Hands-on 1, build: filter by UK size | #1 | `main`, `app.py`, `templates/catalogue.html` |
| 11:15 | GitHub and teamwork: branch, commit, pull request | #1 | `feature/size-filter` |
| 11:45 | Hands-on 2, debugging | #2 | `planted-bugs`, `app.py`, `tests/test_shop.py` |
| 12:15 | Hands-on 3, database: best customers and brands | #3 | `main`, `db.py`, `colne_kicks.db` |
| 13:15 | Hands-on 4, support and security | #4 | `main`, `support/ticket-1042.md`, `logs/server.log`, `app.py` (staff login) |
| 14:00 | Hands-on 5, automation: daily sales summary | #5 | `main`, new script |
| 14:30 | Mini hackathon or "You direct, I build" | #6 to #13 | `main` |
