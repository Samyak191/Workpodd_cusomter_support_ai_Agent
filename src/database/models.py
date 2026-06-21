import sqlite3
import os
from datetime import datetime, timedelta
from loguru import logger

DB_PATH = "data/refund_agent.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs("data", exist_ok=True)
    conn = get_connection()
    cursor = conn.cursor()

    # Customers table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            customer_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT,
            is_vip INTEGER DEFAULT 0
        )
    """)

    # Orders table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            product TEXT NOT NULL,
            category TEXT NOT NULL,
            purchase_date TEXT NOT NULL,
            amount REAL NOT NULL,
            status TEXT NOT NULL,
            discount_percent REAL DEFAULT 0,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
        )
    """)

    # Refund requests table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS refund_requests (
            request_id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL,
            customer_id TEXT NOT NULL,
            reason TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            decision TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id)
        )
    """)

    conn.commit()
    conn.close()
    logger.info("Database initialized.")


def seed_data():
    conn = get_connection()
    cursor = conn.cursor()

    # Check if already seeded
    cursor.execute("SELECT COUNT(*) FROM customers")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return

    today = datetime.now()

    customers = [
        ("C001", "Rahul Sharma", "rahul@gmail.com", "9876543210", 0),
        ("C002", "Priya Patel", "priya@gmail.com", "9876543211", 1),
        ("C003", "Amit Kumar", "amit@gmail.com", "9876543212", 0),
        ("C004", "Sneha Singh", "sneha@gmail.com", "9876543213", 0),
        ("C005", "Vikram Mehta", "vikram@gmail.com", "9876543214", 1),
        ("C006", "Ananya Roy", "ananya@gmail.com", "9876543215", 0),
        ("C007", "Rohan Gupta", "rohan@gmail.com", "9876543216", 0),
        ("C008", "Kavya Nair", "kavya@gmail.com", "9876543217", 0),
        ("C009", "Arjun Reddy", "arjun@gmail.com", "9876543218", 0),
        ("C010", "Meera Joshi", "meera@gmail.com", "9876543219", 1),
        ("C011", "Siddharth Rao", "siddharth@gmail.com", "9876543220", 0),
        ("C012", "Pooja Sharma", "pooja@gmail.com", "9876543221", 0),
        ("C013", "Karan Malhotra", "karan@gmail.com", "9876543222", 0),
        ("C014", "Divya Krishnan", "divya@gmail.com", "9876543223", 0),
        ("C015", "Raj Thakur", "raj@gmail.com", "9876543224", 0),
    ]

    orders = [
        # Normal refund cases
        ("ORD001", "C001", "Samsung Galaxy S24", "Electronics", (today - timedelta(days=10)).strftime("%Y-%m-%d"), 65000, "delivered", 0),
        ("ORD002", "C002", "Nike Running Shoes", "Clothing", (today - timedelta(days=5)).strftime("%Y-%m-%d"), 8500, "delivered", 0),
        ("ORD003", "C003", "Python Programming Book", "Books", (today - timedelta(days=3)).strftime("%Y-%m-%d"), 599, "delivered", 0),
        # Edge cases
        ("ORD004", "C004", "Sony Headphones", "Electronics", (today - timedelta(days=35)).strftime("%Y-%m-%d"), 15000, "delivered", 0),  # expired
        ("ORD005", "C005", "Leather Sofa", "Furniture", (today - timedelta(days=10)).strftime("%Y-%m-%d"), 45000, "delivered", 0),  # VIP
        ("ORD006", "C006", "Organic Rice 10kg", "Grocery", (today - timedelta(days=2)).strftime("%Y-%m-%d"), 850, "delivered", 0),  # non-refundable
        ("ORD007", "C007", "Levi's Jeans", "Clothing", (today - timedelta(days=7)).strftime("%Y-%m-%d"), 3999, "delivered", 25),  # sale item
        ("ORD008", "C008", "OnePlus Watch", "Electronics", (today - timedelta(days=1)).strftime("%Y-%m-%d"), 12000, "shipped", 0),  # can cancel
        ("ORD009", "C009", "Table Lamp", "General", (today - timedelta(days=20)).strftime("%Y-%m-%d"), 2500, "delivered", 0),
        ("ORD010", "C010", "MacBook Pro", "Electronics", (today - timedelta(days=15)).strftime("%Y-%m-%d"), 150000, "delivered", 0),  # VIP high value
        ("ORD011", "C011", "Cotton T-Shirt", "Clothing", (today - timedelta(days=25)).strftime("%Y-%m-%d"), 799, "delivered", 0),
        ("ORD012", "C012", "Coffee Maker", "General", (today - timedelta(days=8)).strftime("%Y-%m-%d"), 4500, "delivered", 0),
        ("ORD013", "C013", "Harry Potter Box Set", "Books", (today - timedelta(days=12)).strftime("%Y-%m-%d"), 2999, "delivered", 0),
        ("ORD014", "C014", "Yoga Mat", "General", (today - timedelta(days=4)).strftime("%Y-%m-%d"), 1200, "delivered", 0),
        ("ORD015", "C015", "Dining Table", "Furniture", (today - timedelta(days=9)).strftime("%Y-%m-%d"), 25000, "delivered", 0),
    ]

    cursor.executemany("INSERT INTO customers VALUES (?,?,?,?,?)", customers)
    cursor.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)", orders)

    conn.commit()
    conn.close()
    logger.info("Mock data seeded — 15 customers, 15 orders.")


if __name__ == "__main__":
    init_db()
    seed_data()
    print("Database ready!")