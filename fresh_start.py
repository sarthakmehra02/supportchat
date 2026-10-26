"""
fresh_start.py - Reset Claims Queue & Active Chat Sessions

Clears all claims, chat sessions, and agent locks from the backend and database,
providing a completely fresh slate for demos and testing.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment
for p in [Path(__file__).parent / ".env", Path(__file__).parent / "backend" / ".env"]:
    if p.exists():
        load_dotenv(dotenv_path=p, override=False)

# Add root directory to python path
sys.path.insert(0, str(Path(__file__).parent))

from backend.db.supabase_client import db_manager
from backend.services.redis_service import session_store
from backend.routers.agent import CLAIM_LOCKS

def run_fresh_start():
    print("=" * 60)
    print("  CLAIMS SUPPORT PLATFORM - FRESH START")
    print("=" * 60)

    # 1. Clear database claims
    print("[1/3] Clearing claims from database & in-memory cache...")
    db_manager.clear_all_claims()

    # 2. Clear customer sessions
    print("[2/3] Resetting active customer chat sessions...")
    session_store.clear_all_sessions()

    # 3. Clear active locks
    print("[3/3] Releasing specialist locks...")
    CLAIM_LOCKS.clear()

    # 4. Record audit log
    db_manager.record_audit_log(
        actor_id=None,
        actor_role="admin",
        action="FRESH_START_QUEUE_RESET",
        entity_type="system",
        entity_id="global_claims_queue",
        after={"status": "cleared", "claims_count": 0}
    )

    print("\n[SUCCESS] Fresh start complete! Claims queue and sessions reset to 0.")
    print("You can now start new customer claims cleanly from the UI.\n")

if __name__ == "__main__":
    run_fresh_start()
