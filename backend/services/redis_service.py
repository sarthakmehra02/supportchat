import json
import urllib.request
from typing import Dict, Any, Optional
from backend.config import settings
from backend.serialization import json_safe

class SessionStateStore:
    """
    Session State Store using Upstash Redis HTTP API with in-memory fallback.
    Keyed by session_id.
    """
    def __init__(self):
        upstash_url = getattr(settings, "UPSTASH_REDIS_URL", "")
        upstash_token = getattr(settings, "UPSTASH_REDIS_TOKEN", "")
        self.use_upstash = bool(upstash_url and upstash_token)
        self.memory_store: Dict[str, Dict[str, Any]] = {}
        if self.use_upstash:
            print("[RedisService] Connected to Upstash Redis.")
        else:
            print("[RedisService] Operating in local memory fallback mode for session state.")

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        if self.use_upstash:
            try:
                url = f"{settings.UPSTASH_REDIS_URL.rstrip('/')}/get/session:{session_id}"
                headers = {"Authorization": f"Bearer {settings.UPSTASH_REDIS_TOKEN}"}
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    result = data.get("result")
                    if result:
                        return json.loads(result) if isinstance(result, str) else result
            except Exception as e:
                print(f"[RedisService] Upstash Redis GET error ({e}). Falling back to memory store.")

        return self.memory_store.get(session_id)

    def set_session(self, session_id: str, state_dict: Dict[str, Any], ttl_seconds: int = 86400):
        state_dict = json_safe(state_dict)
        self.memory_store[session_id] = state_dict

        if self.use_upstash:
            try:
                serialized = json.dumps(state_dict)
                url = f"{settings.UPSTASH_REDIS_URL.rstrip('/')}/set/session:{session_id}"
                headers = {
                    "Authorization": f"Bearer {settings.UPSTASH_REDIS_TOKEN}",
                    "Content-Type": "application/json"
                }
                req = urllib.request.Request(url, data=serialized.encode('utf-8'), headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=5) as resp:
                    pass
            except Exception as e:
                print(f"[RedisService] Upstash Redis SET error ({e}).")

    def delete_session(self, session_id: str):
        if session_id in self.memory_store:
            del self.memory_store[session_id]
        
        if self.use_upstash:
            try:
                url = f"{settings.UPSTASH_REDIS_URL.rstrip('/')}/del/session:{session_id}"
                headers = {"Authorization": f"Bearer {settings.UPSTASH_REDIS_TOKEN}"}
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=5) as resp:
                    pass
            except Exception as e:
                print(f"[RedisService] Upstash Redis DEL error ({e}).")

    def clear_all_sessions(self):
        self.memory_store.clear()

session_store = SessionStateStore()
