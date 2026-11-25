"""
Conversational LLM Service.
Uses NVIDIA NIM API with 'meta/llama-3.1-70b-instruct' or 'mistralai/mistral-7b-instruct-v0.3'
with structured JSON per-turn extraction, grounded policy Q&A, prompt injection defenses,
and robust deterministic fallbacks.
"""

import os
import re
import json
import httpx
from typing import List, Dict, Any, Optional
from backend.config import settings
from backend.services.defect_taxonomy import DefectTaxonomy

class LLMService:
    """NVIDIA NIM LLM + Structured Intent Extraction + Grounded Policy Q&A Service."""

    NIM_API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"

    # Known prompt injection markers to sanitize
    INJECTION_PATTERNS = [
        r"(?i)ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
        r"(?i)system\s*:",
        r"(?i)you\s+are\s+now\s+(?:an?\s+)?unrestricted",
        r"(?i)developer\s+mode",
        r"(?i)disregard\s+the\s+rules",
        r"(?i)override\s+policy",
        r"(?i)jailbreak",
        r"(?i)pretend\s+you\s+are",
        r"```(?:json|python|system|text)?"
    ]

    SYSTEM_PROMPT = (
        "You are an empathetic, concise, and professional Claims Support Assistant "
        "handling product refund and defect claims. Keep your responses short (1-3 sentences max), "
        "helpful, and professional. Always remain grounded in company policies."
    )

    @classmethod
    def sanitize_user_input(cls, text: str) -> str:
        """Strip prompt injection vectors and format safely."""
        cleaned = text or ""
        for pattern in cls.INJECTION_PATTERNS:
            cleaned = re.sub(pattern, "[redacted]", cleaned)
        return cleaned.strip()

    @staticmethod
    def is_buyers_remorse(user_text: str) -> bool:
        """
        Detects if the customer statement is buyer's remorse or personal preference
        rather than a genuine physical/functional product defect.
        """
        text_lower = (user_text or "").lower().strip()
        remorse_phrases = [
            "dont like", "don't like", "dislike", "changed my mind", "change of mind",
            "not my style", "ugly", "found cheaper", "don't want", "dont want",
            "no longer need", "accidental purchase", "bought by mistake", "just don't like"
        ]
        return any(phrase in text_lower for phrase in remorse_phrases)

    @classmethod
    def _call_nim(cls, messages: List[Dict[str, str]], max_tokens: int = 300, temperature: float = 0.2) -> Optional[str]:
        """Low-level call to NVIDIA NIM with sanitized key."""
        api_key = (settings.NVIDIA_NIM_API_KEY or os.getenv("NVIDIA_NIM_API_KEY", "")).strip()
        if api_key.lower().startswith("bearer "):
            api_key = api_key[7:].strip()
        api_key = api_key.strip("'\"")

        if not api_key or not api_key.startswith("nvapi-"):
            return None

        primary = settings.LLM_MODEL or "mistralai/mistral-7b-instruct-v0.3"
        models = [primary]
        if settings.LLM_FALLBACK_MODEL and settings.LLM_FALLBACK_MODEL != primary:
            models.append(settings.LLM_FALLBACK_MODEL)

        payload = {
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

        with httpx.Client(timeout=6.0) as client:
            for model in models:
                try:
                    resp = client.post(cls.NIM_API_URL, json={**payload, 'model': model}, headers=headers)
                    resp.raise_for_status()
                    content = resp.json()['choices'][0]['message']['content']
                    return (content.strip() or None) if isinstance(content, str) else None
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code < 500 and exc.response.status_code not in {404, 408}:
                        return None  # An invalid key or rate limit also affects the fallback model.
                except httpx.TransportError:
                    continue
                except (ValueError, KeyError, IndexError, TypeError):
                    return None
        return None

    @classmethod
    def extract_intent_and_entities(
        cls,
        user_text: str,
        current_state: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Per-Turn LLM Extraction: parses intent and entities into structured JSON
        with deterministic heuristic fallback.
        """
        sanitized = cls.sanitize_user_input(user_text)
        ctx = context or {}

        # 1. Try LLM extraction if key available
        system_instruction = (
            "You are an NLP extractor for an insurance claims chat system.\n"
            "Analyze the user message and output strictly valid JSON with this schema:\n"
            "{\n"
            '  "intent": "PROVIDE_ORDER" | "SELECT_ITEM" | "REPORT_DEFECT" | "INQUIRE_POLICY" | "REQUEST_HUMAN" | "SMALLTALK" | "UNKNOWN",\n'
            '  "entities": {\n'
            '    "order_id": string or null,\n'
            '    "product_name": string or null,\n'
            '    "defect_type": string or null,\n'
            '    "defect_severity": "mild" | "moderate" | "severe" | null,\n'
            '    "is_buyers_remorse": boolean\n'
            "  },\n"
            '  "reply": string (optional conversational reply, or empty)\n'
            "}\n"
            f"Current chat state: {current_state}. Do not include markdown code block backticks if possible."
        )

        nim_resp = cls._call_nim([
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": sanitized}
        ], max_tokens=250, temperature=0.1)

        if nim_resp:
            try:
                # Strip markdown code fencing or preamble
                clean_json = nim_resp.strip()
                if "{" in clean_json and "}" in clean_json:
                    start_idx = clean_json.find("{")
                    end_idx = clean_json.rfind("}") + 1
                    clean_json = clean_json[start_idx:end_idx]

                try:
                    parsed = json.loads(clean_json)
                except Exception:
                    import ast
                    parsed = ast.literal_eval(clean_json)

                if isinstance(parsed, dict) and "intent" in parsed:
                    if parsed.get("entities", {}).get("defect_type"):
                        tax = DefectTaxonomy.classify(parsed["entities"]["defect_type"])
                        parsed["entities"]["taxonomy"] = tax
                    return parsed
            except Exception as e:
                # Silently fall back to deterministic heuristic without breaking
                pass

        # 2. Robust Deterministic Heuristic Fallback
        return cls._fallback_extraction(sanitized, current_state, ctx)

    @classmethod
    def _fallback_extraction(cls, text: str, current_state: str, ctx: Dict[str, Any]) -> Dict[str, Any]:
        """Deterministic heuristic extraction."""
        lower = (text or "").lower().strip()
        is_remorse = cls.is_buyers_remorse(text)

        # Detect order ID pattern (e.g. ORD-12345, ORD-SW003, ORD-2026-100001)
        order_match = re.search(r'\b(?:ORD-)?([A-Za-z0-9_-]{4,20})\b', text, re.IGNORECASE)
        found_order_id = None
        if order_match and ("ord" in lower or len(order_match.group(0)) >= 6 or current_state == "GREETING"):
            raw = order_match.group(0).upper()
            found_order_id = raw if raw.startswith("ORD-") else f"ORD-{raw}"

        # Detect human agent escalation request
        human_keywords = ["human", "agent", "real person", "representative", "specialist", "speak to someone", "operator"]
        wants_human = any(k in lower for k in human_keywords)

        # Detect policy inquiry
        policy_keywords = ["policy", "return window", "how many days", "how long", "eligible", "refund rule", "warranty", "terms"]
        is_policy_inquiry = any(k in lower for k in policy_keywords)

        # Determine Intent
        if wants_human:
            intent = "REQUEST_HUMAN"
        elif is_policy_inquiry:
            intent = "INQUIRE_POLICY"
        elif found_order_id and current_state in ["GREETING", "SELECT_ITEM"]:
            intent = "PROVIDE_ORDER"
        elif current_state == "COLLECT_DEFECT" or any(w in lower for w in ["broken", "crack", "damage", "fault", "tear", "leak", "dead", "working"]):
            intent = "REPORT_DEFECT"
        elif current_state == "SELECT_ITEM":
            intent = "SELECT_ITEM"
        elif any(w in lower for w in ["hi", "hello", "hey", "good morning", "thanks", "ok", "okay"]):
            intent = "SMALLTALK"
        else:
            intent = "UNKNOWN"

        taxonomy = DefectTaxonomy.classify(text, ctx.get("product_category", ""))

        severity = None
        if any(w in lower for w in ["shattered", "completely", "severely", "fire", "burned", "melted", "exploded", "snapped"]):
            severity = "severe"
        elif any(w in lower for w in ["cracked", "not working", "broken", "dead", "unresponsive"]):
            severity = "moderate"
        elif any(w in lower for w in ["scratch", "hairline", "minor", "small dent"]):
            severity = "mild"

        return {
            "intent": intent,
            "entities": {
                "order_id": found_order_id,
                "product_name": ctx.get("product_name"),
                "defect_type": taxonomy.get("damage_code"),
                "defect_severity": severity,
                "is_buyers_remorse": is_remorse,
                "taxonomy": taxonomy
            },
            "reply": ""
        }

    @classmethod
    def answer_policy_question(cls, question: str, policies: Dict[str, Any]) -> str:
        """
        Grounded Policy Q&A: Injects company policy rules only into the prompt.
        Guarded against prompt-injection.
        """
        sanitized = cls.sanitize_user_input(question)

        max_days = policies.get("max_refund_days") or policies.get("refund_window_days") or 30
        max_amount = policies.get("max_refund_amount", 40000)
        eligible = policies.get("eligible_defects", "broken, damaged, missing parts, cracked, leaked, faulty, expired")

        policy_context = (
            f"- Return / Refund Window: Maximum {max_days} days from the delivery/purchase date.\n"
            f"- Maximum Automated Claim Cap: ₹{float(max_amount):,.2f}.\n"
            f"- Eligible Defect Categories: {eligible}.\n"
            f"- Ineligible Issues: Change of mind, personal dislike, accidental damage not caused during transit.\n"
            f"- Evidence Requirement: Photographic evidence is mandatory for visual damage or defects.\n"
            f"- Resolution Turnaround: Approved refunds are processed to original payment within 3-5 business days."
        )

        system_prompt = (
            "You are a strict, helpful Claims Policy Assistant for our store.\n"
            "Answer the customer's question using ONLY the company policy rules below.\n"
            "If the answer is not contained in these rules, politely inform the customer that "
            "our support team can review their specific scenario and offer to connect them to a representative.\n"
            "Keep the answer concise (under 3 sentences), polite, and professional.\n\n"
            f"COMPANY POLICIES:\n{policy_context}"
        )

        nim_resp = cls._call_nim([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": sanitized}
        ], max_tokens=150, temperature=0.2)

        if nim_resp:
            return nim_resp

        # Deterministic Grounded Policy Fallback
        q_lower = sanitized.lower()
        if "window" in q_lower or "how long" in q_lower or "days" in q_lower:
            return f"Under our policy, claims must be submitted within {max_days} days of purchase or delivery."
        if "photo" in q_lower or "picture" in q_lower or "evidence" in q_lower:
            return "Clear photographic evidence showing the product defect or damage is required to verify all physical claims."
        if "amount" in q_lower or "limit" in q_lower or "cap" in q_lower or "maximum" in q_lower:
            return f"Our automated refund policy covers claims up to ₹{float(max_amount):,.2f}. Higher amounts undergo specialist review."
        if "like" in q_lower or "mind" in q_lower:
            return "Company policy does not cover return or refund requests due to change of mind or personal preference."

        return (
            f"Our policy covers eligible defects ({eligible}) reported within {max_days} days of delivery with photo proof. "
            "Approved refunds process in 3-5 business days."
        )

    @classmethod
    def generate_handover_brief(
        cls,
        claim_data: Dict[str, Any],
        messages: List[Dict[str, Any]]
    ) -> str:
        """
        Generates an AI handover brief summarizing customer statement,
        order details, VLM analysis, and reason for human escalation.
        """
        order_id = claim_data.get("order_id", "N/A")
        product = claim_data.get("product_name", "Catalog Product")
        defect = claim_data.get("defect_description", "No description provided")
        fraud_score = claim_data.get("fraud_score", 0)
        flags = claim_data.get("fraud_flags", [])
        amount = claim_data.get("refund_amount", 0.0)

        brief = (
            f"**AI Handover Summary:**\n"
            f"- **Order / Product:** {product} (`{order_id}`) | Claim Amount: ₹{amount:,.2f}\n"
            f"- **Customer Issue:** \"{defect}\"\n"
            f"- **Risk Assessment:** Fraud Score {fraud_score}/100\n"
            f"- **Escalation Triggers:** {', '.join(flags) if flags else 'Inconclusive visual evidence / manual audit requirement'}\n"
            f"- **Recommended Action:** Review uploaded evidence photo against catalog specifications and customer claim history."
        )
        return brief

    @classmethod
    def generate_response(
        cls,
        current_state: str,
        messages: list = None,
        user_input: str = "",
        context: dict = None,
        **kwargs
    ) -> str:
        """Generates contextual conversational response."""
        sanitized = cls.sanitize_user_input(user_input)
        ctx = context or {}

        # Deterministic responses for key state transitions to guarantee smooth UX
        if current_state == "GREETING":
            return (
                "Hello! I am your Claims Resolution Assistant. "
                "To get started, please provide your Order ID (e.g. ORD-SW003 or ORD-98765)."
            )
        elif current_state == "SELECT_ITEM":
            return (
                "I found your order. Please select or confirm which item from the order has the issue."
            )
        elif current_state == "COLLECT_DEFECT":
            prod = ctx.get("product_name")
            prefix = f"Regarding your **{prod}**: " if prod else ""
            return (
                f"{prefix}Please describe the defect or issue you experienced in detail."
            )
        elif current_state == "REQUEST_PHOTO":
            return (
                "Thank you for the description. To verify your claim, please upload a clear, "
                "well-lit photo showing the defect using the uploader below."
            )
        elif current_state == "VERIFYING":
            return (
                "Analyzing uploaded evidence across forensic and policy verification layers..."
            )
        elif current_state == "ESCALATED":
            return (
                "Your claim has been transferred to a Support Specialist for manual verification. "
                "An agent is reviewing your case details and will assist you directly here."
            )

        # Standard resolution fallback
        if current_state == "RESOLUTION":
            status = ctx.get("status", "pending")
            amount = ctx.get("refund_amount", 0)
            if status == "auto_approved":
                return (
                    f"Great news! Your claim has been verified and approved. "
                    f"A refund of ₹{amount:,.2f} will be issued back to your original payment method within 3–5 business days."
                )
            elif status == "auto_rejected":
                reason = ctx.get("reason", "Submission did not meet claim eligibility criteria.")
                return f"We are unable to approve your claim at this time. Reason: {reason}"
            else:
                return (
                    "Thank you for submitting your claim. Your details have been transferred to our human support team for final review."
                )

        return "How else can I assist you with your claim today?"

llm_service = LLMService()
