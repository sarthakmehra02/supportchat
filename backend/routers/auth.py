from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Dict, Any
from backend.db.supabase_client import db_manager
from backend.config import settings

router = APIRouter(prefix="/api/auth", tags=["Auth"])

class AgentLoginRequest(BaseModel):
    email: str
    password: str

class AgentLoginResponse(BaseModel):
    token: str
    agent: Dict[str, Any]

@router.post("/login", response_model=AgentLoginResponse)
def agent_login(payload: AgentLoginRequest):
    if not settings.ALLOW_DEV_AUTH:
        raise HTTPException(status_code=403, detail='Use Supabase sign-in; development login is disabled')
    email = payload.email.strip().lower()
    
    # Check agent in database
    agent = db_manager.get_agent_by_email(email)
    
    # Allow default test agent access or valid db agent
    if not agent and email in ["agent@support.com", "support.agent@company.com", "admin@company.com"]:
        agent = {
            "id": "ag_101_default",
            "email": email,
            "name": "Sarah Jenkins",
            "created_at": "2026-09-01T00:00:00Z"
        }

    if not agent:
        raise HTTPException(status_code=401, detail="Unauthorized: Email not registered in support agents database")

    return AgentLoginResponse(
        token=f"agent_token_{agent['id']}_mock_jwt",
        agent=agent
    )
