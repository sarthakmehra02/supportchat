"""Upload reviewed primary catalog images to Supabase Storage and link rows."""

import datetime
import hashlib
import io
import json
import re
import sys
import time
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.db.supabase_client import db_manager
from scripts.seed import PRODUCTS_CATALOG


def _source_urls() -> dict[str, str]:
    source_file = PROJECT_ROOT / "seed" / "product_images" / "SOURCES.md"
    result = {}
    if not source_file.exists():
        return result
    for line in source_file.read_text(encoding="utf-8").splitlines():
        sku_match = re.match(r"\|\s*`([^`]+)`\s*\|", line)
        url_match = re.search(r"\[[^]]+\]\((https?://[^)]+)\)", line)
        if sku_match and url_match:
            result[sku_match.group(1)] = url_match.group(1)
    return result


def main() -> None:
    if not db_manager.client:
        raise RuntimeError("Supabase unavailable; no catalog images were uploaded")

    bucket = db_manager.client.storage.from_("product-images")
    catalog = {product["sku"]: product for product in PRODUCTS_CATALOG}
    source_urls = _source_urls()
    image_paths = {
        path.parent.name: path
        for path in (PROJECT_ROOT / "seed" / "product_images").glob("*/front_1.jpg")
    }
    missing_local = sorted(set(catalog) - set(image_paths))
    if missing_local:
        raise RuntimeError(f"Missing reviewed primary image(s): {missing_local}")

    skus = sorted(catalog)
    products = db_manager.client.table("products").select("id,sku,name").in_("sku", skus).execute().data or []
    product_by_sku = {product["sku"]: product for product in products}
    missing_products = sorted(set(skus) - set(product_by_sku))
    if missing_products:
        raise RuntimeError(f"Missing product rows in Supabase: {missing_products}")

    product_ids = [product["id"] for product in products]
    existing_rows = db_manager.client.table("product_images").select("*").in_("product_id", product_ids).execute().data or []
    existing_objects = bucket.list()

    backup_dir = PROJECT_ROOT / "backups" / (
        "catalog-images-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    )
    backup_dir.mkdir(parents=True, exist_ok=False)
    (backup_dir / "product_images_rows.json").write_text(json.dumps(existing_rows, indent=2), encoding="utf-8")
    (backup_dir / "storage_objects.json").write_text(json.dumps(existing_objects, indent=2, default=str), encoding="utf-8")

    imagehash = None
    try:
        import imagehash as imagehash_module
        from PIL import Image
        imagehash = (imagehash_module, Image)
    except ImportError:
        pass

    uploaded = []
    for sku in skus:
        path = image_paths[sku]
        image_bytes = path.read_bytes()
        sha256 = hashlib.sha256(image_bytes).hexdigest()
        storage_path = f"{sku}/front_1.jpg"
        for attempt in range(4):
            try:
                bucket.upload(
                    storage_path,
                    image_bytes,
                    {"content-type": "image/jpeg", "upsert": "true", "cache-control": "31536000"},
                )
                break
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(attempt + 1)

        phash = None
        if imagehash:
            hash_module, image_module = imagehash
            with image_module.open(io.BytesIO(image_bytes)) as image:
                phash = str(hash_module.phash(image))

        product_id = product_by_sku[sku]["id"]
        matching_rows = [
            row for row in existing_rows
            if row.get("product_id") == product_id and row.get("view") == "front"
        ]
        if len(matching_rows) > 1:
            raise RuntimeError(f"Multiple front image rows already exist for {sku}; refusing to guess which to replace")

        row_data = {
            "product_id": product_id,
            "storage_path": storage_path,
            "view": "front",
            "source_url": source_urls.get(sku),
            "sha256": sha256,
            "phash": phash,
        }
        if matching_rows:
            db_manager.client.table("product_images").update(row_data).eq("id", matching_rows[0]["id"]).execute()
        else:
            db_manager.client.table("product_images").insert(row_data).execute()

        stored = bucket.download(storage_path)
        if hashlib.sha256(stored).hexdigest() != sha256:
            raise RuntimeError(f"Storage checksum verification failed for {sku}")
        uploaded.append({"sku": sku, "storage_path": storage_path, "sha256": sha256})

    print(json.dumps({
        "backup": str(backup_dir),
        "images_uploaded_and_verified": len(uploaded),
        "products": uploaded,
    }, indent=2))


if __name__ == "__main__":
    main()
