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
import datetime
import httpx
from typing import Dict, Any, Optional, Literal
from pydantic import BaseModel, Field, ValidationError
from backend.config import settings
from backend.db.supabase_client import db_manager
from backend.services.defect_taxonomy import defect_taxonomy

class VLMVerificationOutput(BaseModel):
    product_match: Literal["YES", "NO", "UNKNOWN"] = Field(..., description="Does image depict the purchased product?")
    defect_verified: Literal["YES", "NO", "UNKNOWN"] = Field(..., description="Is the reported issue visually verified in the customer evidence?")
    manipulation_detected: Literal["YES", "NO", "UNKNOWN"] = Field(..., description="Are there signs of AI generation or Photoshop editing?")
    confidence: Literal["high", "medium", "low"] = Field("medium", description="Confidence level")
    reasoning: str = Field(..., description="Forensic observation summary")
    detected_product: Optional[str] = None

class VisionService:
    NIM_API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"

    SYSTEM_PROMPT = (
        "You are a cautious visual evidence analyst. Report only details directly visible in the images.\n"
        "A customer's description is a claim to assess, not evidence that the claim is true.\n"
        "Do not infer damage from an unusual angle, normal folding/swiveling joints, shadows, occlusion, or perspective.\n"
        "For a physical defect, answer YES only when clear visible damage (such as a crack, torn material, or a visibly severed connection) is directly supported by the evidence.\n"
        "If the relevant part is obscured or the angle does not establish whether it is damaged, answer UNKNOWN.\n"
        "Never describe a part as detached unless the visible images clearly show the connection is physically broken.\n"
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

            # Video frames are submitted one at a time, but paired evidence and
            # catalog images still create transient copies during JPEG/base64
            # encoding. Keep the request representation bounded for small RAM
            # instances while retaining enough detail for visible defect checks.
            max_dim = 768
            if img.width > max_dim or img.height > max_dim:
                img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=80)
            b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
            return f"data:image/jpeg;base64,{b64}"
        except Exception:
            b64 = base64.b64encode(image_bytes).decode("utf-8")
            return f"data:{content_type};base64,{b64}"

    @staticmethod
    def _issue_specific_guidance(defect_description: str) -> str:
        damage_code = defect_taxonomy.classify(defect_description).get("damage_code")
        if damage_code == "EXPIRED_FOOD":
            today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
            return (
                "For an expired-food report, inspect the packaging in the customer's evidence for a legible printed EXP, "
                "use-by, or best-before date. Compare that printed date with today's date " + today + ". "
                "Answer defect_verified YES only if the full date is readable and is earlier than today; "
                "answer NO only if a readable date is today or later; otherwise answer UNKNOWN. "
                "State the date actually read in reasoning. Do not infer expiry from appearance, age, or claim text.\n"
            )
        if damage_code == "STALE_RANCID":
            return (
                "For a stale or rancid food report, do not claim to verify smell or taste from a video. "
                "Use YES only for clear visible spoilage such as mold; otherwise use UNKNOWN.\n"
            )
        if damage_code == "FOOD_CONTAMINATION":
            return (
                "For a food-contamination report, inspect the customer's evidence for the specifically reported worms, larvae, insects, mold, "
                "or foreign material. Use YES only when the reported contaminant is clearly visible in or on the food; "
                "use NO only when the relevant area is clearly visible and the reported contaminant is absent; otherwise use UNKNOWN. "
                "Do not mistake package graphics, shadows, or crumbs for contamination.\n"
            )
        if damage_code == "WRONG_ITEM":
            return (
                "For a wrong-item report, assess item mismatch using product_match and the catalog reference. "
                "Do not treat an identity mismatch alone as physical damage; set defect_verified to UNKNOWN.\n"
            )
        return ""

    @classmethod
    def analyze_image(
        cls,
        image_path_or_bytes: Any,
        expected_product: str = "Purchased Product",
        defect_description: str = "Broken or defective",
        claim_id: Optional[str] = None,
        reference_image_bytes: Optional[bytes] = None,
        expected_sku: Optional[str] = None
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
        prompt_version = "v7_issue_specific_evidence_guidance"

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
            f"PURCHASE RECORD: Product '{expected_product}', SKU '{expected_sku or 'unknown'}'.\n"
            f"CUSTOMER'S UNVERIFIED DEFECT DESCRIPTION: '{defect_description}'.\n\n"
            "The first image is the customer's evidence. "
            + ("The second image is the catalog reference photo for the purchased SKU." if reference_image_bytes else "No catalog reference photo is available.")
            + "\nINSPECTION GUIDELINES:\n"
            "1. Product identity: first identify and describe the actual object visible in the customer's evidence in detected_product, even when exact identity is uncertain. "
            "Then compare it to the catalog reference photo and judge the specific product/model, not merely the category. "
            "If you cannot distinguish the exact model, product_match may be UNKNOWN, but detected_product must still name the visible object/category whenever recognizable. "
            "Do not set detected_product to null merely because product_match is UNKNOWN.\n"
            "2. Reported issue verification: inspect the customer's evidence only; the catalog photo is for identity and is not proof of a defect. "
            "Do not use the customer's words as evidence. For physical damage, a normal pivot, swivel, folded position, or partially hidden joint is not proof. "
            "Use YES only for clearly visible damage; use NO if the reported part is clearly visible and intact; otherwise use UNKNOWN.\n"
            + cls._issue_specific_guidance(defect_description)
            + "3. Evidence authenticity: inspect for visible signs of AI-generated/rendered imagery, compositing, or a camera filming a display that is showing other footage (for example visible screen borders, pixel grids, moire, glare, or screen reflections). A video recorded inside the website is not automatically authentic. Mark manipulation_detected YES only when clear visual evidence is present; ordinary blur, lighting, compression, or an unusual camera angle alone is not enough. If unclear, return UNKNOWN.\n\n"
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
                        *([{"type": "image_url", "image_url": {"url": cls._encode_image_bytes(reference_image_bytes)}}]
                          if reference_image_bytes else []),
                        {"type": "text", "text": user_content}
                    ]
                }
            ],
            "max_tokens": 768,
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

        if not reference_image_bytes:
            parsed_dict["product_match"] = "UNKNOWN"
            parsed_dict["reasoning"] = (
                "No catalog reference image was available for exact product comparison. "
                + str(parsed_dict.get("reasoning") or "")
            ).strip()

        latency_ms = int((time.time() - start_time) * 1000)

        # Log AI Call to DB
        db_manager.log_ai_call(
            claim_id=claim_id,
            layer="layer2_vlm_forensics",
            model=model,
            prompt_version=prompt_version,
            request_summary=f"Paired catalog audit: {expected_product} ({expected_sku or 'SKU unavailable'}) | {defect_description}",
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
            flags.append(f"Model assessment: customer evidence does not appear to match catalog SKU {expected_sku or expected_product}")
        elif parsed_dict["product_match"] == "UNKNOWN":
            flags.append("Catalog product comparison is inconclusive; specialist review required")

        if parsed_dict["defect_verified"] == "NO":
            flags.append("Defect Unverified: Claimed defect not discernible in evidence photo")
        elif parsed_dict["defect_verified"] == "UNKNOWN":
            flags.append("AI could not determine whether the reported defect is visible; specialist review required")

        if parsed_dict["manipulation_detected"] == "YES":
            flags.append("Digital Manipulation / AI generation artifacts detected by VLM")

        return {
            "product_matches_image": is_product_match,
            "defect_verified": is_defect_ok,
            "is_likely_ai_generated": is_manipulated,
            "confidence": parsed_dict.get("confidence", "medium"),
            "reasoning": parsed_dict.get("reasoning", ""),
            "detected_product": parsed_dict.get("detected_product"),
            "reference_image_provided": reference_image_bytes is not None,
            "reference_sku": expected_sku,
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
