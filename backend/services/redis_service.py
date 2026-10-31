import json
import urllib.request
import uuid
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
            print("[RedisService] Using Supabase-backed session state when available; local memory is the fallback.")

    @staticmethod
    def _conversation_id(session_id: str) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"claimspro:session:{session_id}"))

    @staticmethod
    def _database_client():
        from backend.db.supabase_client import db_manager
        return db_manager.client

    def _get_from_database(self, session_id: str) -> Optional[Dict[str, Any]]:
        client = self._database_client()
        if not client:
            return None
        try:
            rows = client.table("conversations").select("context").eq(
                "id", self._conversation_id(session_id)
            ).limit(1).execute().data or []
            context = (rows[0].get("context") or {}) if rows else {}
            if context.get("store") == "claimspro_session":
                return context.get("state")
        except Exception as exc:
            print(f"[RedisService] Supabase session GET error ({exc}).")
        return None

    def _save_to_database(self, session_id: str, state_dict: Dict[str, Any]):
        client = self._database_client()
        if not client:
            return
        try:
            customer_id = str(uuid.UUID(str(state_dict.get("customer_id"))))
        except (ValueError, TypeError, AttributeError):
            return
        try:
            client.table("conversations").upsert({
                "id": self._conversation_id(session_id),
                "customer_id": customer_id,
                "mode": "human" if state_dict.get("mode") in {"agent", "human"} else "bot",
                "state": str(state_dict.get("current_state") or "GREETING"),
                "context": {"store": "claimspro_session", "state": state_dict},
            }).execute()
        except Exception as exc:
            print(f"[RedisService] Supabase session SET error ({exc}).")

    def _delete_from_database(self, session_id: str):
        client = self._database_client()
        if not client:
            return
        try:
            client.table("conversations").delete().eq(
                "id", self._conversation_id(session_id)
            ).execute()
        except Exception as exc:
            print(f"[RedisService] Supabase session DEL error ({exc}).")

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        cached = self.memory_store.get(session_id)
        if cached is not None:
            return cached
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

        stored = self._get_from_database(session_id)
        if stored is not None:
            self.memory_store[session_id] = stored
            return stored
        return self.memory_store.get(session_id)

    def set_session(self, session_id: str, state_dict: Dict[str, Any], ttl_seconds: int = 86400):
        state_dict = json_safe(state_dict)
        self.memory_store[session_id] = state_dict

        if not self.use_upstash:
            self._save_to_database(session_id, state_dict)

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

        if not self.use_upstash:
            self._delete_from_database(session_id)
        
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
        client = self._database_client()
        if client and not self.use_upstash:
            try:
                client.table("conversations").delete().contains(
                    "context", {"store": "claimspro_session"}
                ).execute()
            except Exception as exc:
                print(f"[RedisService] Supabase session CLEAR error ({exc}).")

session_store = SessionStateStore()
