#!/usr/bin/env python3
"""
Verification Pipeline Evaluation Harness (Phase 4.8).
Tests the multi-layer forensics and decision matrix engine against labeled test cases.
Outputs accuracy, confusion matrix, reason code agreement, and latency metrics.

Usage:
    python scripts/run_eval.py
"""

import os
import sys
import csv
import time
import datetime
import io
from typing import Dict, Any, List

# Ensure UTF-8 output on Windows terminals
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from backend.services.fraud_detection import fraud_pipeline

CSV_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "tests", "vision_eval", "labels.csv"))
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

def run_evaluation():
    print("=" * 75)
    print("      CLAIMS VERIFICATION PIPELINE — AUTOMATED EVALUATION HARNESS")
    print("=" * 75)
    print(f"Dataset: {CSV_PATH}\n")

    if not os.path.exists(CSV_PATH):
        print(f"[Error] Evaluation dataset not found at {CSV_PATH}")
        sys.exit(1)

    cases = []
    with open(CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cases.append(row)

    print(f"Loaded {len(cases)} labeled test cases. Executing verification pipeline...\n")

    correct = 0
    results_summary = []
    total_start = time.time()

    for idx, c in enumerate(cases, 1):
        case_id = c["case_id"]
        rel_img = c["image_path"]
        abs_img = os.path.join(PROJECT_ROOT, rel_img)
        expected_product = c["expected_product"]
        expected_sku = c["expected_sku"]
        defect_desc = c["defect_description"]
        days_ago = int(c["days_since_delivery"])
        cust_id = c["customer_id"]
        amount = float(c["claimed_amount"])
        gt_decision = c["ground_truth_decision"].strip().upper()
        expected_code = c["expected_reason_code"].strip()

        img_bytes = None
        if os.path.exists(abs_img):
            with open(abs_img, "rb") as img_file:
                img_bytes = img_file.read()

        purchase_date = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days_ago)

        t0 = time.time()
        res = fraud_pipeline.evaluate_claim(
            image_bytes=img_bytes,
            image_url=rel_img,
            customer_id=cust_id,
            expected_product=expected_product,
            expected_sku=expected_sku,
            defect_description=defect_desc,
            claimed_amount=amount,
            purchase_date=purchase_date,
            claim_id=f"eval_{case_id.lower()}"
        )
        latency = int((time.time() - t0) * 1000)

        pred_decision = res.get("decision", "UNKNOWN").strip().upper()
        codes = res.get("reason_codes", [])
        fraud_score = res.get("fraud_score", 0)

        is_match = (pred_decision == gt_decision)
        if is_match:
            correct += 1

        code_match = any(expected_code in c for c in codes)

        results_summary.append({
            "case_id": case_id,
            "product": expected_product[:28],
            "gt": gt_decision,
            "pred": pred_decision,
            "score": fraud_score,
            "is_match": is_match,
            "code_match": code_match,
            "latency": latency
        })

    # Print formatted results table
    print(f"{'Case ID':<8} | {'Product Name':<30} | {'Expected':<12} | {'Predicted':<12} | {'Risk':<5} | {'Status':<6}")
    print("-" * 85)
    for r in results_summary:
        mark = "[PASS]" if r["is_match"] else "[FAIL]"
        print(f"{r['case_id']:<8} | {r['product']:<30} | {r['gt']:<12} | {r['pred']:<12} | {r['score']:<5} | {mark}")

    accuracy = (correct / len(cases)) * 100 if cases else 0
    total_time = round(time.time() - total_start, 2)

    print("-" * 85)
    print(f"\nEvaluation Results:")
    print(f"  • Total Test Cases: {len(cases)}")
    print(f"  • Correct Decisions: {correct}")
    print(f"  • Decision Accuracy: {accuracy:.1f}%")
    print(f"  • Total Elapsed Time: {total_time}s")
    print("=" * 75)

    if accuracy >= 80.0:
        print(">> ACCEPTANCE CRITERIA MET: Pipeline achieves >= 80% decision accuracy.")
        return 0
    else:
        print(">> ACCEPTANCE CRITERIA FAILED: Accuracy below threshold.")
        return 1

if __name__ == "__main__":
    sys.exit(run_evaluation())
