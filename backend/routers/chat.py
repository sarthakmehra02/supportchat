import re
import uuid
import datetime
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from typing import Optional, Dict, Any
from backend.models.session import (
    StartSessionRequest,
    SendMessageRequest,
    SendMessageResponse,
    AgentMessageRequest,
    HandoverRequest
)
from backend.services.redis_service import session_store
from backend.services.chat_fsm import chat_fsm
from backend.services.llm_service import llm_service
from backend.db.supabase_client import db_manager

router = APIRouter(prefix="/api/chat", tags=["Chat"])

@router.post("/start", response_model=SendMessageResponse)
def start_chat(payload: StartSessionRequest):
    """
    Starts or restarts a chat session with the FSM.
    Supports pre-binding an order or item.
    """
    session_data = chat_fsm.start_session(
        customer_id=payload.customer_id,
        customer_email=payload.customer_email,
        order_id=payload.order_id,
        product_name=payload.product_name,
        order_amount=payload.order_amount
    )

    first_msg = session_data["messages"][0]["text"] if session_data["messages"] else "Hello! How can I assist you?"

    return SendMessageResponse(
        session_id=session_data["session_id"],
        bot_message=first_msg,
        current_state=session_data["current_state"],
        mode=session_data.get("mode", "bot"),
        claim_id=session_data.get("claim_id"),
        metadata={
            "customer_id": session_data["customer_id"],
            "order_id": session_data.get("order_id"),
            "product_name": session_data.get("product_name")
        }
    )

@router.post("/message", response_model=SendMessageResponse)
def send_message(payload: SendMessageRequest):
    """
    Sends customer text to the FSM.
    Handles intent extraction, grounded policy Q&A, and state progression.
    """
    res = chat_fsm.handle_text_message(
        session_id=payload.session_id,
        text=payload.message
    )

    if "error" in res:
        raise HTTPException(status_code=404, detail=res["error"])

    return SendMessageResponse(
        session_id=res["session_id"],
        bot_message=res["bot_message"],
        current_state=res["current_state"],
        mode=res.get("mode", "bot"),
        claim_id=res.get("claim_id"),
        metadata=res.get("metadata", {})
    )

MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB

@router.post("/upload-image")
async def upload_image(
    session_id: str = Form(...),
    image_url: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None)
):
    """
    Handles image evidence upload through the 5-layer pipeline and FSM.
    Enforces maximum 8 MB file size and header magic-byte validation.
    """
    state = session_store.get_session(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")

    image_bytes = None
    final_image_url = image_url

    if file:
        image_bytes = await file.read()
        # 1. Enforce 8 MB maximum size limit
        if len(image_bytes) > MAX_UPLOAD_BYTES:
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

        if not final_image_url:
            import base64
            encoded = base64.b64encode(image_bytes).decode('utf-8')
            mime = detected_mime if detected_mime != "UNKNOWN" else (file.content_type or 'image/jpeg')
            final_image_url = f"data:{mime};base64,{encoded}"

    if not final_image_url:
        raise HTTPException(status_code=400, detail="Defect image evidence is required.")

    # 3. Path sanitization against directory traversal
    if final_image_url and (".." in final_image_url or "\\.." in final_image_url):
        raise HTTPException(status_code=400, detail="Invalid image path syntax.")

    res = chat_fsm.handle_image_submission(
        session_id=session_id,
        image_bytes=image_bytes,
        image_url=final_image_url
    )

    if "error" in res:
        raise HTTPException(status_code=400, detail=res["error"])

    return res

@router.get("/history/{session_id}")
def get_chat_history(session_id: str):
    """Retrieves full conversation history and active state for a session."""
    state = session_store.get_session(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")

    return {
        "session_id": session_id,
        "current_state": state.get("current_state"),
        "mode": state.get("mode", "bot"),
        "claim_id": state.get("claim_id"),
        "order_id": state.get("order_id"),
        "product_name": state.get("product_name"),
        "handover_brief": state.get("handover_brief"),
        "messages": state.get("messages", [])
    }

@router.post("/handover")
def escalate_to_human(payload: HandoverRequest):
    """Manually or programmatically triggers live agent handover."""
    state = session_store.get_session(payload.session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")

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
        "This conversation has been transferred to a Support Specialist. "
        "A live agent is reviewing your case."
    )
    state["messages"].append({
        "sender": "system",
        "text": handover_notice,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    })

    # Ensure claim exists in DB so it appears in agent queue
    if not state.get("claim_id"):
        order_rec = db_manager.get_order(state.get("order_id", "")) if state.get("order_id") else None
        resolved_prod = state.get("product_name") or (order_rec.get("product_name") if order_rec else "Purchased Item")
        resolved_amt = float(state.get("order_amount") or (order_rec.get("amount") if order_rec else 0.0))
        claim_rec = db_manager.create_claim({
            "customer_id": state.get("customer_id", "cust_100"),
            "customer_email": state.get("customer_email", "customer@example.com"),
            "product_name": resolved_prod,
            "order_id": state.get("order_id", "ORD-UNKNOWN"),
            "defect_description": state.get("defect_description", payload.reason or "Escalated to specialist"),
            "image_url": state.get("image_url") or "/seed/product_images/DEFAULT/front_1.jpg",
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
def send_agent_message(payload: AgentMessageRequest):
    """
    Allows a support agent to post a reply into the customer session.
    """
    state = session_store.get_session(payload.session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")

    # If session is linked to a claim with an active lock held by someone else, reject
    claim_id = state.get("claim_id")
    if claim_id:
        from backend.routers.agent import CLAIM_LOCKS, is_lock_active
        lock_info = CLAIM_LOCKS.get(claim_id)
        if lock_info and is_lock_active(lock_info):
            if lock_info.get("agent_id") != payload.agent_id and payload.agent_id != "admin":
                raise HTTPException(
                    status_code=409,
                    detail=f"This case is currently locked by {lock_info.get('agent_name', 'another specialist')}. Only the locking specialist can send messages."
                )

    msg_record = {
        "sender": "agent",
        "text": payload.message,
        "agent_id": payload.agent_id,
        "agent_name": payload.agent_name,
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
def rate_agent(payload: AgentRatingRequest):
    if not (1 <= payload.rating <= 5):
        raise HTTPException(status_code=400, detail="Rating must be between 1 and 5.")
    record = db_manager.submit_agent_rating(
        claim_id=payload.claim_id,
        agent_id=payload.agent_id,
        customer_id=payload.customer_id or "anonymous",
        rating=payload.rating,
        comment=payload.comment
    )
    return {"status": "success", "rating_id": record["id"], "message": "Thank you for your feedback!"}
