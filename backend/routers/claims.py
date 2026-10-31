from fastapi import APIRouter, HTTPException, Query, Depends
from typing import Optional, List, Dict, Any
from backend.auth.deps import get_current_user
from backend.models.claim import ClaimResponse
from backend.db.supabase_client import db_manager
from backend.services.video_metadata import enrich_existing_video_metadata

router = APIRouter(prefix="/api/claims", tags=["Claims"])


def can_view_claim(claim, user):
    if user.get('role') in {'agent', 'admin'}:
        return True
    return (bool(user.get('id')) and claim.get('customer_id') == user['id']) or (
        bool(user.get('email')) and str(claim.get('customer_email', '')).lower() == user['email'].lower())

@router.get("", response_model=List[ClaimResponse])
def get_claims(status: Optional[str] = Query(None, description="Filter by claim status"), current_user: Dict[str, Any] = Depends(get_current_user)):
    claims = db_manager.get_all_claims(status=status)
    return [c for c in claims if can_view_claim(c, current_user)]

@router.get("/{claim_id}", response_model=ClaimResponse)
def get_claim(claim_id: str, current_user: Dict[str, Any] = Depends(get_current_user)):
    claim = db_manager.get_claim(claim_id)
    if not claim or not can_view_claim(claim, current_user):
        raise HTTPException(status_code=404, detail="Claim not found")

    claim_videos = db_manager.get_claim_videos(claim_id)
    if claim_videos:
        claim["videos"] = claim_videos
        all_frames = []
        for cv in claim_videos:
            frms = db_manager.get_claim_video_frames(cv["id"])
            all_frames.extend(frms)
        claim["video_frames"] = all_frames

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
    return claim
