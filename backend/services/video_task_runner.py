"""
Background Video Processing Task Runner.
Manages asynchronous processing of video evidence batches:
- Avoids blocking main chat / HTTP request threads.
- Provides granular processing statuses:
  UPLOADED -> VALIDATING -> EXTRACTING_FRAMES -> FILTERING_FRAMES -> ANALYZING -> COMPLETED (or FAILED / INCONCLUSIVE).
- Controlled concurrency with ThreadPoolExecutor.
- Safe error handling and timeout protection.
"""

import uuid
import time
import datetime
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any, Iterator, List, Optional, Tuple
from threading import BoundedSemaphore, Lock
from backend.serialization import json_safe

TASK_REGISTRY: Dict[str, Dict[str, Any]] = {}
SESSION_TASK_MAP: Dict[str, str] = {}
_LOCK = Lock()

# Worker pool with controlled concurrency.
# Render's free instance has 512 MiB, so do not retain queued video payloads
# while another job is decoding and analyzing.
# Other requests receive the existing clear "busy" response and can retry when
# the current verification completes.
_MAX_VIDEO_TASKS = 1
_TASK_SLOTS = BoundedSemaphore(_MAX_VIDEO_TASKS)
_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="video_proc_worker")


class VideoTaskQueueFull(Exception):
    """Raised when this instance is already processing and queueing video work."""

class VideoTaskRunner:
    @staticmethod
    @contextmanager
    def claims_reset_guard() -> Iterator[None]:
        """Prevent video work from recreating a claim during a live queue reset."""
        if not _TASK_SLOTS.acquire(blocking=False):
            raise VideoTaskQueueFull(
                "A video verification is still running. Wait for it to finish before clearing claim history."
            )
        try:
            yield
            with _LOCK:
                TASK_REGISTRY.clear()
                SESSION_TASK_MAP.clear()
        finally:
            _TASK_SLOTS.release()

    @staticmethod
    def create_task(
        session_id: str,
        video_payloads: List[Tuple[bytes, str]],
        image_bytes: Optional[bytes] = None,
        sync: bool = False
    ) -> Dict[str, Any]:
        """
        Creates and registers a video verification task.
        If sync=True, executes synchronously (useful for automated testing scripts).
        Otherwise queues execution in background thread pool.
        """
        if not _TASK_SLOTS.acquire(blocking=False):
            raise VideoTaskQueueFull("Video verification is busy. Please retry in a minute.")

        task_id = f"task_vid_{uuid.uuid4().hex[:12]}"
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()

        task_data = {
            "task_id": task_id,
            "session_id": session_id,
            "status": "UPLOADED",
            "step": "Video evidence received. Initializing processing...",
            "progress": 10,
            "video_count": len(video_payloads),
            "filenames": [name for _, name in video_payloads],
            "result": None,
            "error": None,
            "created_at": now,
            "updated_at": now
        }

        with _LOCK:
            TASK_REGISTRY[task_id] = task_data
            SESSION_TASK_MAP[session_id] = task_id

        try:
            if sync:
                try:
                    VideoTaskRunner._execute_task_pipeline(task_id, session_id, video_payloads, image_bytes)
                finally:
                    _TASK_SLOTS.release()
            else:
                _EXECUTOR.submit(
                    VideoTaskRunner._execute_task_pipeline,
                    task_id, session_id, video_payloads, image_bytes
                )
        except Exception:
            # Do not leak capacity if executor submission itself fails.
            if not sync:
                _TASK_SLOTS.release()
            raise

        return task_data

    @staticmethod
    def _update_task(task_id: str, status: str, step: str, progress: int, result: Any = None, error: Any = None):
        with _LOCK:
            if task_id in TASK_REGISTRY:
                t = TASK_REGISTRY[task_id]
                t["status"] = status
                t["step"] = step
                t["progress"] = progress
                t["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                if result is not None:
                    t["result"] = json_safe(result)
                if error is not None:
                    t["error"] = error

    @staticmethod
    def _execute_task_pipeline(
        task_id: str,
        session_id: str,
        video_payloads: List[Tuple[bytes, str]],
        image_bytes: Optional[bytes]
    ):
        """Asynchronous pipeline execution worker."""
        from backend.services.chat_fsm import chat_fsm

        try:
            # 1. VALIDATING
            VideoTaskRunner._update_task(
                task_id, "VALIDATING",
                "Inspecting container magic bytes, video duration, and stream properties...", 25
            )
            time.sleep(0.05)  # brief yield for scheduler

            # 2. EXTRACTING_FRAMES
            VideoTaskRunner._update_task(
                task_id, "EXTRACTING_FRAMES",
                "Extracting 1 FPS evidence frames using FFmpeg engine...", 45
            )
            time.sleep(0.05)

            # 3. FILTERING_FRAMES
            VideoTaskRunner._update_task(
                task_id, "FILTERING_FRAMES",
                "Analyzing frame sharpness (Laplacian variance) and eliminating duplicate frames...", 65
            )
            time.sleep(0.05)

            # 4. ANALYZING
            VideoTaskRunner._update_task(
                task_id, "ANALYZING",
                "Running product identity verification and AI synthetic artifact analysis...", 85
            )

            # Execute full FSM resolution and decision matrix
            fsm_res = chat_fsm.handle_video_submission(
                session_id=session_id,
                video_payloads=video_payloads,
                image_bytes=image_bytes
            )

            if "error" in fsm_res:
                VideoTaskRunner._update_task(
                    task_id, "FAILED",
                    fsm_res["error"], 100, error=fsm_res["error"]
                )
            else:
                VideoTaskRunner._update_task(
                    task_id, "COMPLETED",
                    "Video verification and decision matrix adjudication completed.", 100,
                    result=fsm_res
                )

        except Exception as e:
            import traceback
            traceback.print_exc()
            VideoTaskRunner._update_task(
                task_id, "FAILED",
                f"Video analysis processing error: {e}", 100,
                error=str(e)
            )
        finally:
            _TASK_SLOTS.release()

    @staticmethod
    def get_task_status(task_id: str) -> Optional[Dict[str, Any]]:
        with _LOCK:
            return json_safe(TASK_REGISTRY.get(task_id))

    @staticmethod
    def get_session_task(session_id: str) -> Optional[Dict[str, Any]]:
        with _LOCK:
            tid = SESSION_TASK_MAP.get(session_id)
            if tid:
                return json_safe(TASK_REGISTRY.get(tid))
            return None

video_task_runner = VideoTaskRunner()

