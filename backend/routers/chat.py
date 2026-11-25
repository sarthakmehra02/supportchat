import re
import uuid
import datetime
import os
import shutil
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Depends
from typing import Optional, Dict, Any
from backend.models.session import (
    StartSessionRequest,
    SendMessageRequest,
    SendMessageResponse,
    AgentMessageRequest,
    HandoverRequest
)
from backend.services.redis_service import session_store
from backend.services.chat_fsm import chat_fsm, closed_claim_status, get_session_order
from backend.services.llm_service import llm_service
from backend.db.supabase_client import db_manager
from backend.services.evidence_storage import evidence_storage
from backend.services.video_processing import (
    video_service,
    MAX_VIDEOS_PER_CLAIM,
    MAX_VIDEO_DURATION_SECONDS,
    MAX_CLAIM_TOTAL_DURATION_SECONDS,
    MAX_VIDEO_FILE_SIZE_BYTES,
    MAX_BATCH_FILE_SIZE_BYTES
)
from backend.services.video_task_runner import video_task_runner, VideoTaskQueueFull
from backend.auth.deps import get_current_user, require_role
from backend.config import settings
from typing import List

router = APIRouter(prefix="/api/chat", tags=["Chat"], dependencies=[Depends(get_current_user)])


def _owned_session(session_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
    state = session_store.get_session(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
    if not user.get('id') or str(state.get("customer_id")) != str(user['id']):
        raise HTTPException(status_code=403, detail="This session belongs to another customer")
    return state


def _sync_claim_status(session_id: str, state: Dict[str, Any]) -> Optional[str]:
    status = closed_claim_status(state)
    if status and (state.get("current_state") != "RESOLUTION" or state.get("mode") != "bot" or state.get("status") != status):
        state["current_state"] = "RESOLUTION"
        state["mode"] = "bot"
        state["status"] = status
        session_store.set_session(session_id, state)
    return status


def _require_open_claim(session_id: str, state: Dict[str, Any]) -> None:
    if _sync_claim_status(session_id, state):
        raise HTTPException(status_code=409, detail="This claim is closed. Start a new inquiry to contact support.")

@router.post("/start", response_model=SendMessageResponse)
def start_chat(payload: StartSessionRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Starts or restarts a chat session with the FSM.
    Supports pre-binding an order or item.
    """
    is_dev = settings.ALLOW_DEV_AUTH and str(user.get("id", "")).startswith("dev_")
    verified_order = None
    if payload.order_id and not is_dev:
        verified_order = db_manager.get_order(payload.order_id, customer_id=user["id"])
        if not verified_order:
            raise HTTPException(status_code=404, detail="Order not found")
    session_data = chat_fsm.start_session(
        customer_id=user["id"],
        customer_email=user.get("email"),
        order_id=payload.order_id,
        product_name=payload.product_name,
        order_amount=payload.order_amount,
        reset=bool(payload.reset),
        verified_order=verified_order,
        enforce_order_owner=not is_dev,
    )

    first_msg = session_data["messages"][-1]["text"] if session_data["messages"] else "Hello! How can I assist you?"

    return SendMessageResponse(
        session_id=session_data["session_id"],
        bot_message=first_msg,
        current_state=session_data["current_state"],
        mode=session_data.get("mode", "bot"),
        claim_id=session_data.get("claim_id"),
        messages=session_data.get("messages", []),
        metadata={
            "customer_id": session_data["customer_id"],
            "order_id": session_data.get("order_id"),
            "product_name": session_data.get("product_name"),
            "status": session_data.get("status")
        }
    )

@router.post("/message", response_model=SendMessageResponse)
def send_message(payload: SendMessageRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """
    Sends customer text to the FSM.
    Handles intent extraction, grounded policy Q&A, and state progression.
    """
    state = _owned_session(payload.session_id, user)
    _require_open_claim(payload.session_id, state)

    res = chat_fsm.handle_text_message(
        session_id=payload.session_id,
        text=payload.message
    )

    if "error" in res:
        raise HTTPException(status_code=res.get("status_code", 404), detail=res["error"])

    return SendMessageResponse(
        session_id=res["session_id"],
        bot_message=res["bot_message"],
        current_state=res["current_state"],
        mode=res.get("mode", "bot"),
        claim_id=res.get("claim_id"),
        metadata=res.get("metadata", {})
    )

MAX_IMAGE_UPLOAD_BYTES = 8 * 1024 * 1024


def _rollback_images(filenames):
    try:
        evidence_storage.remove('images', filenames)
    except Exception:
        print('[Evidence] Could not remove files from a failed photo upload.')

@router.post("/upload-photos")
async def upload_photos(
    session_id: str = Form(...),
    files: List[UploadFile] = File(...),
    defect_description: str = Form(""),
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Accept exactly three camera-captured photos as one claim evidence set."""
    state = _owned_session(session_id, user)
    _require_open_claim(session_id, state)
    if len(files) != 3:
        raise HTTPException(status_code=400, detail="Capture exactly 3 photos in the camera before submitting evidence.")

    defect_description = defect_description.strip()
    if len(defect_description) > 2000:
        raise HTTPException(status_code=422, detail="Defect description must be 2,000 characters or fewer.")

    from backend.services.image_forensics import ImageForensicsEngine
    extensions = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    validated = []
    total_size = 0
    for upload in files:
        content = await upload.read(MAX_IMAGE_UPLOAD_BYTES + 1)
        if not content:
            raise HTTPException(status_code=400, detail="A captured photo was empty. Retake all 3 photos and try again.")
        if len(content) > MAX_IMAGE_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Each photo must be 8 MB or smaller.")
        total_size += len(content)
        if total_size > 20 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="The 3-photo evidence set must be 20 MB or smaller.")
        valid, detected_mime = ImageForensicsEngine.validate_magic_bytes(content)
        if not valid:
            raise HTTPException(status_code=400, detail="A captured photo did not pass image validation. Please retake it.")
        validated.append((content, detected_mime))

    photos = []
    filenames = []
    try:
        for content, mime in validated:
            name = f'img_{uuid.uuid4().hex}{extensions[mime]}'
            filenames.append(name)
            photos.append((content, evidence_storage.put('images', name, content, mime)))
    except Exception as exc:
        _rollback_images(filenames)
        raise HTTPException(status_code=503, detail='Cloud image storage is unavailable. No local copy was saved; please retry.') from exc

    if defect_description:
        state["defect_description"] = defect_description
        state.setdefault("messages", []).append({
            "sender": "customer", "text": defect_description,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })
        session_store.set_session(session_id, state)

    try:
        result = chat_fsm.handle_image_submission(
            session_id=session_id, image_bytes=photos[0][0], image_url=photos[0][1], photo_evidence=photos,
        )
    except Exception:
        _rollback_images(filenames)
        raise
    if "error" in result:
        _rollback_images(filenames)
        raise HTTPException(status_code=400, detail=result["error"])
    return result

@router.post("/upload-image")
async def upload_image(
    session_id: str = Form(...),
    image_url: Optional[str] = Form(None),
    defect_description: str = Form(""),
    file: Optional[UploadFile] = File(None),
    user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Handles image evidence upload through the 5-layer pipeline and FSM.
    Enforces maximum 8 MB file size and header magic-byte validation.
    """
    state = _owned_session(session_id, user)
    _require_open_claim(session_id, state)

    if not file and image_url and image_url not in (state.get('image_url'), *(state.get('image_urls') or ())):
        raise HTTPException(status_code=400, detail='Use an uploaded image from this session.')
    defect_description = defect_description.strip()
    if len(defect_description) > 2000:
        raise HTTPException(status_code=422, detail="Defect description must be 2,000 characters or fewer.")

    image_bytes = None
    final_image_url = image_url
    filenames = []

    if file:
        if file.size is not None and file.size > MAX_IMAGE_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="File too large. Maximum upload size is 8MB.")
        image_bytes = await file.read(MAX_IMAGE_UPLOAD_BYTES + 1)
        # 1. Enforce 8 MB maximum size limit
        if len(image_bytes) > MAX_IMAGE_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File too large. Maximum upload size is 8MB (received {len(image_bytes) / (1024 * 1024):.2f}MB)."
            )

        # 2. Strict Magic Byte Verification (JPEG, PNG, WebP)
        from backend.services.image_forensics import ImageForensicsEngine
        is_valid, detected_mime = ImageForensicsEngine.validate_magic_bytes(image_bytes)
        if not is_valid:
            raise HTTPException(
                status_code=400,
                detail="Security Error: File failed magic-byte header validation. Only authentic JPEG, PNG, or WebP images are permitted."
            )

        extension = {'image/jpeg':'.jpg','image/png':'.png','image/webp':'.webp'}[detected_mime]
        name = f'img_{uuid.uuid4().hex}{extension}'
        filenames.append(name)
        try:
            final_image_url = evidence_storage.put('images', name, image_bytes, detected_mime)
        except Exception as exc:
            _rollback_images(filenames)
            raise HTTPException(status_code=503, detail='Cloud image storage unavailable. Please retry; no local file was saved.') from exc

    if not final_image_url:
        raise HTTPException(status_code=400, detail="Defect image evidence is required.")

    # 3. Path sanitization against directory traversal
    if final_image_url and (".." in final_image_url or "\\.." in final_image_url):
        raise HTTPException(status_code=400, detail="Invalid image path syntax.")

    if defect_description:
        state["defect_description"] = defect_description
        state.setdefault("messages", []).append({
            "sender": "customer",
            "text": defect_description,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })
        session_store.set_session(session_id, state)

    try:
        res = chat_fsm.handle_image_submission(session_id=session_id, image_bytes=image_bytes, image_url=final_image_url)
    except Exception:
        _rollback_images(filenames)
        raise

    if "error" in res:
        _rollback_images(filenames)
        raise HTTPException(status_code=400, detail=res["error"])

    return res


@router.post("/upload-video")
def upload_video(
    session_id: str = Form(...),
    files: List[UploadFile] = File(...),
    defect_description: str = Form(""),
    sync: bool = Form(False),
    user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Handles multiple video evidence uploads (up to 3 videos, <= 6s each, max 18s total).
    Enforces format validation using actual container signatures (MP4/MOV/WebM).
    Rejects videos exceeding 6 seconds (never silently trims).
    Launches asynchronous background verification and returns a tracking task ID.
    """
    state = _owned_session(session_id, user)
    _require_open_claim(session_id, state)

    if not files or len(files) == 0:
        raise HTTPException(status_code=400, detail="At least one video evidence file is required.")

    if len(files) > MAX_VIDEOS_PER_CLAIM:
        raise HTTPException(
            status_code=400,
            detail=f"Video limit exceeded: Maximum {MAX_VIDEOS_PER_CLAIM} videos permitted per claim (received {len(files)})."
        )

    video_payloads = []
    total_duration = 0.0
    total_upload_bytes = 0

    for f in files:
        size = getattr(f, 'size', None)
        if size is not None and size > MAX_VIDEO_FILE_SIZE_BYTES:
            mb = size / (1024 * 1024)
            raise HTTPException(status_code=413, detail=f"File '{f.filename}' is too large ({mb:.1f}MB). Maximum upload size is {MAX_VIDEO_FILE_SIZE_BYTES // (1024*1024)}MB.")
        remaining = MAX_BATCH_FILE_SIZE_BYTES - total_upload_bytes
        if size is not None and size > remaining:
            raise HTTPException(status_code=413, detail=f"Total video upload size exceeds the {MAX_BATCH_FILE_SIZE_BYTES // (1024*1024)}MB limit.")
        read_limit = min(MAX_VIDEO_FILE_SIZE_BYTES, remaining) + 1
        if hasattr(f, "file") and hasattr(f.file, "read"):
            file_bytes = f.file.read(read_limit)
            if hasattr(f.file, "seek"):
                try:
                    f.file.seek(0)
                except Exception:
                    pass
        elif hasattr(f, "read"):
            file_bytes = f.read(read_limit)
        elif isinstance(f, (bytes, bytearray)):
            file_bytes = bytes(f)
        else:
            file_bytes = b""

        # 1. Size limit
        if len(file_bytes) > MAX_VIDEO_FILE_SIZE_BYTES:
            mb = len(file_bytes) / (1024 * 1024)
            raise HTTPException(
                status_code=413,
                detail=f"File '{f.filename}' is too large ({mb:.1f}MB). Maximum upload size is {MAX_VIDEO_FILE_SIZE_BYTES // (1024*1024)}MB."
            )
        total_upload_bytes += len(file_bytes)
        if total_upload_bytes > MAX_BATCH_FILE_SIZE_BYTES:
            raise HTTPException(status_code=413, detail=f"Total video upload size exceeds the {MAX_BATCH_FILE_SIZE_BYTES // (1024*1024)}MB limit.")

        # 2. Magic byte check
        is_valid_magic, detected_mime = video_service.validate_magic_bytes(file_bytes)
        if not is_valid_magic:
            raise HTTPException(
                status_code=400,
                detail=f"Security Error: File '{f.filename}' failed container signature validation. Only authentic MP4, QuickTime (MOV), and WebM videos are permitted."
            )

        # 3. Stream validation & duration check
        val_res, temp_path = video_service.validate_video_file(file_bytes, f.filename)
        if not val_res.is_valid:
            raise HTTPException(status_code=400, detail=val_res.error)

        # Validation creates an isolated FFmpeg temp directory. The actual
        # processing path re-validates the bytes, so do not leak this probe
        # directory while the upload waits for background processing.
        if temp_path:
            shutil.rmtree(os.path.dirname(temp_path), ignore_errors=True)

        total_duration += val_res.duration
        video_payloads.append((file_bytes, val_res.filename))

    # 4. Total claim duration check
    if total_duration > (MAX_CLAIM_TOTAL_DURATION_SECONDS + 0.15):
        raise HTTPException(
            status_code=400,
            detail=f"Total video duration ({total_duration:.1f}s) exceeds the maximum limit of {int(MAX_CLAIM_TOTAL_DURATION_SECONDS)} seconds for a claim."
        )

    defect_description = defect_description.strip()
    if len(defect_description) > 2000:
        raise HTTPException(status_code=422, detail="Defect description must be 2,000 characters or fewer.")
    if defect_description:
        state["defect_description"] = defect_description
        state.setdefault("messages", []).append({
            "sender": "customer",
            "text": defect_description,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })
        session_store.set_session(session_id, state)

    # 5. Execute processing (sync or async background task)
    if sync:
        res = chat_fsm.handle_video_submission(session_id=session_id, video_payloads=video_payloads)
        if "error" in res:
            raise HTTPException(status_code=400, detail=res["error"])
        return res

    try:
        task_data = video_task_runner.create_task(
            session_id=session_id,
            video_payloads=video_payloads,
            sync=False
        )
    except VideoTaskQueueFull as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    return {
        "session_id": session_id,
        "task_id": task_data["task_id"],
        "status": "UPLOADED",
        "message": f"Received {len(files)} video evidence file(s). Verification is processing in the background.",
        "video_count": len(files),
        "total_duration": round(total_duration, 2)
    }

@router.get("/video-status/{task_id}")
def get_video_status(task_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves asynchronous processing status and progress for a video verification task."""
    status_info = video_task_runner.get_task_status(task_id)
    if not status_info:
        raise HTTPException(status_code=404, detail="Video verification task not found")
    _owned_session(status_info["session_id"], user)
    return status_info

@router.get("/video-session-status/{session_id}")
def get_session_video_status(session_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves latest video verification task for a session."""
    _owned_session(session_id, user)
    status_info = video_task_runner.get_session_task(session_id)
    if not status_info:
        raise HTTPException(status_code=404, detail="No video task found for session")
    return status_info

@router.get("/history/{session_id}")
def get_chat_history(session_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves full conversation history and active state for a session."""
    state = _owned_session(session_id, user)

    claim_status = _sync_claim_status(session_id, state)

    return {
        "session_id": session_id,
        "current_state": state.get("current_state"),
        "mode": state.get("mode", "bot"),
        "claim_id": state.get("claim_id"),
        "claim_status": claim_status or state.get("status"),
        "order_id": state.get("order_id"),
        "product_name": state.get("product_name"),
        "handover_brief": state.get("handover_brief"),
        "messages": state.get("messages", [])
    }

@router.post("/handover")
def escalate_to_human(payload: HandoverRequest, user: Dict[str, Any] = Depends(get_current_user)):
    """Manually or programmatically triggers live agent handover."""
    state = _owned_session(payload.session_id, user)
    _require_open_claim(payload.session_id, state)

    state["mode"] = "human"
    state["current_state"] = "ESCALATED"

    # Generate Handover Brief if not present
    if not state.get("handover_brief"):
        claim_data = {
            "order_id": state.get("order_id", "N/A"),
            "product_name": state.get("product_name", "Item"),
            "defect_description": state.get("defect_description", payload.reason or "Escalated"),
            "fraud_score": 0,
            "refund_amount": state.get("order_amount", 0.0),
            "fraud_flags": [payload.reason or "Customer requested agent handover"]
        }
        state["handover_brief"] = llm_service.generate_handover_brief(claim_data, state.get("messages", []))

    handover_notice = (
        "Your request for specialist support has been added to the case review queue. "
        "A specialist has not joined this chat yet."
    )
    state["messages"].append({
        "sender": "system",
        "text": handover_notice,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    })

    # Ensure claim exists in DB so it appears in agent queue
    if not state.get("claim_id"):
        order_rec = get_session_order(state)
        resolved_prod = state.get("product_name") or (order_rec.get("product_name") if order_rec else "Purchased Item")
        resolved_amt = float(state.get("order_amount") or (order_rec.get("amount") if order_rec else 0.0))
        claim_rec = db_manager.create_claim({
            "customer_id": state.get("customer_id") or "cust_101",
            "customer_email": state.get("customer_email") or "customer1@example.com",
            "product_name": resolved_prod,
            "order_id": state.get("order_id") or "ORD-2026-100002",
            "defect_description": state.get("defect_description", payload.reason or "Escalated to specialist"),
            "image_url": state.get("image_url"),
            "fraud_score": 15,
            "fraud_flags": [payload.reason or "Customer requested live specialist handover"],
            "status": "flagged",
            "resolution": "Transferred to live agent specialist.",
            "refund_amount": resolved_amt,
            "session_id": payload.session_id,
            "handover_brief": state.get("handover_brief"),
            "messages": state.get("messages", [])
        })
        state["claim_id"] = claim_rec["id"]
    else:
        db_manager.update_claim(state["claim_id"], {
            "status": "flagged",
            "resolution": "Transferred to live agent specialist.",
            "handover_brief": state.get("handover_brief"),
            "messages": state.get("messages", [])
        })

    session_store.set_session(payload.session_id, state)

    return {
        "session_id": payload.session_id,
        "mode": "human",
        "current_state": "ESCALATED",
        "claim_id": state.get("claim_id"),
        "handover_brief": state.get("handover_brief"),
        "message": handover_notice
    }

@router.post("/agent-message")
def send_agent_message(payload: AgentMessageRequest, user: Dict[str, Any] = Depends(require_role(["agent", "admin"]))):
    """
    Allows a support agent to post a reply into the customer session.
    """
    state = session_store.get_session(payload.session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
    _require_open_claim(payload.session_id, state)

    # If session is linked to a claim with an active lock held by someone else, reject
    claim_id = state.get("claim_id")
    if claim_id:
        from backend.routers.agent import CLAIM_LOCKS, is_lock_active
        lock_info = CLAIM_LOCKS.get(claim_id)
        if lock_info and is_lock_active(lock_info):
            if lock_info.get("agent_id") != user['id'] and user['role'] != 'admin':
                raise HTTPException(
                    status_code=409,
                    detail=f"This case is currently locked by {lock_info.get('agent_name', 'another specialist')}. Only the locking specialist can send messages."
                )

    msg_record = {
        "sender": "agent",
        "text": payload.message,
        "agent_id": user['id'],
        "agent_name": user.get('full_name') or 'Specialist',
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }
    state["messages"].append(msg_record)
    session_store.set_session(payload.session_id, state)

    # Sync to claim in db_manager
    if claim_id:
        db_manager.update_claim(claim_id, {"messages": state["messages"]})

    return {
        "status": "success",
        "session_id": payload.session_id,
        "message": msg_record
    }



# Agent Rating Endpoint

from pydantic import BaseModel as _RatingBase
from typing import Optional as _Opt


class AgentRatingRequest(_RatingBase):
    claim_id: str
    agent_id: str
    customer_id: _Opt[str] = "anonymous"
    rating: int
    comment: _Opt[str] = None


@router.post("/rate-agent")
def rate_agent(payload: AgentRatingRequest, user: Dict[str, Any] = Depends(get_current_user)):
    if not (1 <= payload.rating <= 5):
        raise HTTPException(status_code=400, detail="Rating must be between 1 and 5.")
    claim = db_manager.get_claim(payload.claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")
    if not user.get('id') or str(claim.get("customer_id")) != str(user['id']):
        raise HTTPException(status_code=403, detail="This claim belongs to another customer")
    record = db_manager.submit_agent_rating(
        claim_id=payload.claim_id,
        agent_id=payload.agent_id,
        customer_id=user["id"],
        rating=payload.rating,
        comment=payload.comment
    )
    return {"status": "success", "rating_id": record["id"], "message": "Thank you for your feedback!"}
