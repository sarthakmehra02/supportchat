from pydantic import BaseModel, StringConstraints
from typing import Annotated, Optional, List, Dict, Any

class ChatMessage(BaseModel):
    sender: str  # "bot", "customer", "agent", "system"
    text: str
    timestamp: str
    metadata: Optional[Dict[str, Any]] = None

class ChatSessionState(BaseModel):
    session_id: str
    customer_id: str
    current_state: str = "GREETING"  # GREETING | SELECT_ITEM | COLLECT_DEFECT | REQUEST_PHOTO | VERIFYING | RESOLUTION | ESCALATED
    mode: str = "bot"  # "bot" or "human"
    order_id: Optional[str] = None
    product_name: Optional[str] = None
    order_amount: Optional[float] = None
    defect_description: Optional[str] = None
    image_url: Optional[str] = None
    claim_id: Optional[str] = None
    handover_brief: Optional[str] = None
    messages: List[ChatMessage] = []

class StartSessionRequest(BaseModel):
    customer_id: Optional[str] = None
    customer_email: Optional[str] = None
    order_id: Optional[str] = None
    product_name: Optional[str] = None
    order_amount: Optional[float] = None
    reset: Optional[bool] = False

class SendMessageRequest(BaseModel):
    session_id: str
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]

class SendMessageResponse(BaseModel):
    session_id: str
    bot_message: str
    current_state: str
    mode: Optional[str] = "bot"
    claim_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    messages: Optional[List[Dict[str, Any]]] = None

class AgentMessageRequest(BaseModel):
    session_id: str
    agent_id: str
    agent_name: Optional[str] = "Support Agent"
    message: str

class HandoverRequest(BaseModel):
    session_id: str
    reason: Optional[str] = "Manual escalation requested"
