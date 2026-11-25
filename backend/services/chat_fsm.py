"""
Chat Finite State Machine (FSM) Service.
Manages deterministic state progression:
GREETING -> SELECT_ITEM -> COLLECT_DEFECT -> REQUEST_PHOTO -> VERIFYING -> RESOLUTION / ESCALATED
Supports Grounded Policy Q&A without state reset, item pre-binding,
and seamless handover to human agents.
"""

import uuid
import datetime
from copy import deepcopy
from typing import Dict, Any, Optional, Tuple, List
from backend.services.redis_service import session_store
from backend.services.llm_service import llm_service
from backend.services.defect_taxonomy import DefectTaxonomy, ClaimType
from backend.services.policy_service import policy_engine
from backend.services.fraud_detection import fraud_pipeline
from backend.db.supabase_client import db_manager

CLOSED_CLAIM_STATUSES = frozenset({
    "approved", "auto_approved", "agent_approved",
    "rejected", "auto_rejected", "agent_rejected",
    "partially_refunded",
})


def closed_claim_status(state: Dict[str, Any]) -> Optional[str]:
    """Use the saved claim decision to determine whether its chat is closed."""
    claim_id = state.get("claim_id")
    claim = db_manager.get_claim(claim_id) if claim_id else None
    status = str((claim or {}).get("status") or state.get("status") or "").lower()
    return status if status in CLOSED_CLAIM_STATUSES else None


def get_session_order(state: Dict[str, Any], order_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    customer_id = state.get('customer_id')
    scope = customer_id if state.get('enforce_order_owner') or db_manager._is_valid_uuid(str(customer_id)) else None
    return db_manager.get_order(order_id or state.get('order_id'), customer_id=scope)


def _issue_evidence_request(damage_code: str, defect_description: str = "") -> str:
    description = (defect_description or "").casefold()
    if damage_code == "FOOD_CONTAMINATION":
        if any(term in description for term in ("worm", "maggot", "larva", "insect", "bug")):
            return "Please use the camera below to capture close-up photos or record a short video clearly showing the worms or larvae in the food, along with the package and label."
        if any(term in description for term in ("mold", "mould", "fungus")):
            return "Please use the camera below to capture close-up photos or record a short video clearly showing the mold or fungus on the food, along with the package and label."
        return "Please use the camera below to capture close-up photos or record a short video clearly showing the reported foreign material and product package."

    requests = {
        "WRONG_ITEM": "Please use the camera below to capture photos or record a video of the item you received and its label or packaging, so we can compare it with your order.",
        "EXPIRED_FOOD": "Please use the camera below to capture close-up views of the product label and its printed expiry, use-by, or best-before date, plus the package.",
        "STALE_RANCID": "Please use the camera below to capture visible spoilage. Smell or taste alone cannot be confirmed from an image.",
        "BROKEN_PART": "Please use the camera below to capture a close-up photo of the broken part and where it connects to the rest of the product.",
        "PHYSICAL_CRACK": "Please use the camera below to capture the cracked or broken part, with enough of the product visible to identify its location.",
        "SHATTERED_SCREEN": "Please use the camera below to capture a clear photo or video of the screen damage.",
        "MISSING_COMPONENT": "Please use the camera below to capture photos of the item and the missing component or included-items list."
    }
    return requests.get(
        damage_code,
        "Please use the camera below to capture three clear photos or record a short video showing the reported issue.",
    )


def _verified_issue_finding(damage_code: str, defect_description: str = "") -> str:
    description = (defect_description or "").casefold()
    if damage_code == "FOOD_CONTAMINATION":
        if any(term in description for term in ("worm", "maggot", "larva", "insect", "bug")):
            return "the reported worms or larvae visibly present in the food"
        if any(term in description for term in ("mold", "mould", "fungus")):
            return "visible mold or fungus on the food"
        return "the reported foreign material visibly present in the product"

    findings = {
        "EXPIRED_FOOD": "a readable expiry, use-by, or best-before date that had passed",
        "FOOD_CONTAMINATION": "the reported contamination visibly present in the product",
        "STALE_RANCID": "visible signs of spoilage on the product",
        "BROKEN_PART": "the reported broken part and its damaged connection",
        "PHYSICAL_CRACK": "the reported crack or break in the product",
        "SHATTERED_SCREEN": "the reported screen damage",
        "TEAR_FABRIC": "the reported tear in the material",
        "LIQUID_STAIN": "the reported liquid damage or stain",
        "BURNT_SURFACE": "the reported burn or melt damage",
        "MISSING_COMPONENT": "the reported missing component",
    }
    return findings.get(damage_code, "the reported issue")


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
        order_amount: Optional[float] = None,
        reset: bool = False,
        verified_order: Optional[Dict[str, Any]] = None,
        enforce_order_owner: bool = False,
    ) -> Dict[str, Any]:
        """
        Initializes or resumes a chat session. If order_id has an existing claim
        or active session and reset=False, restores existing transcript and state to prevent
        data loss.
        """
        cid = customer_id or "cust_101"
        email = customer_email or "customer1@example.com"
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()

        initial_state = "GREETING"
        initial_order = None
        bound_product = product_name
        bound_amount = order_amount or 0.0

        if order_id:
            order_info = verified_order if enforce_order_owner else db_manager.get_order(order_id)
            if order_info:
                initial_order = order_info["order_id"]
                bound_product = order_info["product_name"]
                bound_amount = order_info.get("amount", bound_amount)
                initial_state = "COLLECT_DEFECT"

            # Check if claim already exists for this order to resume session and history
            if not reset:
                clean_target_oid = str(initial_order or order_id or "").strip().upper()
                all_claims = db_manager.get_all_claims(status="all")
                # Sort newest first so latest user submission takes precedence over initial seed records
                sorted_claims = sorted(
                    all_claims,
                    key=lambda x: str(x.get("updated_at") or x.get("created_at") or ""),
                    reverse=True
                )
                matching_claim = None
                for c in sorted_claims:
                    c_oid = str(c.get("order_id") or "").strip().upper()
                    # An order can legitimately have claims from different
                    # customers in local/test data.  Resume only the claim
                    # belonging to this customer; otherwise a stale claim
                    # can move a newly started pre-bound session straight to
                    # ESCALATED/RESOLUTION and skip the FSM entirely.
                    claim_customer = str(c.get("customer_id") or "").strip()
                    same_customer = claim_customer == str(cid).strip() or (not enforce_order_owner and not claim_customer)
                    if c_oid and c_oid == clean_target_oid and same_customer:
                        matching_claim = c
                        break

                if matching_claim:
                    sess_id = matching_claim.get("session_id") or f"sess_{matching_claim['id']}"
                    existing_state = session_store.get_session(sess_id)
                    claim_status = matching_claim.get("status", "flagged")
                    claim_msgs = matching_claim.get("messages") or []
                    if not claim_msgs and existing_state and existing_state.get("messages"):
                        claim_msgs = existing_state["messages"]
                    if not claim_msgs:
                        claim_msgs = [
                            {"sender": "customer", "text": matching_claim.get("defect_description", "Defect reported with video evidence."), "timestamp": matching_claim.get("created_at", now)},
                            {"sender": "bot", "text": matching_claim.get("resolution") or "Your claim has been recorded and is currently under review.", "timestamp": matching_claim.get("updated_at", now)}
                        ]

                    curr_st = "ESCALATED" if claim_status in ["flagged", "in_review"] else (
                        "RESOLUTION" if claim_status in ["approved", "auto_approved", "agent_approved", "rejected", "auto_rejected", "agent_rejected"] else "REQUEST_PHOTO"
                    )
                    curr_mode = "human" if claim_status in ["flagged", "in_review"] else "bot"

                    restored_state = {
                        "session_id": sess_id,
                        "customer_id": matching_claim.get("customer_id") or cid,
                        "customer_email": matching_claim.get("customer_email") or email,
                        "enforce_order_owner": enforce_order_owner,
                        "current_state": curr_st,
                        "mode": curr_mode,
                        "order_id": matching_claim.get("order_id") or initial_order,
                        "product_name": matching_claim.get("product_name") or bound_product,
                        "order_amount": float(matching_claim.get("refund_amount", bound_amount)),
                        "defect_description": matching_claim.get("defect_description"),
                        "taxonomy": None,
                        "image_url": matching_claim.get("image_url"),
                        "claim_id": matching_claim["id"],
                        "status": claim_status,
                        "resolution": matching_claim.get("resolution"),
                        "handover_brief": matching_claim.get("handover_brief"),
                        "messages": claim_msgs
                    }
                    session_store.set_session(sess_id, restored_state)
                    return restored_state

                # Check if an active session exists in memory for this order
                for sess_k, s in list(session_store.memory_store.items()):
                    s_oid = str(s.get("order_id") or "").strip().upper()
                    same_customer = str(s.get("customer_id") or "").strip() == str(cid).strip()
                    if s_oid and s_oid == clean_target_oid and same_customer and s.get("messages"):
                        return s

        session_id = f"sess_{uuid.uuid4().hex[:12]}"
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
            "enforce_order_owner": enforce_order_owner,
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

        if closed_claim_status(state):
            return {
                "error": "This claim is closed. Start a new inquiry to contact support.",
                "status_code": 409,
            }

        user_text = (text or "").strip()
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
            # Ensure claim exists in DB so it immediately appears in Agent and Customer portals
            if not state.get("claim_id"):
                order_rec = get_session_order(state)
                resolved_product = state.get("product_name") or (order_rec.get("product_name") if order_rec else "Sony WH-1000XM5 Wireless Headphones")
                resolved_amount = float(state.get("order_amount") or (order_rec.get("amount") if order_rec else 29990.0))
                claim_rec = db_manager.create_claim({
                    "customer_id": state.get("customer_id") or "cust_101",
                    "customer_email": state.get("customer_email") or "customer1@example.com",
                    "product_name": resolved_product,
                    "order_id": state.get("order_id") or "ORD-2026-100002",
                    "defect_description": (state.get("defect_description") or "").strip() or user_text or "Customer complaint requiring specialist review.",
                    "image_url": state.get("image_url") or "/seed/product_images/ELEC-SONY-XM5/front_1.jpg",
                    "fraud_score": 15,
                    "fraud_flags": ["Customer inquiry/complaint escalated to specialist"],
                    "status": "flagged",
                    "resolution": "Transferred to live agent specialist for manual review.",
                    "refund_amount": resolved_amount,
                    "session_id": session_id,
                    "messages": state.get("messages", [])
                })
                state["claim_id"] = claim_rec["id"]
            else:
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
                order_rec = get_session_order(state)
                resolved_product = state.get("product_name") or (order_rec.get("product_name") if order_rec else "Purchased Item")
                resolved_amount = float(state.get("order_amount") or (order_rec.get("amount") if order_rec else 0.0))
                claim_rec = db_manager.create_claim({
                    "customer_id": state.get("customer_id") or "cust_101",
                    "customer_email": state.get("customer_email") or "customer1@example.com",
                    "product_name": resolved_product,
                    "order_id": state.get("order_id") or "ORD-2026-100002",
                    "defect_description": state.get("defect_description") or user_text or "Customer requested live specialist handover.",
                    "image_url": state.get("image_url"),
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
                order = get_session_order(state, order_id)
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
                    "customer_id": state.get("customer_id") or "cust_101",
                    "customer_email": state.get("customer_email") or "customer1@example.com",
                    "product_name": state.get("product_name") or "Purchased Item",
                    "order_id": state.get("order_id") or "ORD-2026-100002",
                    "defect_description": user_text,
                    "image_url": "N/A - Ineligible",
                    "fraud_score": 100,
                    "fraud_flags": ["Buyer's remorse / change of mind ineligible"],
                    "status": "auto_rejected",
                    "resolution": "Auto-declined: Ineligible defect reason (change of mind).",
                    "refund_amount": 0.0,
                    "session_id": session_id,
                    "messages": list(state.get("messages", []))
                })
                state["claim_id"] = claim["id"]
            else:
                tax = DefectTaxonomy.classify(user_text)
                state["taxonomy"] = tax
                next_state = "REQUEST_PHOTO"
                state["current_state"] = next_state
                bot_reply = (
                    f"Thank you for reporting this issue ({tax.get('description', 'Defect identified')}). "
                    f"{_issue_evidence_request(tax.get('damage_code', 'UNKNOWN'), user_text)}"
                )

                # Persist claim in database immediately so it shows in Customer Claims & Agent Portal
                order_rec = get_session_order(state)
                resolved_product = state.get("product_name") or (order_rec.get("product_name") if order_rec else "Purchased Item")
                resolved_amount = float(state.get("order_amount") or (order_rec.get("amount") if order_rec else 0.0))
                cid = state.get("customer_id") or "cust_101"
                email = state.get("customer_email") or "customer1@example.com"
                oid = state.get("order_id") or "ORD-2026-100002"

                if not state.get("claim_id"):
                    claim_rec = db_manager.create_claim({
                        "customer_id": cid,
                        "customer_email": email,
                        "product_name": resolved_product,
                        "order_id": oid,
                        "defect_description": user_text,
                        "image_url": None,
                        "fraud_score": 15,
                        "fraud_flags": [f"Defect reported: {tax.get('description', 'Physical defect')}"],
                        "status": "flagged",
                        "resolution": "Defect complaint logged. Case queued for evidence verification.",
                        "refund_amount": resolved_amount,
                        "session_id": session_id,
                        "messages": list(state.get("messages", []))
                    })
                    state["claim_id"] = claim_rec["id"]
                else:
                    db_manager.update_claim(state["claim_id"], {
                        "defect_description": user_text,
                        "messages": list(state.get("messages", []))
                    })

        elif current_state == "REQUEST_PHOTO":
            bot_reply = (
                "We still need photographic or video evidence to verify the damage on your item. "
                "Please capture three photos or record a video (≤6s) using the camera controls below to proceed."
            )

        elif current_state in ["RESOLUTION", "ESCALATED"]:
            bot_reply = "Your case has been recorded. If you have further questions, our support agents are here to assist."

        # Record bot reply
        state["messages"].append({
            "sender": "bot",
            "text": bot_reply,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        if state.get("claim_id"):
            db_manager.update_claim(state["claim_id"], {"messages": state["messages"]})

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
        image_url: Optional[str],
        photo_evidence: Optional[List[Tuple[bytes, str]]] = None
    ) -> Dict[str, Any]:
        """
        Executes the 5-layer verification pipeline on uploaded evidence photo,
        applies Decision Matrix, transitions FSM to RESOLUTION or ESCALATED,
        and generates an AI handover brief if flagged.
        """
        state = deepcopy(session_store.get_session(session_id))
        if not state:
            return {"error": "Session not found"}

        photo_evidence = photo_evidence or []
        final_urls = [url for _, url in photo_evidence] if photo_evidence else ([image_url] if image_url else [])
        final_url = final_urls[0] if final_urls else image_url
        if image_bytes and not final_url:
            from backend.services.evidence_storage import evidence_storage
            final_url = evidence_storage.put('images', f'img_{uuid.uuid4().hex}.jpg', image_bytes, 'image/jpeg')

        state["image_url"] = final_url
        if final_urls:
            state["image_urls"] = final_urls
        state["current_state"] = "VERIFYING"

        order_info = get_session_order(state)
        cat = order_info.get("product_category", "") if order_info else ""
        sku = order_info.get("sku") if order_info else None
        amt = float(order_info.get("amount", 14999.0)) if order_info and order_info.get("amount") else float(state.get("order_amount", 14999.0))

        # 1. Evaluate Multi-layer Fraud Pipeline
        fraud_kwargs = {
            "expected_product": state.get("product_name", "Purchased Item"),
            "defect_description": state.get("defect_description", ""),
            "customer_id": state.get("customer_id", "cust_100"),
            "order_id": state.get("order_id", "ORD-12345"),
            "expected_sku": sku,
            "expected_category": cat,
            "claimed_amount": amt,
        }
        if photo_evidence:
            fraud_results = fraud_pipeline.evaluate_photo_set(photos=photo_evidence, **fraud_kwargs)
            state["messages"].append({
                "sender": "customer",
                "text": "Captured and attached 3 defect evidence photos.",
                "image_urls": final_urls,
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
            })
        else:
            fraud_results = fraud_pipeline.evaluate(
                image_url=final_url,
                image_bytes=image_bytes,
                **fraud_kwargs
            )

        # 2. Evaluate Policy Engine
        policy_results = policy_engine.evaluate_claim(
            customer_id=state.get("customer_id", "cust_100"),
            defect_description=state.get("defect_description", "defective item"),
            claimed_amount=amt,
            product_name=state.get("product_name", "Purchased Item"),
            product_category=cat
        )

        # Combine results
        fraud_status = fraud_results["status"]

        reason_codes = fraud_results.get("reason_codes", [])
        has_unverified = "DEFECT_UNVERIFIED" in reason_codes or any("Defect Unverified" in str(f) for f in fraud_results.get("fraud_flags", []))
        has_mismatch = any("MISMATCH" in str(code) for code in reason_codes) or any("Product Mismatch" in str(f) or "instead of" in str(f) for f in fraud_results.get("fraud_flags", []))

        # ── Low-value Instant Refund with Claim History Check ─────────────────
        # ────────────────────────────────────────────────────────────────────────

        bot_message = ""
        resolution_text = ""
        next_state = "RESOLUTION"
        if fraud_status == "auto_approved":
            resolution_text = "Claim auto-approved after all required evidence and policy checks passed. No payment has been issued."
            bot_message = "Your claim passed the automatic approval checks. Refund processing is not connected yet, so no payment has been issued."
            next_state = "RESOLUTION"
        elif fraud_status == "auto_rejected":
            image_reason_codes = fraud_results.get("reason_codes", [])
            if "OUTSIDE_REFUND_WINDOW" in image_reason_codes:
                resolution_text = "Claim declined because the return window has ended. No payment has been issued."
                bot_message = "Your claim could not be approved because the order is outside the return window."
            elif "CLEAR_EVIDENCE_DEFECT_NOT_PRESENT" in image_reason_codes:
                resolution_text = "Claim declined because clear evidence did not show the reported defect. No payment has been issued."
                bot_message = "The submitted evidence did not show the reported defect, so the claim was not approved. No payment has been issued."
            elif has_mismatch:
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
            if has_unverified:
                bot_message = "The photo did not let us confirm the reported defect. Your case has been queued for specialist review. This is not a live agent chat."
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
            "image_urls": final_urls or ([final_url] if final_url else []),
            "exif_data": fraud_results.get("exif_data", {}),
            "vision_analysis": fraud_results.get("vision_analysis", {}),
            "fraud_score": fraud_results.get("fraud_score", 0),
            "fraud_flags": fraud_results.get("fraud_flags", []),
            "status": fraud_status,
            "resolution": resolution_text,
            "refund_amount": amt,
            "policy_check": policy_results
        }
        # Generate Handover Brief if escalated
        if next_state == "ESCALATED":
            brief = llm_service.generate_handover_brief(claim_data, state.get("messages", []))
            state["handover_brief"] = brief

        claim_rec = db_manager.create_claim(claim_data)
        if final_urls:
            db_manager.save_claim_images(claim_rec["id"], final_urls, state.get("customer_id", ""))
        state["claim_id"] = claim_rec["id"]
        state["current_state"] = next_state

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
            "image_urls": final_urls,
            "policy_results": policy_results,
            "handover_brief": state.get("handover_brief"),
            "messages": list(state.get('messages', []))
        }


    @classmethod
    def handle_video_submission(
        cls,
        session_id: str,
        video_payloads: List[Tuple[bytes, str]],
        image_bytes: Optional[bytes] = None
    ) -> Dict[str, Any]:
        """
        Executes multi-video evidence verification across uploaded videos,
        applies Decision Matrix, transitions FSM to RESOLUTION or ESCALATED,
        persists video and frame records, and generates AI handover brief if flagged.
        """
        state = session_store.get_session(session_id)
        if not state:
            return {"error": "Session not found"}

        state["current_state"] = "VERIFYING"

        # 1. Evaluate Multi-Video Decision Matrix Pipeline
        order_info = get_session_order(state)
        cat = order_info.get("product_category", "") if order_info else ""
        raw_amt = (order_info.get("amount") if order_info else None) or state.get("order_amount")
        try:
            amt = float(raw_amt) if (raw_amt is not None and float(raw_amt) > 0) else 14999.0
        except Exception:
            amt = 14999.0
        sku = order_info.get("sku") if order_info else None
        prod_name = (order_info.get("product_name") if order_info else None) or state.get("product_name", "Sony WH-1000XM5 Wireless Headphones")
        p_date = order_info.get("purchase_date") if order_info else None
        
        # When customer attaches video directly, treat as physical defect shown in video
        defect_desc = (state.get("defect_description") or "").strip() or "Defect reported with video evidence"
        state["defect_description"] = defect_desc

        # Record customer's video evidence submission into conversation transcript
        state["messages"].append({
            "sender": "customer",
            "text": f"Attached {len(video_payloads)} defect evidence video(s) for verification.",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        eval_res = fraud_pipeline.evaluate_video_claim(
            video_payloads=video_payloads,
            image_bytes=image_bytes,
            customer_id=state.get("customer_id", "cust_100"),
            order_id=state.get("order_id", "ORD-12345"),
            expected_product=prod_name,
            expected_sku=sku,
            expected_category=cat,
            defect_description=defect_desc,
            claimed_amount=amt,
            purchase_date=p_date
        )

        fraud_status = eval_res["status"]
        policy_results = eval_res.get("policy_check", {})

        bot_message = ""
        resolution_text = ""
        next_state = "RESOLUTION"

        if fraud_status == "auto_approved":
            if "WRONG_PRODUCT_REPORTED" in eval_res.get("reason_codes", []):
                resolution_text = (
                    "Wrong-product claim auto-approved after the uploaded video corroborated "
                    "the reported product mismatch. A delivery partner will be arranged to "
                    "collect the incorrect item. Refund transfer is due after collection is confirmed."
                )
                bot_message = (
                    "Your wrong-product claim has been approved because the video confirms "
                    "that the item shown is different from the item in your order. A delivery "
                    "partner will be sent to collect the incorrect product. Your refund will be "
                    "transferred once the incorrect product has been collected."
                )
            else:
                damage_code = (eval_res.get("taxonomy") or {}).get("damage_code", "UNKNOWN")
                verified_finding = _verified_issue_finding(damage_code, state.get("defect_description", ""))
                resolution_text = (
                    f"Claim auto-approved: video evidence verified {verified_finding}. "
                    "No payment has been issued."
                )
                bot_message = (
                    f"Your claim was approved because the video evidence verified {verified_finding}. "
                    "Refund processing is not connected yet, so no payment has been issued."
                )
            next_state = "RESOLUTION"
        elif fraud_status == "auto_rejected":
            reason_codes = eval_res.get("reason_codes", [])
            if "OUTSIDE_REFUND_WINDOW" in reason_codes:
                days = policy_results.get("days_since_purchase", 35)
                max_days = policy_results.get("max_allowed_days", 30)
                resolution_text = f"Claim declined: Purchase delivered {days} days ago, exceeding the {max_days}-day return policy window."
                bot_message = f"Your return claim could not be approved because your order was delivered {days} days ago, which exceeds our {max_days}-day return policy window."
            elif "INELIGIBLE_DEFECT_REASON" in reason_codes:
                resolution_text = "Claim declined: Defect reason does not qualify under standard return policy."
                bot_message = "Your return claim could not be approved because the reported reason does not qualify under our standard return policy."
            elif "CATALOG_IDENTITY_MISMATCH" in reason_codes:
                resolution_text = "Claim auto-rejected: Product shown in video does not match the purchased item across multiple angles."
                bot_message = "Your claim was declined because the item shown across the uploaded video angles does not match the product in your order."
            elif "CLEAR_EVIDENCE_DEFECT_NOT_PRESENT" in reason_codes:
                damage_code = (eval_res.get("taxonomy") or {}).get("damage_code", "UNKNOWN")
                if damage_code == "EXPIRED_FOOD":
                    not_verified = "a readable expiry, use-by, or best-before date that had passed"
                elif damage_code == "FOOD_CONTAMINATION":
                    not_verified = _verified_issue_finding(damage_code, state.get("defect_description", ""))
                elif damage_code == "STALE_RANCID":
                    not_verified = "clear visible signs of spoilage"
                else:
                    not_verified = _verified_issue_finding(damage_code, state.get("defect_description", ""))
                resolution_text = (
                    f"Claim declined because the video did not clearly show {not_verified}. "
                    "No payment has been issued."
                )
                bot_message = (
                    f"The video did not clearly show {not_verified}, so we could not verify the reported issue. "
                    "The claim was not approved. No payment has been issued."
                )
            elif "HIGH_CONFIDENCE_AI_GENERATED" in reason_codes:
                resolution_text = "Claim auto-rejected: Video evidence exhibits high indicators of synthetic generation or manipulation."
                bot_message = "Your claim was declined because the submitted video evidence contains high indicators of digital alteration or synthetic generation."
            else:
                flags_msg = eval_res.get("flags", ["Policy verification requirements not met"])
                resolution_text = f"Claim auto-rejected: {flags_msg[0]}"
                bot_message = f"Your claim could not be approved based on our return policy: {flags_msg[0]}"
            next_state = "RESOLUTION"
        else:
            fraud_status = "flagged"
            next_state = "ESCALATED"
            state["mode"] = "human"
            resolution_text = "Claim routed to specialist for manual video inspection."
            damage_code = (eval_res.get("taxonomy") or {}).get("damage_code", "UNKNOWN")
            issue_finding = _verified_issue_finding(damage_code, state.get("defect_description", ""))
            bot_message = (
                f"Thank you for uploading {len(video_payloads)} video evidence file(s). "
                f"We could not confidently verify {issue_finding} from the video, so your evidence has been queued for specialist review. "
                "This is not a live agent chat."
            )

        # Append bot resolution message to conversation transcript
        state["messages"].append({
            "sender": "bot",
            "text": bot_message,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        frames_summary = eval_res.get("frames_summary", [])
        videos_summary = eval_res.get("videos_summary", [])
        first_frame_url = None
        if frames_summary:
            first_frame_url = frames_summary[0].get("storage_path") or frames_summary[0].get("preview_url") or first_frame_url

        # Create or update claim in DB
        claim_id = state.get("claim_id") or f"clm_{uuid.uuid4().hex[:8]}"
        claim_data = {
            "id": claim_id,
            "customer_id": state.get("customer_id") or "cust_101",
            "customer_email": state.get("customer_email") or "customer1@example.com",
            "product_name": prod_name,
            "order_id": state.get("order_id") or "ORD-2026-100002",
            "defect_description": state.get("defect_description", "Defect reported with video evidence"),
            "image_url": first_frame_url,
            "exif_data": eval_res.get("exif_data", {}),
            "vision_analysis": eval_res.get("vision_analysis", {}),
            "fraud_score": eval_res.get("fraud_score", 0),
            "fraud_flags": eval_res.get("flags", []),
            "status": fraud_status,
            "resolution": resolution_text,
            "refund_amount": amt,
            "policy_check": policy_results,
            "session_id": session_id,
            "messages": list(state.get("messages", [])),
            "video_evidence": {
                "product_identity": eval_res.get("product_identity", {}),
                "ai_content_risk": eval_res.get("ai_content_risk", {}),
                "video_consistency": eval_res.get("video_consistency", {}),
                "evidence_confidence": eval_res.get("evidence_confidence", "medium"),
                "videos_summary": videos_summary,
                "frames_summary": frames_summary
            }
        }
        
        if state.get("claim_id") and db_manager.get_claim(state["claim_id"]):
            claim_rec = db_manager.update_claim(state["claim_id"], claim_data)
        else:
            claim_rec = db_manager.create_claim(claim_data)

        state["claim_id"] = claim_rec["id"]
        state["current_state"] = next_state

        # Persist video records and frame records in db_manager
        for v in videos_summary:
            db_manager.save_claim_video({
                "id": v.get("video_id"),
                "claim_id": claim_rec["id"],
                "customer_id": state.get("customer_id", "cust_100"),
                "original_filename": v.get("filename"),
                "file_size": v.get("file_size"),
                "duration": v.get("duration"),
                "mime_type": v.get("mime_type"),
                "width": v.get("width"),
                "height": v.get("height"),
                "storage_path": v.get("storage_path"),
                "preview_url": v.get("preview_url") or v.get("storage_path"),
                "metadata": v.get('metadata', {}),
                "status": "COMPLETED"
            })
            matching_frames = [dict(f, claim_id=claim_rec['id']) for f in frames_summary if f.get("video_id") == v.get("video_id")]
            db_manager.save_claim_video_frames(v.get("video_id"), matching_frames)

        db_manager.save_video_verification(claim_rec["id"], eval_res)

        # Handover brief if escalated
        if next_state == "ESCALATED":
            brief = llm_service.generate_handover_brief(claim_data, state.get("messages", []))
            state["handover_brief"] = brief

        session_store.set_session(session_id, state)

        return {
            "session_id": session_id,
            "claim_id": claim_rec["id"],
            "status": fraud_status,
            "current_state": next_state,
            "mode": state.get("mode", "bot"),
            "bot_message": bot_message,
            "fraud_results": eval_res,
            "policy_results": policy_results,
            "handover_brief": state.get("handover_brief"),
            "messages": list(state.get('messages', []))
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
            return "Please capture three clear photos of the damaged product or record a short video using the camera below."
        return ""

chat_fsm = ChatFSM()
