import os
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Query, Depends
from backend.db.supabase_client import db_manager
from scripts.seed import PRODUCTS_CATALOG
from backend.services.catalog_images import catalog_image_url

router = APIRouter(prefix="/api/products", tags=["Products"])

SEED_IMAGE_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "seed", "product_images")
)


def _use_catalog_images(products: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Expose the Supabase-backed primary image for each SKU."""
    for product in products:
        sku = product.get("sku")
        if not sku:
            product["product_images"] = []
            product["images"] = []
            product["thumbnail"] = None
            continue
        url = catalog_image_url(sku)
        image = {
            "view": "front",
            "storage_path": url,
            "source_url": url,
            "image_url": url,
            "is_primary": True,
        }
        product["product_images"] = [image]
        product["images"] = [image]
        product["thumbnail"] = url
    return products

@router.get("")
def list_products(
    category: Optional[str] = None,
    search: Optional[str] = None
) -> List[Dict[str, Any]]:
    """List all active products in the catalog."""
    if db_manager.client:
        try:
            q = db_manager.client.table("products").select("*, product_images(*)").eq("is_active", True)
            if category:
                q = q.eq("category", category)
            if search:
                q = q.ilike("name", f"%{search}%")
            res = q.execute()
            if res.data:
                return _use_catalog_images(res.data)
        except Exception as e:
            print(f"Products query error: {e}")

    # Fallback to local catalog definitions with local reference images
    results = []
    base_img_dir = SEED_IMAGE_DIR

    for p in PRODUCTS_CATALOG:
        if category and p.get("category", "").lower() != category.lower():
            continue
        if search and search.lower() not in p.get("name", "").lower():
            continue

        sku = p["sku"]
        sku_dir = os.path.join(base_img_dir, sku)
        images = []
        if os.path.isdir(sku_dir):
            for f in sorted(os.listdir(sku_dir)):
                if f.endswith((".jpg", ".png")):
                    if sku == "ELEC-SONY-XM5" and f.lower() != "front_1.jpg":
                        continue
                    images.append({
                        "view": "front" if "front" in f else ("side" if "side" in f else "packaging"),
                        "storage_path": f"/images/{sku}/{f}",
                        "source_url": catalog_image_url(sku, f)
                    })

        results.append({
            "id": f"prod_{sku.lower()}",
            "sku": sku,
            "name": p["name"],
            "brand": p["brand"],
            "category": p["category"],
            "description": p["description"],
            "price_inr": p["price_inr"],
            "attributes": p.get("attributes", {}),
            "is_active": True,
            "images": images,
            "thumbnail": images[0]["source_url"] if images else None
        })

    return results

@router.get("/{product_id}")
def get_product(product_id: str) -> Dict[str, Any]:
    """Retrieve detailed product information by ID or SKU."""
    if db_manager.client:
        try:
            res = db_manager.client.table("products").select("*, product_images(*)").or_(f"id.eq.{product_id},sku.eq.{product_id}").single().execute()
            if res.data:
                return _use_catalog_images([res.data])[0]
        except Exception:
            pass

    # Search local catalog
    for p in PRODUCTS_CATALOG:
        if p["sku"] == product_id or f"prod_{p['sku'].lower()}" == product_id:
            return p

    raise HTTPException(status_code=404, detail="Product not found in catalog")
