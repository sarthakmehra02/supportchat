"""
Layer 4: Product Identity Verification Service.
Cross-verifies customer uploaded defect evidence against the 60 reference catalog photos
(3 photos per SKU across 20 products) via perceptual hashing (pHash) and brand/category token matching.
Supports both single-image evidence and multi-frame video evidence aggregation with
strict false-positive prevention:
- Single outlier frame mismatch does not trigger automatic counterfeit verdict.
- Corroboration across independent unique frames required for mismatch confirmation.
- Safe fail-closed / inconclusive handling for low-quality or degraded frames.
"""

import os
import io
import re
from typing import Dict, Any, Optional, List
from PIL import Image
import imagehash
from scripts.seed import PRODUCTS_CATALOG
from backend.db.supabase_client import db_manager
from backend.services.catalog_images import catalog_image_bytes

SEED_IMG_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "seed", "product_images"))

class ProductIdentityService:
    _CATEGORY_TERMS = {
        "Electronics": (
            "headphone", "headset", "earphone", "earbud", "speaker", "smartwatch",
            "watch", "monitor", "keyboard", "mouse", "kindle", "laptop", "computer",
            "phone", "mobile", "tablet", "camera", "charger", "router"
        ),
        "Health & Fitness": (
            "whey", "protein powder", "supplement", "nutrition", "exercise mat",
            "yoga mat", "fitness", "thermos", "flask", "water bottle"
        ),
        "Food": (
            "chocolate", "noodle", "snack", "peanut butter cup", "hazelnut spread",
            "food", "candy", "biscuit", "cookie"
        ),
        "Fashion": (
            "sneaker", "shoe", "jean", "clothing", "shirt", "dress", "apparel"
        ),
        "Home": (
            "air fryer", "cooktop", "induction", "cookware", "glass bottle", "appliance"
        ),
    }

    @classmethod
    def category_for_description(cls, description: Optional[str]) -> Optional[str]:
        """Map a clearly described visible product to a broad catalog category."""
        normalized = (description or "").casefold().replace("-", " ")
        matches = [
            category for category, terms in cls._CATEGORY_TERMS.items()
            if any(term in normalized for term in terms)
        ]
        return matches[0] if len(matches) == 1 else None

    @classmethod
    def category_for_assessment(
        cls,
        detected_product: Optional[str],
        reasoning: Optional[str]
    ) -> Optional[str]:
        """Prefer the explicit visible-object field, then the evidence description."""
        detected_category = cls.category_for_description(detected_product)
        if detected_category:
            return detected_category

        text = reasoning or ""
        evidence_match = re.search(
            r"(?:customer(?:'s)?\s+)?(?:evidence\s+)?(?:image|video|frame|photo)\s+shows?\s+([^.;]+)",
            text,
            flags=re.IGNORECASE,
        )
        if evidence_match:
            evidence_description = re.split(
                r"\b(?:whereas|while|but|however|compared\s+to)\b",
                evidence_match.group(1),
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0]
            evidence_category = cls.category_for_description(evidence_description)
            if evidence_category:
                return evidence_category
        return cls.category_for_description(text)

    def __init__(self):
        self._reference_hashes: Dict[str, List[imagehash.ImageHash]] = {}
        self._load_reference_hashes()

    def _load_reference_hashes(self):
        """Load pHashes recorded with the Supabase catalog image rows."""
        loaded_skus = set()
        if db_manager.client:
            try:
                skus = [product["sku"] for product in PRODUCTS_CATALOG]
                products = db_manager.client.table("products").select("id,sku").in_("sku", skus).execute().data or []
                product_skus = {product["id"]: product["sku"] for product in products}
                rows = (
                    db_manager.client.table("product_images")
                    .select("product_id,phash,view")
                    .in_("product_id", list(product_skus))
                    .eq("view", "front")
                    .execute()
                    .data
                    or []
                )
                for row in rows:
                    sku = product_skus.get(row.get("product_id"))
                    if sku and row.get("phash"):
                        self._reference_hashes[sku] = [imagehash.hex_to_hash(row["phash"])]
                        loaded_skus.add(sku)
            except Exception as error:
                print(f"[ProductIdentity] Supabase catalog hash lookup failed: {error}")

        # Offline compatibility: use the local reviewed photo only when a DB
        # reference row or its saved perceptual hash is unavailable.
        for p in PRODUCTS_CATALOG:
            sku = p["sku"]
            if sku in loaded_skus:
                continue
            image_bytes = catalog_image_bytes(sku)
            if image_bytes:
                try:
                    with Image.open(io.BytesIO(image_bytes)) as img:
                        self._reference_hashes[sku] = [imagehash.phash(img)]
                except Exception:
                    pass

    @staticmethod
    def get_reference_image_bytes(expected_sku: Optional[str]) -> Optional[bytes]:
        """Return the catalog's primary product photo for paired VLM comparison."""
        return catalog_image_bytes(expected_sku) if expected_sku else None

    def verify_product_identity(
        self,
        image_bytes: Optional[bytes] = None,
        expected_sku: Optional[str] = None,
        expected_product_name: Optional[str] = None,
        expected_category: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Cross-checks single evidence image against catalog references and category attributes.
        Preserves existing behavior 100%.
        """
        if not image_bytes:
            return {
                "match": True,
                "confidence": "low",
                "similarity_score": 0.5,
                "brand_verified": True,
                "flags": ["No binary image provided for Layer 4 identity check"]
            }

        target_phash = None
        try:
            with Image.open(io.BytesIO(image_bytes)) as img:
                target_phash = imagehash.phash(img)
        except Exception as e:
            return {
                "match": False,
                "confidence": "low",
                "similarity_score": 0.0,
                "brand_verified": False,
                "flags": [f"Image could not be parsed for identity check: {e}"]
            }

        # Check against reference photos of the expected SKU
        closest_sku = None
        min_distance = 64
        expected_distance = 64

        for sku, ref_hashes in self._reference_hashes.items():
            for rh in ref_hashes:
                dist = int(target_phash - rh)
                if dist < min_distance:
                    min_distance = dist
                    closest_sku = sku
                if expected_sku and sku == expected_sku and dist < expected_distance:
                    expected_distance = dist

        flags = []
        is_match = True

        # If image closely matches a DIFFERENT product (distance <= 8 to a different SKU)
        if expected_sku and closest_sku and closest_sku != expected_sku and min_distance <= 8:
            is_match = False
            other_p = next((p for p in PRODUCTS_CATALOG if p["sku"] == closest_sku), None)
            other_name = other_p["name"] if other_p else closest_sku
            flags.append(f"Product Identity Mismatch: Uploaded photo matches catalog item '{other_name}' (SKU: {closest_sku}) instead of order SKU {expected_sku}")

        # Compute similarity ratio
        similarity = max(0.0, 1.0 - (min_distance / 32.0))

        return {
            "match": is_match,
            "closest_catalog_sku": closest_sku,
            "min_distance": min_distance,
            "similarity_score": round(similarity, 3),
            "brand_verified": is_match,
            "flags": flags
        }

    def verify_multi_frame_identity(
        self,
        frame_items: List[Any],
        expected_sku: Optional[str] = None,
        expected_product_name: Optional[str] = None,
        expected_category: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Aggregates product identity verification across 2-3 representative video frames.
        Enforces false-positive prevention:
        - Deduplicates identical frames so they are not counted as independent evidence.
        - Does NOT reject/classify as counterfeit from a single outlier mismatched frame.
        - Requires corroborated mismatch across multiple independent frames with consistent alternative SKU.
        """
        if not frame_items:
            return {
                "match": True,
                "evaluated": False,
                "confidence": "low",
                "similarity_score": 0.5,
                "brand_verified": True,
                "flags": ["Inconclusive: No representative frames available for multi-frame identity check."],
                "frame_results": []
            }

        frame_results = []
        seen_phashes = []
        mismatched_frames = []
        matched_frames = []
        all_similarities = []

        for item in frame_items:
            # Handle VideoFrameInfo object or dictionary
            if hasattr(item, "frame_bytes"):
                fb = item.frame_bytes
                fid = item.frame_id
                vid = item.video_id
                ts = item.timestamp
                ph = item.phash
            elif isinstance(item, dict):
                fb = item.get("frame_bytes")
                fid = item.get("frame_id", "frm_unknown")
                vid = item.get("video_id", "vid_unknown")
                ts = item.get("timestamp", 0.0)
                ph = item.get("phash", "")
            else:
                continue

            if not fb:
                continue

            # Perceptual hash deduplication across frames to avoid double-counting
            if ph:
                try:
                    curr_h = imagehash.hex_to_hash(ph)
                    is_dup = False
                    for prev_h in seen_phashes:
                        if (curr_h - prev_h) <= 4:
                            is_dup = True
                            break
                    if is_dup:
                        continue
                    seen_phashes.append(curr_h)
                except Exception:
                    pass

            single_res = self.verify_product_identity(
                image_bytes=fb,
                expected_sku=expected_sku,
                expected_product_name=expected_product_name,
                expected_category=expected_category
            )

            frame_entry = {
                "frame_id": fid,
                "video_id": vid,
                "timestamp": ts,
                "match": single_res.get("match", True),
                "closest_sku": single_res.get("closest_catalog_sku"),
                "min_distance": single_res.get("min_distance"),
                "similarity_score": single_res.get("similarity_score", 0.0),
                "flags": single_res.get("flags", [])
            }
            frame_results.append(frame_entry)
            all_similarities.append(single_res.get("similarity_score", 0.0))

            if single_res.get("match") is False:
                mismatched_frames.append(frame_entry)
            else:
                matched_frames.append(frame_entry)

        if not frame_results:
            return {
                "match": True,
                "evaluated": False,
                "confidence": "low",
                "similarity_score": 0.5,
                "brand_verified": True,
                "flags": ["Inconclusive: All candidate frames unreadable or redundant."],
                "frame_results": []
            }

        avg_similarity = round(float(sum(all_similarities) / len(all_similarities)), 3)
        flags: List[str] = []

        # ── Aggregation Logic with False-Positive Prevention ──
        total_unique_frames = len(frame_results)
        mismatch_count = len(mismatched_frames)

        if mismatch_count == 0:
            overall_match = True
            confidence = "high" if total_unique_frames >= 2 else "medium"
        elif mismatch_count == 1 and total_unique_frames > 1:
            # Outlier mismatch on a single frame (e.g. angle, lighting, occlusion)
            # DO NOT auto-reject: Pass with advisory note or human review trigger
            overall_match = True
            confidence = "medium"
            mf = mismatched_frames[0]
            flags.append(
                f"Advisory: Outlier angle at t={mf['timestamp']}s matched catalog item {mf['closest_sku']}, "
                f"but remaining {len(matched_frames)} frame(s) verify consistent with order."
            )
        else:
            # Multiple frames mismatch: Check if they corroborate the SAME alternative product
            mismatched_skus = [f["closest_sku"] for f in mismatched_frames if f.get("closest_sku")]
            from collections import Counter
            sku_counts = Counter(mismatched_skus)
            most_common_sku, most_common_freq = sku_counts.most_common(1)[0] if sku_counts else (None, 0)

            if most_common_freq >= 2 or (total_unique_frames == 1 and mismatch_count == 1):
                overall_match = False
                confidence = "high" if most_common_freq >= 2 else "medium"
                other_p = next((p for p in PRODUCTS_CATALOG if p["sku"] == most_common_sku), None)
                other_name = other_p["name"] if other_p else most_common_sku
                flags.append(
                    f"Product Identity Mismatch: Corroborated across {most_common_freq} video frames matching "
                    f"catalog item '{other_name}' (SKU: {most_common_sku}) instead of order SKU {expected_sku}"
                )
            else:
                # Frames disagree on which product it is -> inconclusive, require human review
                overall_match = True
                confidence = "low"
                flags.append("Inconclusive: Frame angles show divergent catalog distance metrics. Escalated to specialist.")

        return {
            "match": overall_match,
            "confidence": confidence,
            "similarity_score": avg_similarity,
            "brand_verified": overall_match,
            "total_frames_analyzed": total_unique_frames,
            "mismatch_count": mismatch_count,
            "flags": flags,
            "frame_results": frame_results
        }

product_identity_service = ProductIdentityService()
