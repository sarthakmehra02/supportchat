import io
import urllib.request
from typing import Dict, Any, Tuple
try:
    import exifread
    HAS_EXIFREAD = True
except ImportError:
    HAS_EXIFREAD = False

class EXIFService:
    @staticmethod
    def extract_and_score(image_bytes: bytes) -> Tuple[int, Dict[str, Any], list]:
        """
        Extracts EXIF metadata from raw image bytes and calculates Layer 1 Fraud Score.
        Returns: (exif_score, exif_data_dict, flags)
        """
        exif_data = {}
        flags = []
        score = 0

        if not image_bytes or not HAS_EXIFREAD:
            # Fallback if no bytes or exifread missing
            if not HAS_EXIFREAD:
                flags.append("EXIF reader library not installed")
            else:
                flags.append("Empty image payload provided")
            # Base penalty for missing EXIF
            score = 50
            flags.append("No EXIF metadata found (+50)")
            return score, exif_data, flags

        try:
            tags = exifread.process_file(io.BytesIO(image_bytes), details=False)
            
            if not tags:
                score += 50
                flags.append("No EXIF metadata found (+50)")
                return score, exif_data, flags

            # Extract human-readable tags
            make = str(tags.get("Image Make", ""))
            model = str(tags.get("Image Model", ""))
            datetime_val = str(tags.get("EXIF DateTimeOriginal", tags.get("Image DateTime", "")))
            has_gps = any("GPS" in k for k in tags.keys())

            if make:
                exif_data["Make"] = make
            if model:
                exif_data["Model"] = model
            if datetime_val:
                exif_data["DateTime"] = datetime_val
            exif_data["HasGPS"] = has_gps
            exif_data['Source'] = 'Original photo EXIF'
            exif_data['RawTags'] = {str(key): str(value) for key, value in tags.items()}

            # Camera Make/Model Scoring
            if make or model:
                camera_name = f"{make} {model}".strip()
                if make and model and model.lower().startswith(make.lower()):
                    camera_name = model
                score -= 20
                flags.append(f"Verified Camera Metadata: {camera_name} (-20 Risk Credit)")
            else:
                flags.append("Missing Camera Make/Model")

            # GPS Tag Scoring
            if has_gps:
                score -= 10
                flags.append("GPS location data present (-10)")

            # DateTime Scoring
            if not datetime_val:
                score += 15
                flags.append("EXIF DateTimeOriginal missing (+15)")

        except Exception as e:
            print(f"[EXIFService] Error processing image: {e}")
            score += 50
            flags.append(f"EXIF Parsing exception (+50): {str(e)}")

        # Clamp score between 0 and 100
        score = max(0, min(100, score))
        return score, exif_data, flags

    @classmethod
    def process_from_url_or_bytes(cls, image_url: str = None, image_bytes: bytes = None) -> Tuple[int, Dict[str, Any], list]:
        if image_bytes:
            return cls.extract_and_score(image_bytes)
        
        if image_url:
            try:
                req = urllib.request.Request(image_url, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=5) as response:
                    raw_bytes = response.read()
                    return cls.extract_and_score(raw_bytes)
            except Exception as e:
                print(f"[EXIFService] Could not fetch image URL {image_url}: {e}")
                return 50, {}, [f"Could not download image for EXIF inspection (+50)"]

        return 50, {}, ["No EXIF data provided (+50)"]

exif_service = EXIFService()
