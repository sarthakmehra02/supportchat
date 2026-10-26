#!/usr/bin/env python3
"""
Testing Database Seeder.
- Creates an 'orders' table with pre-existing customer orders.
- Claims table stays empty — claims are ONLY created when a customer files a complaint through chat.
"""

import os
import json
import sqlite3
import datetime

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "local_claims.db"))

def seed_database():
    print(f"[*] Initializing database at: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Create Tables
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        order_id TEXT PRIMARY KEY,
        customer_id TEXT NOT NULL,
        customer_email TEXT NOT NULL,
        product_name TEXT NOT NULL,
        product_category TEXT,
        purchase_date TEXT,
        amount REAL,
        description TEXT
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS claims (
        id TEXT PRIMARY KEY,
        customer_id TEXT NOT NULL,
        customer_email TEXT NOT NULL,
        product_name TEXT NOT NULL,
        order_id TEXT NOT NULL,
        defect_description TEXT NOT NULL,
        image_url TEXT,
        exif_data TEXT,
        vision_analysis TEXT,
        fraud_score INTEGER DEFAULT 0,
        fraud_flags TEXT,
        status TEXT DEFAULT 'pending',
        resolution TEXT,
        refund_amount REAL,
        policy_check TEXT,
        created_at TEXT,
        updated_at TEXT,
        transferred_at TEXT,
        agent_id TEXT,
        agent_notes TEXT
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS policies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        policy_key TEXT UNIQUE NOT NULL,
        policy_value TEXT NOT NULL,
        description TEXT
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS agents (
        id TEXT PRIMARY KEY,
        email TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        created_at TEXT
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chat_sessions (
        session_id TEXT PRIMARY KEY,
        customer_id TEXT NOT NULL,
        claim_id TEXT,
        status TEXT DEFAULT 'active',
        created_at TEXT
    );
    """)

    # Seed Default Policies
    policies = [
        ('max_refund_days', '30', 'Days after purchase eligible for refund'),
        ('max_refund_amount', '40000', 'Maximum refund in INR'),
        ('require_photo', 'true', 'Photo of defect required for claim'),
        ('auto_approve_threshold', '30', 'Fraud score below this = auto approve'),
        ('auto_reject_threshold', '80', 'Fraud score above this = auto reject'),
        ('eligible_defects', 'broken,damaged,missing,wrong,defective,cracked,leaked,faulty,expired,contaminated,mouldy,mold,rancid,stale', 'Valid defect keywords')
    ]
    cursor.executemany("INSERT OR REPLACE INTO policies (policy_key, policy_value, description) VALUES (?, ?, ?)", policies)

    # Seed Support Agent
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    cursor.execute("INSERT OR REPLACE INTO agents (id, email, name, created_at) VALUES (?, ?, ?, ?)",
                   ('ag_101_support', 'support@gmail.com', 'Support Agent', now))

    # Clear and re-seed orders
    cursor.execute("DELETE FROM orders")

    # Clear claims table (claims come strictly from customer chat filings)
    cursor.execute("DELETE FROM claims")

    # Pre-existing Orders for customer claims
    orders = [
        ("ORD-CPB001", "cust_4082", "abc@gmail.com", "Reese's Chocolate Peanut Butter Cups (Party Pack)", "Food & Snacks",    "2026-08-20", 1999.00, "36-count party pack, milk chocolate with peanut butter filling"),
        ("ORD-98765",  "cust_4082", "abc@gmail.com", "Sony WH-1000XM5 Wireless Headphones",               "Electronics",      "2026-08-25", 29999.00,"Industry-leading noise cancelling over-ear headphones"),
        ("ORD-11223",  "cust_4082", "abc@gmail.com", "LG UltraGear 27\" 4K Gaming Monitor",               "Electronics",      "2026-09-01", 41999.00,"27-inch 4K UHD IPS gaming monitor, 144Hz"),
        ("ORD-55443",  "cust_4082", "abc@gmail.com", "Keychron K2 Mechanical Keyboard",                   "Electronics",      "2026-09-03", 10999.00,"Compact wireless mechanical keyboard, hot-swappable"),
        ("ORD-PP002",  "cust_4082", "abc@gmail.com", "Optimum Nutrition Gold Standard Whey Protein",       "Health & Fitness", "2026-09-05", 4999.00, "5lb double rich chocolate flavour, 24g protein per serving"),
        ("ORD-SW003",  "cust_4082", "abc@gmail.com", "Apple Watch Series 9 (45mm)",                       "Electronics",      "2026-09-06", 34999.00,"GPS + Cellular, Midnight aluminium case"),
    ]

    cursor.executemany("""
        INSERT OR REPLACE INTO orders (order_id, customer_id, customer_email, product_name, product_category, purchase_date, amount, description)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, orders)

    conn.commit()
    conn.close()
    print("[+] Database initialized successfully! (Orders seeded, Claims cleared)")

if __name__ == "__main__":
    seed_database()
