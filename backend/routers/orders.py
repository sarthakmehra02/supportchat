import datetime
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Depends
from backend.auth.deps import get_current_user
from backend.db.supabase_client import db_manager
from scripts.seed import PRODUCTS_CATALOG
from backend.services.catalog_images import catalog_image_url

router = APIRouter(prefix="/api/orders", tags=["Orders"])

# Product lookup cache
PRODUCT_BY_SKU = {p["sku"]: p for p in PRODUCTS_CATALOG}

def get_demo_orders(user_email: str) -> List[Dict[str, Any]]:
    """Generates customer-specific realistic orders based on user scenario."""
    now = datetime.datetime.now(datetime.timezone.utc)
    email = (user_email or "").lower().strip()

    if "customer5" in email:
        return []

    if "customer2" in email:
        # Delivered 45 days ago (outside return window)
        del_date = now - datetime.timedelta(days=45)
        placed_date = del_date - datetime.timedelta(days=5)
        p = PRODUCT_BY_SKU["HOME-PHIL-AF"]
        return [{
            "id": "ord_c2_001",
            "order_number": "ORD-2026-200001",
            "status": "delivered",
            "placed_at": placed_date.isoformat(),
            "delivered_at": del_date.isoformat(),
            "total_inr": p["price_inr"],
            "items": [{
                "id": "item_c2_001",
                "product_id": "prod_home-phil-af",
                "product_name": p["name"],
                "sku": p["sku"],
                "category": p["category"],
                "quantity": 1,
                "unit_price_inr": p["price_inr"],
                "image_url": catalog_image_url(p['sku']),
                "has_open_claim": False,
                "claim_id": None
            }]
        }]

    if "customer3" in email:
        # Has 3 approved claims + 1 fresh delivered order
        del_date = now - datetime.timedelta(days=6)
        placed_date = del_date - datetime.timedelta(days=4)
        p = PRODUCT_BY_SKU["ELEC-JBL-FLIP6"]
        return [{
            "id": "ord_c3_001",
            "order_number": "ORD-2026-300004",
            "status": "delivered",
            "placed_at": placed_date.isoformat(),
            "delivered_at": del_date.isoformat(),
            "total_inr": p["price_inr"],
            "items": [{
                "id": "item_c3_001",
                "product_id": "prod_elec-jbl-flip6",
                "product_name": p["name"],
                "sku": p["sku"],
                "category": p["category"],
                "quantity": 1,
                "unit_price_inr": p["price_inr"],
                "image_url": catalog_image_url(p['sku']),
                "has_open_claim": False,
                "claim_id": None
            }]
        }]

    if "customer4" in email:
        # High-value single order (Apple Watch S9 ₹44,900)
        del_date = now - datetime.timedelta(days=4)
        placed_date = del_date - datetime.timedelta(days=3)
        p = PRODUCT_BY_SKU["ELEC-APPLE-W9"]
        return [{
            "id": "ord_c4_001",
            "order_number": "ORD-2026-400001",
            "status": "delivered",
            "placed_at": placed_date.isoformat(),
            "delivered_at": del_date.isoformat(),
            "total_inr": p["price_inr"],
            "items": [{
                "id": "item_c4_001",
                "product_id": "prod_elec-apple-w9",
                "product_name": p["name"],
                "sku": p["sku"],
                "category": p["category"],
                "quantity": 1,
                "unit_price_inr": p["price_inr"],
                "image_url": catalog_image_url(p['sku']),
                "has_open_claim": False,
                "claim_id": None
            }]
        }]

    # Default / customer1: 6 delivered recent orders + 1 shipped order
    orders = []
    c1_specs = [
        ("ORD-2026-100001", "FOOD-REESE-PBC", "delivered", 8, 5, 2),
        ("ORD-2026-100002", "ELEC-SONY-XM5", "delivered", 10, 7, 1),
        ("ORD-2026-100003", "ELEC-LG-27GN", "delivered", 14, 10, 1),
        ("ORD-2026-100004", "ELEC-KEY-K2", "delivered", 6, 3, 1),
        ("ORD-2026-100005", "HLTH-ON-WHEY5", "delivered", 12, 8, 1),
        ("ORD-2026-100006", "ELEC-APPLE-W9", "delivered", 5, 2, 1),
        ("ORD-2026-100007", "FASH-NIKE-AF1", "shipped", 3, None, 1), # In transit
    ]

    for num, sku, status, p_days, d_days, qty in c1_specs:
        p = PRODUCT_BY_SKU.get(sku, {})
        unit_price = p.get("price_inr", 1000.0)
        p_date = (now - datetime.timedelta(days=p_days)).isoformat()
        d_date = (now - datetime.timedelta(days=d_days)).isoformat() if d_days is not None else None

        orders.append({
            "id": f"ord_{num.lower().replace('-', '_')}",
            "order_number": num,
            "status": status,
            "placed_at": p_date,
            "delivered_at": d_date,
            "total_inr": unit_price * qty,
            "items": [{
                "id": f"item_{num.lower().replace('-', '_')}_1",
                "product_id": f"prod_{sku.lower()}",
                "product_name": p.get("name", "Product"),
                "sku": sku,
                "category": p.get("category", "General"),
                "quantity": qty,
                "unit_price_inr": unit_price,
                "image_url": catalog_image_url(sku),
                "has_open_claim": False,
                "claim_id": None
            }]
        })

    return orders

def annotate_claim_eligibility(order: Dict[str, Any], window_days: int = 30) -> Dict[str, Any]:
    """Computes return window eligibility and explains reasons if locked."""
    # Supabase's joined relation and demo orders share one frontend contract.
    order = dict(order)
    items = []
    for source in order.get("items", order.get("order_items", [])) or []:
        item = dict(source)
        product = item.get("products") or {}
        item["product_name"] = item.get("product_name") or product.get("name") or "Purchased item"
        item["sku"] = item.get("sku") or product.get("sku")
        item["category"] = item.get("category") or product.get("category")
        if item.get("sku"):
            item["image_url"] = catalog_image_url(item['sku'])
        items.append(item)
    order["items"] = items
    now = datetime.datetime.now(datetime.timezone.utc)
    status = order.get("status")
    delivered_at_str = order.get("delivered_at")
    order["return_window_days"] = window_days

    for item in order.get("items", []):
        item["return_window_days"] = window_days
        if item.get("has_open_claim"):
            item["can_claim"] = False
            item["ineligible_reason"] = f"Claim already filed ({item.get('claim_id')})"
            continue

        if status != "delivered":
            item["can_claim"] = False
            item["ineligible_reason"] = f"Item is not yet delivered ({str(status or 'pending').title()})"
            continue

        if not delivered_at_str:
            item["can_claim"] = False
            item["ineligible_reason"] = "Delivery date unrecorded"
            continue

        try:
            delivered_at = datetime.datetime.fromisoformat(delivered_at_str.replace("Z", "+00:00"))
            if delivered_at.tzinfo is None:
                delivered_at = delivered_at.replace(tzinfo=datetime.timezone.utc)
            delta = now - delivered_at
            days_since = delta.days
            item["days_since_delivery"] = days_since

            if days_since < 0:
                item["can_claim"] = False
                item["ineligible_reason"] = "Delivery date is in the future"
            elif now > delivered_at + datetime.timedelta(days=window_days):
                item["can_claim"] = False
                expiry_date = (delivered_at + datetime.timedelta(days=window_days)).strftime("%d %b %Y")
                item["ineligible_reason"] = f"Return window closed on {expiry_date} ({days_since} days since delivery, max {window_days} days)"
            else:
                item["can_claim"] = True
                days_left = window_days - days_since
                item["ineligible_reason"] = None
                item["eligible_info"] = f"Eligible for refund/claim ({days_left} of {window_days} days remaining)"
        except Exception:
            item["can_claim"] = False
            item["ineligible_reason"] = "Delivery date could not be verified"

    return order

@router.get("")
def list_orders(current_user: Dict[str, Any] = Depends(get_current_user)) -> List[Dict[str, Any]]:
    """List orders belonging to authenticated customer."""
    user_id = current_user.get("id")
    email = current_user.get("email", "")
    role = current_user.get("role", "customer")

    policies = db_manager.get_policies()
    raw_window = policies.get("max_refund_days") or policies.get("refund_window_days") or 30
    window_days = int(raw_window)

    if db_manager.client:
        try:
            q = db_manager.client.table("orders").select("*, order_items(*, products(*, product_images(*)))")
            if role == "customer":
                q = q.eq("customer_id", user_id)
            res = q.order("placed_at", desc=True).execute()
            if res.data:
                annotated = [annotate_claim_eligibility(o, window_days) for o in res.data]
                return annotated
        except Exception as e:
            print(f"Error fetching DB orders: {e}")

    # Fallback to test scenario orders
    demo_orders = get_demo_orders(email)
    return [annotate_claim_eligibility(o, window_days) for o in demo_orders]

@router.get("/{order_id}")
def get_order_detail(order_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """Retrieve detailed order information with item claim eligibility."""
    user_id = current_user.get("id")
    email = current_user.get("email", "")
    is_staff = current_user.get("role") in {"agent", "admin"}

    policies = db_manager.get_policies()
    raw_window = policies.get("max_refund_days") or policies.get("refund_window_days") or 30
    window_days = int(raw_window)

    if db_manager.client:
        try:
            query = db_manager.client.table("orders").select("*, order_items(*, products(*, product_images(*)))").eq("id", order_id)
            if not is_staff:
                query = query.eq("customer_id", user_id)
            row = query.single().execute().data
            if row and (is_staff or (user_id and str(row.get("customer_id")) == str(user_id))):
                return annotate_claim_eligibility(row, window_days)
        except Exception:
            pass

    demo_orders = get_demo_orders(email)
    for o in demo_orders:
        if o["id"] == order_id or o["order_number"] == order_id:
            return annotate_claim_eligibility(o, window_days)

    raise HTTPException(status_code=404, detail="Order not found")
