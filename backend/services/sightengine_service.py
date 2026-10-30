"""
Sightengine AI-Generated Image Detection Service with Round-Robin Multi-Account Failover.
Supports pooling multiple free-tier user/secret pairs (SIGHTENGINE_API_USER_1..3).
Rotates requests across accounts and automatically fails over on rate limits or errors.
"""

import os
import threading
import httpx
from typing import Dict, Any, Optional, List, Tuple
from backend.config import settings

class SightengineService:
    API_URL = "https://api.sightengine.com/1.0/check.json"
    _lock = threading.Lock()
    _account_index = 0

    @classmethod
    def _get_account_pool(cls) -> List[Tuple[str, str]]:
        """Collects all configured user/secret account pairs."""
        return settings.sightengine_accounts

    @classmethod
    def detect_ai_generation(
        cls,
        image_bytes: Optional[bytes] = None,
        image_url: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes Sightengine detection with round-robin load distribution
        and automatic failover to alternative accounts if quota is exhausted.
        """
        pool = cls._get_account_pool()
        if not pool:
            return {
                "success": False,
                "status": "UNKNOWN",
                "error": "No Sightengine API accounts configured in environment",
                "aiGenerated": 0.0,
                "percentage": 0
            }

        with cls._lock:
            start_index = cls._account_index
            cls._account_index = (cls._account_index + 1) % len(pool)

        last_error = "Unknown error"

        # Try every account in the pool starting from the round-robin index
        for attempt in range(len(pool)):
            idx = (start_index + attempt) % len(pool)
            api_user, api_secret = pool[idx]

            params = {
                "models": "genai",
                "api_user": api_user,
                "api_secret": api_secret
            }

            try:
                print(f"[SightengineService] Calling Sightengine account #{idx + 1} ({api_user[:4]}***)...")
                with httpx.Client(timeout=8.0) as client:
                    if image_bytes and len(image_bytes) > 0:
                        files = {"media": ("uploaded_image.jpg", image_bytes, "image/jpeg")}
                        response = client.post(cls.API_URL, data=params, files=files)
                    elif image_url and image_url.startswith("http"):
                        params["url"] = image_url
                        response = client.get(cls.API_URL, params=params)
                    else:
                        return {
                            "success": False,
                            "status": "UNKNOWN",
                            "error": "No valid image bytes or URL provided for Sightengine analysis",
                            "aiGenerated": 0.0,
                            "percentage": 0
                        }

                    if response.status_code == 429 or response.status_code >= 500:
                        last_error = f"HTTP {response.status_code} on account #{idx + 1}"
                        print(f"[SightengineService] {last_error}, failing over to next account...")
                        continue

                    response.raise_for_status()
                    data = response.json()

                    if data.get("status") == "failure":
                        last_error = f"API error on account #{idx + 1}: {data.get('error', {}).get('message')}"
                        print(f"[SightengineService] {last_error}, failing over...")
                        continue

                    # Extract aiGenerated score
                    type_info = data.get("type", {})
                    ai_score = float(type_info.get("ai_generated", 0.0))
                    percentage = int(ai_score * 100)

                    return {
                        "success": True,
                        "status": "PASS" if ai_score < 0.40 else "FAIL",
                        "aiGenerated": ai_score,
                        "percentage": percentage,
                        "account_used": f"account_#{idx + 1}",
                        "raw_data": data
                    }

            except Exception as e:
                last_error = f"Exception on account #{idx + 1}: {e}"
                print(f"[SightengineService] {last_error}")
                if "getaddrinfo failed" in str(e).lower() or isinstance(e, (httpx.ConnectError, httpx.NetworkError)):
                    # Network unavailable or sandboxed: do not loop over remaining accounts
                    break

        # If all accounts failed, return fail-closed UNKNOWN
        return {
            "success": False,
            "status": "UNKNOWN",
            "error": f"All {len(pool)} Sightengine accounts failed or rate-limited: {last_error}",
            "aiGenerated": 0.0,
            "percentage": 0
        }

sightengine_service = SightengineService()
