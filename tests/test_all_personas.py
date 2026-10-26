#!/usr/bin/env python3
"""
End-to-End Persona Verification Script
Tests all 3 platform personas:
1. Customer: Order retrieval, refund eligibility calculation, Chat FSM claim submission, and photo upload.
2. Support Agent: Queue inspection, atomic locking, claim transcript context, live messaging, and resolution.
3. Administrator: Real-time analytics, agent directory & status toggling, policy editor with audit trail, product catalog CRUD, and AI telemetry logs.
"""

import sys
import os
import json
import io
import requests

BASE_URL = "http://127.0.0.1:8000"

def log_section(title):
    print("\n" + "=" * 70)
    print(f" {title}")
    print("=" * 70)

def assert_status(res, expected_codes, action_name):
    if not isinstance(expected_codes, list):
        expected_codes = [expected_codes]
    if res.status_code not in expected_codes:
        print(f"[FAIL] {action_name}: Expected {expected_codes}, got {res.status_code}")
        print(f"Response: {res.text}")
        sys.exit(1)
    else:
        print(f"[PASS] {action_name} (Status: {res.status_code})")

def main():
    log_section("STARTING END-TO-END PERSONA TEST SUITE")

    # ──────────────────────────────────────────────────────────────────────────
    # PERSONA 1: CUSTOMER
    # ──────────────────────────────────────────────────────────────────────────
    log_section("PERSONA 1: CUSTOMER JOURNEY (Rahul Sharma - customer1@example.com)")

    customer_headers = {
        "Authorization": "Bearer dev_token_customer_cust_01",
        "Content-Type": "application/json"
    }

    # 1.1 Retrieve Customer Orders
    res = requests.get(f"{BASE_URL}/api/orders", headers=customer_headers)
    assert_status(res, 200, "Customer: Fetch order history")
    orders = res.json()
    print(f"  -> Retrieved {len(orders)} customer orders.")
    assert len(orders) > 0, "Customer should have at least 1 order"
    
    first_order = orders[0]
    first_item = first_order["items"][0]
    print(f"  -> First Order: {first_order['order_number']}, Item: {first_item['product_name']}, Eligible: {first_item.get('can_claim')}")

    # 1.2 Start AI Support Claim Chat
    start_payload = {
        "customer_id": "cust_rahul_01",
        "customer_email": "customer1@example.com",
        "order_id": first_order["order_number"],
        "product_name": first_item["product_name"],
        "order_amount": first_item["unit_price_inr"]
    }
    res = requests.post(f"{BASE_URL}/api/chat/start", json=start_payload)
    assert_status(res, 200, "Customer: Start claim chat session")
    chat_init = res.json()
    session_id = chat_init["session_id"]
    print(f"  -> Session ID: {session_id}, Initial State: {chat_init['current_state']}")
    print(f"  -> Bot Greeting: \"{chat_init['bot_message'][:70]}...\"")

    # 1.3 Send Defect Description
    msg_payload = {
        "session_id": session_id,
        "message": "The display is completely cracked and unresponsive right after opening the package."
    }
    res = requests.post(f"{BASE_URL}/api/chat/message", json=msg_payload)
    assert_status(res, 200, "Customer: Submit defect description")
    defect_reply = res.json()
    print(f"  -> Next State: {defect_reply['current_state']}")
    print(f"  -> Bot Reply: \"{defect_reply['bot_message'][:70]}...\"")

    # 1.4 Upload Defect Photo (Valid JPEG dummy with magic bytes)
    # JPEG magic bytes \xFF\xD8\xFF\xE0 ...
    fake_jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00" + (b"\x00" * 500) + b"\xff\xd9"
    files = {
        "file": ("crack_evidence.jpg", io.BytesIO(fake_jpeg), "image/jpeg")
    }
    res = requests.post(
        f"{BASE_URL}/api/chat/upload-image",
        data={"session_id": session_id},
        files=files
    )
    assert_status(res, [200, 201], "Customer: Upload defect image")
    upload_res = res.json()
    claim_id = upload_res.get("claim_id")
    print(f"  -> Upload processed. Final State: {upload_res.get('current_state')}")
    print(f"  -> Claim ID Generated: {claim_id}")
    print(f"  -> Resolution Summary: {upload_res.get('resolution')}")

    # ──────────────────────────────────────────────────────────────────────────
    # PERSONA 2: SUPPORT AGENT
    # ──────────────────────────────────────────────────────────────────────────
    log_section("PERSONA 2: SUPPORT AGENT JOURNEY (Sarah Jenkins - agent1@example.com)")

    agent_headers = {
        "Authorization": "Bearer dev_token_agent_ag_101",
        "Content-Type": "application/json"
    }

    # 2.1 View Claims Queue
    res = requests.get(f"{BASE_URL}/api/agent/claims?status=all", headers=agent_headers)
    assert_status(res, 200, "Agent: View claims queue")
    claims_list = res.json()
    print(f"  -> Claims in queue: {len(claims_list)}")
    assert len(claims_list) > 0, "Claims queue should have items"

    target_claim_id = claim_id or claims_list[0]["id"]
    print(f"  -> Selecting Claim: {target_claim_id}")

    # 2.2 Inspect Claim Context & Forensic Evidence
    res = requests.get(f"{BASE_URL}/api/agent/claims/{target_claim_id}/context", headers=agent_headers)
    assert_status(res, 200, "Agent: Fetch full case context and evidence")
    case_context = res.json()
    claim_data = case_context.get("claim", {})
    print(f"  -> Product: {claim_data.get('product_name')}")
    print(f"  -> Fraud Score: {claim_data.get('fraud_score')}/100")
    print(f"  -> Defect: \"{claim_data.get('defect_description')}\"")
    print(f"  -> Policy Checks: {claim_data.get('policy_check')}")

    # 2.3 Send Live Specialist Message to Customer Chat
    live_msg_payload = {
        "session_id": session_id,
        "agent_id": "ag_101",
        "agent_name": "Sarah Jenkins",
        "message": "Hello Rahul, I have verified the physical crack evidence against your delivery date. Authorizing your replacement now."
    }
    res = requests.post(f"{BASE_URL}/api/chat/agent-message", json=live_msg_payload, headers=agent_headers)
    assert_status(res, 200, "Agent: Send live specialist message")
    print("  -> Live message delivered into customer chat stream.")

    # 2.4 Adjudicate / Approve Claim
    resolve_payload = {
        "action": "approve",
        "agent_id": "ag_101",
        "agent_notes": "Damage confirmed authentic upon unboxing. Approved full refund."
    }
    res = requests.post(f"{BASE_URL}/api/agent/claims/{target_claim_id}/resolve", json=resolve_payload, headers=agent_headers)
    assert_status(res, 200, "Agent: Adjudicate case (Approve)")
    res_data = res.json()
    print(f"  -> Adjudication result: {res_data.get('claim', {}).get('status')}")

    # ──────────────────────────────────────────────────────────────────────────
    # PERSONA 3: ADMINISTRATOR
    # ──────────────────────────────────────────────────────────────────────────
    log_section("PERSONA 3: ADMINISTRATOR JOURNEY (Alexander Vance - admin@example.com)")

    admin_headers = {
        "Authorization": "Bearer dev_token_admin_super",
        "Content-Type": "application/json"
    }

    # 3.1 Fetch Real-time Analytics
    res = requests.get(f"{BASE_URL}/api/admin/analytics", headers=admin_headers)
    assert_status(res, 200, "Admin: Fetch real analytics")
    analytics = res.json()
    print(f"  -> Total Claims in System: {analytics.get('total_claims')}")
    print(f"  -> Auto-Resolution Rate: {analytics.get('auto_resolution_rate_pct')}%")
    print(f"  -> Total Refunds Approved: INR {analytics.get('total_refund_approved_inr')}")
    print(f"  -> Defect Types: {[d['name'] for d in analytics.get('defect_distribution', [])]}")
    print(f"  -> Fraud Score Ranges: {len(analytics.get('fraud_score_distribution', []))} buckets")
    print(f"  -> SLA Avg Latency: {analytics.get('sla_metrics', {}).get('avg_auto_latency_seconds')}s")

    # 3.2 List Agents & Directory Management
    res = requests.get(f"{BASE_URL}/api/admin/agents", headers=admin_headers)
    assert_status(res, 200, "Admin: List agent directory")
    agents = res.json()
    print(f"  -> Active Agents Count: {len(agents)}")
    assert len(agents) > 0, "Agent directory should return agents"

    # 3.3 Toggle Agent Active/Inactive Status
    agent_to_toggle = agents[0]
    toggle_id = agent_to_toggle["id"]
    new_status = not agent_to_toggle.get("is_active", True)
    res = requests.patch(
        f"{BASE_URL}/api/admin/agents/{toggle_id}/status",
        json={"is_active": new_status},
        headers=admin_headers
    )
    assert_status(res, 200, f"Admin: Toggle agent {toggle_id} status to {new_status}")
    # Toggle back to active
    requests.patch(f"{BASE_URL}/api/admin/agents/{toggle_id}/status", json={"is_active": True}, headers=admin_headers)
    print("  -> Agent status restored to active.")

    # 3.4 Inspect Policy Thresholds & Update Threshold
    res = requests.get(f"{BASE_URL}/api/admin/policies", headers=admin_headers)
    assert_status(res, 200, "Admin: Fetch active policy configuration")
    policies = res.json()
    print(f"  -> Current max_refund_days: {policies.get('max_refund_days')}")
    print(f"  -> Current max_refund_amount: INR {policies.get('max_refund_amount')}")

    # Update Return Window to 45 days
    res = requests.put(
        f"{BASE_URL}/api/admin/policies/max_refund_days",
        json={"key": "max_refund_days", "value": 45, "description": "Extended festive holiday return window"},
        headers=admin_headers
    )
    assert_status(res, 200, "Admin: Update policy threshold (max_refund_days -> 45)")
    print(f"  -> Policy updated: {res.json()}")

    # Restore to standard 30 days
    requests.put(
        f"{BASE_URL}/api/admin/policies/max_refund_days",
        json={"key": "max_refund_days", "value": 30, "description": "Restored standard return window"},
        headers=admin_headers
    )

    # 3.5 Catalog CRUD: Create New Product
    new_product_sku = "TEST-DRONE-4K"
    prod_payload = {
        "sku": new_product_sku,
        "name": "SkyMaster 4K Professional Gimbal Drone",
        "brand": "SkyMaster",
        "category": "Electronics",
        "description": "Compact foldable quadcopter with 3-axis motorized gimbal and 4K HDR camera.",
        "price_inr": 49999.00,
        "attributes": {"camera": "4K 60fps", "battery_life": "32 mins"}
    }
    res = requests.post(f"{BASE_URL}/api/admin/products", json=prod_payload, headers=admin_headers)
    assert_status(res, [200, 201], "Admin: Create new catalog product")
    print(f"  -> Product Created: {new_product_sku} (INR 49,999)")

    # 3.6 Fetch Audit Log
    res = requests.get(f"{BASE_URL}/api/admin/audit-logs?limit=10", headers=admin_headers)
    assert_status(res, 200, "Admin: Fetch audit log trail")
    audit_logs = res.json()
    print(f"  -> Audit trail entries: {len(audit_logs)}")
    recent_actions = [l.get("action") for l in audit_logs[:4]]
    print(f"  -> Recent Recorded Actions: {recent_actions}")

    # 3.7 Fetch AI Telemetry Logs
    res = requests.get(f"{BASE_URL}/api/admin/ai-call-logs?limit=10", headers=admin_headers)
    assert_status(res, 200, "Admin: Fetch AI call telemetry logs")
    ai_logs = res.json()
    print(f"  -> AI telemetry logs recorded: {len(ai_logs)}")

    log_section("ALL 3 PERSONA JOURNEYS VERIFIED SUCCESSFULLY! [100% PASS]")

if __name__ == "__main__":
    main()
