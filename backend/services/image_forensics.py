"""
Layer 1 Image Forensics Engine:
- Magic-byte file format verification (JPEG, PNG, WEBP)
- Cryptographic SHA-256 hashing
- Perceptual hashing (pHash) for near-duplicate cross-claim matching
- EXIF metadata inspection (camera hardware, GPS, timestamp, editing software)
- AI-generator parameter and text chunk scanning
"""

import io
import re
import hashlib
from typing import Dict, Any, Tuple, List, Optional
from PIL import Image
import imagehash

# Prior submitted hashes in-memory registry for cross-claim duplicate detection
_HASH_REGISTRY: Dict[str, Dict[str, str]] = {}

class ImageForensicsEngine:
    @staticmethod
    def validate_magic_bytes(data: bytes) -> Tuple[bool, str]:
        """
        Verify header magic bytes. Reject any non-authentic image payload.
        """
        if not data or len(data) < 12:
            return False, "UNKNOWN"

        # JPEG: FF D8 FF
        if data[:3] == b"\xFF\xD8\xFF":
            return True, "image/jpeg"

        # PNG: 89 50 4E 47 0D 0A 1A 0A
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return True, "image/png"

        # WEBP: RIFF .... WEBP
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return True, "image/webp"

        return False, "UNKNOWN"

    @staticmethod
    def calculate_hashes(data: bytes) -> Tuple[str, Optional[str]]:
        """Calculate exact SHA-256 and perceptual pHash."""
        sha256 = hashlib.sha256(data).hexdigest()
        phash_str = None
        try:
            with Image.open(io.BytesIO(data)) as img:
                ph = imagehash.phash(img)
                phash_str = str(ph)
        except Exception as e:
            print(f"[ImageForensics] pHash computation warning: {e}")

        return sha256, phash_str

    @staticmethod
    def scan_ai_metadata(data: bytes) -> List[str]:
        """
        Scan raw image bytes and text chunks for AI image generation markers.
        """
        flags = []
        raw_header = data[:65536]  # check first 64KB where metadata headers reside

        ai_patterns = [
            (b"parameters", "Contains Stable Diffusion parameters metadata chunk"),
            (b"Negative prompt:", "Contains Stable Diffusion negative prompt parameter"),
            (b"Steps:", "Contains AI diffusion sampler steps metadata"),
            (b"Seed:", "Contains AI diffusion seed metadata"),
            (b"ComfyUI", "Generated via ComfyUI workflow"),
            (b"InvokeAI", "Generated via InvokeAI tool"),
            (b"Midjourney", "Generated via Midjourney tool"),
            (b"DALL-E", "Generated via OpenAI DALL-E"),
            (b"Adobe Photoshop", "Edited using Adobe Photoshop software")
        ]

        for pattern, desc in ai_patterns:
            if pattern in raw_header:
                flags.append(desc)

        return flags

    @staticmethod
    def check_duplicate_registry(sha256: str, phash: Optional[str], current_claim_id: Optional[str]) -> List[str]:
        """
        Cross-check against prior claims for exact (SHA-256) or near-duplicate (pHash) re-use.
        """
        flags = []
        global _HASH_REGISTRY

        for claim_id, record in _HASH_REGISTRY.items():
            if current_claim_id and claim_id == current_claim_id:
                continue

            if record.get("sha256") == sha256:
                flags.append(f"Exact Duplicate Image: Matches prior claim #{claim_id[:8]} (SHA-256 collision)")
                break

            if phash and record.get("phash"):
                try:
                    h1 = imagehash.hex_to_hash(phash)
                    h2 = imagehash.hex_to_hash(record["phash"])
                    distance = h1 - h2
                    if distance <= 4:
                        flags.append(f"Near-Duplicate Image: Perceptual match to claim #{claim_id[:8]} (pHash distance {distance})")
                        break
                except Exception:
                    pass

        # Register current hash
        if current_claim_id:
            _HASH_REGISTRY[current_claim_id] = {"sha256": sha256, "phash": phash or ""}

        return flags

    @classmethod
    def analyze(cls, data: bytes, claim_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Comprehensive Layer 1 Image Forensics pipeline.
        """
        flags = []
        score = 0

        # 1. Magic bytes validation
        valid_magic, mime_type = cls.validate_magic_bytes(data)
        if not valid_magic:
            return {
                "valid": False,
                "mime_type": "UNKNOWN",
                "sha256": None,
                "phash": None,
                "fraud_score": 100,
                "flags": ["Invalid image payload: Magic bytes do not match JPEG, PNG, or WEBP standard. Fail-closed."],
                "exif": {}
            }

        # 2. Hashing
        sha256, phash = cls.calculate_hashes(data)

        # 3. Duplicate checks
        dup_flags = cls.check_duplicate_registry(sha256, phash, claim_id)
        if dup_flags:
            score += 60
            flags.extend(dup_flags)

        # 4. AI Metadata scanning
        ai_flags = cls.scan_ai_metadata(data)
        if ai_flags:
            score += 70
            flags.extend(ai_flags)

        # 5. EXIF parsing
        from backend.services.exif_service import exif_service
        exif_score, exif_data, raw_exif_flags = exif_service.extract_and_score(data)
        score += exif_score
        flags.extend(raw_exif_flags)

        final_score = max(0, min(100, score))

        return {
            "valid": True,
            "mime_type": mime_type,
            "sha256": sha256,
            "phash": phash,
            "fraud_score": final_score,
            "flags": flags,
            "exif": exif_data
        }

image_forensics = ImageForensicsEngine()
