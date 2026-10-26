"""
Chat Finite State Machine (FSM) Service.
Manages deterministic state progression:
GREETING -> SELECT_ITEM -> COLLECT_DEFECT -> REQUEST_PHOTO -> VERIFYING -> RESOLUTION / ESCALATED
Supports Grounded Policy Q&A without state reset, item pre-binding,
and seamless handover to human agents.
"""

import uuid
import datetime
from typing import Dict, Any, Optional, Tuple, List
from backend.services.redis_service import session_store
from backend.services.llm_service import llm_service
from backend.services.defect_taxonomy import DefectTaxonomy, ClaimType
from backend.services.policy_service import policy_engine
from backend.services.fraud_detection import fraud_pipeline
from backend.db.supabase_client import db_manager

class ChatFSM:
    """Finite State Machine orchestrating customer claim chat sessions."""

    VALID_STATES = [
        "GREETING",
        "SELECT_ITEM",
        "COLLECT_DEFECT",
        "REQUEST_PHOTO",
        "VERIFYING",
        "RESOLUTION",
        "ESCALATED"
    ]

    @classmethod
    def start_session(
        cls,
        customer_id: Optional[str] = None,
        customer_email: Optional[str] = None,
        order_id: Optional[str] = None,
        product_name: Optional[str] = None,
        order_amount: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Initializes a chat session. If order_id / item is provided upfront (e.g. from
        an order card 'Report a Problem' button), pre-binds and fast-tracks to COLLECT_DEFECT.
        """
        session_id = f"sess_{uuid.uuid4().hex[:12]}"
        cid = customer_id or f"cust_{uuid.uuid4().hex[:8]}"
        email = customer_email or f"{cid}@example.com"
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()

        initial_state = "GREETING"
        initial_order = None
        bound_product = product_name
        bound_amount = order_amount or 0.0

        if order_id:
            order_info = db_manager.get_order(order_id)
            if order_info:
                initial_order = order_info["order_id"]
                bound_product = order_info["product_name"]
                bound_amount = order_info.get("amount", bound_amount)
                initial_state = "COLLECT_DEFECT"

        greeting = (
            f"Hello! I am your Claims Assistant. I see you'd like to report an issue with **{bound_product}** (`{initial_order}`).\n\n"
            f"Please describe the defect or issue you experienced in detail."
            if initial_state == "COLLECT_DEFECT"
            else "Hello! I am your Claims Resolution Assistant. To get started, please provide your Order ID (e.g. ORD-SW003 or ORD-98765)."
        )

        state_dict = {
            "session_id": session_id,
            "customer_id": cid,
            "customer_email": email,
            "current_state": initial_state,
            "mode": "bot",  # "bot" or "human"
            "order_id": initial_order,
            "product_name": bound_product,
            "order_amount": bound_amount,
            "defect_description": None,
            "taxonomy": None,
            "image_url": None,
            "claim_id": None,
            "handover_brief": None,
            "messages": [
                {
                    "sender": "bot",
                    "text": greeting,
                    "timestamp": now
                }
            ]
        }

        session_store.set_session(session_id, state_dict)
        return state_dict

    @classmethod
    def handle_text_message(cls, session_id: str, text: str) -> Dict[str, Any]:
        """
        Processes incoming customer text messages through FSM logic,
        extracting intent, handling policy inquiries, and advancing states.
        """
        state = session_store.get_session(session_id)
        if not state:
            return {
                "error": "Session not found",
                "session_id": session_id,
                "current_state": "GREETING",
                "bot_message": "Session expired or not found. Please start a new session."
            }

        user_text = text.strip()
        current_state = state.get("current_state", "GREETING")
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()

        # Record user message
        state["messages"].append({
            "sender": "customer",
            "text": user_text,
            "timestamp": now
        })

        # Check if conversation is in live HUMAN mode
        if state.get("mode") == "human":
            # In human mode, sync live message to claim in db_manager so agent sees it instantly
            if state.get("claim_id"):
                db_manager.update_claim(state["claim_id"], {"messages": state["messages"]})
            session_store.set_session(session_id, state)
            return {
                "session_id": session_id,
                "bot_message": "Your message has been sent to the Support Specialist handling your case.",
                "current_state": current_state,
                "mode": "human",
                "claim_id": state.get("claim_id")
            }

        # 1. Per-Turn LLM Extraction
        extraction = llm_service.extract_intent_and_entities(
            user_text=user_text,
            current_state=current_state,
            context={"product_name": state.get("product_name")}
        )
        intent = extraction.get("intent", "UNKNOWN")
        entities = extraction.get("entities", {})

        bot_reply = ""
        next_state = current_state

        # 2. Handle Grounded Policy Inquiry without breaking current FSM state
        if intent == "INQUIRE_POLICY":
            policies = db_manager.get_policies()
            policy_answer = llm_service.answer_policy_question(user_text, policies)
            bot_reply = policy_answer + "\n\n" + cls._prompt_for_state(current_state, state)
            next_state = current_state

        # 3. Handle Explicit Request for Human Support
        elif intent == "REQUEST_HUMAN":
            next_state = "ESCALATED"
            state["mode"] = "human"
            state["current_state"] = next_state
            
            # Generate Handover Brief
            claim_info = {
                "order_id": state.get("order_id", "Unspecified"),
                "product_name": state.get("product_name", "Catalog Product"),
                "defect_description": state.get("defect_description", user_text),
                "fraud_score": 15,
                "fraud_flags": ["Customer requested live human support handover"],
                "refund_amount": float(state.get("order_amount", 0.0))
            }
            brief = llm_service.generate_handover_brief(claim_info, state["messages"])
            state["handover_brief"] = brief

            # Immediately create or link Claim in DB so it appears in the Agent queue
            if not state.get("claim_id"):
                order_rec = db_manager.get_order(state.get("order_id", "")) if state.get("order_id") else None
                resolved_product = state.get("product_name") or (order_rec.get("product_name") if order_rec else "Purchased Item")
                resolved_amount = float(state.get("order_amount") or (order_rec.get("amount") if order_rec else 0.0))
                claim_rec = db_manager.create_claim({
                    "customer_id": state.get("customer_id", "cust_100"),
                    "customer_email": state.get("customer_email", "customer@example.com"),
                    "product_name": resolved_product,
                    "order_id": state.get("order_id", "ORD-UNKNOWN"),
                    "defect_description": state.get("defect_description") or user_text or "Customer requested live specialist handover.",
                    "image_url": state.get("image_url") or "/seed/product_images/DEFAULT/front_1.jpg",
                    "fraud_score": 15,
                    "fraud_flags": ["Customer requested live human support handover"],
                    "status": "flagged",
                    "resolution": "Transferred to live agent specialist.",
                    "refund_amount": resolved_amount,
                    "session_id": session_id,
                    "handover_brief": brief,
                    "messages": state.get("messages", [])
                })
                state["claim_id"] = claim_rec["id"]
            else:
                db_manager.update_claim(state["claim_id"], {
                    "status": "flagged",
                    "resolution": "Transferred to live agent specialist.",
                    "handover_brief": brief,
                    "messages": state.get("messages", [])
                })

            bot_reply = (
                "I am transferring you to a live Support Specialist. "
                "An agent has been notified and will assist you in this thread shortly."
            )

        # 4. State-Specific Progression
        elif current_state == "GREETING":
            order_id = entities.get("order_id")
            if not order_id:
                # Check plain uppercase or numbers
                import re
                m = re.search(r'\b(ORD-[A-Za-z0-9_-]+|\b[A-Za-z0-9_-]{5,20}\b)', user_text)
                if m:
                    clean = m.group(1).upper()
                    order_id = clean if clean.startswith("ORD-") else f"ORD-{clean}"

            if order_id:
                order = db_manager.get_order(order_id)
                if order:
                    state["order_id"] = order["order_id"]
                    state["product_name"] = order["product_name"]
                    state["order_amount"] = order.get("amount", 0.0)
                    next_state = "COLLECT_DEFECT"
                    state["current_state"] = next_state
                    bot_reply = (
                        f"Order identified: **{order['product_name']}** (₹{order.get('amount', 0.0):,.2f}), "
                        f"purchased on {order.get('purchase_date', 'N/A')}.\n\n"
                        f"Please describe the defect or issue experienced with this product."
                    )
                else:
                    bot_reply = (
                        f"Order ID **{order_id}** was not found in our records. "
                        f"Please check your order confirmation email and try again (e.g. ORD-SW003 or ORD-98765)."
                    )
            else:
                bot_reply = "Please provide your Order ID to proceed with your claim (e.g. ORD-SW003 or ORD-98765)."

        elif current_state == "SELECT_ITEM":
            # If multiple items were present, user selects one
            state["product_name"] = user_text
            next_state = "COLLECT_DEFECT"
            state["current_state"] = next_state
            bot_reply = f"Selected **{user_text}**. Please describe the issue or damage in detail."

        elif current_state == "COLLECT_DEFECT":
            state["defect_description"] = user_text
            
            # Check for buyer's remorse
            if entities.get("is_buyers_remorse"):
                next_state = "RESOLUTION"
                state["current_state"] = next_state
                bot_reply = (
                    "Under our return and refund policy, claims for change of mind or personal preference "
                    "are not eligible for product defect reimbursement. Your claim has been declined."
                )
                # Create rejected claim record
                claim = db_manager.create_claim({
                    "id": f"clm_{uuid.uuid4().hex[:8]}",
                    "customer_id": state.get("customer_id", "cust_100"),
                    "customer_email": state.get("customer_email", "user@example.com"),
                    "product_name": state.get("product_name", "Purchased Item"),
                    "order_id": state.get("order_id", "ORD-UNKNOWN"),
                    "defect_description": user_text,
                    "image_url": "N/A - Ineligible",
                    "fraud_score": 100,
                    "fraud_flags": ["Buyer's remorse / change of mind ineligible"],
                    "status": "auto_rejected",
                    "resolution": "Auto-declined: Ineligible defect reason (change of mind).",
                    "refund_amount": 0.0
                })
                state["claim_id"] = claim["id"]
            else:
                tax = DefectTaxonomy.classify(user_text)
                state["taxonomy"] = tax
                next_state = "REQUEST_PHOTO"
                state["current_state"] = next_state
                bot_reply = (
                    f"Thank you for reporting this issue ({tax.get('description', 'Defect identified')}). "
                    f"To verify your claim, please upload a clear photo of the product defect using the uploader below."
                )

        elif current_state == "REQUEST_PHOTO":
            bot_reply = (
                "We still need photographic evidence to verify the damage on your item. "
                "Please upload a photo using the file uploader below to proceed."
            )

        elif current_state in ["RESOLUTION", "ESCALATED"]:
            bot_reply = "Your case has been recorded. If you have further questions, our support agents are here to assist."

        # Record bot reply
        state["messages"].append({
            "sender": "bot",
            "text": bot_reply,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        session_store.set_session(session_id, state)

        return {
            "session_id": session_id,
            "bot_message": bot_reply,
            "current_state": state["current_state"],
            "claim_id": state.get("claim_id"),
            "mode": state.get("mode", "bot"),
            "metadata": {
                "intent": intent,
                "order_id": state.get("order_id"),
                "product_name": state.get("product_name"),
                "handover_brief": state.get("handover_brief")
            }
        }

    @classmethod
    def handle_image_submission(
        cls,
        session_id: str,
        image_bytes: Optional[bytes],
        image_url: Optional[str]
    ) -> Dict[str, Any]:
        """
        Executes the 5-layer verification pipeline on uploaded evidence photo,
        applies Decision Matrix, transitions FSM to RESOLUTION or ESCALATED,
        and generates an AI handover brief if flagged.
        """
        state = session_store.get_session(session_id)
        if not state:
            return {"error": "Session not found"}

        final_url = image_url
        if image_bytes and not final_url:
            import base64
            encoded = base64.b64encode(image_bytes).decode('utf-8')
            final_url = f"data:image/jpeg;base64,{encoded}"

        state["image_url"] = final_url
        state["current_state"] = "VERIFYING"

        # 1. Evaluate Multi-layer Fraud Pipeline
        fraud_results = fraud_pipeline.evaluate(
            image_url=final_url,
            image_bytes=image_bytes,
            expected_product=state.get("product_name", "Purchased Item"),
            defect_description=state.get("defect_description", "")
        )

        # 2. Evaluate Policy Engine
        order_info = db_manager.get_order(state.get("order_id", "")) if state.get("order_id") else None
        cat = order_info.get("product_category", "") if order_info else ""
        amt = float(order_info.get("amount", 14999.0)) if order_info and order_info.get("amount") else float(state.get("order_amount", 14999.0))

        policy_results = policy_engine.evaluate_claim(
            customer_id=state.get("customer_id", "cust_100"),
            defect_description=state.get("defect_description", "defective item"),
            claimed_amount=amt,
            product_name=state.get("product_name", "Purchased Item"),
            product_category=cat
        )

        # Combine results
        fraud_status = fraud_results["status"]
        if not policy_results["all_passed"] and fraud_status == "auto_approved":
            fraud_status = "flagged"

        has_unverified = any("Defect Unverified" in str(f) for f in fraud_results.get("fraud_flags", []))
        has_mismatch = any("Product Mismatch" in str(f) or "instead of" in str(f) for f in fraud_results.get("fraud_flags", []))

        # ── Low-value Instant Refund with Claim History Check ─────────────────
        policies = db_manager.get_policies()
        low_val_threshold = float(policies.get("low_value_auto_refund_threshold", 400.0))
        max_claims_allowed = int(policies.get("max_allowed_claims_for_auto_refund", 2))

        cust_id = state.get("customer_id", "cust_100")
        prior_claims_count = db_manager.get_customer_approved_claims_count(cust_id)
        claim_history_good = (prior_claims_count <= max_claims_allowed)
        is_low_value = (amt <= low_val_threshold)
        low_val_auto_approved = False

        if is_low_value:
            if claim_history_good and fraud_status != "auto_rejected":
                # Orders under threshold auto-approved if claim history is good
                fraud_status = "auto_approved"
                has_unverified = False
                has_mismatch = False
                low_val_auto_approved = True
            elif not claim_history_good and fraud_status == "auto_approved":
                # Low value, but exceeded prior claim threshold -> route to specialist
                fraud_status = "flagged"
        # ────────────────────────────────────────────────────────────────────────

        bot_message = ""
        resolution_text = ""
        next_state = "RESOLUTION"

        if fraud_status == "auto_approved":
            if low_val_auto_approved or (is_low_value and claim_history_good):
                resolution_text = f"Instant refund approved: order amount ₹{amt:,.2f} is within ₹{low_val_threshold:,.0f} low-value threshold and customer claim history is good ({prior_claims_count} prior claims, limit {max_claims_allowed})."
                bot_message = f"✅ **Instant Refund Approved!** Because your order value is ₹{amt:,.2f} (under the ₹{low_val_threshold:,.0f} threshold) and your account has a clean claim history, your refund of ₹{amt:,.2f} has been automatically processed without waiting for manual inspection."
            else:
                resolution_text = "Claim auto-approved based on low fraud score and verified defect."
                bot_message = f"Great news! Your claim has been verified and approved. You will receive a refund of ₹{amt:,.2f} within 3-5 business days."

            next_state = "RESOLUTION"
        elif fraud_status == "auto_rejected":
            if has_mismatch:
                resolution_text = "Claim auto-rejected: Uploaded photo does not match purchased product."
                bot_message = "Your claim was declined because the uploaded image does not match the product in your order."
            else:
                resolution_text = "Claim auto-rejected: Evidence failed digital authenticity checks."
                bot_message = "Your claim was declined due to high indicators of digital image alteration or non-authentic evidence."
            next_state = "RESOLUTION"
        else: # flagged / in_review
            fraud_status = "flagged"
            next_state = "ESCALATED"
            state["mode"] = "human"
            if is_low_value and not claim_history_good:
                resolution_text = f"Claim held for review: Order amount (₹{amt:,.2f}) is low-value, but customer has {prior_claims_count} prior claims (exceeds threshold of {max_claims_allowed})."
                bot_message = f"Your claim for ₹{amt:,.2f} has been transferred to a Support Specialist for review because your account has {prior_claims_count} prior claim submissions."
            elif has_unverified:
                bot_message = "Visual inspection could not confirm visible physical defect in the photo. Your case has been transferred to a Support Specialist for manual verification."
            elif has_mismatch:
                bot_message = "The uploaded photo appears to differ from the catalog item. Your case has been transferred to a specialist for human review."
            else:
                bot_message = "Your claim requires verification by our support team. I have transferred your case to an agent in the portal."

        # Create Claim in Database
        claim_data = {
            "customer_id": state.get("customer_id", "cust_100"),
            "customer_email": state.get("customer_email", "user@example.com"),
            "product_name": state.get("product_name", "Purchased Item"),
            "order_id": state.get("order_id", "ORD-12345"),
            "defect_description": state.get("defect_description", "Defect reported"),
            "image_url": final_url,
            "exif_data": fraud_results.get("exif_data", {}),
            "vision_analysis": fraud_results.get("vision_analysis", {}),
            "fraud_score": fraud_results.get("fraud_score", 0),
            "fraud_flags": fraud_results.get("fraud_flags", []),
            "status": fraud_status,
            "resolution": resolution_text,
            "refund_amount": amt,
            "policy_check": policy_results
        }
        claim_rec = db_manager.create_claim(claim_data)
        state["claim_id"] = claim_rec["id"]
        state["current_state"] = next_state

        # Generate Handover Brief if escalated
        if next_state == "ESCALATED":
            brief = llm_service.generate_handover_brief(claim_data, state.get("messages", []))
            state["handover_brief"] = brief

        # Add resolution message to messages
        state["messages"].append({
            "sender": "bot",
            "text": bot_message,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        session_store.set_session(session_id, state)

        return {
            "session_id": session_id,
            "claim_id": claim_rec["id"],
            "status": fraud_status,
            "current_state": next_state,
            "mode": state.get("mode", "bot"),
            "bot_message": bot_message,
            "fraud_results": fraud_results,
            "policy_results": policy_results,
            "handover_brief": state.get("handover_brief")
        }

    @staticmethod
    def _prompt_for_state(state: str, context: Dict[str, Any]) -> str:
        """Returns the ongoing task prompt for the current state."""
        if state == "GREETING":
            return "Please provide your Order ID to proceed."
        elif state == "SELECT_ITEM":
            return "Please select the item you are reporting."
        elif state == "COLLECT_DEFECT":
            return "Please describe what defect or damage occurred with your product."
        elif state == "REQUEST_PHOTO":
            return "Please attach a clear photo of the damaged product using the uploader below."
        return ""

chat_fsm = ChatFSM()
