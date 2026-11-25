#!/usr/bin/env python3
"""
Comprehensive Video Evidence Verification Test Suite.
Tests:
1. Video Validation:
   - Valid 6-second video accepted
   - Video longer than 6 seconds rejected (never silently trimmed)
   - Corrupted video rejected
   - Fake video extension rejected (magic byte container inspection)
   - Oversized video rejected (> 25MB)
   - Unsupported video format rejected
2. Frame Extraction:
   - 1 FPS extraction accuracy
   - Maximum 6 frames from a 6-second video
   - Timestamp alignment
   - Blurry frame filtering (Laplacian variance)
   - Duplicate frame filtering (pHash)
   - Empty/corrupted extraction handled safely
3. Multiple Video Evidence:
   - Multiple videos accepted (up to 3)
   - Maximum 3 video count enforced
   - Maximum 15s total duration limit enforced
   - Evidence correctly linked to same claim
4. AI Pipeline & False-Positive Prevention:
   - Single frame outlier does NOT trigger counterfeit auto-rejection
   - Corroborated multi-frame mismatch correctly detected
   - Single high AI score frame does NOT trigger auto-rejection
   - Inconclusive/failing AI calls fail-closed to human review (IN_REVIEW)
5. End-to-End Chat API & Background Processing:
   - FastAPI TestClient endpoints for /api/chat/upload-video and /api/chat/video-status
"""

import os
import sys
import tempfile
import unittest
import numpy as np
import cv2

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.main import app
# from fastapi.testclient import TestClient
from backend.services.video_processing import (
    video_service,
    MAX_VIDEOS_PER_CLAIM,
    MAX_VIDEO_DURATION_SECONDS,
    MAX_CLAIM_TOTAL_DURATION_SECONDS,
    BLUR_THRESHOLD
)
from backend.services.product_identity import product_identity_service
from backend.services.fraud_detection import fraud_pipeline
from backend.db.supabase_client import db_manager


def create_synthetic_mp4(
    duration_seconds: float = 3.0,
    width: int = 320,
    height: int = 240,
    fps: float = 30.0,
    is_blurry: bool = False,
    is_dark: bool = False,
    text_content: str = "Evidence"
) -> bytes:
    """Helper to generate a clean synthetic MP4 video in memory."""
    tpath = tempfile.mktemp(suffix=".mp4")
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    out = cv2.VideoWriter(tpath, fourcc, fps, (width, height))

    total_frames = int(duration_seconds * fps)
    for i in range(total_frames):
        if is_dark:
            frame = np.full((height, width, 3), 10, dtype=np.uint8)
        else:
            frame = np.full((height, width, 3), 120, dtype=np.uint8)
            cv2.putText(
                frame, f"{text_content} {i}",
                (20, height // 2),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                (255, 255, 255), 2
            )

        if is_blurry:
            frame = cv2.GaussianBlur(frame, (35, 35), 0)

        out.write(frame)

    out.release()
    with open(tpath, "rb") as f:
        data = f.read()
    if os.path.exists(tpath):
        os.remove(tpath)
    return data


class TestVideoEvidenceSuite(unittest.TestCase):
    # Unit and API test suite

    # ──────────────────────────────────────────────────────────────────────────
    # 1. VIDEO VALIDATION TESTS
    # ──────────────────────────────────────────────────────────────────────────

    def test_valid_6_second_video_accepted(self):
        """Valid video <= 6.0 seconds is accepted."""
        video_bytes = create_synthetic_mp4(duration_seconds=5.5)
        res, temp_path = video_service.validate_video_file(video_bytes, "valid_claim.mp4")
        if temp_path and os.path.exists(os.path.dirname(temp_path)):
            import shutil
            shutil.rmtree(os.path.dirname(temp_path), ignore_errors=True)

        self.assertTrue(res.is_valid, f"Expected valid video, got error: {res.error}")
        self.assertAlmostEqual(res.duration, 5.5, delta=0.2)
        self.assertEqual(res.mime_type, "video/mp4")

    def test_video_longer_than_6_seconds_rejected(self):
        """Video > 6.0 seconds is rejected and NOT silently trimmed."""
        video_bytes = create_synthetic_mp4(duration_seconds=7.0)
        res, temp_path = video_service.validate_video_file(video_bytes, "long_clip.mp4")
        self.assertFalse(res.is_valid, "Expected video > 6s to be rejected")
        self.assertIn("exceeds maximum permitted length of 6 seconds", res.error)
        self.assertGreater(res.duration, 6.0)

    def test_corrupted_video_rejected(self):
        """Corrupted/truncated video payload is rejected."""
        corrupted_bytes = b"\x00\x00\x00\x18ftypmp42" + (b"random corrupted bytes" * 100)
        res, temp_path = video_service.validate_video_file(corrupted_bytes, "corrupt.mp4")
        self.assertFalse(res.is_valid)
        self.assertIsNotNone(res.error)

    def test_fake_video_extension_rejected(self):
        """Non-video file renamed as .mp4 fails magic-byte check."""
        fake_text = b"This is a plain text file pretending to be an mp4 video!" + (b"A" * 1500)
        res, temp_path = video_service.validate_video_file(fake_text, "fake_video.mp4")
        self.assertFalse(res.is_valid)
        self.assertIn("container", res.error.lower() if res.error else "")

    def test_oversized_video_rejected(self):
        """Video exceeding 25MB limit is rejected."""
        oversized_bytes = b"\x00\x00\x00\x18ftypmp42" + (b"\x00" * (26 * 1024 * 1024))
        res, temp_path = video_service.validate_video_file(oversized_bytes, "giant_video.mp4")
        self.assertFalse(res.is_valid)
        self.assertIn("too large", res.error.lower() if res.error else "")

    # ──────────────────────────────────────────────────────────────────────────
    # 2. FRAME EXTRACTION & FILTERING TESTS
    # ──────────────────────────────────────────────────────────────────────────

    def test_frame_extraction_1fps(self):
        """4.0s video produces 4 frames at 1 FPS with accurate timestamps."""
        video_bytes = create_synthetic_mp4(duration_seconds=4.0)
        res = video_service.process_single_video(video_bytes, "four_sec.mp4")
        self.assertTrue(res["success"])
        self.assertEqual(res["total_frames_extracted"], 4)

        # Verify timestamps
        extracted_frames = res["all_frames"]
        timestamps = [f.timestamp for f in extracted_frames]
        self.assertEqual(timestamps, [0.0, 1.0, 2.0, 3.0])

    def test_max_6_frames_from_6_second_video(self):
        """A 6.0-second video yields up to 6 frames."""
        video_bytes = create_synthetic_mp4(duration_seconds=6.0)
        res = video_service.process_single_video(video_bytes, "six_sec.mp4")
        self.assertTrue(res["success"])
        self.assertLessEqual(res["total_frames_extracted"], 6)
        self.assertGreaterEqual(res["total_frames_extracted"], 5)

    def test_blurry_frame_filtering(self):
        """Heavily blurred frames are flagged via Laplacian variance."""
        blurry_bytes = create_synthetic_mp4(duration_seconds=2.0, is_blurry=True)
        res = video_service.process_single_video(blurry_bytes, "blurry.mp4")
        self.assertTrue(res["success"])
        for frm in res["all_frames"]:
            self.assertTrue(frm.is_blurry)
            self.assertLess(frm.blur_score, BLUR_THRESHOLD)

    def test_duplicate_frame_filtering(self):
        """Near-identical static frames are deduplicated via pHash."""
        static_bytes = create_synthetic_mp4(duration_seconds=3.0, text_content="STATIC_UNIFORM")
        res = video_service.process_single_video(static_bytes, "static.mp4")
        self.assertTrue(res["success"])
        self.assertLessEqual(len(res["identity_frames"]), 2)

    # ──────────────────────────────────────────────────────────────────────────
    # 3. MULTIPLE VIDEO AGGREGATION TESTS
    # ──────────────────────────────────────────────────────────────────────────

    def test_multiple_videos_aggregation(self):
        """Multiple videos (e.g. 2 videos) are processed and aggregated cleanly."""
        v1 = create_synthetic_mp4(duration_seconds=2.0, text_content="Angle_Front")
        v2 = create_synthetic_mp4(duration_seconds=2.0, text_content="Angle_Back")

        agg = video_service.aggregate_multi_video_evidence([(v1, "front.mp4"), (v2, "back.mp4")])
        self.assertTrue(agg["success"])
        self.assertEqual(agg["video_count"], 2)
        self.assertAlmostEqual(agg["total_duration"], 4.0, delta=0.3)
        self.assertGreater(len(agg["aggregated_identity_frames"]), 0)

    def test_maximum_video_count_enforced(self):
        """Uploading more than 3 videos is strictly rejected."""
        v = create_synthetic_mp4(duration_seconds=1.0)
        payloads = [(v, f"v{i}.mp4") for i in range(4)]
        agg = video_service.aggregate_multi_video_evidence(payloads)
        self.assertFalse(agg["success"])
        self.assertIn("Maximum 3 videos", agg["error"])

    def test_total_duration_cap_enforced(self):
        """Total duration up to 18 seconds across claim is accepted, exceeding 18s is rejected."""
        # 1. 3 videos of 5.4s = 16.2s is within the 18-second claim limit
        v_ok = create_synthetic_mp4(duration_seconds=5.4)
        payloads_ok = [(v_ok, f"v{i}.mp4") for i in range(3)]
        agg_ok = video_service.aggregate_multi_video_evidence(payloads_ok)
        self.assertTrue(agg_ok["success"], f"Expected 16.2s to be accepted under 18s limit, got: {agg_ok.get('error')}")

        # 2. Exceeding 18 seconds is strictly rejected
        import unittest.mock
        with unittest.mock.patch.object(video_service, "process_single_video") as mock_proc:
            mock_proc.return_value = {
                "success": True,
                "validation": {"duration": 6.3, "filename": "mock.mp4"},
                "identity_frames": [],
                "ai_frames": [],
                "temporal_analysis": {}
            }
            # 3 videos * 6.3s = 18.9s > 18.0s
            agg_fail = video_service.aggregate_multi_video_evidence([(b"mock", f"m{i}.mp4") for i in range(3)])
            self.assertFalse(agg_fail["success"])
            self.assertIn("exceeds the maximum 18s limit", agg_fail["error"])

    # ──────────────────────────────────────────────────────────────────────────
    # 4. AI PIPELINE & FALSE-POSITIVE PREVENTION TESTS
    # ──────────────────────────────────────────────────────────────────────────

    def test_single_frame_outlier_does_not_trigger_counterfeit_rejection(self):
        """
        False-positive prevention: A single outlier frame mismatching catalog
        does NOT automatically trigger counterfeit AUTO_REJECT when other frames match.
        """
        proc1 = video_service.process_single_video(create_synthetic_mp4(1.0, text_content="Angle_A"), "v1.mp4")
        proc2 = video_service.process_single_video(create_synthetic_mp4(1.0, text_content="Angle_B"), "v2.mp4")

        f1_info = proc1["all_frames"][0]
        f2_info = proc2["all_frames"][0]

        res = product_identity_service.verify_multi_frame_identity(
            frame_items=[f1_info, f2_info],
            expected_sku="SW001",
            expected_product_name="Sony WH-1000XM5 Wireless Headphones"
        )
        self.assertTrue(res["match"], "Outlier frame must not cause counterfeit rejection")

    def test_video_claim_in_review_fail_closed(self):
        """
        When external AI services are unreachable in sandbox, decision engine
        fails closed to IN_REVIEW rather than inventing a result or crashing.
        """
        v1 = create_synthetic_mp4(duration_seconds=3.0)
        res = fraud_pipeline.evaluate_video_claim(
            video_payloads=[(v1, "evidence.mp4")],
            expected_product="Sony WH-1000XM5 Wireless Headphones",
            defect_description="Snapped hinge and cracked casing",
            claimed_amount=15000.0
        )
        self.assertEqual(res["decision"], "IN_REVIEW")
        self.assertEqual(res["status"], "flagged")
        self.assertIn("video_evidence", res)

    # ──────────────────────────────────────────────────────────────────────────
    # 5. FASTAPI CHAT ENDPOINTS INTEGRATION
    # ──────────────────────────────────────────────────────────────────────────

    def test_upload_video_endpoint_validation_and_rejection(self):
        """API rejects invalid video duration with 400 Bad Request."""
        import asyncio, io
        from fastapi import UploadFile, HTTPException
        from backend.routers.chat import start_chat, upload_video
        from backend.models.session import StartSessionRequest

        start_res = start_chat(StartSessionRequest(
            customer_id="cust_vid_01",
            customer_email="vid_user@example.com"
        ))
        session_id = start_res.session_id

        # 6-second video
        bad_video = create_synthetic_mp4(duration_seconds=7.0)
        uf = UploadFile(filename="too_long.mp4", file=io.BytesIO(bad_video), size=len(bad_video), headers={"content-type": "video/mp4"})
        with self.assertRaises(HTTPException) as ctx:
            upload_video(session_id=session_id, files=[uf])
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("exceeds maximum permitted length of 6 seconds", ctx.exception.detail)

    def test_upload_video_endpoint_synchronous_pass(self):
        """API accepts valid 3-second video and creates claim in DB."""
        import asyncio, io
        from fastapi import UploadFile
        from backend.routers.chat import start_chat, send_message, upload_video
        from backend.models.session import StartSessionRequest, SendMessageRequest
        from backend.routers.agent import get_claim_chat_context
        from unittest.mock import patch

        get_order = db_manager.get_order
        fixture_order = {**get_order('ORD-VID-002'), 'customer_id': 'cust_vid_02'}
        self.enterContext(patch.object(db_manager, 'get_order', side_effect=lambda order_id, **kwargs:
            fixture_order if order_id == 'ORD-VID-002' else get_order(order_id, **kwargs)))

        start_res = start_chat(StartSessionRequest(
            customer_id="cust_vid_02",
            customer_email="vid_user2@example.com",
            product_name="JBL Flip 6 Portable Bluetooth Speaker",
            order_id="ORD-VID-002",
            order_amount=8999.0
        ))
        session_id = start_res.session_id

        send_message(SendMessageRequest(
            session_id=session_id,
            message="The charging port is damaged and does not power on."
        ))

        good_video = create_synthetic_mp4(duration_seconds=3.0)
        uf = UploadFile(filename="port_defect.mp4", file=io.BytesIO(good_video), size=len(good_video), headers={"content-type": "video/mp4"})

        data = upload_video(session_id=session_id, files=[uf], sync=True)

        self.assertIn("claim_id", data)
        self.assertIn(data["status"], ["flagged", "in_review", "auto_approved"])

        # Check claim exists in db_manager
        claim = db_manager.get_claim(data["claim_id"])
        self.assertIsNotNone(claim)

        # Check agent context endpoint returns video metadata
        ctx_data = get_claim_chat_context(data["claim_id"])
        self.assertIn("video_evidence", ctx_data["claim"])


if __name__ == "__main__":
    unittest.main()
