"""
Full Forensic Decision Matrix Pipeline:
Orchestrates Layer 0 (Policy), Layer 1 (Forensics), Layer 2 (VLM), Layer 3 (Sightengine), and Layer 4 (Product Identity).
Applies strict Decision Matrix: AUTO_APPROVE | AUTO_REJECT | IN_REVIEW with standardized reason codes.
Enforces rule #1: Fail-Closed to IN_REVIEW on any UNKNOWN or API anomaly.
"""

from typing import Dict, Any, Optional, List
from backend.db.supabase_client import db_manager
from backend.services.image_forensics import image_forensics
from backend.services.vision_service import vision_service
from backend.services.sightengine_service import sightengine_service
from backend.services.product_identity import product_identity_service
from backend.services.policy_service import policy_engine
from backend.services.defect_taxonomy import defect_taxonomy

class DecisionMatrixEngine:
    @classmethod
    def evaluate(
        cls,
        image_url: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
        expected_product: str = "Purchased Product",
        defect_description: str = "",
        **kwargs
    ) -> Dict[str, Any]:
        """Convenience wrapper for chat router."""
        res = cls.evaluate_claim(
            image_bytes=image_bytes,
            image_url=image_url,
            expected_product=expected_product,
            defect_description=defect_description,
            **kwargs
        )
        return {
            "fraud_score": res["fraud_score"],
            "fraud_flags": res["flags"],
            "status": res["status"],
            "decision": res["decision"],
            "reason_codes": res["reason_codes"],
            "exif_data": res["exif_data"],
            "vision_analysis": res["vision_analysis"],
            "policy_check": res["policy_check"],
            "taxonomy": res["taxonomy"]
        }

    @staticmethod
    def evaluate_claim(
        image_bytes: Optional[bytes] = None,
        image_url: Optional[str] = None,
        customer_id: str = "cust_001",
        order_id: str = "ORD-001",
        expected_product: str = "Purchased Product",
        expected_sku: Optional[str] = None,
        expected_category: Optional[str] = None,
        defect_description: str = "",
        claimed_amount: float = 0.0,
        purchase_date = None,
        claim_id: Optional[str] = None
    ) -> Dict[str, Any]:
        flags: List[str] = []
        reason_codes: List[str] = []
        weighted_fraud_score = 0

        # Load active policy settings dynamically
        policies = db_manager.get_policies()
        auto_reject_min_score = int(policies.get("auto_reject_min_fraud_score", 75))
        auto_approve_max_score = int(policies.get("auto_approval_max_fraud_score", 30))
        abuse_limit = int(policies.get("repeat_claim_abuse_limit", 3))

        # ── LAYER 0: Deterministic Policy Engine ──
        policy_res = policy_engine.evaluate_claim(
            customer_id=customer_id,
            defect_description=defect_description,
            claimed_amount=claimed_amount,
            purchase_date=purchase_date,
            product_name=expected_product,
            product_category=expected_category or ""
        )

        # Defect taxonomy classification
        taxonomy_res = defect_taxonomy.classify(defect_description, expected_category)

        # Immediate Auto-Reject conditions from Layer 0:
        if not policy_res.get("within_refund_window", True):
            reason_codes.append("OUTSIDE_REFUND_WINDOW")
            flags.append(f"Purchase delivered {policy_res.get('days_since_purchase')} days ago (exceeds {policy_res.get('max_allowed_days')} days policy)")
            return {
                "decision": "AUTO_REJECT",
                "status": "auto_rejected",
                "fraud_score": 90,
                "reason_codes": reason_codes,
                "flags": flags,
                "policy_check": policy_res,
                "taxonomy": taxonomy_res,
                "exif_data": {},
                "vision_analysis": {}
            }

        if not policy_res.get("valid_defect", True):
            reason_codes.append("INELIGIBLE_DEFECT_REASON")
            flags.append("Claimed defect reason does not qualify under standard return policy")
            return {
                "decision": "AUTO_REJECT",
                "status": "auto_rejected",
                "fraud_score": 95,
                "reason_codes": reason_codes,
                "flags": flags,
                "policy_check": policy_res,
                "taxonomy": taxonomy_res,
                "exif_data": {},
                "vision_analysis": {}
            }

        # ── LAYER 1: Image Forensics ──
        layer1_res = {}
        if image_bytes:
            layer1_res = image_forensics.analyze(image_bytes, claim_id=claim_id)
            if not layer1_res.get("valid", False):
                reason_codes.append("CORRUPTED_OR_INVALID_PAYLOAD")
                flags.extend(layer1_res.get("flags", []))
                return {
                    "decision": "AUTO_REJECT",
                    "status": "auto_rejected",
                    "fraud_score": 100,
                    "reason_codes": reason_codes,
                    "flags": flags,
                    "policy_check": policy_res,
                    "taxonomy": taxonomy_res,
                    "exif_data": {},
                    "vision_analysis": {}
                }
            flags.extend(layer1_res.get("flags", []))
            weighted_fraud_score += int(layer1_res.get("fraud_score", 0) * 0.25)
        else:
            # If visual defect requires photo but none was provided
            if taxonomy_res.get("requires_photo", True):
                reason_codes.append("MISSING_MANDATORY_EVIDENCE")
                flags.append("Visual physical defect requires photographic proof")
                return {
                    "decision": "IN_REVIEW",
                    "status": "flagged",
                    "fraud_score": 50,
                    "reason_codes": reason_codes,
                    "flags": flags,
                    "policy_check": policy_res,
                    "taxonomy": taxonomy_res,
                    "exif_data": {},
                    "vision_analysis": {}
                }

        # ── LAYER 2: VLM Anti-Hallucination Analysis ──
        vlm_res = vision_service.analyze_image(
            image_path_or_bytes=image_bytes or image_url,
            expected_product=expected_product,
            defect_description=defect_description,
            claim_id=claim_id
        )
        flags.extend(vlm_res.get("flags", []))

        # Check VLM findings
        raw_vlm = vlm_res.get("raw_decision", {})
        call_a = raw_vlm.get("product_match", "UNKNOWN")
        call_b = raw_vlm.get("defect_verified", "UNKNOWN")
        call_c = raw_vlm.get("manipulation_detected", "UNKNOWN")

        if call_c == "YES":
            reason_codes.append("VLM_MANIPULATION_DETECTED")
            weighted_fraud_score += 60
        elif call_c == "UNKNOWN":
            reason_codes.append("VLM_MANIPULATION_INDETERMINATE")
            weighted_fraud_score += 25

        if call_a == "NO":
            reason_codes.append("PRODUCT_MISMATCH")
            weighted_fraud_score += 50
        elif call_a == "UNKNOWN":
            reason_codes.append("PRODUCT_IDENTITY_UNKNOWN")
            weighted_fraud_score += 20

        if call_b == "NO":
            reason_codes.append("DEFECT_UNVERIFIED")
            weighted_fraud_score += 40
        elif call_b == "UNKNOWN":
            reason_codes.append("DEFECT_SEVERITY_UNKNOWN")
            weighted_fraud_score += 15

        # ── LAYER 3: Sightengine AI Generation Detection ──
        sightengine_res = sightengine_service.detect_ai_generation(image_bytes=image_bytes, image_url=image_url)
        vlm_res["sightengine"] = sightengine_res
        se_pct = sightengine_res.get("percentage", 0)

        if se_pct >= 70:
            reason_codes.append("HIGH_CONFIDENCE_AI_GENERATED")
            flags.append(f"Sightengine GenAI score {se_pct}% exceeds synthetic threshold")
            weighted_fraud_score += 70
        elif se_pct >= 30:
            reason_codes.append("MODERATE_AI_RISK")
            flags.append(f"Advisory: GenAI confidence score at {se_pct}%")
            weighted_fraud_score += 30

        # ── LAYER 4: Product Identity Reference Cross-Check ──
        l4_res = product_identity_service.verify_product_identity(
            image_bytes=image_bytes,
            expected_sku=expected_sku,
            expected_product_name=expected_product,
            expected_category=expected_category
        )
        if not l4_res.get("match", True):
            reason_codes.append("CATALOG_IDENTITY_MISMATCH")
            flags.extend(l4_res.get("flags", []))
            weighted_fraud_score += 50

        # Final score normalization (0 to 100)
        final_fraud_score = max(0, min(100, weighted_fraud_score))

        # ── DECISION MATRIX RESOLUTION ──

        is_repeat_abuser = not policy_res.get("not_repeat_abuser", True)

        # 0. REPEAT ABUSER PRIORITY — escalate to specialist queue before AI auto-reject
        #    Rationale: repeat abusers need human review, not an automated rejection
        #    that could be challenged. This supersedes even high AI-detection signals.
        if is_repeat_abuser:
            reason_codes.append("REPEAT_CLAIM_ABUSE_RULE")
            flags.append(f"Account exceeds {policy_res.get('abuse_claim_limit', abuse_limit)} prior claims -> Escalated to specialist queue")
            return {
                "decision": "IN_REVIEW",
                "status": "flagged",
                "fraud_score": max(50, final_fraud_score),
                "reason_codes": reason_codes or ["REPEAT_CLAIM_ABUSE_RULE"],
                "flags": flags,
                "policy_check": policy_res,
                "taxonomy": taxonomy_res,
                "exif_data": layer1_res.get("exif", {}),
                "vision_analysis": vlm_res
            }

        # 1. AUTO_REJECT Criteria (AI-based hard signals)
        if se_pct >= auto_reject_min_score or (call_c == "YES" and raw_vlm.get("confidence") == "high"):
            return {
                "decision": "AUTO_REJECT",
                "status": "auto_rejected",
                "fraud_score": max(90, final_fraud_score),
                "reason_codes": reason_codes or ["SYNTHETIC_IMAGE_DETECTED"],
                "flags": flags,
                "policy_check": policy_res,
                "taxonomy": taxonomy_res,
                "exif_data": layer1_res.get("exif", {}),
                "vision_analysis": vlm_res
            }

        # 2. IN_REVIEW Criteria (Fail-closed)
        has_unknown = any(code.endswith("_UNKNOWN") or code.endswith("_INDETERMINATE") for code in reason_codes)
        has_mismatch = any("MISMATCH" in code for code in reason_codes)
        has_unverified = any("DEFECT_UNVERIFIED" in code for code in reason_codes)

        if (
            has_unknown
            or has_mismatch
            or has_unverified
            or final_fraud_score > auto_approve_max_score
            or not policy_res.get("all_passed", False)
        ):
            return {
                "decision": "IN_REVIEW",
                "status": "flagged",
                "fraud_score": max(35, final_fraud_score),
                "reason_codes": reason_codes or ["MANUAL_AUDIT_REQUIRED"],
                "flags": flags,
                "policy_check": policy_res,
                "taxonomy": taxonomy_res,
                "exif_data": layer1_res.get("exif", {}),
                "vision_analysis": vlm_res
            }


        # 3. AUTO_APPROVE Criteria
        reason_codes.append("ALL_LAYERS_VERIFIED_CLEAN")
        return {
            "decision": "AUTO_APPROVE",
            "status": "auto_approved",
            "fraud_score": min(20, final_fraud_score),
            "reason_codes": reason_codes,
            "flags": flags if flags else ["All forensic layers verified clean"],
            "policy_check": policy_res,
            "taxonomy": taxonomy_res,
            "exif_data": layer1_res.get("exif", {}),
            "vision_analysis": vlm_res
        }

fraud_pipeline = DecisionMatrixEngine()
