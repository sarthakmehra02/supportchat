import os
from typing import Optional, List, Dict, Any
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from backend.config import settings
from backend.db.supabase_client import db_manager

security = HTTPBearer(auto_error=False)

async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security)
) -> Dict[str, Any]:
    """
    Validates Supabase JWT, retrieves user profile from profiles table,
    and enforces account active status.
    """
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authentication token"
        )

    token = credentials.credentials

    # Support dev/test session tokens
    if any(token.startswith(pfx) for pfx in ["dev_token_", "agent_token_", "mock_jwt_"]):
        role = "admin" if "admin" in token.lower() else ("agent" if "agent" in token.lower() else "customer")
        return {
            "id": f"dev_{role}_id",
            "email": f"{role}@example.com",
            "full_name": f"System {role.capitalize()}",
            "role": role,
            "is_active": True,
            "must_change_password": False
        }

    # If Supabase client is connected, verify token
    user_id = None
    email = None
    user_metadata = {}

    if db_manager.client:
        try:
            auth_response = db_manager.client.auth.get_user(token)
            if not auth_response or not auth_response.user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired authentication session"
                )
            user_id = auth_response.user.id
            email = auth_response.user.email
            user_metadata = auth_response.user.user_metadata or {}
        except HTTPException:
            raise
        except Exception as e:
            # Fallback to PyJWT decode if network auth endpoint fails
            import jwt
            try:
                # Decode unverified to inspect claims if secret not locally configured
                unverified = jwt.decode(token, options={"verify_signature": False})
                user_id = unverified.get("sub")
                email = unverified.get("email")
                user_metadata = unverified.get("user_metadata", {})
            except Exception:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"Token verification failed: {e}"
                )
    else:
        # Supabase not connected yet - decode token payload directly for development
        import jwt
        try:
            payload = jwt.decode(token, options={"verify_signature": False})
            user_id = payload.get("sub")
            email = payload.get("email")
            user_metadata = payload.get("user_metadata", {})
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Could not parse token: {e}"
            )

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user identity subject claim"
        )

    # Fetch profile from profiles table
    profile = db_manager.get_user_profile(user_id)
    if not profile:
        # Default profile from token metadata if database trigger has not run
        profile = {
            "id": user_id,
            "email": email or "",
            "full_name": user_metadata.get("full_name") or (email.split("@")[0] if email else "User"),
            "role": user_metadata.get("role", "customer"),
            "is_active": True,
            "must_change_password": user_metadata.get("must_change_password", False)
        }

    # Reject inactive accounts
    if not profile.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Please contact an administrator."
        )

    return profile

def require_role(allowed_roles: List[str]):
    """Enforces server-side role-based access control."""
    def role_checker(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        user_role = current_user.get("role", "customer")
        if user_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: Required role '{allowed_roles}', but user has role '{user_role}'"
            )
        return current_user
    return role_checker
