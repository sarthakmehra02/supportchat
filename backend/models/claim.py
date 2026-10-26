from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

class ClaimBase(BaseModel):
    customer_id: str
    customer_email: str
    product_name: str
    order_id: str
    defect_description: str
    refund_amount: Optional[float] = 0.0

class ClaimCreate(ClaimBase):
    image_url: Optional[str] = None

class ClaimLockRequest(BaseModel):
    agent_id: str
    agent_name: Optional[str] = "Support Specialist"

class ClaimResolveRequest(BaseModel):
    action: str = Field(..., description="approve, reject, partial_refund, or request_info")
    agent_id: str
    agent_notes: Optional[str] = ""
    refund_amount: Optional[float] = None

class ClaimResponse(ClaimBase):
    id: str
    image_url: Optional[str] = None
    exif_data: Optional[Dict[str, Any]] = None
    vision_analysis: Optional[Dict[str, Any]] = None
    fraud_score: int = 0
    fraud_flags: List[str] = []
    status: str = "pending"
    resolution: Optional[str] = None
    policy_check: Optional[Dict[str, Any]] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    transferred_at: Optional[str] = None
    agent_id: Optional[str] = None
    agent_notes: Optional[str] = None
    locked_by: Optional[str] = None
    locked_at: Optional[str] = None

    class Config:
        from_attributes = True
