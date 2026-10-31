#!/usr/bin/env python3
"""
Seed script for Claims Support Platform v2.
Idempotent seeder that populates Supabase Auth users, profiles,
products catalog, orders, and writes username_and_password.txt.

Usage:
    python scripts/seed.py [--reset]
"""

import os
import sys
import argparse
import datetime
from typing import Dict, Any, List
from supabase import create_client, Client

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from backend.config import settings

DEV_PASSWORD = "Test@1234!"

USERS_TO_SEED = [
    {
        "email": "admin@example.com",
        "full_name": "Alexander Vance (Admin)",
        "role": "admin",
        "scenario": "dashboards, agent invites, policies, global claim audit"
    },
    {
        "email": "agent1@example.com",
        "full_name": "Sarah Jenkins (Support Agent)",
        "role": "agent",
        "scenario": "queue locking, live chat, evidence inspection, case resolution"
    },
    {
        "email": "agent2@example.com",
        "full_name": "David Miller (Senior Agent)",
        "role": "agent",
        "scenario": "queue locking, live chat, multi-agent handover"
    },
    {
        "email": "customer1@example.com",
        "full_name": "Rahul Sharma",
        "role": "customer",
        "scenario": "6+ delivered recent orders (Reese's, Sony XM5, LG 27\", Keychron K2, ON Whey, Apple Watch S9) + 1 shipped order"
    },
    {
        "email": "customer2@example.com",
        "full_name": "Priya Patel",
        "role": "customer",
        "scenario": "order delivered 45 days ago (outside 30-day refund window -> deterministic auto-reject)"
    },
    {
        "email": "customer3@example.com",
        "full_name": "Vikram Malhotra",
        "role": "customer",
        "scenario": "customer already has 3 approved claims (abuse rule -> routes to human review)"
    },
    {
        "email": "customer4@example.com",
        "full_name": "Ananya Desai",
        "role": "customer",
        "scenario": "single high-value order above auto-approve cap (always routes to human review)"
    },
    {
        "email": "customer5@example.com",
        "full_name": "Karan Mehra",
        "role": "customer",
        "scenario": "brand new customer with no orders (empty state UI testing)"
    },
]

PRODUCTS_CATALOG = [
    # Electronics
    {
        "sku": "ELEC-SONY-XM5",
        "name": "Sony WH-1000XM5 Wireless Noise Cancelling Headphones",
        "brand": "Sony",
        "category": "Electronics",
        "description": "Industry-leading noise cancellation with Auto NC Optimizer, 30-hour battery life, and crystal-clear hands-free calling.",
        "price_inr": 29990.00,
        "attributes": {"color": "Black", "connectivity": "Bluetooth 5.2", "warranty": "1 Year"}
    },
    {
        "sku": "ELEC-APPLE-W9",
        "name": "Apple Watch Series 9 GPS 45mm",
        "brand": "Apple",
        "category": "Electronics",
        "description": "Smartwatch with S9 SiP, Double Tap gesture, brighter Always-On Retina display, and advanced health tracking.",
        "price_inr": 44900.00,
        "attributes": {"case_size": "45mm", "connectivity": "GPS", "band": "Midnight Sport Band"}
    },
    {
        "sku": "ELEC-JBL-FLIP6",
        "name": "JBL Flip 6 Portable Bluetooth Speaker",
        "brand": "JBL",
        "category": "Electronics",
        "description": "IP67 waterproof and dustproof portable speaker with 12 hours of playtime and bold JBL Original Pro Sound.",
        "price_inr": 8999.00,
        "attributes": {"color": "Ocean Blue", "waterproof": "IP67"}
    },
    {
        "sku": "ELEC-LOGI-MX3S",
        "name": "Logitech MX Master 3S Wireless Performance Mouse",
        "brand": "Logitech",
        "category": "Electronics",
        "description": "Quiet clicks mouse with 8K DPI tracking on glass, MagSpeed scrolling, and ergonomic design.",
        "price_inr": 9495.00,
        "attributes": {"dpi": 8000, "connectivity": "Bluetooth / Bolt USB"}
    },
    {
        "sku": "ELEC-LG-27GN",
        "name": "LG UltraGear 27\" QHD IPS Gaming Monitor (27GN800)",
        "brand": "LG",
        "category": "Electronics",
        "description": "144Hz 1ms IPS gaming monitor with HDR10, NVIDIA G-SYNC Compatible, and AMD FreeSync Premium.",
        "price_inr": 22499.00,
        "attributes": {"screen_size": "27 inch", "resolution": "2560x1440", "refresh_rate": "144Hz"}
    },
    {
        "sku": "ELEC-KEY-K2",
        "name": "Keychron K2 Wireless Mechanical Keyboard (Version 2)",
        "brand": "Keychron",
        "category": "Electronics",
        "description": "75% layout compact Bluetooth mechanical keyboard with Gateron G Pro Brown switches and RGB backlighting.",
        "price_inr": 7999.00,
        "attributes": {"switch": "Gateron Brown", "layout": "75%", "backlight": "RGB"}
    },
    {
        "sku": "ELEC-SAMS-BUDS2",
        "name": "Samsung Galaxy Buds2 Pro True Wireless Earbuds",
        "brand": "Samsung",
        "category": "Electronics",
        "description": "24-bit Hi-Fi audio with Intelligent Active Noise Cancellation, 360 Audio, and ergonomic fit.",
        "price_inr": 12990.00,
        "attributes": {"color": "Graphite", "anc": True}
    },
    {
        "sku": "ELEC-AMZ-KINDLE",
        "name": "Amazon Kindle Paperwhite (16 GB, 6.8\" Display)",
        "brand": "Amazon",
        "category": "Electronics",
        "description": "6.8\" 300 ppi glare-free display with adjustable warm light and up to 10 weeks of battery life.",
        "price_inr": 14999.00,
        "attributes": {"storage": "16 GB", "screen": "6.8 inch 300ppi"}
    },

    # Food & Grocery
    {
        "sku": "FOOD-REESE-PBC",
        "name": "Reese's Peanut Butter Cups (Pack of 6)",
        "brand": "Reese's",
        "category": "Food",
        "description": "Classic combination of smooth Hershey's milk chocolate and creamy peanut butter filling.",
        "price_inr": 499.00,
        "attributes": {"net_weight": "252g", "flavor": "Peanut Butter & Milk Chocolate"}
    },
    {
        "sku": "FOOD-NUTELLA-750",
        "name": "Nutella Hazelnut Spread with Cocoa 750g Glass Jar",
        "brand": "Nutella",
        "category": "Food",
        "description": "Delicious hazelnut spread crafted with selected quality ingredients and roasted hazelnuts.",
        "price_inr": 620.00,
        "attributes": {"container": "Glass Jar", "net_weight": "750g"}
    },
    {
        "sku": "FOOD-CAD-DMILK",
        "name": "Cadbury Dairy Milk Silk Chocolate Bar 150g",
        "brand": "Cadbury",
        "category": "Food",
        "description": "Rich, smooth and creamy chocolate made with the finest cocoa beans.",
        "price_inr": 195.00,
        "attributes": {"net_weight": "150g", "vegetarian": True}
    },
    {
        "sku": "FOOD-NEST-MAGGI",
        "name": "Maggi 2-Minute Masala Instant Noodles (Pack of 12)",
        "brand": "Maggi",
        "category": "Food",
        "description": "Favorite Indian instant noodles enriched with iron and roasted aromatic spices.",
        "price_inr": 168.00,
        "attributes": {"pack_size": "12 x 70g", "flavor": "Masala"}
    },

    # Health & Fitness
    {
        "sku": "HLTH-ON-WHEY5",
        "name": "Optimum Nutrition Gold Standard 100% Whey Protein 5 lb",
        "brand": "Optimum Nutrition",
        "category": "Health & Fitness",
        "description": "24g whey protein blend with whey protein isolate as primary ingredient and 5.5g naturally occurring BCAAs.",
        "price_inr": 7299.00,
        "attributes": {"flavor": "Double Rich Chocolate", "weight": "5 lbs (2.27 kg)"}
    },
    {
        "sku": "HLTH-BOLD-YOGA",
        "name": "Boldfit Anti-Slip Exercise Yoga Mat 6mm",
        "brand": "Boldfit",
        "category": "Health & Fitness",
        "description": "High-density TPE yoga mat with alignment lines, carry strap, and superior cushioning.",
        "price_inr": 999.00,
        "attributes": {"thickness": "6mm", "material": "TPE"}
    },
    {
        "sku": "HLTH-MILT-BOTTLE",
        "name": "Milton Thermosteel Flip Lid Flask 1000ml",
        "brand": "Milton",
        "category": "Health & Fitness",
        "description": "Double-wall vacuum insulated stainless steel bottle keeping beverages hot or cold for 24 hours.",
        "price_inr": 1140.00,
        "attributes": {"capacity": "1000 ml", "material": "Grade 304 Stainless Steel"}
    },

    # Fashion
    {
        "sku": "FASH-NIKE-AF1",
        "name": "Nike Air Force 1 '07 Men's Sneakers",
        "brand": "Nike",
        "category": "Fashion",
        "description": "Legendary basketball icon crafted from crisp leather with Nike Air cushioning for all-day comfort.",
        "price_inr": 8195.00,
        "attributes": {"color": "Triple White", "size": "UK 9"}
    },
    {
        "sku": "FASH-LEVI-501",
        "name": "Levi's 501 Original Fit Straight Leg Jeans",
        "brand": "Levi's",
        "category": "Fashion",
        "description": "The quintessential straight fit jean featuring signature button fly and durable 100% cotton denim.",
        "price_inr": 3799.00,
        "attributes": {"waist": "32", "inseam": "32", "wash": "Dark Indigo"}
    },

    # Home & Kitchen
    {
        "sku": "HOME-PHIL-AF",
        "name": "Philips Digital Air Fryer HD9252/90 4.1L",
        "brand": "Philips",
        "category": "Home",
        "description": "Rapid Air technology air fryer with 7 preset cooking menus, digital touch screen, and Keep Warm function.",
        "price_inr": 8499.00,
        "attributes": {"capacity": "4.1 Litres", "power": "1400W"}
    },
    {
        "sku": "HOME-PRES-INDUC",
        "name": "Prestige PIC 20 1200 Watt Induction Cooktop",
        "brand": "Prestige",
        "category": "Home",
        "description": "Compact induction cooktop with Indian menu options, aerodynamic cooling, and automatic voltage regulator.",
        "price_inr": 2395.00,
        "attributes": {"wattage": "1200W", "preset_menus": "Indian Menu Options"}
    },
    {
        "sku": "HOME-BORO-BOTTLE",
        "name": "Borosil Crysto Wide Mouth Clear Glass Bottle 750ml",
        "brand": "Borosil",
        "category": "Home",
        "description": "Borosil Crysto wide-mouth clear borosilicate glass bottle with stainless steel lid, 750ml capacity.",
        "price_inr": 695.00,
        "attributes": {"material": "Borosilicate Glass", "capacity": "750ml", "lid": "Stainless Steel"}
    }
]

def get_supabase_admin() -> Client:
    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        print("[ERROR] SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY is missing from environment.")
        sys.exit(1)
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)

def seed_users(supabase: Client) -> Dict[str, str]:
    """Create or update auth users and profiles. Returns email -> user_id map."""
    user_map = {}
    print("--- Seeding Auth Users & Profiles ---")

    for u in USERS_TO_SEED:
        email = u["email"]
        role = u["role"]
        name = u["full_name"]

        # Check existing user
        user_id = None
        try:
            # Look up profile by email first
            p_res = supabase.table("profiles").select("id").eq("email", email).execute()
            if p_res.data:
                user_id = p_res.data[0]["id"]
        except Exception:
            pass

        if not user_id:
            try:
                # Create via Admin API
                res = supabase.auth.admin.create_user({
                    "email": email,
                    "password": DEV_PASSWORD,
                    "email_confirm": True,
                    "user_metadata": {
                        "full_name": name,
                        "role": role,
                        "must_change_password": False
                    }
                })
                if res.user:
                    user_id = res.user.id
                    print(f"Created Auth User: {email} ({role}) -> {user_id}")
            except Exception as e:
                # User might exist in auth but not profile
                print(f"User {email} creation note: {e}")
                # Try fetching via admin list_users
                try:
                    users_res = supabase.auth.admin.list_users()
                    for usr in users_res:
                        if usr.email == email:
                            user_id = usr.id
                            break
                except Exception:
                    pass

        if user_id:
            user_map[email] = user_id
            # Upsert profile with proper role
            supabase.table("profiles").upsert({
                "id": user_id,
                "full_name": name,
                "email": email,
                "role": role,
                "is_active": True,
                "must_change_password": False
            }).execute()

    return user_map

def seed_products(supabase: Client) -> Dict[str, str]:
    """Upsert products catalog. Returns sku -> product_id map."""
    print("--- Seeding Products Catalog ---")
    sku_map = {}
    for p in PRODUCTS_CATALOG:
        res = supabase.table("products").upsert(p, on_conflict="sku").execute()
        if res.data:
            prod_id = res.data[0]["id"]
            sku_map[p["sku"]] = prod_id
        else:
            # Select id
            r = supabase.table("products").select("id").eq("sku", p["sku"]).single().execute()
            sku_map[p["sku"]] = r.data["id"]

    print(f"Upserted {len(sku_map)} products.")
    return sku_map

def seed_orders(supabase: Client, user_map: Dict[str, str], sku_map: Dict[str, str]):
    """Seed orders for test scenarios."""
    print("--- Seeding Orders & Scenarios ---")
    now = datetime.datetime.now(datetime.timezone.utc)

    # Helper to insert order + item
    def create_order(
        cust_email: str,
        order_num: str,
        sku: str,
        status: str,
        placed_days_ago: int,
        delivered_days_ago: int = None,
        quantity: int = 1
    ) -> Dict[str, Any]:
        cust_id = user_map.get(cust_email)
        prod_id = sku_map.get(sku)
        if not cust_id or not prod_id:
            return None

        # Fetch product price
        p_data = supabase.table("products").select("price_inr").eq("id", prod_id).single().execute()
        unit_price = float(p_data.data["price_inr"])
        total = unit_price * quantity

        placed_at = (now - datetime.timedelta(days=placed_days_ago)).isoformat()
        delivered_at = (now - datetime.timedelta(days=delivered_days_ago)).isoformat() if delivered_days_ago is not None else None

        o_res = supabase.table("orders").upsert({
            "order_number": order_num,
            "customer_id": cust_id,
            "status": status,
            "placed_at": placed_at,
            "delivered_at": delivered_at,
            "total_inr": total
        }, on_conflict="order_number").execute()

        order_id = o_res.data[0]["id"]

        # Reuse the existing line ID: upsert without a primary key inserts a
        # fresh row on every run, even when order_id/product_id are unchanged.
        existing_items = supabase.table("order_items").select("id").eq("order_id", order_id).eq("product_id", prod_id).execute().data or []
        if len(existing_items) > 1:
            raise RuntimeError(f"Duplicate items for {order_num}; run scripts.deduplicate_order_items first")
        item_payload = {
            "order_id": order_id,
            "product_id": prod_id,
            "quantity": quantity,
            "unit_price_inr": unit_price
        }
        if existing_items:
            item_payload["id"] = existing_items[0]["id"]
        item_res = supabase.table("order_items").upsert(item_payload).execute()

        return {"order_id": order_id, "order_item_id": item_res.data[0]["id"]}

    # Scenario 1: customer1@example.com (Rahul Sharma)
    # 6 delivered recent orders + 1 shipped order + 2 low-value items for instant-refund demo
    c1_orders = [
        ("ORD-2026-100001", "FOOD-REESE-PBC", "delivered", 8, 5, 2),
        ("ORD-2026-100002", "ELEC-SONY-XM5", "delivered", 10, 7, 1),
        ("ORD-2026-100003", "ELEC-LG-27GN", "delivered", 14, 10, 1),
        ("ORD-2026-100004", "ELEC-KEY-K2", "delivered", 6, 3, 1),
        ("ORD-2026-100005", "HLTH-ON-WHEY5", "delivered", 12, 8, 1),
        ("ORD-2026-100006", "ELEC-APPLE-W9", "delivered", 5, 2, 1),
        ("ORD-2026-100007", "FASH-NIKE-AF1", "shipped", 3, None, 1),  # In transit
        # Low-value items — trigger instant auto-refund (< ₹400)
        ("ORD-2026-100008", "FOOD-CAD-DMILK", "delivered", 4, 2, 1),   # ₹195
        ("ORD-2026-100009", "FOOD-NEST-MAGGI", "delivered", 7, 4, 1),  # ₹168
    ]
    for num, sku, st, p_days, d_days, qty in c1_orders:
        create_order("customer1@example.com", num, sku, st, p_days, d_days, qty)

    # Scenario 2: customer2@example.com (Delivered 45 days ago -> outside refund window)
    create_order("customer2@example.com", "ORD-2026-200001", "HOME-PHIL-AF", "delivered", 50, 45, 1)

    # Scenario 3: customer3@example.com (Already has 3 approved claims -> abuse rule)
    res_c3_1 = create_order("customer3@example.com", "ORD-2026-300001", "FOOD-CAD-DMILK", "delivered", 25, 20, 1)
    res_c3_2 = create_order("customer3@example.com", "ORD-2026-300002", "FOOD-NEST-MAGGI", "delivered", 22, 18, 1)
    res_c3_3 = create_order("customer3@example.com", "ORD-2026-300003", "HLTH-BOLD-YOGA", "delivered", 18, 14, 1)
    create_order("customer3@example.com", "ORD-2026-300004", "ELEC-JBL-FLIP6", "delivered", 10, 6, 1)

    # Seed 3 prior approved claims for customer3
    c3_id = user_map.get("customer3@example.com")
    if c3_id and res_c3_1 and res_c3_2 and res_c3_3:
        claims_to_seed = [
            ("CLM-PRIOR-0001", res_c3_1["order_item_id"], 195.00, "Melted chocolate on delivery"),
            ("CLM-PRIOR-0002", res_c3_2["order_item_id"], 168.00, "Torn packaging leaking noodles"),
            ("CLM-PRIOR-0003", res_c3_3["order_item_id"], 999.00, "Tear on side of yoga mat"),
        ]
        for c_num, o_item_id, amt, defect in claims_to_seed:
            supabase.table("claims").upsert({
                "claim_number": c_num,
                "order_item_id": o_item_id,
                "customer_id": c3_id,
                "status": "auto_approved",
                "claim_type": "visual",
                "defect_text": defect,
                "defect_category": "torn_or_broken",
                "refund_amount_inr": amt,
                "decision_source": "auto",
                "fraud_score": 10,
                "priority": "low"
            }, on_conflict="claim_number").execute()

    # Scenario 4: customer4@example.com (High-value item > ₹5000 -> always human review)
    create_order("customer4@example.com", "ORD-2026-400001", "ELEC-APPLE-W9", "delivered", 7, 4, 1)

    # Scenario 5: customer5@example.com (No orders -> empty state)
    print("customer5@example.com configured with 0 orders.")

def write_credentials_file():
    """Generates username_and_password.txt at the repository root."""
    txt_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "username_and_password.txt"))
    lines = [
        "DEV/TEST ONLY — never deploy these accounts",
        "=" * 80,
        f"{'Email':<28} | {'Password':<14} | {'Role':<10} | {'Scenario it exists to test'}",
        "-" * 80
    ]
    for u in USERS_TO_SEED:
        lines.append(f"{u['email']:<28} | {DEV_PASSWORD:<14} | {u['role']:<10} | {u['scenario']}")

    lines.append("=" * 80)
    lines.append("Note: All customer orders are priced in INR (₹). Currency formatted via en-IN.")

    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"\nWrote credentials file: {txt_path}")

def main():
    parser = argparse.ArgumentParser(description="Seed Supabase database for Claims Support Platform v2")
    parser.add_argument("--reset", action="store_true", help="Reset existing seed data before seeding")
    args = parser.parse_args()

    supabase = get_supabase_admin()
    print("Starting database seed process...")

    user_map = seed_users(supabase)
    sku_map = seed_products(supabase)
    seed_orders(supabase, user_map, sku_map)
    write_credentials_file()

    print("\nDatabase seed completed successfully!")

if __name__ == "__main__":
    main()
