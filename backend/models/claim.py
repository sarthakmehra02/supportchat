from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, List, Dict, Any

class ClaimBase(BaseModel):
    customer_id: Optional[str] = "cust_101"
    customer_email: Optional[str] = "customer1@example.com"
    product_name: Optional[str] = "Purchased Item"
    order_id: Optional[str] = "ORD-2026-100002"
    defect_description: Optional[str] = "Defect reported"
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
    model_config = ConfigDict(from_attributes=True, extra='allow')
    id: str
    image_url: Optional[str] = None
    exif_data: Optional[Dict[str, Any]] = None
    vision_analysis: Optional[Dict[str, Any]] = None
    video_evidence: Optional[Dict[str, Any]] = None
    videos: Optional[List[Dict[str, Any]]] = None
    video_frames: Optional[List[Dict[str, Any]]] = None
    fraud_score: Optional[int] = 0
    fraud_flags: Optional[List[str]] = []
    status: str = "pending"
    resolution: Optional[str] = None
    policy_check: Optional[Dict[str, Any]] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    transferred_at: Optional[str] = None
    agent_id: Optional[str] = None
    agent_notes: Optional[str] = None
    locked_by: Optional[str] = None
    locked_agent_id: Optional[str] = None
    locked_at: Optional[str] = None
    messages: Optional[List[Dict[str, Any]]] = None
    handover_brief: Optional[str] = None
