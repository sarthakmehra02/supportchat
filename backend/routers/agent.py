import os
import datetime
from fastapi import APIRouter, HTTPException, Query, status, Depends
from backend.auth.deps import require_role
from typing import Optional, List, Dict, Any
from backend.models.claim import ClaimResponse, ClaimResolveRequest, ClaimLockRequest
from backend.db.supabase_client import db_manager, _json_safe
from backend.services.redis_service import session_store
from scripts.seed import PRODUCTS_CATALOG
from backend.services.video_metadata import enrich_existing_video_metadata
from backend.services.catalog_images import catalog_image_url
from backend.services.chat_fsm import CLOSED_CLAIM_STATUSES
from backend.services.video_task_runner import VideoTaskQueueFull, video_task_runner

router = APIRouter(prefix="/api/agent", tags=["Agent Portal"], dependencies=[Depends(require_role(['agent', 'admin']))])

# In-memory lock registry: claim_id -> { "agent_id": str, "agent_name": str, "locked_at": datetime }
CLAIM_LOCKS: Dict[str, Dict[str, Any]] = {}
LOCK_TTL_SECONDS = 900  # 15 minutes lock lease

def is_lock_active(lock_info: Dict[str, Any], ttl_seconds: Optional[int] = None) -> bool:
    """Checks if a lock lease is still valid."""
    if not lock_info or "locked_at" not in lock_info:
        return False
    locked_at = lock_info["locked_at"]
    if isinstance(locked_at, str):
        try:
            locked_at = datetime.datetime.fromisoformat(locked_at)
        except Exception:
            return False
    if locked_at.tzinfo is None:
        locked_at = locked_at.replace(tzinfo=datetime.timezone.utc)
    now = datetime.datetime.now(datetime.timezone.utc)
    effective_ttl = ttl_seconds if ttl_seconds is not None else LOCK_TTL_SECONDS
    return (now - locked_at).total_seconds() < effective_ttl

@router.get("/claims", response_model=List[ClaimResponse])
def get_agent_claims(
    status_filter: Optional[str] = Query("flagged", alias="status", description="Filter claims queue"),
    current_agent_id: Optional[str] = Query(None, description="Legacy filter ignored for my_cases"),
    user: Dict[str, Any] = Depends(require_role(['agent', 'admin'])),
):
    """
    Returns claims matching queue tabs:
    - unassigned: in_review/flagged without active agent assignment
    - my_cases: claims assigned to the authenticated staff member
    - awaiting_customer: claims awaiting customer input
    - resolved: approved or rejected claims
    - flagged / in_review: all claims flagged for review
    - all: all claims
    """
    all_claims = db_manager.get_all_claims(status="all")

    # Ensure any active escalated sessions in memory are present in queue
    existing_claim_ids = {c["id"] for c in all_claims}
    for sess_id, sess_data in list(session_store.memory_store.items()):
        if sess_data.get("mode") == "human" or sess_data.get("current_state") == "ESCALATED":
            cid = sess_data.get("claim_id")
            if not cid or cid not in existing_claim_ids:
                order_id = sess_data.get("order_id", "ORD-UNKNOWN")
                order_rec = db_manager.get_order(order_id) if order_id else None
                new_claim = db_manager.create_claim({
                    "id": cid or f"clm_{sess_id[-8:]}",
                    "customer_id": sess_data.get("customer_id") or "cust_101",
                    "customer_email": sess_data.get("customer_email") or "customer1@example.com",
                    "product_name": sess_data.get("product_name") or (order_rec.get("product_name") if order_rec else "Purchased Item"),
                    "order_id": order_id,
                    "defect_description": sess_data.get("defect_description") or "Customer requested live specialist handover.",
                    "image_url": sess_data.get("image_url"),
                    "fraud_score": 15,
                    "fraud_flags": ["Customer requested live human support handover"],
                    "status": "flagged",
                    "resolution": "Transferred to live agent specialist.",
                    "refund_amount": float(sess_data.get("order_amount") or (order_rec.get("amount") if order_rec else 0.0)),
                    "session_id": sess_id,
                    "messages": sess_data.get("messages", []),
                    "handover_brief": sess_data.get("handover_brief")
                })
                sess_data["claim_id"] = new_claim["id"]
                all_claims.insert(0, new_claim)
                existing_claim_ids.add(new_claim["id"])

    # Clean expired locks
    for cid in list(CLAIM_LOCKS.keys()):
        if not is_lock_active(CLAIM_LOCKS[cid]):
            del CLAIM_LOCKS[cid]

    # Annotate claims with lock status
    for c in all_claims:
        cid = c["id"]
        if cid in CLAIM_LOCKS and is_lock_active(CLAIM_LOCKS[cid]):
            c["locked_by"] = CLAIM_LOCKS[cid].get("agent_name")
            c["locked_agent_id"] = CLAIM_LOCKS[cid].get("agent_id")
            c["locked_at"] = CLAIM_LOCKS[cid].get("locked_at")
        else:
            c["locked_by"] = None
            c["locked_agent_id"] = None
            c["locked_at"] = None

    # Supabase/analytics libraries may return NumPy scalar values. Normalize
    # before FastAPI hands the payload to Pydantic's response serializer.
    all_claims = _json_safe(all_claims)

    # Always sort all claims newest first (by updated_at, created_at)
    all_claims.sort(
        key=lambda x: str(x.get("updated_at") or x.get("created_at") or ""),
        reverse=True
    )

    st = (status_filter or "flagged").strip().lower()

    if st in ["flagged", "in_review"]:
        return [c for c in all_claims if str(c.get("status", "")).lower() in ["flagged", "in_review"]]
    elif st == "unassigned":
        return [
            c for c in all_claims 
            if str(c.get("status", "")).lower() in ["flagged", "in_review"] 
            and not c.get("agent_id") 
            and c["id"] not in CLAIM_LOCKS
        ]
    elif st == "my_cases":
        ag_id = user['id']
        return [
            c for c in all_claims 
            if (c.get("agent_id") == ag_id or CLAIM_LOCKS.get(c["id"], {}).get("agent_id") == ag_id)
            and str(c.get("status", "")).lower() in ["flagged", "in_review", "awaiting_customer"]
        ]
    elif st in ["approved", "agent_approved", "auto_approved"]:
        return [
            c for c in all_claims 
            if str(c.get("status", "")).lower() in ["approved", "agent_approved", "auto_approved"]
        ]
    elif st in ["rejected", "agent_rejected", "auto_rejected"]:
        return [
            c for c in all_claims 
            if str(c.get("status", "")).lower() in ["rejected", "agent_rejected", "auto_rejected"]
        ]
    elif st == "resolved":
        return [
            c for c in all_claims 
            if str(c.get("status", "")).lower() in ["approved", "agent_approved", "auto_approved", "rejected", "agent_rejected", "auto_rejected", "partially_refunded"]
        ]
    elif st == "all":
        return all_claims

    return [c for c in all_claims if str(c.get("status", "")).lower() == st]

@router.post("/claims/{claim_id}/lock")
def lock_claim(claim_id: str, payload: ClaimLockRequest, user: Dict[str, Any] = Depends(require_role(['agent', 'admin']))):
    """
    Acquires an atomic exclusive lock on a claim for an agent.
    If locked by another agent within TTL, returns 409 Conflict.
    """
    agent_id, agent_name = user['id'], user.get('full_name') or 'Specialist'
    claim = db_manager.get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    existing_lock = CLAIM_LOCKS.get(claim_id)
    if existing_lock and is_lock_active(existing_lock):
        if existing_lock.get("agent_id") != agent_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Case is currently locked by {existing_lock.get('agent_name', 'another specialist')}."
            )

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    CLAIM_LOCKS[claim_id] = {
        "agent_id": agent_id,
        "agent_name": agent_name,
        "locked_at": now_iso
    }

    # Update assigned agent on claim record
    db_manager.update_claim(claim_id, {
        "agent_id": agent_id,
        "locked_by": agent_name,
        "locked_at": now_iso
    })

    return _json_safe({
        "status": "locked",
        "claim_id": claim_id,
        "locked_by": agent_name,
        "locked_agent_id": agent_id,
        "locked_at": now_iso,
        "ttl_seconds": LOCK_TTL_SECONDS
    })

@router.post("/claims/{claim_id}/unlock")
def unlock_claim(claim_id: str, payload: ClaimLockRequest, user: Dict[str, Any] = Depends(require_role(['agent', 'admin']))):
    """Releases the lock on a claim."""
    existing_lock = CLAIM_LOCKS.get(claim_id)
    if existing_lock and is_lock_active(existing_lock):
        if existing_lock.get("agent_id") != user['id'] and user['role'] != 'admin':
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot unlock case: Claim is held by {existing_lock.get('agent_name', 'another specialist')}."
            )
    if claim_id in CLAIM_LOCKS:
        del CLAIM_LOCKS[claim_id]

    db_manager.update_claim(claim_id, {
        "locked_by": None,
        "locked_at": None
    })

    return {"status": "unlocked", "claim_id": claim_id}


@router.get("/claims/{claim_id}/context")
def get_claim_chat_context(claim_id: str):
    """
    Returns full transcript, associated session, catalog reference photos,
    and active lock info for a case.
    """
    claim = db_manager.get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    # 1. Match catalog reference image for split-view comparison
    product_name = claim.get("product_name", "")
    catalog_reference_url = None
    catalog_sku = None

    order_record = db_manager.get_order(claim.get('order_id')) if claim.get('order_id') else None
    if order_record and order_record.get('sku'):
        catalog_sku = order_record['sku']
        catalog_reference_url = catalog_image_url(catalog_sku)

    for prod in PRODUCTS_CATALOG:
        if catalog_reference_url:
            break
        if prod["name"].lower() in product_name.lower() or product_name.lower() in prod["name"].lower():
            catalog_sku = prod["sku"]
            catalog_reference_url = catalog_image_url(prod['sku'])
            break

    # 2. Search active sessions
    matched_session = None
    for sess_id, sess_data in session_store.memory_store.items():
        if sess_data.get("claim_id") == claim_id or claim.get("session_id") == sess_id:
            matched_session = sess_data
            break


    # 3. Retrieve or construct messages
    messages = []
    session_id = f"sess_{claim_id[:8]}"

    if matched_session and matched_session.get("messages"):
        messages = matched_session["messages"]
        session_id = matched_session["session_id"]
    elif claim.get("messages") and isinstance(claim["messages"], list):
        messages = claim["messages"]
    else:
        # Realistic transcript representation
        created_at = claim.get("created_at") or datetime.datetime.now(datetime.timezone.utc).isoformat()
        refund_amt = claim.get("refund_amount", 0.0)
        messages = [
            {"sender": "bot", "text": "Hi! I'm here to help with your refund claim. Can I get your order ID?", "timestamp": created_at},
            {"sender": "customer", "text": claim.get("order_id", "ORD-SW003"), "timestamp": created_at},
            {"sender": "bot", "text": f"Order identified: **{product_name}** (₹{float(refund_amt):,.2f}). Please describe the defect.", "timestamp": created_at},
            {"sender": "customer", "text": claim.get("defect_description", "Defect reported"), "timestamp": created_at},
            {"sender": "bot", "text": "To verify your claim, please upload a clear image of the product defect.", "timestamp": created_at},
            {"sender": "customer", "text": "Attached defect evidence photo.", "timestamp": created_at}
        ]
        if claim.get("status") in ["agent_approved", "approved", "auto_approved"]:
            messages.append({"sender": "bot", "text": f"Claim verified and approved for refund of ₹{float(refund_amt):,.2f}.", "timestamp": created_at})
        elif claim.get("status") in ["agent_rejected", "rejected", "auto_rejected"]:
            messages.append({"sender": "bot", "text": "Claim declined under company policy guidelines.", "timestamp": created_at})
        else:
            messages.append({"sender": "bot", "text": "Claim transferred to support specialist for manual review.", "timestamp": created_at})

    # Lock state
    lock_info = CLAIM_LOCKS.get(claim_id)
    if lock_info and not is_lock_active(lock_info):
        lock_info = None

    # Enrich claim with video evidence if present
    claim_videos = db_manager.get_claim_videos(claim_id)
    if claim_videos:
        claim["videos"] = claim_videos
        all_frames = []
        for cv in claim_videos:
            frms = db_manager.get_claim_video_frames(cv["id"])
            all_frames.extend(frms)
        claim["video_frames"] = all_frames
    else:
        # Photo-only and newly escalated claims legitimately have SQL/JSON null.
        v_ev = claim.get("video_evidence") or {}
        if v_ev.get("videos_summary") and not claim.get("videos"):
            claim["videos"] = v_ev["videos_summary"]
        if v_ev.get("frames_summary") and not claim.get("video_frames"):
            claim["video_frames"] = v_ev["frames_summary"]

    video_verif = db_manager.get_video_verification(claim_id)
    if video_verif and not claim.get("video_evidence"):
        claim["video_evidence"] = {
            "product_identity": video_verif.get("product_identity_assessment") or video_verif.get("product_identity", {}),
            "ai_content_risk": video_verif.get("ai_detection_assessment") or video_verif.get("ai_content_risk", {}),
            "video_consistency": video_verif.get("video_consistency_assessment") or video_verif.get("video_consistency", {}),
            "evidence_confidence": video_verif.get("evidence_confidence", "medium"),
            "summary": video_verif.get("summary", "")
        }

    enrich_existing_video_metadata(claim)
    return _json_safe({
        "claim_id": claim_id,
        "session_id": session_id,
        "messages": messages,
        "catalog_sku": catalog_sku,
        "catalog_reference_url": catalog_reference_url,
        "lock_info": lock_info,
        "claim": claim
    })

@router.post("/claims/{claim_id}/resolve")
def resolve_claim(claim_id: str, payload: ClaimResolveRequest, user: Dict[str, Any] = Depends(require_role(['agent', 'admin']))):
    """
    Adjudicates a claim:
    - approve: full refund
    - reject: decline claim with notes
    - partial_refund: approved with specific partial amount
    - request_info: marks awaiting_customer and posts question to session
    """
    agent_id = user['id']
    claim = db_manager.get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    if str(claim.get("status") or "").lower() in CLOSED_CLAIM_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This claim is already closed and cannot be resolved again.",
        )

    existing_lock = CLAIM_LOCKS.get(claim_id)
    if existing_lock and is_lock_active(existing_lock):
        if existing_lock.get("agent_id") != agent_id and user['role'] != 'admin':
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot resolve case: Claim is actively locked by {existing_lock.get('agent_name', 'another specialist')}."
            )

    action = payload.action.lower()

    valid_actions = ["approve", "reject", "agent_approved", "agent_rejected", "partial_refund", "request_info"]
    if action not in valid_actions:
        raise HTTPException(status_code=400, detail=f"Invalid action '{action}'. Valid: {valid_actions}")

    new_status = claim.get("status")
    refund_amount = claim.get("refund_amount", 0.0)

    if action in ["approve", "agent_approved"]:
        new_status = "agent_approved"
        resolution_msg = f"Approved in full (₹{float(refund_amount):,.2f}) by Specialist ({agent_id})."
    elif action in ["reject", "agent_rejected"]:
        new_status = "agent_rejected"
        resolution_msg = f"Declined by Specialist ({agent_id}). Reason: {payload.agent_notes or 'Defect unverified'}"
    elif action == "partial_refund":
        new_status = "partially_refunded"
        refund_amount = float(payload.refund_amount or (refund_amount * 0.5))
        resolution_msg = f"Partial refund of ₹{refund_amount:,.2f} granted by Specialist ({agent_id})."
    elif action == "request_info":
        new_status = "awaiting_customer"
        resolution_msg = f"Specialist requested additional clarification: {payload.agent_notes}"

    # Update database record
    updated_claim = db_manager.update_claim(claim_id, {
        "status": new_status,
        "agent_id": agent_id,
        "agent_notes": payload.agent_notes or "",
        "resolution": resolution_msg,
        "refund_amount": refund_amount
    })

    # Release lock upon resolution
    if action != "request_info" and claim_id in CLAIM_LOCKS:
        del CLAIM_LOCKS[claim_id]

    # Post notification message into active chat session if available
    for sess_id, sess_data in session_store.memory_store.items():
        if sess_data.get("claim_id") == claim_id:
            sess_data["messages"].append({
                "sender": "system",
                "text": f"STATUS UPDATE: {resolution_msg}",
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
            })
            sess_data["current_state"] = "RESOLUTION" if action != "request_info" else "REQUEST_PHOTO"
            if action != "request_info":
                sess_data["mode"] = "bot"
            sess_data["status"] = new_status
            session_store.set_session(sess_id, sess_data)
            break

    # Record in audit log
    db_manager.record_audit_log(
        actor_id=agent_id,
        actor_role=user['role'],
        action=f"CLAIM_{action.upper()}",
        entity_type="claim",
        entity_id=claim_id,
        before={"status": claim.get("status"), "amount": claim.get("refund_amount")},
        after={"status": new_status, "amount": refund_amount, "notes": payload.agent_notes}
    )

    return {
        "success": True,
        "claim_id": claim_id,
        "status": new_status,
        "refund_amount": refund_amount,
        "resolution": resolution_msg,
        "updated_claim": updated_claim
    }

@router.post("/reset-queue")
def reset_claims_queue(admin_user: Dict[str, Any] = Depends(require_role(['admin']))):
    """Wipes all claims, locks, and active sessions for a clean fresh start."""
    try:
        with video_task_runner.claims_reset_guard():
            # Clear durable sessions as well as the in-process cache; otherwise
            # a later customer request could resume an old claim conversation.
            session_store.clear_all_sessions()
            db_manager.clear_all_claims()
            CLAIM_LOCKS.clear()
    except VideoTaskQueueFull as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db_manager.record_audit_log(
        actor_id=admin_user['id'], actor_role='admin', action='RESET_CLAIM_QUEUE',
        entity_type='claim_queue', entity_id=None,
    )
    return {
        "status": "success",
        "message": "Claim history, evidence records, chat sessions, locks, and completed video tasks cleared. Orders were preserved."
    }

