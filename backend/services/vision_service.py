"""
NVIDIA NIM Anti-Hallucination VLM Service (Layer 2).
Uses meta/llama-3.2-11b-vision-instruct with structured closed-set classification
(Calls A/B/C), strict Pydantic parsing, fail-closed UNKNOWN behavior, and
comprehensive telemetry logging to `ai_call_logs`.
"""

import os
import time
import json
import base64
import httpx
from typing import Dict, Any, Optional, Literal
from pydantic import BaseModel, Field, ValidationError
from backend.config import settings
from backend.db.supabase_client import db_manager

class VLMVerificationOutput(BaseModel):
    product_match: Literal["YES", "NO", "UNKNOWN"] = Field(..., description="Does image depict the purchased product?")
    defect_verified: Literal["YES", "NO", "UNKNOWN"] = Field(..., description="Is the physical defect visible on the product?")
    manipulation_detected: Literal["YES", "NO", "UNKNOWN"] = Field(..., description="Are there signs of AI generation or Photoshop editing?")
    confidence: Literal["high", "medium", "low"] = Field("medium", description="Confidence level")
    reasoning: str = Field(..., description="Forensic observation summary")
    detected_product: Optional[str] = None

class VisionService:
    NIM_API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"

    SYSTEM_PROMPT = (
        "You are an expert forensic image verification specialist for insurance and e-commerce returns.\n"
        "Inspect evidence photos thoroughly for genuine physical defects, structural damage, broken components, or tampering.\n"
        "Examine critical structural details including hinges, bands, joints, buttons, ports, cables, seams, and surfaces.\n"
        "If a customer reports a product is 'broken' or 'damaged' and the image depicts any snapped plastic, detached hinge, fracture, crack, or physical separation, confirm defect_verified as YES.\n"
        "You must output ONLY valid JSON adhering strictly to the schema provided."
    )

    @staticmethod
    def _encode_image_bytes(image_bytes: bytes, content_type: str = "image/jpeg") -> str:
        """Resize and compress while preserving defect clarity."""
        try:
            from PIL import Image
            import io

            img = Image.open(io.BytesIO(image_bytes))
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")

            max_dim = 1280
            if img.width > max_dim or img.height > max_dim:
                img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=90)
            b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
            return f"data:image/jpeg;base64,{b64}"
        except Exception:
            b64 = base64.b64encode(image_bytes).decode("utf-8")
            return f"data:{content_type};base64,{b64}"

    @classmethod
    def analyze_image(
        cls,
        image_path_or_bytes: Any,
        expected_product: str = "Purchased Product",
        defect_description: str = "Broken or defective",
        claim_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes Layer 2 closed-set VLM verification with fail-closed UNKNOWN fallback
        and logs to `ai_call_logs`.
        """
        start_time = time.time()
        api_key = (settings.NVIDIA_NIM_API_KEY or os.getenv("NVIDIA_NIM_API_KEY", "")).strip()
        if api_key.lower().startswith("bearer "):
            api_key = api_key[7:].strip()
        api_key = api_key.strip("'\"")

        model = settings.VISION_MODEL or "meta/llama-3.2-11b-vision-instruct"
        prompt_version = "v3_structural_defect_audit"

        # Prepare image URL
        image_data_url = None
        try:
            if isinstance(image_path_or_bytes, (bytes, bytearray)) and len(image_path_or_bytes) > 0:
                image_data_url = cls._encode_image_bytes(image_path_or_bytes)
            elif isinstance(image_path_or_bytes, str):
                if image_path_or_bytes.startswith("data:"):
                    image_data_url = image_path_or_bytes
                elif image_path_or_bytes.startswith("http"):
                    image_data_url = image_path_or_bytes
                elif os.path.exists(image_path_or_bytes):
                    with open(image_path_or_bytes, "rb") as f:
                        image_data_url = cls._encode_image_bytes(f.read())
        except Exception as e:
            print(f"[VisionService] Error preparing image: {e}")

        if not image_data_url or not api_key:
            fallback = cls._fail_closed_result("Missing API credentials or invalid image input", claim_id, start_time)
            return fallback

        user_content = (
            f"AUDIT SPECIFICATION:\n"
            f"- Expected Product: '{expected_product}'\n"
            f"- Customer Claimed Defect: '{defect_description}'\n\n"
            "INSPECTION GUIDELINES:\n"
            "1. Call A (Product Identity): Does this photograph depict the expected product (or matching category)? If yes, set 'YES'.\n"
            "2. Call B (Defect Physicality): Thoroughly examine all structural points, hinge pivots, headband/arms, earcups, seams, screens, and joints. "
            "If any component is snapped, fractured, detached, disconnected, bent, broken off, cracked, torn, or shows clear mechanical failure matching the claim (such as 'broken', 'damaged', 'defective'), set 'YES'. "
            "Only set 'NO' if the item is pristine and demonstrably completely intact with zero damage.\n"
            "3. Call C (Digital Manipulation): Are there visual signs of AI synthetic generation, digital cloning, or Photoshop tampering?\n\n"
            "Respond ONLY with a single JSON object in this format:\n"
            "{\n"
            '  "product_match": "YES" | "NO" | "UNKNOWN",\n'
            '  "defect_verified": "YES" | "NO" | "UNKNOWN",\n'
            '  "manipulation_detected": "YES" | "NO" | "UNKNOWN",\n'
            '  "confidence": "high" | "medium" | "low",\n'
            '  "detected_product": "description of depicted item",\n'
            '  "reasoning": "concise factual explanation of observations"\n'
            "}"
        )

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": cls.SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": image_data_url}},
                        {"type": "text", "text": user_content}
                    ]
                }
            ],
            "max_tokens": 2048,
            "temperature": 0.05,
            "stream": False
        }

        # Nemotron Omni otherwise spends the response budget on reasoning and
        # can return content=null with finish_reason=length. Request the audit
        # JSON directly; this still makes one VLM call per sampled frame.
        if 'nemotron' in model.lower():
            payload['chat_template_kwargs'] = {'enable_thinking': False}

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        raw_output = ""
        parse_ok = False
        parsed_dict = None

        try:
            # Vision requests can legitimately take longer when the model is
            # reasoning over an image; short timeouts incorrectly fail closed.
            with httpx.Client(timeout=httpx.Timeout(settings.VISION_REQUEST_TIMEOUT_SECONDS, connect=15.0)) as client:
                res = client.post(cls.NIM_API_URL, json=payload, headers=headers)
                res.raise_for_status()
                data = res.json()
                message = data.get("choices", [{}])[0].get("message", {})
                content = message.get("content")
                if not isinstance(content, str) or not content.strip():
                    raise ValueError(
                        "VLM returned no textual content "
                        f"(finish_reason={data.get('choices', [{}])[0].get('finish_reason')})"
                    )
                raw_output = content.strip()

            # Parse with Pydantic
            clean_json = raw_output
            if "```" in clean_json:
                clean_json = clean_json.split("```")[1]
                if clean_json.startswith("json"):
                    clean_json = clean_json[4:]
            clean_json = clean_json.strip()

            loaded = json.loads(clean_json)
            validated = VLMVerificationOutput(**loaded)
            parse_ok = True
            parsed_dict = validated.model_dump()

        except (httpx.HTTPError, json.JSONDecodeError, ValidationError, Exception) as e:
            print(f"[VisionService] VLM execution or parsing anomaly ({e}). Failing closed to UNKNOWN.")
            parsed_dict = {
                "product_match": "UNKNOWN",
                "defect_verified": "UNKNOWN",
                "manipulation_detected": "UNKNOWN",
                "confidence": "low",
                "reasoning": f"Fail-closed audit: verification returned error ({str(e)[:120]})",
                "detected_product": None
            }

        latency_ms = int((time.time() - start_time) * 1000)

        # Log AI Call to DB
        db_manager.log_ai_call(
            claim_id=claim_id,
            layer="layer2_vlm_forensics",
            model=model,
            prompt_version=prompt_version,
            request_summary=f"Audit: {expected_product} | {defect_description}",
            raw_output=raw_output,
            parsed=parsed_dict,
            parse_ok=parse_ok,
            latency_ms=latency_ms
        )

        # Format into standard downstream pipeline payload
        is_manipulated = (parsed_dict["manipulation_detected"] == "YES")
        is_product_match = (parsed_dict["product_match"] == "YES")
        is_defect_ok = (parsed_dict["defect_verified"] == "YES")

        flags = []
        if parsed_dict["product_match"] == "NO":
            flags.append(f"Product Identity Mismatch: Uploaded photo does not depict {expected_product}")
        elif parsed_dict["product_match"] == "UNKNOWN":
            flags.append("Product Identity Indeterminate (UNKNOWN) -> Queued for specialist inspection")

        if parsed_dict["defect_verified"] == "NO":
            flags.append("Defect Unverified: Claimed defect not discernible in evidence photo")
        elif parsed_dict["defect_verified"] == "UNKNOWN":
            flags.append("Defect Severity Indeterminate (UNKNOWN) -> Specialist verification required")

        if parsed_dict["manipulation_detected"] == "YES":
            flags.append("Digital Manipulation / AI generation artifacts detected by VLM")

        return {
            "product_matches_image": is_product_match,
            "defect_verified": is_defect_ok,
            "is_likely_ai_generated": is_manipulated,
            "confidence": parsed_dict.get("confidence", "medium"),
            "reasoning": parsed_dict.get("reasoning", ""),
            "detected_product": parsed_dict.get("detected_product"),
            "raw_decision": parsed_dict,
            "flags": flags,
            "lighting_score": 75 if is_manipulated else 10,
            "texture_score": 80 if is_manipulated else 15,
            "edge_score": 70 if is_manipulated else 10,
            "background_score": 75 if is_manipulated else 10,
            "overall_suspicion_score": 85 if is_manipulated else (15 if (is_product_match and is_defect_ok) else 55)
        }

    @classmethod
    def _fail_closed_result(cls, reason: str, claim_id: Optional[str], start_time: float) -> Dict[str, Any]:
        """Strict fail-closed UNKNOWN fallback."""
        latency_ms = int((time.time() - start_time) * 1000)
        parsed = {
            "product_match": "UNKNOWN",
            "defect_verified": "UNKNOWN",
            "manipulation_detected": "UNKNOWN",
            "confidence": "low",
            "reasoning": f"Fail-closed safe state: {reason}"
        }

        db_manager.log_ai_call(
            claim_id=claim_id,
            layer="layer2_vlm_forensics",
            model="fail_closed_fallback",
            prompt_version="v2_fail_closed",
            request_summary="Fail-closed execution",
            raw_output="",
            parsed=parsed,
            parse_ok=False,
            latency_ms=latency_ms
        )

        return {
            "product_matches_image": False,
            "defect_verified": False,
            "is_likely_ai_generated": False,
            "confidence": "low",
            "reasoning": f"Fail-closed: {reason}",
            "raw_decision": parsed,
            "parse_ok": False,
            "flags": [f"Visual Inspection Fail-Closed: {reason}. Enqueued for human review."],
            "lighting_score": 20,
            "texture_score": 20,
            "edge_score": 20,
            "background_score": 20,
            "overall_suspicion_score": 50
        }

vision_service = VisionService()
