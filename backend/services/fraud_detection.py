"""
Full Forensic Decision Matrix Pipeline:
Orchestrates Layer 0 (Policy), Layer 1 (Forensics), Layer 2 (VLM), Layer 3 (Sightengine), and Layer 4 (Product Identity).
Applies strict Decision Matrix: AUTO_APPROVE | AUTO_REJECT | IN_REVIEW with standardized reason codes.
Enforces rule #1: Fail-Closed to IN_REVIEW on any UNKNOWN or API anomaly.
Extends verification to multi-video evidence with:
- Temporal consistency assessment across frames.
- False-positive prevention: No single frame rejection for AI or identity.
- Multi-video aggregation linked to claim record.
"""

import os
import random
from backend.services.video_metadata import summarize_video_metadata
from typing import Dict, Any, Optional, List, Tuple
from backend.db.supabase_client import db_manager
from backend.services.image_forensics import image_forensics
from backend.services.vision_service import vision_service
from backend.services.sightengine_service import sightengine_service
from backend.services.product_identity import product_identity_service
from backend.services.policy_service import policy_engine
from backend.services.defect_taxonomy import defect_taxonomy
from backend.services.llm_service import llm_service
from backend.services.video_processing import video_service, VideoFrameInfo

class DecisionMatrixEngine:
    @classmethod
    def evaluate(
        cls,
        image_url: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
        expected_product: str = "Purchased Product",
        defect_description: str = "",
        video_payloads: Optional[List[Tuple[bytes, str]]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Convenience wrapper for chat router supporting both image and video evidence."""
        if video_payloads:
            res = cls.evaluate_video_claim(
                video_payloads=video_payloads,
                image_bytes=image_bytes,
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
                "exif_data": res.get("exif_data", {}),
                "vision_analysis": res.get("vision_analysis", {}),
                "policy_check": res.get("policy_check", {}),
                "taxonomy": res.get("taxonomy", {}),
                "video_evidence": {
                    "product_identity": res.get("product_identity", {}),
                    "ai_content_risk": res.get("ai_content_risk", {}),
                    "video_consistency": res.get("video_consistency", {}),
                    "evidence_confidence": res.get("evidence_confidence", "medium"),
                    "videos_summary": res.get("videos_summary", []),
                    "frames_summary": res.get("frames_summary", [])
                }
            }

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
        claim_id: Optional[str] = None,
        run_sightengine: bool = True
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
        # Sightengine is an external paid/advisory check. Keep it enabled for
        # real application claims, but allow evaluation harnesses to skip it.
        if run_sightengine:
            sightengine_res = sightengine_service.detect_ai_generation(image_bytes=image_bytes, image_url=image_url)
        else:
            sightengine_res = {
                "success": False,
                "status": "SKIPPED",
                "error": "Sightengine skipped for this evaluation run",
                "aiGenerated": 0.0,
                "percentage": 0
            }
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

    @classmethod
    def evaluate_video_claim(
        cls,
        video_payloads: List[Tuple[bytes, str]],
        image_bytes: Optional[bytes] = None,
        customer_id: str = "cust_001",
        order_id: str = "ORD-001",
        expected_product: str = "Purchased Product",
        expected_sku: Optional[str] = None,
        expected_category: Optional[str] = None,
        defect_description: str = "",
        claimed_amount: float = 0.0,
        purchase_date = None,
        claim_id: Optional[str] = None,
        run_sightengine: bool = True
    ) -> Dict[str, Any]:
        """
        Comprehensive Video Evidence Decision Matrix.
        Enforces:
        - Validation of multiple videos (max 3, max 6s each, max 18s total).
        - Multi-video frame aggregation and deduplication.
        - Separate assessment fields: Product Identity, AI Generation, Video Consistency, Image Evidence.
        - Strict false-positive prevention rules:
          * No rejection solely from 1 AI frame.
          * No rejection solely from 1 product identity outlier frame.
          * No rejection solely from lighting or blur.
          * No penalty for missing EXIF metadata in video.
          * Low confidence or API failures fail-closed to IN_REVIEW.
        """
        flags: List[str] = []
        reason_codes: List[str] = []
        weighted_fraud_score = 0
        processing_errors: List[str] = []

        # Tests must never spend money on the external Sightengine API.
        # Production remains enabled by the default run_sightengine=True.
        if os.getenv("CLAIMS_TEST_MODE", "").strip().lower() in {"1", "true", "yes"}:
            run_sightengine = False

        policies = db_manager.get_policies()
        auto_reject_min_score = int(policies.get("auto_reject_min_fraud_score", 75))
        auto_approve_max_score = int(policies.get("auto_approval_max_fraud_score", 30))
        abuse_limit = int(policies.get("repeat_claim_abuse_limit", 3))

        # ── LAYER 0: Deterministic Policy Engine ──
        # Parse purchase_date if provided as string
        effective_pdate = purchase_date
        if isinstance(effective_pdate, str):
            try:
                from datetime import datetime
                effective_pdate = datetime.fromisoformat(effective_pdate.replace('Z', '+00:00'))
            except Exception:
                # Pass the invalid supplied value to the policy engine so it
                # fails closed instead of resetting the delivery date to today.
                effective_pdate = purchase_date

        effective_defect = (defect_description or "").strip() or "Defect reported with video evidence"

        policy_res = policy_engine.evaluate_claim(
            customer_id=customer_id,
            defect_description=effective_defect,
            claimed_amount=claimed_amount,
            purchase_date=effective_pdate,
            product_name=expected_product,
            product_category=expected_category or ""
        )
        taxonomy_res = defect_taxonomy.classify(effective_defect, expected_category)

        # Policy Auto-Rejections
        if not policy_res.get("within_refund_window", True):
            reason_codes.append("OUTSIDE_REFUND_WINDOW")
            flags.append(f"Purchase delivered {policy_res.get('days_since_purchase')} days ago (exceeds {policy_res.get('max_allowed_days')} days policy)")
            return cls._build_video_decision_payload(
                decision="AUTO_REJECT",
                status="auto_rejected",
                fraud_score=90,
                confidence="high",
                reason_codes=reason_codes,
                flags=flags,
                policy_res=policy_res,
                taxonomy_res=taxonomy_res,
                product_id_res={"match": True, "evaluated": False},
                ai_risk_res={"evaluated": False},
                temporal_res={"evaluated": False},
                videos_summary=[],
                frames_summary=[],
                errors=processing_errors
            )

        # Check for buyer's remorse vs genuine defect proof
        is_remorse = llm_service.is_buyers_remorse(effective_defect)
        if is_remorse:
            reason_codes.append("INELIGIBLE_DEFECT_REASON")
            flags.append("Claimed defect reason does not qualify under standard return policy (change of mind/personal preference)")
            return cls._build_video_decision_payload(
                decision="AUTO_REJECT",
                status="auto_rejected",
                fraud_score=95,
                confidence="high",
                reason_codes=reason_codes,
                flags=flags,
                policy_res=policy_res,
                taxonomy_res=taxonomy_res,
                product_id_res={"match": True, "evaluated": False},
                ai_risk_res={"evaluated": False},
                temporal_res={"evaluated": False},
                videos_summary=[],
                frames_summary=[],
                errors=processing_errors
            )

        if not policy_res.get("valid_defect", True):
            # If video payloads are attached, do NOT auto-reject solely due to informal description phrasing!
            # The uploaded video serves as visual defect evidence; flag for human specialist review.
            reason_codes.append("INFORMAL_DEFECT_DESCRIPTION")
            flags.append("Defect description phrasing requires specialist corroboration against uploaded video evidence")
            weighted_fraud_score += 20

        # ── STEP 1: Video Processing & Frame Extraction ──
        agg_result = video_service.aggregate_multi_video_evidence(video_payloads)
        if not agg_result.get("success"):
            err_msg = agg_result.get("error", "Video processing failed")
            processing_errors.append(err_msg)
            reason_codes.append("CORRUPTED_OR_INVALID_PAYLOAD")
            flags.append(f"Video validation rejected: {err_msg}")
            return cls._build_video_decision_payload(
                decision="AUTO_REJECT",
                status="auto_rejected",
                fraud_score=100,
                confidence="high",
                reason_codes=reason_codes,
                flags=flags,
                policy_res=policy_res,
                taxonomy_res=taxonomy_res,
                product_id_res={"match": False, "evaluated": False},
                ai_risk_res={"evaluated": False},
                temporal_res={"evaluated": False},
                videos_summary=[],
                frames_summary=[],
                errors=processing_errors
            )

        videos_data = agg_result.get("videos", [])
        identity_frames = agg_result.get("aggregated_identity_frames", [])
        ai_frames = agg_result.get("aggregated_ai_frames", [])
        # Choose once per claim, then reuse this sample for all provider calls.
        analysis_frames = random.sample(ai_frames, min(3, len(ai_frames)))
        llm_frame_ids = {frm.frame_id for frm in analysis_frames}
        sightengine_frame_id = random.choice(analysis_frames).frame_id if analysis_frames and run_sightengine else None
        flags.extend(agg_result.get("aggregated_flags", []))

        # Build video and frame summaries for persistence and agent portal
        videos_summary = []
        frames_summary = []
        for v in videos_data:
            val = v.get("validation", {})
            v_storage = v.get("storage_path") or f"/api/media/videos/{v.get('video_id')}_{v.get('filename')}"
            v_preview = v.get("preview_url") or v_storage
            videos_summary.append({
                "video_id": v.get("video_id"),
                "filename": v.get("filename"),
                "duration": val.get("duration", 0.0),
                "file_size": val.get("file_size", 0),
                "mime_type": val.get("mime_type", "video/mp4"),
                "width": val.get("width", 0),
                "height": val.get("height", 0),
                "storage_path": v_storage,
                "preview_url": v_preview,
                "metadata": v.get('metadata', {}),
                "status": "COMPLETED"
            })
            for frm in v.get("all_frames", []):
                f_path = getattr(frm, "storage_path", "") or f"/api/media/frames/{frm.frame_id}.jpg"
                f_preview = f_path
                frames_summary.append({
                    "frame_id": frm.frame_id,
                    "video_id": frm.video_id,
                    "frame_index": frm.frame_index,
                    "timestamp": frm.timestamp,
                    "blur_score": frm.blur_score,
                    "brightness": frm.brightness,
                    "quality_score": frm.quality_score,
                    "phash": frm.phash,
                    "storage_path": f_path,
                    "frame_url": f_path,
                    "preview_url": f_preview,
                    "selected_for_identity": frm.selected_for_identity,
                    "selected_for_llm": frm.frame_id in llm_frame_ids,
                    "selected_for_ai": frm.frame_id == sightengine_frame_id
                })

        # Evidence confidence estimation
        avg_quality = 0.5
        if frames_summary:
            avg_quality = sum(f["quality_score"] for f in frames_summary) / len(frames_summary)
        evidence_confidence = "high" if avg_quality >= 0.55 else ("medium" if avg_quality >= 0.3 else "low")

        # ── STEP 2: Temporal Consistency Check ──
        temporal_anomalies = []
        for v in videos_data:
            t_res = v.get("temporal_analysis", {})
            if t_res.get("temporal_anomaly_detected"):
                temporal_anomalies.append(v.get("filename"))

        video_consistency_res = {
            "evaluated": True,
            "temporal_anomaly_detected": len(temporal_anomalies) > 0,
            "anomalous_videos": temporal_anomalies,
            "flags": [f"Video consistency warning: Sudden unnatural geometry/motion shift in {', '.join(temporal_anomalies)}"] if temporal_anomalies else []
        }
        if temporal_anomalies:
            reason_codes.append("TEMPORAL_INCONSISTENCY")
            flags.extend(video_consistency_res["flags"])
            weighted_fraud_score += 35

        # ── STEP 3: Product Identity Verification (Layer 4) across frames ──
        prod_identity_res = product_identity_service.verify_multi_frame_identity(
            frame_items=identity_frames,
            expected_sku=expected_sku,
            expected_product_name=expected_product,
            expected_category=expected_category
        )
        flags.extend(prod_identity_res.get("flags", []))

        # Check corroborated identity outcome
        if prod_identity_res.get("match") is False:
            # Corroborated mismatch across multiple independent frames
            reason_codes.append("CATALOG_IDENTITY_MISMATCH")
            weighted_fraud_score += 55
        elif prod_identity_res.get("confidence") == "low":
            reason_codes.append("PRODUCT_IDENTITY_UNKNOWN")
            weighted_fraud_score += 15

        # ── STEP 4: AI Generation Analysis (Layer 3 & Layer 2) across frames ──
        # Verify the random sample with the VLM; send only ONE sampled frame
        # to Sightengine. Never select a new frame on a provider failure.
        ai_frame_scores = []
        vlm_results = []
        ai_frame_evals = []
        sightengine_error = None

        for frm in analysis_frames:
            # Run the paid Sightengine check once on a representative frame.
            # The VLM receives all representative frames independently.
            if not run_sightengine or frm.frame_id != sightengine_frame_id:
                se_res = {"success": False, "status": "SKIPPED", "percentage": 0}
            else:
                se_res = sightengine_service.detect_ai_generation(image_bytes=frm.frame_bytes)
            se_score = se_res.get("percentage") if se_res.get("success") else None
            if se_res.get("success") and se_score is not None:
                ai_frame_scores.append(se_score)
            elif frm.frame_id == sightengine_frame_id:
                sightengine_error = se_res.get('error') or 'Sightengine returned no result'

            vlm_res = vision_service.analyze_image(
                image_path_or_bytes=frm.frame_bytes,
                expected_product=expected_product,
                defect_description=defect_description,
                claim_id=claim_id
            )
            vlm_results.append(vlm_res)

            ai_frame_evals.append({
                "frame_id": frm.frame_id,
                "timestamp": frm.timestamp,
                "sightengine_score": se_score,
                "sightengine_status": se_res.get("status", "UNKNOWN")
            })

        print(f"[VideoSampling] LLM frames: {[f.frame_id for f in analysis_frames]}; Sightengine frame: {sightengine_frame_id}")

        # Calculate corroborated AI score (median across frames)
        median_ai_score = int(sorted(ai_frame_scores)[len(ai_frame_scores) // 2]) if ai_frame_scores else None
        primary_vlm = vlm_results[0] if vlm_results else {}

        raw_vlm_results = [v.get("raw_decision", {}) for v in vlm_results]

        def aggregate_closed_set(field: str) -> str:
            values = [r.get(field, "UNKNOWN") for r in raw_vlm_results]
            if not values:
                return 'UNKNOWN'
            if "YES" in values:
                return "YES"
            if "UNKNOWN" in values:
                return "UNKNOWN"
            return "NO"

        call_b = aggregate_closed_set("defect_verified")
        call_c = aggregate_closed_set("manipulation_detected")
        raw_vlm = dict(primary_vlm.get("raw_decision", {}))
        raw_vlm["defect_verified"] = call_b
        raw_vlm["manipulation_detected"] = call_c
        for result in vlm_results:
            flags.extend(flag for flag in result.get('flags', [])
                         if not (call_b == 'YES' and str(flag).startswith('Defect Unverified:')))
        flags = list(dict.fromkeys(flags))

        if call_c == "YES":
            reason_codes.append("VLM_MANIPULATION_DETECTED")
            weighted_fraud_score += 45
        elif call_c == "UNKNOWN":
            reason_codes.append("VLM_MANIPULATION_INDETERMINATE")
            weighted_fraud_score += 15

        if call_b == "NO":
            reason_codes.append("DEFECT_UNVERIFIED")
            weighted_fraud_score += 35
        elif call_b == "UNKNOWN":
            reason_codes.append("DEFECT_SEVERITY_UNKNOWN")
            weighted_fraud_score += 10
        elif call_b == "YES":
            weighted_fraud_score = max(0, weighted_fraud_score - 10)

        # False-positive prevention: Count how many frames exceeded high threshold
        high_ai_frames_count = sum(1 for s in ai_frame_scores if s >= 70)
        moderate_ai_frames_count = sum(1 for s in ai_frame_scores if 30 <= s < 70)

        ai_content_risk = {
            "llm_frame_ids": [f.frame_id for f in analysis_frames],
            "sightengine_frame_id": sightengine_frame_id,
            "evaluated": len(ai_frame_scores) > 0,
            "median_synthetic_score": median_ai_score,
            "high_ai_frames_count": high_ai_frames_count,
            "frame_breakdowns": ai_frame_evals,
            "vlm_manipulation": call_c,
            "vlm_defect_verified": call_b,
            "llm_assessments": [dict(v.get('raw_decision', {}), frame_id=f.frame_id) for f, v in zip(analysis_frames, vlm_results)],
            "status": 'COMPLETED' if ai_frame_scores else ('FAILED' if sightengine_error else 'NOT_EVALUATED'),
            "error": sightengine_error,
            "flags": []
        }
        if not ai_frame_scores:
            reason_codes.append('AI_DETECTION_UNKNOWN')
            flags.append('AI generation check unavailable; specialist review required.')

        if high_ai_frames_count >= 2:
            # Corroborated across multiple frames
            reason_codes.append("HIGH_CONFIDENCE_AI_GENERATED")
            ai_content_risk["flags"].append(f"Sightengine GenAI score corroborated high across {high_ai_frames_count} video frames (median: {median_ai_score}%)")
            flags.extend(ai_content_risk["flags"])
            weighted_fraud_score += 65
        elif high_ai_frames_count == 1 or moderate_ai_frames_count >= 1:
            # Single outlier frame or moderate confidence -> NEVER auto-reject, trigger human review
            reason_codes.append("MODERATE_AI_RISK")
            ai_content_risk["flags"].append(f"Advisory: Moderate AI generation signal (score {median_ai_score}%), requires specialist verification.")
            flags.extend(ai_content_risk["flags"])
            weighted_fraud_score += 25

        # ── STEP 5: Static Image Evidence (if also attached) ──
        image_evidence_res = None
        if image_bytes:
            img_forensics = image_forensics.analyze(image_bytes, claim_id=claim_id)
            if img_forensics.get("valid"):
                image_evidence_res = {
                    "valid": True,
                    "mime_type": img_forensics.get("mime_type"),
                    "sha256": img_forensics.get("sha256"),
                    "flags": img_forensics.get("flags", [])
                }
                flags.extend(img_forensics.get("flags", []))
                weighted_fraud_score += int(img_forensics.get("fraud_score", 0) * 0.2)

        final_fraud_score = max(0, min(100, weighted_fraud_score))

        # ── STEP 6: Decision Matrix Resolution with False-Positive Prevention ──
        is_repeat_abuser = not policy_res.get("not_repeat_abuser", True)

        # 0. Repeat Abuser check -> Escalates to Human Specialist
        if is_repeat_abuser:
            reason_codes.append("REPEAT_CLAIM_ABUSE_RULE")
            flags.append(f"Account exceeds prior claim abuse limit ({policy_res.get('abuse_claim_limit', abuse_limit)} claims) -> Escalated to specialist queue")
            return cls._build_video_decision_payload(
                decision="IN_REVIEW",
                status="flagged",
                fraud_score=max(50, final_fraud_score),
                confidence=evidence_confidence,
                reason_codes=reason_codes,
                flags=flags,
                policy_res=policy_res,
                taxonomy_res=taxonomy_res,
                product_id_res=prod_identity_res,
                ai_risk_res=ai_content_risk,
                temporal_res=video_consistency_res,
                videos_summary=videos_summary,
                frames_summary=frames_summary,
                image_evidence_res=image_evidence_res,
                errors=processing_errors
            )

        # 1. AUTO_REJECT: ONLY on corroborated, strong evidence
        # Rule: Never auto-reject from 1 frame! Requires corroborated mismatch or corroborated high AI
        corroborated_identity_mismatch = (prod_identity_res.get("match") is False and prod_identity_res.get("confidence") == "high")
        corroborated_ai_generation = (high_ai_frames_count >= 2 and call_c == "YES" and raw_vlm.get("confidence") == "high")

        if corroborated_identity_mismatch or corroborated_ai_generation:
            return cls._build_video_decision_payload(
                decision="AUTO_REJECT",
                status="auto_rejected",
                fraud_score=max(85, final_fraud_score),
                confidence=evidence_confidence,
                reason_codes=reason_codes or ["CORROBORATED_EVIDENCE_REJECTION"],
                flags=flags,
                policy_res=policy_res,
                taxonomy_res=taxonomy_res,
                product_id_res=prod_identity_res,
                ai_risk_res=ai_content_risk,
                temporal_res=video_consistency_res,
                videos_summary=videos_summary,
                frames_summary=frames_summary,
                image_evidence_res=image_evidence_res,
                errors=processing_errors
            )

        # 2. IN_REVIEW: Fail-closed on uncertainty, low confidence, single frame flags, or moderate risk
        has_unknown = any(code.endswith("_UNKNOWN") or code.endswith("_INDETERMINATE") for code in reason_codes)
        has_moderate_ai = "MODERATE_AI_RISK" in reason_codes or high_ai_frames_count == 1
        has_temporal_issue = "TEMPORAL_INCONSISTENCY" in reason_codes
        has_unverified = any("DEFECT_UNVERIFIED" in code for code in reason_codes)
        has_outlier_id = prod_identity_res.get("mismatch_count", 0) > 0 and prod_identity_res.get("match") is True

        if (
            has_unknown
            or has_moderate_ai
            or has_temporal_issue
            or has_unverified
            or has_outlier_id
            or evidence_confidence == "low"
            or final_fraud_score > auto_approve_max_score
            or not policy_res.get("all_passed", False)
        ):
            return cls._build_video_decision_payload(
                decision="IN_REVIEW",
                status="flagged",
                fraud_score=final_fraud_score,
                confidence=evidence_confidence,
                reason_codes=reason_codes or ["MANUAL_AUDIT_REQUIRED"],
                flags=flags,
                policy_res=policy_res,
                taxonomy_res=taxonomy_res,
                product_id_res=prod_identity_res,
                ai_risk_res=ai_content_risk,
                temporal_res=video_consistency_res,
                videos_summary=videos_summary,
                frames_summary=frames_summary,
                image_evidence_res=image_evidence_res,
                errors=processing_errors
            )

        # 3. AUTO_APPROVE: Clean verified video evidence
        reason_codes.append("ALL_LAYERS_VERIFIED_CLEAN")
        return cls._build_video_decision_payload(
            decision="AUTO_APPROVE",
            status="auto_approved",
            fraud_score=min(20, final_fraud_score),
            confidence=evidence_confidence,
            reason_codes=reason_codes,
            flags=flags if flags else ["Multi-video evidence and policy verified clean"],
            policy_res=policy_res,
            taxonomy_res=taxonomy_res,
            product_id_res=prod_identity_res,
            ai_risk_res=ai_content_risk,
            temporal_res=video_consistency_res,
            videos_summary=videos_summary,
            frames_summary=frames_summary,
            image_evidence_res=image_evidence_res,
            errors=processing_errors
        )

    @staticmethod
    def _build_video_decision_payload(
        decision: str,
        status: str,
        fraud_score: int,
        confidence: str,
        reason_codes: List[str],
        flags: List[str],
        policy_res: Dict[str, Any],
        taxonomy_res: Dict[str, Any],
        product_id_res: Dict[str, Any],
        ai_risk_res: Dict[str, Any],
        temporal_res: Dict[str, Any],
        videos_summary: List[Dict[str, Any]],
        frames_summary: List[Dict[str, Any]],
        image_evidence_res: Optional[Dict[str, Any]] = None,
        errors: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Constructs standardized video decision payload."""
        return {
            "decision": decision,
            "status": status,
            "fraud_score": fraud_score,
            "evidence_confidence": confidence,
            "reason_codes": reason_codes,
            "flags": flags,
            "policy_check": policy_res,
            "taxonomy": taxonomy_res,
            "product_identity": product_id_res,
            "ai_content_risk": ai_risk_res,
            "video_consistency": temporal_res,
            "image_evidence": image_evidence_res,
            "videos_summary": videos_summary,
            "frames_summary": frames_summary,
            "video_evidence": {
                "product_identity": product_id_res,
                "ai_content_risk": ai_risk_res,
                "video_consistency": temporal_res,
                "evidence_confidence": confidence,
                "videos_summary": videos_summary,
                "frames_summary": frames_summary
            },
            "processing_errors": errors or [],
            "exif_data": summarize_video_metadata(videos_summary),
            "vision_analysis": {
                "confidence": confidence,
                "flags": flags,
                "video_verified": True,
                "product_match": product_id_res.get("match", True),
                "sightengine": {
                    "success": ai_risk_res.get("evaluated", False),
                    "percentage": ai_risk_res.get("median_synthetic_score"),
                    "status": ai_risk_res.get('status', 'NOT_EVALUATED'),
                    "error": ai_risk_res.get('error')
                }
            }
        }

fraud_pipeline = DecisionMatrixEngine()
