# Claims Support Platform v2 — Implementation Task Checklist

Legend: `X` = Done · `-` = In Progress · ` ` = Not Started

---

## 📌 Phase 0: Cleanup & Security Hygiene
- [X] **0.1 Secrets Purge**: Remove all hardcoded keys from `.env.example`, `backend/.env.example`, `backend/config.py`.
- [X] **0.2 Fallbacks Removal**: Remove SQLite fallback, mock agent token, default agent email bypass, Unsplash placeholder.
- [X] **0.3 Repository Hygiene**: `.gitignore` excludes `.env`, `username_and_password.txt`, `*.db`, build caches.
- [X] **0.4 Config Validation**: Startup check in `backend/config.py` validates env and prints key rotation warning.
- [X] **0.5 CORS Restriction**: FastAPI CORS origins strictly restricted to configured `CORS_ORIGINS`.
- [X] **0.6 Model Verification Script**: `scripts/check_models.py` verifies live NVIDIA NIM models.

---

## 📌 Phase 1: Supabase Schema, RLS, Storage & Seed Data
- [X] **1.1 Core Database Migration**: `supabase/migrations/20260929000001_initial_schema.sql` — 13 tables with RLS on every table.
- [X] **1.2 Storage Migration**: `supabase/migrations/20260929000002_storage_setup.sql` — `product-images` (public) + `claim-evidence` (private signed URLs).
- [X] **1.3 Supabase-Only Database Manager**: `backend/db/supabase_client.py` with audit logging and AI call logging.
- [X] **1.4 Seed Script**: `scripts/seed.py` — 8 test accounts, 20 catalog products in INR, demo orders per persona.
- [X] **1.5 Reference Images Pipeline**: 60 verified reference photos (3/product) with SHA-256 + pHash in `seed/product_images/`.

---

## 📌 Phase 2: Authentication & Role Guards
- [X] **2.1 JWT Verification Dependency**: `backend/auth/deps.py` — `get_current_user` with Supabase JWT, profiles lookup, is_active check.
- [X] **2.2 Server-Side Role Enforcement**: `require_role(['customer', 'agent', 'admin'])` FastAPI dependency.
- [X] **2.3 Admin Agent Invitations**: `POST /api/admin/agents/invite` and `POST /api/admin/agents/create-with-password`.
- [X] **2.4 Agent Management APIs**: Deactivate/reactivate, resend invite, all logged to `audit_log`.
- [X] **2.5 Backend Lint Fix**: Re-import `session_store` in `backend/main.py` (fixes NameError at lines 91 & 131).
- [X] **2.6 Env Files**: Separate `frontend/.env` (Vercel), `backend/.env` (Python server), root `.env` created.

---

## 📌 Phase 3: Frontend — Professional UI via Lovable
- [X] **3.1 Lovable Project Creation**: ClaimsPro built on Lovable (`8ccad8bc-c702-404b-86f3-ac6c82a136bf`) — preview at https://id-preview--8ccad8bc-c702-404b-86f3-ac6c82a136bf.lovable.app
- [X] **3.2 Auth Pages**: `/login` (quick-fill demo buttons), `/signup`, `/accept-invite` — Supabase auth integrated.
- [X] **3.3 Customer Orders Page (`/orders`)**: Card grid, INR formatting, status badges, return window pills, Report a Problem CTA.
- [X] **3.4 Customer Order Detail (`/orders/:id`)**: Delivery timeline, line items, Report a Problem card.
- [X] **3.5 Customer Claims Pages (`/claims`, `/claims/:id`)**: Status stepper, evidence viewer, agent notes.
- [X] **3.6 Agent Portal (`/agent`)**: Sidebar nav, Tabs (Unassigned / My Cases / Awaiting / Resolved), claims table.
- [X] **3.7 Agent Case View (`/agent/claims/:id`)**: 60/40 split — evidence left, AI decision + action controls right.
- [X] **3.8 Admin Dashboard (`/admin`)**: Stat cards, Recharts donut + line charts, recent claims table.
- [X] **3.9 Admin Agent Management (`/admin/agents`)**: Agent table, invite modal, status toggle.
- [X] **3.10 Local Frontend Ledger Redesign**: Replaced generic dark SaaS look with Insurance Case File / Ledger design system (Fraunces + Inter + IBM Plex Mono, flat hairline cards, 6px radius, no gradients/shadows, verified with `npm run build`).
- [-] **3.11 Connect Supabase (Lovable)**: CORS updated in `backend/.env`. Add VITE_SUPABASE_URL + VITE_SUPABASE_ANON_KEY in Lovable editor settings (workspace out of credits for MCP API).

---

## 📌 Phase 4: Verification Pipeline
- [X] **4.1 Layer 0 Deterministic Policy Engine**: `backend/services/policy_service.py` — refund window, defect keyword check, product-defect semantic relevance, abuse history, amount cap.
- [X] **4.2 Layer 1 Image Forensics**: `backend/services/image_forensics.py` — magic-byte validation, SHA-256 & pHash, EXIF check, AI-generator metadata scan.
- [X] **4.3 Defect Taxonomy**: `backend/services/defect_taxonomy.py` — visual vs functional defects, damage type codes, `requires_photo` flag.
- [X] **4.4 Layer 2 Anti-Hallucination VLM**: `backend/services/vision_service.py` — Llama 3.2 Vision via NVIDIA NIM, closed-set Call A/B/C, two-pass, strict Pydantic parse, fail-closed UNKNOWN, logs to `ai_call_logs`.
- [X] **4.5 Layer 3 Sightengine**: `backend/services/sightengine_service.py` — advisory AI-generation score, graceful degradation to UNKNOWN on rate-limit.
- [X] **4.6 Layer 4 Product Identity**: `backend/services/product_identity.py` — pHash catalog reference match, brand & category cross-check.
- [X] **4.7 Decision Matrix**: `backend/services/fraud_detection.py` — AUTO_APPROVE | AUTO_REJECT | IN_REVIEW with weighted fraud score and reason codes.
- [X] **4.8 Evaluation Harness**: `tests/vision_eval/labels.csv` (TC01–TC06), `scripts/run_eval.py` — UnicodeEncodeError fixed, ASCII PASS/FAIL output.
- [X] **4.9 RLS Fix**: `supabase/migrations/20260929000003_rls_service_role_fix.sql` — INSERT policies for `ai_call_logs` and `audit_log`.

---

## 📌 Phase 5: Chatbot & Live Agent Handover
- [X] **5.1 Chat FSM**: `backend/services/chat_fsm.py` — GREETING → SELECT_ITEM → COLLECT_DEFECT → REQUEST_PHOTO → VERIFYING → RESOLUTION / ESCALATED.
- [X] **5.2 Per-Turn LLM Extraction**: `backend/services/llm_service.py` — Structured JSON (`intent`, `entities`, `reply`) with robust deterministic fallback.
- [X] **5.3 Grounded Policy Q&A**: `answer_policy_question` in `backend/services/llm_service.py` with prompt-injection defense and policy rule grounding.
- [X] **5.4 Floating Chat Widget**: `frontend/src/components/FloatingChatWidget.jsx` — Ledger styling, state progress, quick replies, item pre-binding, photo upload.
- [X] **5.5 Live Agent Handover**: Mode switch to `human`, AI handover brief generation, live bidirectional messaging via `/api/chat/agent-message` and `AgentPortal.jsx`.

---

## 📌 Phase 6: Agent Portal, Admin Portal & Analytics
- [X] **6.1 Agent Claim Queue**: Realtime tabs, atomic locking, filter by `status`, 8s polling + live transcript polling.
- [X] **6.2 Agent Case View**: Split layout — customer evidence + forensics left, policy check + live chat + adjudication right.
- [X] **6.3 Admin Analytics**: Recharts — defect distribution (pie), fraud score (bar), status breakdown (bar), SLA metrics.
- [X] **6.4 Admin Agent Management**: Directory table, invite modal (email + name), active/inactive toggle with audit log.
- [X] **6.5 Admin Product Catalog CRUD**: Paginated table + add-product form with live feedback.
- [X] **6.6 Admin Policy Editor**: Inline threshold editing with `group-hover` reveal, save confirmation, full audit trail.
- [X] **6.7 Admin Audit Log & AI Quality**: Searchable audit trail, per-model AI telemetry cards + raw call log table.
- [X] **6.8 Admin Portal Routing**: `AdminPortal.jsx` created with sidebar nav, wired into `App.jsx` at `/admin/*`.
- [X] **6.9 API Service Layer & Auth Fix**: `api.js` extended with all 9 admin endpoint methods with live Bearer token headers, eliminating 401 unauthenticated errors.
- [X] **6.10 Single Widget Architecture**: Created dedicated `CustomerOrders.jsx` portal (`/orders`, `/claims`) with return window eligibility pills; suppressed duplicate floating chat on dedicated chat pages.
- [X] **6.11 Dedicated Return / Claim Modal Window**: Replaced inline chat with `ReturnClaimModal.jsx` modal dialog when clicking "Report Issue / Claim" from orders, featuring claim step timeline, photo upload, and instant verification state transitions.
- [X] **6.12 Clean Portal Separation**: Removed `FloatingChatWidget` entirely from Admin and Agent portals in `AppLayout` to prevent visual clutter and confusion.
- [X] **6.13 Admin Portal Deep-Link Routing**: Refactored `AdminPortal.jsx` and `Header.jsx` to synchronize navigation tabs via `?section=` query params (`analytics`, `agents`, `products`, `policies`, `audit`, `ai-quality`) preserving browser history and direct bookmarking.

---

## 📌 Phase 7: Hardening & Documentation
- [X] **7.1 Security Hardening**: Magic byte verification, max 8 MB uploads, rate limiting, directory traversal sanitization verified with `tests/test_security_hardening.py`.
- [X] **7.2 End-to-End Persona Test**: Comprehensive automated test suite (`tests/test_all_personas.py`) verified Customer, Support Agent, and Admin workflows with 100% pass rate.
- [X] **7.3 Comprehensive README**: Architecture diagrams (Mermaid), setup guide, 5-layer verification pipeline specification, test personas reference, evaluation harness guide.
- [X] **7.4 Verification Runs**: 100% test pass rate confirmed across both `tests/test_all_personas.py` and `tests/test_security_hardening.py` on live running servers (Backend: `:8000`, Frontend: `:5174`).

