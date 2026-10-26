#!/usr/bin/env python3
"""
NVIDIA NIM Model Availability Checker.
Queries GET https://integrate.api.nvidia.com/v1/models with NVIDIA_NIM_API_KEY
and reports whether configured models exist and are accessible.
"""

import os
import sys
import httpx

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.config import settings

def check_models():
    api_key = settings.NVIDIA_NIM_API_KEY
    if not api_key:
        print("[ERROR] NVIDIA_NIM_API_KEY is not set in environment or .env file.")
        sys.exit(1)

    # Normalize Bearer token prefix if present
    auth_header = api_key if api_key.startswith("Bearer ") else f"Bearer {api_key}"
    headers = {
        "Authorization": auth_header,
        "Accept": "application/json"
    }

    url = "https://integrate.api.nvidia.com/v1/models"
    print(f"Connecting to {url}...")

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code != 200:
                print(f"[FAIL] NVIDIA API returned status {resp.status_code}: {resp.text}")
                sys.exit(1)

            data = resp.json()
            models_data = data.get("data", [])
            available_ids = {m.get("id") for m in models_data if "id" in m}

            print(f"\nDiscovered {len(available_ids)} models available to your NVIDIA API Key.\n")

            models_to_check = [
                ("Chat LLM (Configured)", settings.LLM_MODEL),
                ("Chat LLM Fallback", settings.LLM_FALLBACK_MODEL),
                ("Vision VLM (Configured)", settings.VISION_MODEL),
                ("Alternative Vision 90B", "meta/llama-3.2-90b-vision-instruct"),
                ("NIM Embedding Model", "nvidia/nv-embedqa-e5-v5"),
            ]

            print(f"{'Role':<26} | {'Model ID':<36} | {'Status'}")
            print("-" * 75)

            for role, model_id in models_to_check:
                status = "AVAILABLE [OK]" if model_id in available_ids else "NOT FOUND / UNAUTHORIZED"
                print(f"{role:<26} | {model_id:<36} | {status}")

            print("\nModel verification check complete.")

    except Exception as e:
        print(f"[ERROR] Failed to query NVIDIA NIM API: {e}")
        sys.exit(1)

if __name__ == "__main__":
    check_models()
