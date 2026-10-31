"""Database-first accessors for the product catalog's reference images."""

import os
import re
from pathlib import Path
from urllib.parse import quote


SEED_IMAGE_DIR = Path(__file__).resolve().parents[2] / "seed" / "product_images"


def _product_image_record(sku: str, filename: str = "front_1.jpg"):
    """Look up a product image row in Supabase; only primary photos are cataloged."""
    if filename != "front_1.jpg":
        return None
    try:
        from backend.db.supabase_client import db_manager

        if not db_manager.client:
            return None
        product = db_manager.client.table("products").select("id").eq("sku", sku).limit(1).execute().data
        if not product:
            return None
        rows = (
            db_manager.client.table("product_images")
            .select("storage_path,sha256,source_url,view")
            .eq("product_id", product[0]["id"])
            .eq("view", "front")
            .limit(1)
            .execute()
            .data
        )
        return rows[0] if rows else None
    except Exception as error:
        print(f"[CatalogImages] Supabase lookup failed for {sku}: {error}")
        return None


def catalog_image_bytes(sku: str, filename: str = "front_1.jpg"):
    """Load the primary image from Supabase Storage, with a local offline fallback."""
    record = _product_image_record(sku, filename)
    if record:
        try:
            from backend.db.supabase_client import db_manager

            image_bytes = db_manager.client.storage.from_("product-images").download(record["storage_path"])
            if image_bytes:
                return image_bytes
        except Exception as error:
            print(f"[CatalogImages] Supabase download failed for {sku}: {error}")

    try:
        return (SEED_IMAGE_DIR / sku / filename).read_bytes()
    except OSError:
        return None


def catalog_image_url(sku: str, filename: str = "front_1.jpg") -> str:
    """Return a public DB image URL, falling back to a versioned local image."""
    clean_sku = str(sku or "")
    clean_filename = Path(str(filename or "front_1.jpg")).name
    if not re.fullmatch(r"[A-Za-z0-9_-]+", clean_sku):
        raise ValueError("Invalid catalog SKU")

    record = _product_image_record(clean_sku, clean_filename)
    if record:
        try:
            from backend.db.supabase_client import db_manager

            public_url = db_manager.client.storage.from_("product-images").get_public_url(record["storage_path"])
            version = (record.get("sha256") or "")[:12]
            if version:
                return f"{public_url}{'&' if '?' in public_url else '?'}v={version}"
            return public_url
        except Exception as error:
            print(f"[CatalogImages] Supabase public URL failed for {clean_sku}: {error}")

    image_path = SEED_IMAGE_DIR / clean_sku / clean_filename
    try:
        version = image_path.stat().st_mtime_ns
    except OSError:
        version = 0

    return f"/seed/product_images/{quote(clean_sku)}/{quote(clean_filename)}?v={version}"
