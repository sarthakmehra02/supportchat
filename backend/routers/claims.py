from fastapi import APIRouter, HTTPException, Query
from typing import Optional, List
from backend.models.claim import ClaimResponse
from backend.db.supabase_client import db_manager

router = APIRouter(prefix="/api/claims", tags=["Claims"])

@router.get("", response_model=List[ClaimResponse])
def get_claims(status: Optional[str] = Query(None, description="Filter by claim status")):
    claims = db_manager.get_all_claims(status=status)
    return claims

@router.get("/{claim_id}", response_model=ClaimResponse)
def get_claim(claim_id: str):
    claim = db_manager.get_claim(claim_id)
    if not claim:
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

    return claim
