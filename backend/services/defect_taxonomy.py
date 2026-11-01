"""
Defect Taxonomy Service for Claims Platform.
Categorizes claimed defects into visual vs. functional domains,
assigns standardized damage type codes, and validates mandatory evidence requirements.
"""

from typing import Dict, Any, List, Optional
from enum import Enum

class ClaimType(str, Enum):
    VISUAL = "visual"
    FUNCTIONAL = "functional"

class DamageCode(str, Enum):
    # Visual defects (photo verification mandatory)
    PHYSICAL_CRACK = "PHYSICAL_CRACK"
    BROKEN_PART = "BROKEN_PART"
    SHATTERED_SCREEN = "SHATTERED_SCREEN"
    TEAR_FABRIC = "TEAR_FABRIC"
    LIQUID_STAIN = "LIQUID_STAIN"
    BURNT_SURFACE = "BURNT_SURFACE"
    MISSING_COMPONENT = "MISSING_COMPONENT"
    WRONG_ITEM = "WRONG_ITEM"
    EXPIRED_FOOD = "EXPIRED_FOOD"
    FOOD_CONTAMINATION = "FOOD_CONTAMINATION"
    STALE_RANCID = "STALE_RANCID"

    # Functional defects (photo may be supplementary or serial proof)
    NO_POWER = "NO_POWER"
    CHARGING_FAILURE = "CHARGING_FAILURE"
    BLUETOOTH_CONNECTIVITY = "BLUETOOTH_CONNECTIVITY"
    AUDIO_DISTORTION = "AUDIO_DISTORTION"
    FIRMWARE_CRASH = "FIRMWARE_CRASH"
    OVERHEATING = "OVERHEATING"
    MOTOR_FAILURE = "MOTOR_FAILURE"
    SENSOR_DEFECT = "SENSOR_DEFECT"
    UNKNOWN = "UNKNOWN"

VISUAL_KEYWORDS = {
    DamageCode.SHATTERED_SCREEN: ["screen", "display", "glass", "cracked screen", "shattered screen", "broken glass"],
    DamageCode.PHYSICAL_CRACK: ["crack", "cracked", "fractured", "hairline", "crease", "dent", "dented"],
    DamageCode.BROKEN_PART: ["snapped", "broken", "split", "hinge", "loose headband", "detached", "fallen off"],
    DamageCode.TEAR_FABRIC: ["tear", "torn", "ripped", "stitch", "seam", "fabric damaged"],
    DamageCode.LIQUID_STAIN: ["leak", "leaking", "spill", "stained", "liquid damage", "water ingress"],
    DamageCode.BURNT_SURFACE: ["burnt", "burn mark", "charred", "melted"],
    DamageCode.MISSING_COMPONENT: ["missing", "box empty", "missing cable", "missing accessory", "missing charger"],
    DamageCode.WRONG_ITEM: [
        "wrong product", "wrong item", "received the wrong", "received wrong",
        "received a wrong product", "got a wrong product", "sent the wrong product",
        "different product", "different item", "incorrect product", "incorrect item",
        "not the product i ordered", "not what i ordered", "not what i had ordered",
        "this is not my product", "this is not my order", "wrong color", "wrong model", "sent wrong"
    ],
    DamageCode.EXPIRED_FOOD: ["expired", "past expiry", "past the expiry", "past its expiry", "out of date", "use-by date", "best-before date"],
    DamageCode.FOOD_CONTAMINATION: ["worm", "worms", "maggot", "maggots", "larvae", "insect", "insects", "bug", "bugs", "mold", "mould", "fungus", "foreign object", "contaminated"],
    DamageCode.STALE_RANCID: ["stale", "rancid", "spoiled", "smells bad", "bad taste"]
}

FUNCTIONAL_KEYWORDS = {
    DamageCode.NO_POWER: ["won't turn on", "does not turn on", "no power", "dead", "unresponsive", "won't boot"],
    DamageCode.CHARGING_FAILURE: ["not charging", "won't charge", "battery drain", "battery swollen", "charge port"],
    DamageCode.BLUETOOTH_CONNECTIVITY: ["bluetooth", "won't connect", "disconnects", "pairing", "range"],
    DamageCode.AUDIO_DISTORTION: ["audio cut", "crackling", "buzzing", "static", "no sound", "mute", "mic broken"],
    DamageCode.FIRMWARE_CRASH: ["freezes", "bootloop", "firmware", "software", "glitch", "error code"],
    DamageCode.OVERHEATING: ["overheating", "extremely hot", "thermal shutdown"],
    DamageCode.MOTOR_FAILURE: ["motor", "blade not spinning", "won't heat", "heating element"]
}

class DefectTaxonomy:
    @staticmethod
    def classify(defect_text: str, category: Optional[str] = "") -> Dict[str, Any]:
        """
        Classifies defect text into visual vs. functional, assigning standard codes.
        """
        text = (defect_text or "").lower()

        # Check visual keywords first
        for code, keywords in VISUAL_KEYWORDS.items():
            if any(kw in text for kw in keywords):
                if code == DamageCode.WRONG_ITEM:
                    return {
                        "claim_type": ClaimType.VISUAL.value,
                        "damage_code": code.value,
                        "requires_photo": True,
                        "confidence": "high",
                        "description": "Wrong product reported; compare the received item with the order reference"
                    }
                if code == DamageCode.EXPIRED_FOOD:
                    return {
                        "claim_type": ClaimType.VISUAL.value,
                        "damage_code": code.value,
                        "requires_photo": True,
                        "confidence": "high",
                        "description": "Expired product reported; verify the printed date on the package label"
                    }
                if code == DamageCode.FOOD_CONTAMINATION:
                    subject = "worms or larvae" if any(term in text for term in ("worm", "maggot", "larva")) else (
                        "insects" if any(term in text for term in ("insect", "bug")) else (
                            "mold or foreign material" if any(term in text for term in ("mold", "mould", "fungus")) else "food contamination"
                        )
                    )
                    return {
                        "claim_type": ClaimType.VISUAL.value,
                        "damage_code": code.value,
                        "requires_photo": True,
                        "confidence": "high",
                        "description": f"Reported {subject}; visual confirmation required"
                    }
                return {
                    "claim_type": ClaimType.VISUAL.value,
                    "damage_code": code.value,
                    "requires_photo": True,
                    "confidence": "high",
                    "description": f"Reported physical defect category: {code.value} (evidence verification required)"
                }

        # Check functional keywords
        for code, keywords in FUNCTIONAL_KEYWORDS.items():
            if any(kw in text for kw in keywords):
                return {
                    "claim_type": ClaimType.FUNCTIONAL.value,
                    "damage_code": code.value,
                    "requires_photo": True,  # photo of serial/device still requested for verification
                    "confidence": "high",
                    "description": f"Functional defect identified: {code.value}"
                }

        # Category based default fallback
        cat = (category or "").lower()
        if any(w in cat for w in ["food", "beverage", "nutrition"]):
            return {
                "claim_type": ClaimType.VISUAL.value,
                "damage_code": DamageCode.EXPIRED_FOOD.value,
                "requires_photo": True,
                "confidence": "medium",
                "description": "General food defect requiring visual verification"
            }

        return {
            "claim_type": ClaimType.VISUAL.value,
            "damage_code": DamageCode.UNKNOWN.value,
            "requires_photo": True,
            "confidence": "low",
            "description": "General defect requiring photographic evidence"
        }

    @classmethod
    def classify_defect(cls, defect_text: str, category: Optional[str] = "") -> Dict[str, Any]:
        """Convenience alias for classify."""
        return cls.classify(defect_text, category)

defect_taxonomy = DefectTaxonomy()
