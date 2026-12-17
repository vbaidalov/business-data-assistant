"""Read-only lookups over a synthetic, in-memory SQLite database."""
import sqlite3
from contextlib import closing

PRODUCTS = [
    ("SKU-100", "Сетевой коммутатор", 24, 12500),
    ("SKU-200", "Оптический модуль", 70, 3100),
    ("SKU-300", "Патч-корд", 120, 440),
]
CUSTOMERS = [
    ("C-001", "Демо-клиент А", 125000),
    ("C-002", "Демо-клиент Б", 47500),
    ("C-003", "Демо-клиент В", 0),
]


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE products (sku TEXT PRIMARY KEY, name TEXT,
                               stock INTEGER, unit_price_rub INTEGER);
        CREATE TABLE customers (customer_id TEXT PRIMARY KEY, name TEXT,
                                debt_rub INTEGER);
    """)
    conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", PRODUCTS)
    conn.executemany("INSERT INTO customers VALUES (?, ?, ?)", CUSTOMERS)
    conn.execute("PRAGMA query_only = ON")
    return conn


def lookup(tool: str, identifier: str | None) -> dict:
    with closing(connect()) as conn:
        if tool == "stock":
            row = conn.execute(
                "SELECT sku, name, stock, unit_price_rub FROM products WHERE sku = ?",
                (identifier,),
            ).fetchone()
        elif tool == "debt":
            row = conn.execute(
                "SELECT customer_id, name, debt_rub FROM customers WHERE customer_id = ?",
                (identifier,),
            ).fetchone()
        elif tool == "summary":
            row = conn.execute("""
                SELECT (SELECT SUM(stock) FROM products) AS total_units,
                       (SELECT SUM(debt_rub) FROM customers) AS total_debt_rub
            """).fetchone()
        else:
            raise ValueError("Unknown operation")
        if row is None:
            raise LookupError("No matching record")
        return dict(row)
