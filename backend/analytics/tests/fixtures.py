"""A deliberately tiny dataset whose every aggregate can be checked by hand.

Testing only against the provided seed would mean asserting the code agrees with itself. This
fixture is small enough that the expected numbers are worked out on paper and written into the
tests as literals.

Shape of the data:

    brands     1 Alpha, 2 Beta
    products   1 A1 (Alpha, Kurta, 100), 2 A2 (Alpha, Dupatta, 200), 3 B1 (Beta, Saree, 50)
    customers  1 Ana (Lahore), 2 Bo (Karachi)

    order  date              customer  items                          revenue
    o1     2025-01-10 09:00  Ana       p1 x2 @100, p2 x1 @200            400
    o2     2025-01-10 20:00  Bo        p1 x1 @100, p2 x1 @150            250
    o3     2025-01-31 12:00  Ana       p3 x3 @50                         150
    o4     2025-03-05 12:00  Bo        p1 x1 @100, p3 x1 @50             150

February is deliberately empty, so zero-filling has something to prove. Two orders share
2025-01-10 and one sits exactly on 2025-01-31, which is what makes the half-open range
boundaries testable.
"""

import sqlite3

SCHEMA = """
CREATE TABLE brands (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE products (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, brand_id INTEGER NOT NULL,
    category TEXT NOT NULL, price REAL NOT NULL);
CREATE TABLE customers (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, created_at TEXT NOT NULL,
    status TEXT NOT NULL);
CREATE TABLE order_items (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL, product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL, unit_price REAL NOT NULL);
"""

BRANDS = [(1, "Alpha"), (2, "Beta")]
PRODUCTS = [
    (1, "A1", 1, "Kurta", 100.0),
    (2, "A2", 1, "Dupatta", 200.0),
    (3, "B1", 2, "Saree", 50.0),
]
CUSTOMERS = [
    (1, "Ana", "Lahore", "2024-12-01"),
    (2, "Bo", "Karachi", "2024-12-02"),
]
ORDERS = [
    (1, 1, "2025-01-10 09:00:00", "completed"),
    (2, 2, "2025-01-10 20:00:00", "completed"),
    (3, 1, "2025-01-31 12:00:00", "completed"),
    (4, 2, "2025-03-05 12:00:00", "completed"),
]
ORDER_ITEMS = [
    (1, 1, 1, 2, 100.0),
    (2, 1, 2, 1, 200.0),
    (3, 2, 1, 1, 100.0),
    (4, 2, 2, 1, 150.0),
    (5, 3, 3, 3, 50.0),
    (6, 4, 1, 1, 100.0),
    (7, 4, 3, 1, 50.0),
]


def build_fixture_db(path) -> None:
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(SCHEMA)
        conn.executemany("INSERT INTO brands VALUES (?, ?)", BRANDS)
        conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?)", PRODUCTS)
        conn.executemany("INSERT INTO customers VALUES (?, ?, ?, ?)", CUSTOMERS)
        conn.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", ORDERS)
        conn.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", ORDER_ITEMS)
        conn.commit()
    finally:
        conn.close()


def build_empty_fixture_db(path) -> None:
    """Same schema, no rows — for the genuinely-no-data case."""
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
