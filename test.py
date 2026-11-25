"""
Comprehensive Isolated Feature Test Suite for ClaimsPro
Tests all major and minute system components without calling external LLMs or Sightengine APIs.
Reports individual test outcomes and overall Pass/Fail tally.
"""



import sys
import os
import time
import datetime
from typing import Dict, Any

# Ensure project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Ensure utf-8 output on Windows terminal
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# ── Test Runner Utilities ──────────────────────────────────────────────────────
class TestRunner:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.tests = []

    def run_test(self, name: str, test_func):
        start_time = time.time()
        try:
            test_func()
            duration_ms = (time.time() - start_time) * 1000
            self.passed += 1
            self.tests.append((name, "PASS", duration_ms, None))
            print(f"  [PASS] {name} ({duration_ms:.1f}ms)")
        except AssertionError as e:
            duration_ms = (time.time() - start_time) * 1000
            self.failed += 1
            self.tests.append((name, "FAIL", duration_ms, str(e)))
            print(f"  [FAIL] {name} ({duration_ms:.1f}ms): {e}")
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            self.failed += 1
            self.tests.append((name, "ERROR", duration_ms, str(e)))
            print(f"  [ERROR] {name} ({duration_ms:.1f}ms): {e}")

    def print_summary(self):
        total = self.passed + self.failed
        rate = (self.passed / total * 100) if total > 0 else 0
        print("\n" + "=" * 70)
        print(f"  TEST EXECUTION SUMMARY")
        print("=" * 70)
        print(f"  Total Executed : {total}")
        print(f"  Passed         : {self.passed} (✓)")
        print(f"  Failed         : {self.failed} (✗)")
        print(f"  Success Rate   : {rate:.1f}%")
        print("=" * 70 + "\n")
        return self.failed == 0


runner = TestRunner()

# ─────────────────────────────────────────────────────────────────────────────
# 1. DATABASE & MEMORY MANAGER TESTS
# ─────────────────────────────────────────────────────────────────────────────
from backend.db.supabase_client import db_manager

def test_db_get_order_valid():
    order = db_manager.get_order("ORD-SW003")
    assert order is not None, "Expected ORD-SW003 to exist in seed orders"
    assert "Sony" in order["product_name"] or "Headphones" in order["product_name"]
    assert order["amount"] > 0

def test_db_get_order_invalid():
    order = db_manager.get_order("")
    assert order is None, "Expected empty order ID to return None"

def test_db_create_and_get_claim():
    claim_id = f"test_clm_{int(time.time() * 1000)}"
    claim_data = {
        "id": claim_id,
        "customer_id": "cust_test_01",
        "customer_email": "test@example.com",
        "product_name": "Test Wireless Headphones",
        "order_id": "ORD-SW003",
        "defect_description": "Right hinge snapped completely",
        "image_url": "/test/img.jpg",
        "fraud_score": 15,
        "status": "flagged",
        "refund_amount": 14999.0,
        "messages": [{"sender": "customer", "text": "They are broken"}]
    }
    created = db_manager.create_claim(claim_data)
    assert created["id"] == claim_id
    assert created["customer_email"] == "test@example.com"
    assert created["refund_amount"] == 14999.0

    retrieved = db_manager.get_claim(claim_id)
    assert retrieved is not None
    assert retrieved["id"] == claim_id
    assert retrieved["status"] == "flagged"

def test_db_update_claim_status():
    claim_id = f"test_upd_{int(time.time() * 1000)}"
    db_manager.create_claim({
        "id": claim_id,
        "customer_id": "cust_test_02",
        "status": "flagged",
        "refund_amount": 5000.0
    })
    updated = db_manager.update_claim(claim_id, {
        "status": "agent_approved",
        "agent_id": "ag_101",
        "agent_notes": "Defect verified by specialist"
    })
    assert updated["status"] == "agent_approved"
    assert updated["agent_id"] == "ag_101"
    assert updated["agent_notes"] == "Defect verified by specialist"

def test_db_staff_directory_and_role_updates():
    test_email = f"staff_{int(time.time() * 1000)}@example.com"
    # Create staff as Agent
    created = db_manager.convert_or_create_agent(test_email, full_name="Alex Staff", role="agent")
    assert created["email"] == test_email
    assert created["role"] == "agent"

    # Update role to Admin
    updated = db_manager.update_agent_role(created["id"], "admin")
    assert updated is not None
    assert updated["role"] == "admin"

    # Retrieve all agents and confirm role is Admin
    all_agents = db_manager.get_all_agents()
    matching = [a for a in all_agents if a["email"] == test_email]
    assert len(matching) == 1
    assert matching[0]["role"] == "admin"

    # Clean up
    deleted = db_manager.delete_agent(created["id"])
    assert deleted is True

def test_db_policies_get_and_set():
    p = db_manager.get_policies()
    assert "max_refund_days" in p
    assert "max_refund_amount" in p
    assert p["max_refund_days"] > 0

    # Test update policy
    db_manager.set_policy("test_policy_key", 999)
    updated_p = db_manager.get_policies()
    assert updated_p.get("test_policy_key") == 999

def test_db_audit_log_recording():
    audit_id = f"audit_{int(time.time() * 1000)}"
    db_manager.record_audit_log(
        actor_id="admin_test",
        actor_role="admin",
        action="TEST_ACTION",
        entity_type="claim",
        entity_id="clm_123",
        before={"status": "draft"},
        after={"status": "approved"}
    )
    logs = db_manager.get_audit_logs(limit=10)
    assert len(logs) > 0
    latest = logs[0]
    assert latest["action"] == "TEST_ACTION" or any(l["action"] == "TEST_ACTION" for l in logs)

def test_db_agent_rating_submission():
    res = db_manager.submit_agent_rating(
        claim_id="clm_rating_test",
        agent_id="ag_101",
        customer_id="cust_test",
        rating=5,
        comment="Fast and fair review!"
    )
    assert res is not None
    assert res["rating"] == 5
    assert res["agent_id"] == "ag_101"

    ratings = db_manager.get_agent_ratings()
    assert len(ratings.get("raw_ratings", [])) > 0
    assert any(r["claim_id"] == "clm_rating_test" for r in ratings.get("raw_ratings", []))


# ─────────────────────────────────────────────────────────────────────────────
# 2. POLICY VERIFICATION ENGINE TESTS
# ─────────────────────────────────────────────────────────────────────────────
from backend.services.policy_service import policy_engine

def test_policy_valid_defect_match():
    # Broken headphones -> valid defect
    res = policy_engine.evaluate_claim(
        customer_id="cust_test_p1",
        defect_description="The right hinge is completely snapped and broken",
        claimed_amount=14999.0
    )
    assert res["valid_defect"] is True, "Expected broken defect to match keywords"

    # Buyer's remorse -> invalid defect
    res_invalid = policy_engine.evaluate_claim(
        customer_id="cust_test_p1",
        defect_description="I just do not like the color anymore",
        claimed_amount=14999.0
    )
    assert res_invalid["valid_defect"] is False, "Expected remorse defect to fail keywords"

def test_policy_refund_window():
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    policies = db_manager.get_policies()
    window = int(policies.get("max_refund_days") or policies.get("refund_window_days") or 30)

    # Within active policy window
    res_recent = policy_engine.evaluate_claim(
        customer_id="cust_test_p2",
        defect_description="Cracked casing",
        purchase_date=now_utc - datetime.timedelta(days=max(0, window - 1))
    )
    assert res_recent["within_refund_window"] is True

    # Outside active policy window
    res_old = policy_engine.evaluate_claim(
        customer_id="cust_test_p2",
        defect_description="Cracked casing",
        purchase_date=now_utc - datetime.timedelta(days=window + 5)
    )
    assert res_old["within_refund_window"] is False

def test_policy_refund_amount_ceiling():
    res_within = policy_engine.evaluate_claim(
        customer_id="cust_test_p3",
        defect_description="Defective battery",
        claimed_amount=25000.0
    )
    assert res_within["within_refund_limit"] is True

    res_exceeded = policy_engine.evaluate_claim(
        customer_id="cust_test_p3",
        defect_description="Defective battery",
        claimed_amount=45000.0
    )
    assert res_exceeded["within_refund_limit"] is False

def test_policy_product_relevance_semantic_check():
    # Food defect on Electronics -> should be flagged as illogical
    res_mismatch = policy_engine.evaluate_product_relevance(
        product_name="Sony WH-1000XM5 Wireless Headphones",
        defect_description="It has expired and smells rotten",
        product_category="Electronics"
    )
    assert res_mismatch["valid"] is False, "Expected food defect on electronics to fail relevance check"

    # Relevant defect on Electronics -> passes
    res_match = policy_engine.evaluate_product_relevance(
        product_name="Sony WH-1000XM5 Wireless Headphones",
        defect_description="Bluetooth disconnects and battery drain",
        product_category="Electronics"
    )
    assert res_match["valid"] is True, "Expected valid defect on electronics to pass"

def test_policy_low_value_threshold_flag():
    # Items under ₹400 flagged as low value
    res_low = policy_engine.evaluate_claim(
        customer_id="cust_test_p4",
        defect_description="Broken clip",
        claimed_amount=350.0
    )
    assert res_low["is_low_value"] is True

    # Items over ₹400 not low value
    res_high = policy_engine.evaluate_claim(
        customer_id="cust_test_p4",
        defect_description="Broken clip",
        claimed_amount=15000.0
    )
    assert res_high["is_low_value"] is False

def test_dynamic_policy_mutation_cross_route_enforcement():
    from backend.routers.orders import annotate_claim_eligibility

    # 1. Simulate Admin updating Return Window to 2 days
    db_manager.set_policy("max_refund_days", 2, "Test admin mutation")
    db_manager.set_policy("refund_window_days", 2, "Test admin mutation")

    p = db_manager.get_policies()
    assert int(p.get("max_refund_days")) == 2

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    # Order delivered 5 days ago (must be rejected under 2-day policy)
    order_old = {
        "id": "ord_dyn_test_old",
        "status": "delivered",
        "delivered_at": (now_utc - datetime.timedelta(days=5)).isoformat(),
        "items": [{"id": "it_1", "product_name": "Test Item", "has_open_claim": False}]
    }
    annotated_old = annotate_claim_eligibility(order_old, window_days=2)
    assert annotated_old["items"][0]["can_claim"] is False
    assert "Return window closed" in annotated_old["items"][0]["ineligible_reason"]

    # Order delivered 1 day ago (must be eligible under 2-day policy)
    order_new = {
        "id": "ord_dyn_test_new",
        "status": "delivered",
        "delivered_at": (now_utc - datetime.timedelta(days=1)).isoformat(),
        "items": [{"id": "it_2", "product_name": "Test Item", "has_open_claim": False}]
    }
    annotated_new = annotate_claim_eligibility(order_new, window_days=2)
    assert annotated_new["items"][0]["can_claim"] is True
    assert "Eligible for refund/claim" in annotated_new["items"][0]["eligible_info"]


# ─────────────────────────────────────────────────────────────────────────────
# 3. REDIS / IN-MEMORY SESSION STORE TESTS
# ─────────────────────────────────────────────────────────────────────────────
from backend.services.redis_service import session_store

def test_session_store_lifecycle():
    sess_id = f"test_sess_{int(time.time() * 1000)}"
    data = {
        "session_id": sess_id,
        "customer_id": "cust_sess_01",
        "current_state": "GREETING",
        "messages": [{"sender": "bot", "text": "Hello"}]
    }
    session_store.set_session(sess_id, data)

    loaded = session_store.get_session(sess_id)
    assert loaded is not None
    assert loaded["session_id"] == sess_id
    assert loaded["current_state"] == "GREETING"
    assert len(loaded["messages"]) == 1

    # Append message
    loaded["messages"].append({"sender": "customer", "text": "ORD-SW003"})
    loaded["current_state"] = "COLLECT_DEFECT"
    session_store.set_session(sess_id, loaded)

    reloaded = session_store.get_session(sess_id)
    assert len(reloaded["messages"]) == 2
    assert reloaded["current_state"] == "COLLECT_DEFECT"


# ─────────────────────────────────────────────────────────────────────────────
# 4. CHAT FINITE STATE MACHINE (FSM) TESTS (ISOLATED)
# ─────────────────────────────────────────────────────────────────────────────
from backend.services.chat_fsm import chat_fsm

def test_fsm_start_session_prebound():
    sess = chat_fsm.start_session(
        customer_id="cust_fsm_01",
        customer_email="fsm@example.com",
        order_id="ORD-SW003",
        product_name="Sony WH-1000XM5 Wireless Headphones",
        order_amount=14999.0
    )
    assert sess["session_id"] is not None
    assert sess["current_state"] == "COLLECT_DEFECT"
    assert len(sess["messages"]) == 1
    assert "Sony" in sess["messages"][0]["text"]

def test_fsm_start_session_unbound_greeting():
    sess = chat_fsm.start_session(
        customer_id="cust_fsm_02",
        customer_email="fsm2@example.com"
    )
    assert sess["session_id"] is not None
    assert sess["current_state"] == "GREETING"

def test_fsm_greeting_order_lookup():
    sess = chat_fsm.start_session(customer_id="cust_fsm_03", customer_email="fsm3@example.com")
    sess_id = sess["session_id"]

    res = chat_fsm.handle_text_message(sess_id, "ORD-SW003")
    assert res["current_state"] == "COLLECT_DEFECT"
    assert "Sony" in res["bot_message"]

def test_fsm_collect_defect_progression():
    sess = chat_fsm.start_session(
        customer_id="cust_fsm_04",
        customer_email="fsm4@example.com",
        order_id="ORD-SW003",
        product_name="Sony WH-1000XM5 Wireless Headphones",
        order_amount=14999.0
    )
    sess_id = sess["session_id"]

    res = chat_fsm.handle_text_message(sess_id, "The headband snapped off and it is broken")
    # For a high-value item (₹14,999 > ₹500 threshold), photo is required
    assert res["current_state"] == "REQUEST_PHOTO"
    assert "photo" in res["bot_message"].lower() or "image" in res["bot_message"].lower()

from unittest.mock import patch

def test_fsm_buyers_remorse_rejection():
    sess = chat_fsm.start_session(
        customer_id="cust_fsm_05",
        customer_email="fsm5@example.com",
        order_id="ORD-SW003",
        product_name="Sony WH-1000XM5 Wireless Headphones",
        order_amount=14999.0
    )
    sess_id = sess["session_id"]

    with patch("backend.services.chat_fsm.llm_service") as mock_llm:
        mock_llm.extract_intent_and_entities.return_value = {
            "intent": "REPORT_DEFECT",
            "entities": {
                "defect_description": "I changed my mind",
                "is_buyers_remorse": True
            }
        }
        res = chat_fsm.handle_text_message(sess_id, "I changed my mind and do not want it anymore")
        assert res["current_state"] == "RESOLUTION"
        assert "policy" in res["bot_message"].lower() or "declined" in res["bot_message"].lower() or "preference" in res["bot_message"].lower()

def test_fsm_human_escalation_transition():
    sess = chat_fsm.start_session(customer_id="cust_fsm_06", customer_email="fsm6@example.com")
    sess_id = sess["session_id"]

    with patch("backend.services.chat_fsm.llm_service") as mock_llm:
        mock_llm.extract_intent_and_entities.return_value = {
            "intent": "REQUEST_HUMAN",
            "entities": {}
        }
        mock_llm.generate_handover_brief.return_value = "Customer requested human specialist."
        res = chat_fsm.handle_text_message(sess_id, "I need to talk to a human specialist right now")
        assert res["current_state"] == "ESCALATED"
        assert res["mode"] == "human"


# ─────────────────────────────────────────────────────────────────────────────
# 5. AGENT CASE LOCKING & ADJUDICATION TESTS
# ─────────────────────────────────────────────────────────────────────────────
from backend.routers.agent import CLAIM_LOCKS, is_lock_active

def test_agent_lock_lifecycle():
    test_cid = f"clm_lock_{int(time.time() * 1000)}"
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

    # Acquire lock
    CLAIM_LOCKS[test_cid] = {
        "agent_id": "ag_101",
        "agent_name": "Sarah Jenkins",
        "locked_at": now_iso
    }
    assert is_lock_active(CLAIM_LOCKS[test_cid]) is True

    # Lock held by another specialist
    lock = CLAIM_LOCKS[test_cid]
    assert lock["agent_id"] == "ag_101"
    assert is_lock_active(lock) is True

    # Expired lock test (301 seconds ago)
    past_iso = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=350)).isoformat()
    expired_lock = {"agent_id": "ag_101", "locked_at": past_iso}
    assert is_lock_active(expired_lock, ttl_seconds=300) is False

    # Release lock
    del CLAIM_LOCKS[test_cid]
    assert test_cid not in CLAIM_LOCKS


# ─────────────────────────────────────────────────────────────────────────────
# 6. AGENT LIVE MESSAGING & CHAT ROUTER TESTS
# ─────────────────────────────────────────────────────────────────────────────
from backend.routers.chat import send_agent_message
from backend.models.session import AgentMessageRequest

def test_agent_message_delivery():
    # Setup session
    sess = chat_fsm.start_session(customer_id="cust_agent_msg_01", customer_email="test@example.com")
    sess_id = sess["session_id"]

    req = AgentMessageRequest(
        session_id=sess_id,
        agent_id="ag_101",
        agent_name="Sarah Jenkins",
        message="Hello! I have reviewed your evidence photo and I am approving your refund."
    )
    res = send_agent_message(req, user={'id': req.agent_id, 'full_name': req.agent_name, 'role': 'agent'})
    assert res["status"] == "success"
    assert res["message"]["sender"] == "agent"
    assert res["message"]["text"] == req.message

    # Verify session contains agent message
    updated_sess = session_store.get_session(sess_id)
    assert any(m["sender"] == "agent" and m["text"] == req.message for m in updated_sess["messages"])


# ─────────────────────────────────────────────────────────────────────────────
# 7. IMAGE FORENSICS & MAGIC BYTE VALIDATION TESTS
# ─────────────────────────────────────────────────────────────────────────────
from backend.services.image_forensics import ImageForensicsEngine

def test_magic_byte_jpeg():
    fake_jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 50
    valid, mime = ImageForensicsEngine.validate_magic_bytes(fake_jpeg)
    assert valid is True
    assert mime == "image/jpeg"

def test_magic_byte_png():
    fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 50
    valid, mime = ImageForensicsEngine.validate_magic_bytes(fake_png)
    assert valid is True
    assert mime == "image/png"

def test_magic_byte_webp():
    fake_webp = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 50
    valid, mime = ImageForensicsEngine.validate_magic_bytes(fake_webp)
    assert valid is True
    assert mime == "image/webp"

def test_magic_byte_rejection_malicious():
    # Plain text / script / executable disguised as image
    fake_script = b"<?php echo 'malicious'; ?>"
    valid, mime = ImageForensicsEngine.validate_magic_bytes(fake_script)
    assert valid is False
    assert mime == "UNKNOWN"

    fake_exe = b"MZ\x90\x00\x03\x00\x00\x00"
    valid, mime = ImageForensicsEngine.validate_magic_bytes(fake_exe)
    assert valid is False


# ─────────────────────────────────────────────────────────────────────────────
# 8. EXIF METADATA SERVICE TESTS
# ─────────────────────────────────────────────────────────────────────────────
from backend.services.exif_service import exif_service

def test_exif_empty_image_fallback():
    # Calling EXIF inspection with empty bytes should return clean fallback without throwing
    score, exif_data, flags = exif_service.extract_and_score(b"")
    assert score >= 50
    assert len(flags) > 0
    assert any("EXIF" in f for f in flags)


# ─────────────────────────────────────────────────────────────────────────────
# 9. DEFECT TAXONOMY & DECISION MATRIX ENGINE TESTS
# ─────────────────────────────────────────────────────────────────────────────
from backend.services.defect_taxonomy import defect_taxonomy, DamageCode, ClaimType
from backend.services.product_identity import product_identity_service
from backend.services.fraud_detection import DecisionMatrixEngine

def test_defect_taxonomy_visual_broken():
    res = defect_taxonomy.classify_defect("The right hinge snapped completely", category="Electronics")
    assert res["claim_type"] == ClaimType.VISUAL.value
    assert res["damage_code"] == DamageCode.BROKEN_PART.value
    assert res["requires_photo"] is True

def test_defect_taxonomy_visual_screen():
    res = defect_taxonomy.classify_defect("Display has a shattered screen", category="Electronics")
    assert res["claim_type"] == ClaimType.VISUAL.value
    assert res["damage_code"] == DamageCode.SHATTERED_SCREEN.value
    assert res["requires_photo"] is True

def test_defect_taxonomy_functional_bluetooth():
    res = defect_taxonomy.classify_defect("Bluetooth continuously disconnects and audio cuts", category="Electronics")
    assert res["claim_type"] == ClaimType.FUNCTIONAL.value
    assert res["damage_code"] == DamageCode.BLUETOOTH_CONNECTIVITY.value

def test_product_identity_empty_image_fallback():
    res = product_identity_service.verify_product_identity(image_bytes=None)
    assert res is not None
    assert "match" in res
    assert res["confidence"] == "low"

def test_decision_matrix_missing_photo_routes_in_review():
    # If a visual defect is reported without image evidence, decision matrix routes to IN_REVIEW
    res = DecisionMatrixEngine.evaluate_claim(
        image_bytes=None,
        expected_product="Sony WH-1000XM5 Wireless Headphones",
        defect_description="The headband is snapped in half",
        claimed_amount=14999.0
    )
    assert res["decision"] == "IN_REVIEW"
    assert res["status"] == "flagged"
    assert "MISSING_MANDATORY_EVIDENCE" in res["reason_codes"]


# ─────────────────────────────────────────────────────────────────────────────
# MAIN TEST EXECUTION ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("  CLAIMS PLATFORM — ISOLATED FEATURE TEST SUITE")
    print("  (Scans each and every major and minute feature without API dependencies)")
    print("=" * 70 + "\n")

    print("[SECTION 1: Database & Memory Persistence]")
    runner.run_test("DB: Valid Order Lookup", test_db_get_order_valid)
    runner.run_test("DB: Invalid Order Handling", test_db_get_order_invalid)
    runner.run_test("DB: Claim Creation & Retrieval", test_db_create_and_get_claim)
    runner.run_test("DB: Claim Status & Specialist Notes Update", test_db_update_claim_status)
    runner.run_test("DB: Staff Directory, Role Assignment & Updates", test_db_staff_directory_and_role_updates)
    runner.run_test("DB: Dynamic Policy Get & Set", test_db_policies_get_and_set)
    runner.run_test("DB: Immutable Audit Log Recording", test_db_audit_log_recording)
    runner.run_test("DB: Agent Rating Submission & Querying", test_db_agent_rating_submission)

    print("\n[SECTION 2: Policy Verification Rules]")
    runner.run_test("Policy: Eligible Defect Keyword Match", test_policy_valid_defect_match)
    runner.run_test("Policy: Return Window Rule", test_policy_refund_window)
    runner.run_test("Policy: Dynamic Admin Mutation Cross-Route Enforcement", test_dynamic_policy_mutation_cross_route_enforcement)
    runner.run_test("Policy: Max Refund Ceiling (INR 40,000) Rule", test_policy_refund_amount_ceiling)
    runner.run_test("Policy: Product-Defect Semantic Relevance Check", test_policy_product_relevance_semantic_check)
    runner.run_test("Policy: Low-Value Flagging Rule (<=INR 400)", test_policy_low_value_threshold_flag)

    print("\n[SECTION 3: Redis / In-Memory Session Store]")
    runner.run_test("Session: Lifecycle & State Mutation", test_session_store_lifecycle)

    print("\n[SECTION 4: Chat Finite State Machine (FSM)]")
    runner.run_test("FSM: Prebound Order Initialization", test_fsm_start_session_prebound)
    runner.run_test("FSM: Unbound Greeting State", test_fsm_start_session_unbound_greeting)
    runner.run_test("FSM: Order Lookup & Entity Transition", test_fsm_greeting_order_lookup)
    runner.run_test("FSM: Defect Collection & Photo Requirement", test_fsm_collect_defect_progression)
    runner.run_test("FSM: Buyer's Remorse Auto-Decline", test_fsm_buyers_remorse_rejection)
    runner.run_test("FSM: Live Human Handover Escalation", test_fsm_human_escalation_transition)

    print("\n[SECTION 5: Agent Concurrency & Case Locks]")
    runner.run_test("Locks: Exclusive Case Lock & Expiry Check", test_agent_lock_lifecycle)

    print("\n[SECTION 6: Live Agent Messaging]")
    runner.run_test("Agent Messaging: Message Delivery to Customer Session", test_agent_message_delivery)

    print("\n[SECTION 7: Image Forensics & Magic Byte Header Validation]")
    runner.run_test("Security: Authentic JPEG Magic Byte (\\xff\\xd8\\xff)", test_magic_byte_jpeg)
    runner.run_test("Security: Authentic PNG Magic Byte (\\x89PNG)", test_magic_byte_png)
    runner.run_test("Security: Authentic WebP Magic Byte (RIFF/WEBP)", test_magic_byte_webp)
    runner.run_test("Security: Malicious / Executable Header Rejection", test_magic_byte_rejection_malicious)

    print("\n[SECTION 8: EXIF Camera Forensics]")
    runner.run_test("EXIF: Metadata Extraction & Unverified Fallback", test_exif_empty_image_fallback)

    print("\n[SECTION 9: Defect Taxonomy & Decision Matrix Engine]")
    runner.run_test("Taxonomy: Broken Part Classification & Photo Mandate", test_defect_taxonomy_visual_broken)
    runner.run_test("Taxonomy: Shattered Screen Damage Classification", test_defect_taxonomy_visual_screen)
    runner.run_test("Taxonomy: Bluetooth Functional Defect Classification", test_defect_taxonomy_functional_bluetooth)
    runner.run_test("Identity: Empty Image Binary Fallback", test_product_identity_empty_image_fallback)
    runner.run_test("Matrix: Missing Evidence Routes to IN_REVIEW", test_decision_matrix_missing_photo_routes_in_review)

    success = runner.print_summary()
    sys.exit(0 if success else 1)
    sys.exit(0 if success else 1)
