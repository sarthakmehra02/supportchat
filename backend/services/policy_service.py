from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional
from backend.db.supabase_client import db_manager

class PolicyEngine:
    @staticmethod
    def evaluate_product_relevance(product_name: str, defect_description: str, product_category: str = "") -> Dict[str, Any]:
        """
        Validates if the reported defect makes logical sense for the product category.
        For example: 'expired' or 'bad taste' makes sense for Food, but NOT for Electronics (e.g. Headphones/Monitor).
        'bluetooth issue' makes sense for Electronics, but NOT for Food/Snacks.
        """
        defect_lower = (defect_description or "").lower()
        prod_lower = (product_name or "").lower()
        cat_lower = (product_category or "").lower()

        # Keyword sets
        food_defect_keywords = {"expired", "expiry", "stale", "rancid", "tastes bad", "taste", "spoiled", "mouldy", "mold", "rotten", "edible", "flavor", "flavour", "smells rotten"}
        electronics_defect_keywords = {"bluetooth", "battery", "charging", "volume", "screen", "pixel", "firmware", "headphone", "audio", "wire", "cable", "power button"}

        is_food = any(w in cat_lower or w in prod_lower for w in ["food", "snack", "chocolate", "peanut", "candy", "protein", "drink", "beverage", "nutrition"])
        is_electronics = any(w in cat_lower or w in prod_lower for w in ["electronics", "headphone", "headset", "monitor", "keyboard", "watch", "camera", "tv", "display", "laptop", "phone"])

        # Check Illogical Mismatch 1: Food defect reported for Electronics product
        if is_electronics and any(kw in defect_lower for kw in food_defect_keywords):
            matched_kw = [kw for kw in food_defect_keywords if kw in defect_lower][0]
            return {
                "valid": False,
                "reason": f"Illogical defect: Food defect '{matched_kw}' is invalid for Electronics ({product_name})."
            }

        # Check Illogical Mismatch 2: Electronics defect reported for Food product
        if is_food and any(kw in defect_lower for kw in electronics_defect_keywords):
            matched_kw = [kw for kw in electronics_defect_keywords if kw in defect_lower][0]
            return {
                "valid": False,
                "reason": f"Illogical defect: Electronics defect '{matched_kw}' is invalid for Food product ({product_name})."
            }

        return {
            "valid": True,
            "reason": "Defect is semantically relevant to product category."
        }

    @staticmethod
    def evaluate_claim(
        customer_id: str,
        defect_description: str,
        claimed_amount: float = 0.0,
        purchase_date: datetime = None,
        product_name: str = "",
        product_category: str = ""
    ) -> Dict[str, Any]:
        """
        Executes deterministic Python policy engine checks.
        """
        policies = db_manager.get_policies()

        max_days = int(policies.get("max_refund_days") or policies.get("refund_window_days") or 30)
        max_amount = float(policies.get("max_refund_amount", 40000))

        # Fallback keyword stems — covers both exact and morphological variants
        # e.g. "crack" matches "cracked", "hairline crack", "cracking"
        FALLBACK_STEMS = [
            "broken", "damage", "missing", "wrong", "defect", "crack",
            "leak", "fault", "expir", "contaminat", "mould", "mold",
            "rancid", "stale", "seal", "torn", "tear", "dent", "shatter",
            "snapped", "burn", "loose", "corrode", "rust", "scratch"
        ]
        raw_keywords = policies.get(
            "eligible_defects",
            "broken,damaged,missing,wrong,defective,cracked,leaked,faulty,expired,contaminated,mouldy,mold,rancid,stale,crack,tear,dent"
        )
        db_keywords = [k.strip().lower() for k in raw_keywords.split(",") if k.strip()]
        # Merge DB keywords with fallback stems (deduplicated)
        all_stems = list(dict.fromkeys(FALLBACK_STEMS + db_keywords))

        results = {}

        # Check 1: Refund Window Check
        now_utc = datetime.now(timezone.utc)
        if isinstance(purchase_date, str):
            try:
                purchase_date = datetime.fromisoformat(purchase_date.replace('Z', '+00:00'))
            except ValueError:
                # Invalid supplied dates must not silently become today's date.
                results['within_refund_window'] = False
                results['days_since_purchase'] = None
                results['max_allowed_days'] = max_days
                results['valid_defect'] = False
                results['all_non_amount_checks_passed'] = False
                results['auto_approval_allowed'] = False
                results['all_passed'] = False
                return results
        if not purchase_date:
            purchase_date = now_utc
        elif purchase_date.tzinfo is None:
            purchase_date = purchase_date.replace(tzinfo=timezone.utc)
        
        days_since_purchase = (now_utc - purchase_date).days
        results["within_refund_window"] = (days_since_purchase <= max_days)
        results["days_since_purchase"] = days_since_purchase
        results["max_allowed_days"] = max_days

        # Check 2: Valid Defect Type Keyword Check (stem matching)
        # Each stem can match as: exact word, word prefix, or contained substring
        defect_lower = (defect_description or "").lower()
        results["valid_defect"] = any(stem in defect_lower for stem in all_stems)
        results["matched_defect_keywords"] = [s for s in all_stems if s in defect_lower]

        # Check 3: Product-Defect Semantic Relevance Check
        relevance_res = PolicyEngine.evaluate_product_relevance(product_name, defect_description, product_category)
        results["product_relevance_valid"] = relevance_res["valid"]
        results["product_relevance_reason"] = relevance_res["reason"]

        # Check 4: Claim History Abuse Check
        abuse_limit = int(policies.get("repeat_claim_abuse_limit", 3))
        prior_approved_claims = db_manager.get_customer_approved_claims_count(customer_id)
        results["not_repeat_abuser"] = (prior_approved_claims < abuse_limit)
        results["prior_approved_claims"] = prior_approved_claims
        results["abuse_claim_limit"] = abuse_limit

        # Check 5: Refund Amount Within Limit Check
        effective_amount = float(claimed_amount) if claimed_amount is not None else 0.0
        results["within_refund_limit"] = (effective_amount <= max_amount)
        results["claimed_amount"] = effective_amount
        results["max_allowed_amount"] = max_amount

        # Low-Value Instant Refund Evaluation
        low_val_threshold = float(policies.get("low_value_auto_refund_threshold", 400.0))
        max_claims_for_auto = int(policies.get("max_allowed_claims_for_auto_refund", 2))
        results["low_value_threshold"] = low_val_threshold
        results["max_allowed_claims_for_auto_refund"] = max_claims_for_auto
        results["is_low_value"] = (effective_amount <= low_val_threshold)
        results["claim_history_good_for_auto_refund"] = (prior_approved_claims <= max_claims_for_auto)

        # Keep the automated refund ceiling separate from the other policy
        # checks. It limits automatic approvals; it is not a reason to avoid
        # rejecting claims when the evidence independently supports rejection.
        results["all_non_amount_checks_passed"] = all([
            results["within_refund_window"],
            results["valid_defect"],
            results["product_relevance_valid"],
            results["not_repeat_abuser"]
        ])
        results["auto_approval_allowed"] = (
            results["all_non_amount_checks_passed"]
            and results["within_refund_limit"]
        )

        # Overall Policy Status remains available for UI/checklist display.
        results["all_passed"] = results["auto_approval_allowed"]

        return results

policy_engine = PolicyEngine()
