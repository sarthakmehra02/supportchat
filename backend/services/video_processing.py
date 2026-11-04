"""
Video Processing Service for Multi-Video Evidence Verification.
Features:
1. Strict container & magic-byte validation (MP4, QuickTime MOV, browser WebM).
2. Duration enforcement (maximum 6 seconds per video, maximum 18s across claim).
3. Safe FFmpeg and OpenCV frame extraction at 1 FPS (up to 6 frames per 6s video).
4. Frame quality assessment:
   - Laplacian variance for blur detection
   - Brightness & exposure anomaly detection
   - Perceptual hashing (pHash) for near-duplicate frame elimination
5. Intelligent representative frame selection:
   - 2-3 quality-filtered frames for Product Identity Verification
   - Up to 3 unique extracted frames for VLM defect verification
6. Temporal consistency analysis across consecutive video frames.
7. Multi-video evidence aggregation per claim.
"""

import os
import random
import re
import io
import sys
import uuid
import time
import shutil
import tempfile
import subprocess
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, asdict

import numpy as np
import cv2
from PIL import Image
import imagehash
import imageio_ffmpeg
from pathlib import Path
from backend.services.video_metadata import extract_video_metadata
from backend.services.evidence_storage import evidence_storage

# Configurable video constraints
MAX_VIDEO_DURATION_SECONDS = 6.0
MAX_CLAIM_TOTAL_DURATION_SECONDS = 18.0
MAX_VIDEOS_PER_CLAIM = 3
MAX_VIDEO_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB per video
MAX_BATCH_FILE_SIZE_BYTES = 60 * 1024 * 1024  # 60 MB total per upload
MAX_ANALYSIS_FRAME_DIMENSION = 960

# Evidence is retained in private cloud storage, never a local uploads folder.

MIN_FRAME_RESOLUTION = (120, 120)
MAX_FRAME_RESOLUTION = (4096, 4096)

# Frame quality thresholds
BLUR_THRESHOLD = 45.0          # Laplacian variance below this is considered blurry
MIN_BRIGHTNESS = 25.0          # Average luminance below this is underexposed / dark
MAX_BRIGHTNESS = 240.0         # Average luminance above this is overexposed / blown out
DUPLICATE_PHASH_DIST = 5       # pHash distance <= 5 implies near-duplicate frame

VALID_CONTAINER_BRANDS = [
    b"ftyp", b"isom", b"iso2", b"mp41", b"mp42", b"avc1", b"qt  ",
    b"MSNV", b"M4V ", b"dash", b"XOMP", b"3gp4", b"3gp5", b"3gp6"
]

@dataclass
class VideoFrameInfo:
    frame_id: str
    video_id: str
    frame_index: int
    timestamp: float
    original_filename: str
    width: int
    height: int
    blur_score: float
    brightness: float
    is_blurry: bool
    is_poor_lighting: bool
    quality_score: float
    phash: str
    frame_bytes: bytes
    storage_path: str = ""
    frame_url: str = ""
    preview_url: str = ""
    selected_for_identity: bool = False
    selected_for_ai: bool = False

@dataclass
class VideoValidationResult:
    is_valid: bool
    video_id: str
    filename: str
    file_size: int
    mime_type: str
    duration: float
    width: int
    height: int
    fps: float
    frame_count: int
    error: Optional[str] = None
    flags: List[str] = None

class VideoProcessingService:
    def __init__(self):
        self._ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()

    def get_ffmpeg_path(self) -> str:
        return self._ffmpeg_bin

    def validate_magic_bytes(self, file_bytes: bytes) -> Tuple[bool, str]:
        """
        Validates ISO base media signatures and the EBML/WebM document type.
        Never trust user-supplied MIME type or extension.
        """
        if not file_bytes or len(file_bytes) < 16:
            return False, "UNKNOWN"

        # WebM uses an EBML header. Require its declared document type to be
        # WebM too, since Matroska files share the same four-byte signature.
        if file_bytes.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in file_bytes[:128].lower():
            return True, "video/webm"

        # Check for standard ISO ftyp box at byte 4
        if file_bytes[4:8] == b"ftyp":
            brand = file_bytes[8:12]
            if brand == b"qt  ":
                return True, "video/quicktime"
            return True, "video/mp4"

        # QuickTime MOV files might start with 'moov', 'free', 'wide', or 'mdat'
        header_tag = file_bytes[4:8]
        if header_tag in [b"moov", b"wide", b"mdat", b"free"]:
            return True, "video/quicktime"

        return False, "UNKNOWN"

    def sanitize_filename(self, filename: str) -> str:
        """Sanitizes filename against path traversal attacks."""
        base = os.path.basename(filename or "evidence_video.mp4")
        cleaned = re.sub(r"[^a-zA-Z0-9_.-]", "_", base)
        return cleaned[:80] or f"video_{uuid.uuid4().hex[:6]}.mp4"

    def probe_video(self, file_path: str) -> Dict[str, Any]:
        """
        Safely probes video parameters using FFmpeg CLI with strict timeouts.
        Extracts duration, dimensions, stream codec, and frame rate.
        """
        cmd = [
            self._ffmpeg_bin,
            "-hide_banner",
            "-i", file_path
        ]

        try:
            # FFmpeg writes stream and format information to stderr
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=12,
                shell=False
            )
            stderr = proc.stderr or ""
        except subprocess.TimeoutExpired:
            return {"valid": False, "error": "Video inspection timed out."}
        except Exception as e:
            return {"valid": False, "error": f"FFmpeg inspection error: {e}"}

        # Parse duration
        # Example: Duration: 00:00:04.20, start: 0.000000, bitrate: 1234 kb/s
        dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", stderr)
        if not dur_match:
            # Fallback probe using OpenCV
            cap = cv2.VideoCapture(file_path)
            if not cap.isOpened():
                return {"valid": False, "error": "Invalid or unreadable video stream."}
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            total_frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            cap.release()

            duration = (total_frames / fps) if fps > 0 else 0.0
            if duration <= 0:
                return {"valid": False, "error": "Could not determine video duration."}
            return {
                "valid": True,
                "duration": round(duration, 3),
                "width": w,
                "height": h,
                "fps": round(fps, 2),
                "frame_count": int(total_frames)
            }

        hours = int(dur_match.group(1))
        minutes = int(dur_match.group(2))
        seconds = float(dur_match.group(3))
        duration = hours * 3600 + minutes * 60 + seconds

        # Parse video stream dimensions & fps
        # Stream #0:0[0x1](und): Video: h264 (High) (avc1 / 0x31637661), yuv420p(progressive), 1280x720 ...
        dim_match = re.search(r"Video:.*,\s*(\d{2,5})x(\d{2,5})", stderr)
        width, height = (0, 0)
        if dim_match:
            width = int(dim_match.group(1))
            height = int(dim_match.group(2))

        fps_match = re.search(r"(\d+(?:\.\d+)?)\s*fps", stderr)
        fps = float(fps_match.group(1)) if fps_match else 30.0

        return {
            "valid": True,
            "duration": round(duration, 3),
            "width": width,
            "height": height,
            "fps": fps,
            "frame_count": int(duration * fps)
        }

    def validate_video_file(
        self,
        file_bytes: bytes,
        original_filename: str,
        video_id: Optional[str] = None
    ) -> Tuple[VideoValidationResult, Optional[str]]:
        """
        STEP 1: Comprehensive video validation.
        Enforces duration <= 6s, file size <= 25MB, magic bytes, valid decodable stream.
        Returns (ValidationResult, temp_file_path). Caller is responsible for temp_file cleanup if kept.
        """
        vid_id = video_id or f"vid_{uuid.uuid4().hex[:10]}"
        safe_filename = self.sanitize_filename(original_filename)
        flags: List[str] = []

        # 1. Size check
        if len(file_bytes) > MAX_VIDEO_FILE_SIZE_BYTES:
            size_mb = len(file_bytes) / (1024 * 1024)
            return VideoValidationResult(
                is_valid=False,
                video_id=vid_id,
                filename=safe_filename,
                file_size=len(file_bytes),
                mime_type="UNKNOWN",
                duration=0.0,
                width=0,
                height=0,
                fps=0.0,
                frame_count=0,
                error=f"Video file too large: {size_mb:.1f}MB exceeds {MAX_VIDEO_FILE_SIZE_BYTES // (1024*1024)}MB limit."
            ), None

        # 2. Magic byte verification
        valid_magic, detected_mime = self.validate_magic_bytes(file_bytes)
        if not valid_magic:
            return VideoValidationResult(
                is_valid=False,
                video_id=vid_id,
                filename=safe_filename,
                file_size=len(file_bytes),
                mime_type="UNKNOWN",
                duration=0.0,
                width=0,
                height=0,
                fps=0.0,
                frame_count=0,
                error="Invalid video container. Only authentic MP4, QuickTime (MOV), and WebM recordings are accepted."
            ), None

        if len(file_bytes) < 1024:
            return VideoValidationResult(
                is_valid=False,
                video_id=vid_id,
                filename=safe_filename,
                file_size=len(file_bytes),
                mime_type="UNKNOWN",
                duration=0.0,
                width=0,
                height=0,
                fps=0.0,
                frame_count=0,
                error="Video file is corrupted or empty (less than 1KB)."
            ), None

        # 3. Write to sandboxed isolated temporary file
        temp_dir = tempfile.mkdtemp(prefix="claims_video_")
        temp_ext = (
            ".mov" if detected_mime == "video/quicktime"
            else ".webm" if detected_mime == "video/webm"
            else ".mp4"
        )
        temp_path = os.path.join(temp_dir, f"{vid_id}{temp_ext}")

        try:
            with open(temp_path, "wb") as f:
                f.write(file_bytes)
        except Exception as e:
            shutil.rmtree(temp_dir, ignore_errors=True)
            return VideoValidationResult(
                is_valid=False,
                video_id=vid_id,
                filename=safe_filename,
                file_size=len(file_bytes),
                mime_type=detected_mime,
                duration=0.0,
                width=0,
                height=0,
                fps=0.0,
                frame_count=0,
                error=f"Failed to buffer video file: {e}"
            ), None

        # 4. Probe video stream properties
        probe = self.probe_video(temp_path)
        if not probe.get("valid"):
            shutil.rmtree(temp_dir, ignore_errors=True)
            return VideoValidationResult(
                is_valid=False,
                video_id=vid_id,
                filename=safe_filename,
                file_size=len(file_bytes),
                mime_type=detected_mime,
                duration=0.0,
                width=0,
                height=0,
                fps=0.0,
                frame_count=0,
                error=probe.get("error", "Failed to parse video stream.")
            ), None

        duration = float(probe["duration"])
        width = int(probe["width"])
        height = int(probe["height"])
        fps = float(probe["fps"])
        frame_count = int(probe["frame_count"])

        # 5. Strict Duration Enforcement (Do NOT silently trim!)
        # Allow tiny rounding leeway of 0.05s from container packet headers
        if duration > (MAX_VIDEO_DURATION_SECONDS + 0.05):
            shutil.rmtree(temp_dir, ignore_errors=True)
            return VideoValidationResult(
                is_valid=False,
                video_id=vid_id,
                filename=safe_filename,
                file_size=len(file_bytes),
                mime_type=detected_mime,
                duration=duration,
                width=width,
                height=height,
                fps=fps,
                frame_count=frame_count,
                error=f"Video duration ({duration:.1f}s) exceeds maximum permitted length of {int(MAX_VIDEO_DURATION_SECONDS)} seconds. Please upload videos up to 6 seconds each."
            ), None

        if duration < 0.2:
            shutil.rmtree(temp_dir, ignore_errors=True)
            return VideoValidationResult(
                is_valid=False,
                video_id=vid_id,
                filename=safe_filename,
                file_size=len(file_bytes),
                mime_type=detected_mime,
                duration=duration,
                width=width,
                height=height,
                fps=fps,
                frame_count=frame_count,
                error="Video is too short to extract evidence frames (less than 0.2 seconds)."
            ), None

        return VideoValidationResult(
            is_valid=True,
            video_id=vid_id,
            filename=safe_filename,
            file_size=len(file_bytes),
            mime_type=detected_mime,
            duration=duration,
            width=width,
            height=height,
            fps=fps,
            frame_count=frame_count,
            error=None,
            flags=flags
        ), temp_path

    def extract_frames_1fps(
        self,
        video_path: str,
        video_id: str,
        original_filename: str,
        duration: float,
        source_width: int = 0,
        source_height: int = 0
    ) -> List[VideoFrameInfo]:
        """
        STEP 2: Frame Extraction at 1 FPS.
        Extracts up to 6 frames for a 6-second video (e.g. at 0.0s, 1.0s, 2.0s, 3.0s, 4.0s, 5.0s).
        Preserves video_id, frame_index, timestamp, and computes quality indicators.
        """
        frames: List[VideoFrameInfo] = []

        # Sample timestamps at 1 FPS: 0s, 1s, 2s, 3s, 4s up to duration
        num_target_frames = min(int(MAX_VIDEO_DURATION_SECONDS), max(1, int(duration)))
        timestamps = [float(sec) for sec in range(num_target_frames)]
        if not timestamps:
            timestamps = [0.0]

        for idx, ts in enumerate(timestamps):
            # Decode one downscaled sample at a time in FFmpeg. OpenCV's video
            # capture can retain multiple full-resolution decoder frames; on
            # 4K phone footage that can exceed Render's 512 MiB free-tier RAM.
            # One FFmpeg thread plus scaling before Python receives the frame
            # keeps the peak bounded while preserving the same 1 FPS samples.
            cmd = [
                self._ffmpeg_bin,
                "-hide_banner", "-loglevel", "error", "-nostdin",
                "-threads", "1", "-ss", str(ts), "-i", video_path,
                "-filter_threads", "1",
                "-vf", f"scale={MAX_ANALYSIS_FRAME_DIMENSION}:{MAX_ANALYSIS_FRAME_DIMENSION}:force_original_aspect_ratio=decrease:force_divisible_by=2",
                "-frames:v", "1", "-q:v", "3", "-f", "image2pipe",
                "-vcodec", "mjpeg", "pipe:1"
            ]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=15, check=False)
            except (subprocess.TimeoutExpired, OSError):
                continue
            if proc.returncode != 0 or not proc.stdout or len(proc.stdout) > 4 * 1024 * 1024:
                continue
            bgr_frame = cv2.imdecode(np.frombuffer(proc.stdout, dtype=np.uint8), cv2.IMREAD_COLOR)
            if bgr_frame is None:
                continue

            sampled_h, sampled_w = bgr_frame.shape[:2]
            frame_width = int(source_width or sampled_w)
            frame_height = int(source_height or sampled_h)

            # Compute quality indicators (Blur via Laplacian variance & luminance)
            gray = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2GRAY)
            blur_variance = float(cv2.Laplacian(gray, cv2.CV_32F).var())
            brightness = float(np.mean(gray))

            is_blurry = blur_variance < BLUR_THRESHOLD
            is_poor_lighting = (brightness < MIN_BRIGHTNESS) or (brightness > MAX_BRIGHTNESS)

            # Compute quality score (0.0 to 1.0)
            # Higher sharpness and balanced luminance give higher score
            norm_blur = min(1.0, blur_variance / 200.0)
            lum_penalty = abs(brightness - 128.0) / 128.0
            lum_score = max(0.0, 1.0 - lum_penalty)
            quality_score = round(0.65 * norm_blur + 0.35 * lum_score, 3)

            # Perceptual hash
            rgb_frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(rgb_frame)
            frame_phash = str(imagehash.phash(pil_img))

            # Encode frame to JPEG bytes
            # Keep persisted evidence compact as well as bounding the decoded
            # image size; this matters on Render's 512 MiB free instance.
            encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), 82]
            success, enc_buf = cv2.imencode(".jpg", bgr_frame, encode_param)
            frame_bytes = enc_buf.tobytes() if success else b""

            frame_id = f"frm_{video_id}_{idx}_{int(ts)}s"
            frame_filename = f"{frame_id}.jpg"
            evidence_storage.put('frames', frame_filename, frame_bytes, 'image/jpeg')

            frame_storage_url = f"/api/media/frames/{frame_filename}"

            frame_obj = VideoFrameInfo(
                frame_id=frame_id,
                video_id=video_id,
                frame_index=idx,
                timestamp=round(ts, 2),
                original_filename=original_filename,
                width=frame_width,
                height=frame_height,
                blur_score=round(blur_variance, 2),
                brightness=round(brightness, 1),
                is_blurry=is_blurry,
                is_poor_lighting=is_poor_lighting,
                quality_score=quality_score,
                phash=frame_phash,
                frame_bytes=frame_bytes,
                storage_path=frame_storage_url,
                frame_url=frame_storage_url,
                preview_url=frame_storage_url
            )
            frames.append(frame_obj)
            # Retain only the compact JPEG evidence, not decoded image buffers.
            del proc, bgr_frame, gray, rgb_frame, pil_img, enc_buf

        return frames

    def filter_and_select_frames(
        self,
        frames: List[VideoFrameInfo]
    ) -> Tuple[List[VideoFrameInfo], List[VideoFrameInfo], List[VideoFrameInfo], List[str]]:
        """
        STEPS 3 & 4: Frame quality filtering and intelligent representative selection.
        - Removes near-duplicate frames using perceptual hashing.
        - Filters severely degraded/blurry frames without emptying the set.
        - Selects 2-3 frames for Product Identity Verification.
        - Selects up to 3 unique frames for VLM assessment, even if quality filters
          mark them as degraded; the VLM can then return UNKNOWN for poor evidence.
        Returns:
            (filtered_frames, identity_frames, ai_frames, filter_flags)
        """
        flags: List[str] = []
        if not frames:
            return [], [], [], ["No frames could be extracted from video evidence."]

        # 1. Deduplicate consecutive or near-duplicate frames
        unique_frames: List[VideoFrameInfo] = []
        for frm in frames:
            if not unique_frames:
                unique_frames.append(frm)
                continue

            # Compare pHash with existing accepted frames
            try:
                curr_h = imagehash.hex_to_hash(frm.phash)
                is_duplicate = False
                for prev in unique_frames:
                    prev_h = imagehash.hex_to_hash(prev.phash)
                    if (curr_h - prev_h) <= DUPLICATE_PHASH_DIST:
                        is_duplicate = True
                        break

                if not is_duplicate:
                    unique_frames.append(frm)
            except Exception:
                unique_frames.append(frm)

        # 2. Quality filtering
        high_quality_frames = [
            f for f in unique_frames
            if not f.is_blurry and not f.is_poor_lighting
        ]

        # Defensive fallback: If all frames were deemed low-quality, keep the best ones
        # rather than discarding all evidence
        if not high_quality_frames:
            flags.append("Low video evidence quality: Frames exhibit significant blur or suboptimal lighting.")
            # Sort by quality score descending and keep best 2
            sorted_unique = sorted(unique_frames, key=lambda f: f.quality_score, reverse=True)
            active_pool = sorted_unique[:max(2, len(sorted_unique))]
        else:
            active_pool = high_quality_frames

        # 3. Intelligent selection for Product Identity (2 to 3 frames with maximum diversity)
        # Sort active pool by timestamp to maintain temporal distribution
        active_pool.sort(key=lambda f: f.timestamp)

        identity_count = min(3, max(1, len(active_pool)))
        if len(active_pool) <= 3:
            selected_identity = list(active_pool)
        else:
            # Pick beginning, middle, and end frames for best angle diversity
            selected_identity = [
                active_pool[0],
                active_pool[len(active_pool) // 2],
                active_pool[-1]
            ]

        for f in selected_identity:
            f.selected_for_identity = True

        # 4. Keep a separate LLM sample from all unique extracted frames.
        # Quality filtering is used for identity/forensics, but must not silently
        # shrink the requested three-frame verification sample to one frame.
        ai_count = min(3, len(unique_frames))
        selected_ai = list(unique_frames) if len(unique_frames) <= 3 else random.sample(unique_frames, ai_count)
        for f in selected_ai:
            f.selected_for_ai = True

        return active_pool, selected_identity, selected_ai, flags

    def check_temporal_consistency(self, frames: List[VideoFrameInfo]) -> Dict[str, Any]:
        """
        Analyzes consecutive frames for unnatural temporal warping or geometric distortions
        characteristic of generative video models (e.g. inconsistent logos, melting contours).
        """
        if len(frames) < 2:
            return {
                "evaluated": False,
                "temporal_anomaly_detected": False,
                "average_drift": 0.0,
                "flags": ["Insufficient frames for temporal consistency assessment (need at least 2)"]
            }

        consecutive_drifts = []
        flags = []
        anomaly_detected = False

        for i in range(len(frames) - 1):
            f1 = frames[i]
            f2 = frames[i + 1]
            try:
                h1 = imagehash.hex_to_hash(f1.phash)
                h2 = imagehash.hex_to_hash(f2.phash)
                drift = h1 - h2
                consecutive_drifts.append(drift)

                # Over a 1-second gap, extreme pHash drift (> 32) indicates unnatural scene transformation
                # unless camera panned violently
                if drift > 34:
                    flags.append(f"High temporal drift ({drift}) between t={f1.timestamp}s and t={f2.timestamp}s: Possible video morphing or synthetic transformation.")
                    anomaly_detected = True
            except Exception:
                pass

        avg_drift = round(float(np.mean(consecutive_drifts)), 2) if consecutive_drifts else 0.0

        return {
            "evaluated": True,
            "temporal_anomaly_detected": anomaly_detected,
            "average_drift": avg_drift,
            "drifts": consecutive_drifts,
            "flags": flags
        }

    def process_single_video(
        self,
        file_bytes: bytes,
        original_filename: str,
        video_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Full end-to-end pipeline for a single video evidence file.
        Cleans up temporary directory on completion.
        """
        val_res, temp_path = self.validate_video_file(file_bytes, original_filename, video_id)
        if not val_res.is_valid or not temp_path:
            return {
                "success": False,
                "video_id": val_res.video_id,
                "filename": val_res.filename,
                "error": val_res.error,
                "validation": asdict(val_res),
                "frames": [],
                "identity_frames": [],
                "ai_frames": [],
                "temporal_analysis": {}
            }

        temp_dir = os.path.dirname(temp_path)
        try:
            # Extract 1 FPS frames
            raw_frames = self.extract_frames_1fps(
                video_path=temp_path,
                video_id=val_res.video_id,
                original_filename=val_res.filename,
                duration=val_res.duration,
                source_width=val_res.width,
                source_height=val_res.height
            )

            if not raw_frames:
                return {
                    "success": False,
                    "video_id": val_res.video_id,
                    "filename": val_res.filename,
                    "error": "Could not extract video frames. Video stream may be corrupt or unrendered.",
                    "validation": asdict(val_res),
                    "frames": [],
                    "identity_frames": [],
                    "ai_frames": [],
                    "temporal_analysis": {}
                }

            # Filter & select
            filtered_frames, identity_frames, ai_frames, filter_flags = self.filter_and_select_frames(raw_frames)

            # Temporal consistency
            temporal_res = self.check_temporal_consistency(raw_frames)

            # Persist video to static media directory for playback in agent desk
            clean_ext = (
                ".mov" if val_res.mime_type == "video/quicktime"
                else ".webm" if val_res.mime_type == "video/webm"
                else ".mp4"
            )
            clean_name = re.sub(r'[^a-zA-Z0-9_\.-]', '_', val_res.filename)
            if not clean_name.endswith(clean_ext):
                clean_name = f"{clean_name}{clean_ext}"
            saved_vid_name = f"{val_res.video_id}_{clean_name}"
            video_storage_url, original_metadata = evidence_storage.prepare_video(temp_path, saved_vid_name, val_res.mime_type)

            return {
                "success": True,
                "video_id": val_res.video_id,
                "filename": val_res.filename,
                "validation": asdict(val_res),
                "storage_path": video_storage_url,
                "preview_url": video_storage_url,
                "metadata": original_metadata,
                "total_frames_extracted": len(raw_frames),
                "filtered_frames_count": len(filtered_frames),
                "identity_frames_count": len(identity_frames),
                "ai_frames_count": len(ai_frames),
                "filter_flags": filter_flags,
                "temporal_analysis": temporal_res,
                "all_frames": raw_frames,
                "identity_frames": identity_frames,
                "ai_frames": ai_frames
            }
        finally:
            # Clean up temporary disk files
            shutil.rmtree(temp_dir, ignore_errors=True)

    def aggregate_multi_video_evidence(
        self,
        video_payloads: List[Tuple[bytes, str]]
    ) -> Dict[str, Any]:
        """
        STEP 7: Multiple Video Aggregation.
        - Enforces maximum video count (default 3).
        - Enforces total duration limit (maximum 18 seconds).
        - Processes each video independently.
        - Aggregates representative frames across all videos without duplicates.
        """
        if not video_payloads:
            return {"success": False, "error": "No video payloads provided."}

        if len(video_payloads) > MAX_VIDEOS_PER_CLAIM:
            return {
                "success": False,
                "error": f"Maximum {MAX_VIDEOS_PER_CLAIM} videos allowed per claim (received {len(video_payloads)})."
            }

        total_bytes = sum(len(b) for b, _ in video_payloads)
        if total_bytes > MAX_BATCH_FILE_SIZE_BYTES:
            mb = total_bytes / (1024 * 1024)
            return {
                "success": False,
                "error": f"Total video upload size ({mb:.1f}MB) exceeds limit of {MAX_BATCH_FILE_SIZE_BYTES // (1024*1024)}MB."
            }

        processed_videos = []
        all_identity_frames: List[VideoFrameInfo] = []
        all_ai_frames: List[VideoFrameInfo] = []
        aggregated_flags: List[str] = []
        total_duration = 0.0

        for idx, (v_bytes, v_name) in enumerate(video_payloads):
            v_res = self.process_single_video(
                file_bytes=v_bytes,
                original_filename=v_name,
                video_id=f"vid_claim_{idx+1}_{uuid.uuid4().hex[:6]}"
            )

            if not v_res["success"]:
                return {
                    "success": False,
                    "error": f"Video '{v_name}' verification error: {v_res.get('error', 'Validation failed')}",
                    "failed_video": v_name
                }

            val = v_res["validation"]
            v_dur = val.get("duration", 0.0)
            total_duration += v_dur

            processed_videos.append(v_res)
            all_identity_frames.extend(v_res["identity_frames"])
            all_ai_frames.extend(v_res["ai_frames"])
            aggregated_flags.extend(v_res.get("filter_flags", []))
            if v_res.get("temporal_analysis", {}).get("flags"):
                aggregated_flags.extend(v_res["temporal_analysis"]["flags"])

        # Enforce total duration cap
        if total_duration > (MAX_CLAIM_TOTAL_DURATION_SECONDS + 0.15):
            return {
                "success": False,
                "error": f"Total video duration ({total_duration:.1f}s) across all videos exceeds the maximum {int(MAX_CLAIM_TOTAL_DURATION_SECONDS)}s limit."
            }

        # Deduplicate representative frames across different videos using pHash
        deduped_identity = self._deduplicate_frame_list(all_identity_frames, max_select=5)
        deduped_ai = self._deduplicate_frame_list(all_ai_frames, max_select=6)

        return {
            "success": True,
            "video_count": len(processed_videos),
            "total_duration": round(total_duration, 2),
            "videos": processed_videos,
            "aggregated_identity_frames": deduped_identity,
            "aggregated_ai_frames": deduped_ai,
            "aggregated_flags": aggregated_flags
        }

    @staticmethod
    def _deduplicate_frame_list(
        frames: List[VideoFrameInfo],
        max_select: int = 5
    ) -> List[VideoFrameInfo]:
        """Eliminates visually duplicate frames across videos."""
        deduped: List[VideoFrameInfo] = []
        for f in frames:
            if not deduped:
                deduped.append(f)
                continue
            is_dup = False
            try:
                curr_h = imagehash.hex_to_hash(f.phash)
                for existing in deduped:
                    ex_h = imagehash.hex_to_hash(existing.phash)
                    if (curr_h - ex_h) <= DUPLICATE_PHASH_DIST:
                        is_dup = True
                        break
            except Exception:
                pass
            if not is_dup:
                deduped.append(f)
            if len(deduped) >= max_select:
                break
        return deduped

video_service = VideoProcessingService()
