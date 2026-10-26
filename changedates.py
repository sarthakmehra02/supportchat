"""
changedates.py - Dynamic Order Date Calibrator for Demonstrations & Production Testing

Reads the database connection URL (DATABASE_URL / SUPABASE_URL) from the environment.
Fetches all orders from the database (or seeds them if empty) and recalculates their placed_at
and delivered_at timestamps relative to the CURRENT date (today).

Ensures all orders remain safely within the eligible 30-day return window (e.g. 18 to 28 days
remaining) regardless of when the demonstration or inspection occurs.
"""

import os
import sys
import uuid
import datetime
from pathlib import Path
from dotenv import load_dotenv

# 1. Load environment variables
env_candidates = [
    Path(__file__).parent / ".env",
    Path(__file__).parent / "backend" / ".env"
]
for p in env_candidates:
    if p.exists():
        load_dotenv(dotenv_path=p, override=False)

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "").strip()

print("=" * 75)
print("  CLAIMS PLATFORM - DYNAMIC ORDER DATE CALIBRATOR (changedates.py)")
print("=" * 75)

# 2. Establish connection to Database
client = None
if DATABASE_URL.startswith("http://") or DATABASE_URL.startswith("https://"):
    supabase_endpoint = DATABASE_URL
    api_key = SUPABASE_SERVICE_ROLE_KEY or SUPABASE_ANON_KEY
    try:
        from supabase import create_client
        client = create_client(supabase_endpoint, api_key)
        print(f"[OK] Connected via Database/Supabase URL: {supabase_endpoint}")
    except Exception as e:
        print(f"[ERROR] Failed to connect to database endpoint: {e}")
        sys.exit(1)
elif SUPABASE_URL:
    try:
        from supabase import create_client
        client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY or SUPABASE_ANON_KEY)
        print(f"[OK] Connected via SUPABASE_URL: {SUPABASE_URL}")
    except Exception as e:
        print(f"[ERROR] Failed to connect to Supabase: {e}")
        sys.exit(1)
else:
    print("[ERROR] Neither DATABASE_URL nor SUPABASE_URL is configured in environment.")
    print("Please set DATABASE_URL in your .env file.")
    sys.exit(1)

def ensure_seed_orders(now):
    """Creates seed orders in DB if table is currently empty."""
    from scripts.seed import PRODUCTS_CATALOG
    print("[NOTICE] Populating database with active demo catalog orders...")
    
    # 1. Ensure products in DB
    prod_sku_map = {}
    p_res = client.table("products").select("id, sku, price_inr, name").execute()
    for row in (p_res.data or []):
        prod_sku_map[row["sku"]] = row
        
    if not prod_sku_map:
        for p in PRODUCTS_CATALOG:
            inserted = client.table("products").upsert({
                "sku": p["sku"],
                "name": p["name"],
                "brand": p["brand"],
                "category": p["category"],
                "description": p["description"],
                "price_inr": p["price_inr"],
                "attributes": p.get("attributes", {})
            }, on_conflict="sku").execute()
            if inserted.data:
                prod_sku_map[p["sku"]] = inserted.data[0]

    # Look for existing customer profile or default uuid
    cust_id = str(uuid.uuid4())
    prof_res = client.table("profiles").select("id").limit(1).execute()
    if prof_res.data and len(prof_res.data) > 0:
        cust_id = prof_res.data[0]["id"]

    specs = [
        ("ORD-2026-100001", "FOOD-REESE-PBC", "delivered", 4, 2, 2),
        ("ORD-2026-100002", "ELEC-SONY-XM5", "delivered", 7, 5, 1),
        ("ORD-2026-100003", "ELEC-LG-27GN", "delivered", 10, 7, 1),
        ("ORD-2026-100004", "ELEC-KEY-K2", "delivered", 6, 3, 1),
        ("ORD-2026-100005", "HLTH-ON-WHEY5", "delivered", 12, 8, 1),
        ("ORD-2026-100006", "ELEC-APPLE-W9", "delivered", 5, 2, 1),
        ("ORD-2026-100007", "FASH-NIKE-AF1", "shipped", 3, None, 1),
    ]

    for num, sku, status, p_days, d_days, qty in specs:
        p_info = prod_sku_map.get(sku)
        unit_price = float(p_info["price_inr"]) if p_info else 1000.0
        p_date = (now - datetime.timedelta(days=p_days)).isoformat()
        d_date = (now - datetime.timedelta(days=d_days)).isoformat() if d_days is not None else None
        
        o_res = client.table("orders").upsert({
            "order_number": num,
            "customer_id": cust_id,
            "status": status,
            "placed_at": p_date,
            "delivered_at": d_date,
            "total_inr": unit_price * qty
        }, on_conflict="order_number").execute()
        
        if o_res.data and p_info:
            order_id = o_res.data[0]["id"]
            client.table("order_items").insert({
                "order_id": order_id,
                "product_id": p_info["id"],
                "quantity": qty,
                "unit_price_inr": unit_price
            }).execute()

def calibrate_order_dates():
    now = datetime.datetime.now(datetime.timezone.utc)
    print(f"\n[INFO] Reference current date (Today): {now.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    
    res = client.table("orders").select("id, order_number, status, placed_at, delivered_at, order_items(product_id, products(name))").execute()
    orders = res.data or []
    
    if len(orders) == 0:
        ensure_seed_orders(now)
        res = client.table("orders").select("id, order_number, status, placed_at, delivered_at, order_items(product_id, products(name))").execute()
        orders = res.data or []

    print(f"[INFO] Found {len(orders)} order records in database. Re-anchoring timestamps...\n")

    offsets = [
        (4, 2),   # Placed 4d ago, delivered 2d ago -> 28 days left
        (7, 5),   # Placed 7d ago, delivered 5d ago -> 25 days left
        (10, 7),  # Placed 10d ago, delivered 7d ago -> 23 days left
        (6, 3),   # Placed 6d ago, delivered 3d ago -> 27 days left
        (12, 8),  # Placed 12d ago, delivered 8d ago -> 22 days left
        (5, 2),   # Placed 5d ago, delivered 2d ago -> 28 days left
        (14, 10), # Placed 14d ago, delivered 10d ago -> 20 days left
        (16, 12), # Placed 16d ago, delivered 12d ago -> 18 days left
        (3, None) # Placed 3d ago, shipped / in transit
    ]

    updated_count = 0
    print(f"{'Order Number':<18} | {'Status':<10} | {'Delivered Date':<14} | {'Days Left':<10} | {'Product Name'}")
    print("-" * 80)

    for idx, order in enumerate(orders):
        order_id = order["id"]
        order_num = order.get("order_number", order_id)
        status = order.get("status", "delivered")
        
        placed_offset, del_offset = offsets[idx % len(offsets)]
        
        new_placed = (now - datetime.timedelta(days=placed_offset)).isoformat()
        if status == "shipped" or del_offset is None:
            new_delivered = None
            days_left_str = "In Transit"
        else:
            new_delivered = (now - datetime.timedelta(days=del_offset)).isoformat()
            days_left = 30 - del_offset
            days_left_str = f"{days_left} days"

        client.table("orders").update({
            "placed_at": new_placed,
            "delivered_at": new_delivered
        }).eq("id", order_id).execute()
        updated_count += 1

        items = order.get("order_items") or []
        first_item = items[0] if items else {}
        prod_obj = first_item.get("products") or {}
        prod_name = prod_obj.get("name") or "Catalog Product"

        del_date_display = (now - datetime.timedelta(days=del_offset)).strftime("%d %b %Y") if del_offset is not None else "Pending"
        print(f"{order_num:<18} | {status:<10} | {del_date_display:<14} | {days_left_str:<10} | {prod_name[:30]}")

    print("-" * 80)
    print(f"[SUCCESS] Successfully calibrated {updated_count} orders relative to today's date!")
    print("All products are now in an active, returnable window for your demo.\n")

if __name__ == "__main__":
    calibrate_order_dates()
