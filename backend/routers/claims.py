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
    return claim
