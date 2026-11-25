from ipaddress import ip_address
from secrets import compare_digest
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from backend.auth import development
from backend.config import settings

router = APIRouter(prefix="/api/auth", tags=["Auth"])


class AgentLoginRequest(BaseModel):
    email: str
    password: str


class AgentLoginResponse(BaseModel):
    token: str
    agent: Dict[str, Any]


@router.post("/login", response_model=AgentLoginResponse)
def agent_login(payload: AgentLoginRequest, request: Request):
    try:
        is_local = bool(request.client and ip_address(request.client.host).is_loopback)
    except ValueError:
        is_local = False
    if not is_local or not development.enabled():
        raise HTTPException(status_code=403, detail='Use Supabase sign-in; development login is disabled')
    email = payload.email.strip().lower()
    agent = development.profile(email)
    password_matches = compare_digest(payload.password.encode(), settings.DEV_AUTH_PASSWORD.encode())
    if not password_matches or not agent:
        raise HTTPException(status_code=401, detail='Invalid development login credentials')
    return AgentLoginResponse(token=development.issue(email), agent=agent)
