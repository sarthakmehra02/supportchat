# Claims Support Platform (AI-Powered Refund & Fraud Detection)

A full-stack, enterprise-grade automated claims and return resolution platform built for modern commerce. The system features a **multi-turn finite state machine (FSM)** conversational assistant, a **5-layer fraud verification and defect inspection pipeline**, a human-agent escalation workbench, a comprehensive administrator operations portal, and a tactile **Insurance Case File / Ledger** design system.

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    subgraph Client Layer ["Client Applications (Vite React + Tailwind)"]
        CP["Customer Orders & Claims Portal (/orders, /claims)"]
        CW["Floating Claims Widget (FSM Assistant)"]
        AP["Support Agent Workbench (/agent)"]
        AD["Admin Console & Telemetry (/admin)"]
    end

    subgraph API Layer ["FastAPI Backend (Port 8001)"]
        RL["Rate Limiting Middleware (120 req/min)"]
        AUTH["Role-Based Access Control (JWT / Dev Tokens)"]
        FSM["Chat Finite State Machine (/api/chat)"]
        AQ["Agent Claim Queue (/api/agent)"]
        AM["Admin Operations & Telemetry (/api/admin)"]
    end

    subgraph Pipeline ["5-Layer Verification Pipeline"]
        L0["Layer 0: Deterministic Policy Engine (Return window, Keyword check, Abuse limits)"]
        L1["Layer 1: Image Forensics (Magic-bytes, SHA-256, pHash, EXIF tags, AI-meta scan)"]
        L2["Layer 2: Vision VLM (Llama 3.2 11B Vision via NVIDIA NIM)"]
        L3["Layer 3: Sightengine (Multi-account AI generation detection pool)"]
        L4["Layer 4: Product Identity (Catalog pHash, Category & Brand cross-check)"]
        DM["Decision Matrix (AUTO_APPROVE | AUTO_REJECT | IN_REVIEW)"]
    end

    subgraph Storage ["Persistence & State Layer"]
        DB["Supabase PostgreSQL (Profiles, Orders, Products, Claims, Audit)"]
        MEM["In-Memory Synchronized Store (Zero-config offline fallback)"]
    end

    CP --> RL
    CW --> RL
    AP --> RL
    AD --> RL
    RL --> AUTH
    AUTH --> FSM
    AUTH --> AQ
    AUTH --> AM

    FSM --> L0 --> L1 --> L2 --> L3 --> L4 --> DM
    DM --> DB
    DM --> MEM
    AQ --> DB
    AM --> DB
```

---

## 👥 Seeded Test Personas & Scenarios

The system includes pre-configured personas ready for end-to-end evaluation:

| Email | Password | Role | Test Scenario & Behavioral Expectations |
| :--- | :--- | :--- | :--- |
| `admin@example.com` | `Test@1234!` | `admin` | Real-time analytics, SLA metrics, agent directory toggles, policy editor with audit trail, product catalog CRUD, AI telemetry. |
| `agent1@example.com` | `Test@1234!` | `agent` | Queue inspection, case locking, evidence & EXIF radar inspection, live bidirectional chat, claim adjudication. |
| `agent2@example.com` | `Test@1234!` | `agent` | Senior specialist queue locking, claim reassignment, and policy exception escalation. |
| `customer1@example.com` | `Test@1234!` | `customer` | 7 active orders (Sony XM5, Reese's, Apple Watch, etc.). Within return window (`can_claim: true`). |
| `customer2@example.com` | `Test@1234!` | `customer` | Order delivered 45 days ago. Deterministic policy engine auto-rejects outside 30-day return window. |
| `customer3@example.com` | `Test@1234!` | `customer` | Prior approved claims abuse rule (&ge; 3 approved claims in 90 days). Automatically routes to human review. |
| `customer4@example.com` | `Test@1234!` | `customer` | High-value single order above auto-approval limit (&gt; ₹40,000 cap). Always escalates to specialist review. |
| `customer5@example.com` | `Test@1234!` | `customer` | Brand new customer with 0 past purchases for testing empty-state UI handling. |

---

## 🔬 5-Layer Verification Pipeline

```mermaid
sequenceDiagram
    autonumber
    actor Customer
    participant FSM as Chat FSM
    participant L0 as Layer 0: Policy
    participant L1 as Layer 1: Forensics
    participant L2 as Layer 2: NIM Vision
    participant L3 as Layer 3: Sightengine
    participant L4 as Layer 4: Catalog
    participant Matrix as Decision Matrix

    Customer->>FSM: Submits claim details & defect photo
    FSM->>L0: Check return window, defect keyword, abuse limit, amount cap
    alt Fails Hard Policy (e.g. > 30 days)
        L0-->>Matrix: Deterministic AUTO_REJECT
    else Passes Policy
        FSM->>L1: Validate magic bytes, EXIF, SHA-256, pHash, AI metadata
        FSM->>L2: 2-Pass Llama 3.2 Vision VLM inspection (Texture, Lighting, Physics)
        FSM->>L3: Sightengine AI synthesis analysis (Round-robin pool)
        FSM->>L4: Catalog reference image pHash similarity
        L1 & L2 & L3 & L4-->>Matrix: Aggregate Fraud Score (0-100) & Reason Flags
        alt Score <= 30
            Matrix-->>Customer: AUTO_APPROVE (Instant refund confirmation)
        else Score >= 75
            Matrix-->>Customer: AUTO_REJECT (Policy violation)
        else 31 <= Score <= 74
            Matrix-->>Customer: IN_REVIEW / ESCALATED (Transfers to Agent Queue)
        end
    end
```

1. **Layer 0 — Deterministic Policy Engine**: Validates eligibility without LLM hallucination risk (order date &le; 30 days, semantic defect keywords, customer abuse history &lt; 3 prior claims, amount &le; ₹40,000).
2. **Layer 1 — Image Forensics**: Verifies file magic bytes (JPEG/PNG/WebP), cryptographic SHA-256, perceptual hash (pHash), EXIF camera hardware tags, GPS presence, and AI text chunk signatures.
3. **Layer 2 — NVIDIA NIM Vision Forensics**: Runs Llama 3.2 11B Vision Instruct via two-pass closed-set JSON schema to grade natural grain, lighting consistency, edge physics, and defect authenticity.
4. **Layer 3 — Sightengine Pool**: Evaluates synthetic AI image generation probabilities across a multi-account failover pool.
5. **Layer 4 — Product Identity**: Compares submitted evidence against known catalog reference images via Hamming distance perceptual hashing.
6. **Decision Matrix**: Computes weighted fraud score and applies automated routing:
   - `0 - 30`: **AUTO_APPROVE**
   - `31 - 74`: **IN_REVIEW** (Transfers to live agent queue)
   - `75 - 100`: **AUTO_REJECT**

---

## 🎨 Design System: Insurance Case File / Ledger

Built with a tactile, document-oriented aesthetic:
- **Color Palette**:
  - `paper`: `#F7F5F0` (warm document ground)
  - `surface`: `#FFFFFF` (card surfaces)
  - `ink`: `#1C2321` (primary text)
  - `slate`: `#5B6563` (secondary text)
  - `verify-teal`: `#1F6F64` (approvals & verified status)
  - `claim-rust`: `#A8491F` (escalations & rejections)
  - `agent-blue`: `#3A4F66` (specialist badges)
- **Typography**:
  - Headers: **Fraunces** (authoritative optical serif)
  - Body: **Inter** (clean screen typography)
  - Metadata / SKUs / Currency: **IBM Plex Mono**
- **Geometry**: Hairline borders (`border-slate-border`), 6px card radius, flat surfaces (no artificial drop-shadows or gradients).

---

## 🚀 Getting Started

### 1. Prerequisites
- Python 3.10+
- Node.js 22.12+ and npm

### 2. Backend Setup
```bash
# Clone repository and navigate to root
cd "Support chat"

# Install Python dependencies
pip install fastapi uvicorn pydantic pydantic-settings pillow imagehash requests exifread supabase pyjwt python-multipart

# Create private local config files from the committed templates:
# PowerShell: Copy-Item backend/.env.example backend/.env; Copy-Item frontend/.env.example frontend/.env
# macOS/Linux: cp backend/.env.example backend/.env && cp frontend/.env.example frontend/.env
# Fill backend/.env with your Supabase URL, anon key, and service-role key.
# Fill frontend/.env with the Supabase URL and anon key only; never put service-role or NVIDIA keys there.
# Add NVIDIA_NIM_API_KEY to backend/.env to enable AI features.
# Leave Sightengine fields blank; this project does not need them for startup.
# These local .env files are ignored by Git; do not commit or upload them.

# Run FastAPI backend server (Port 8001)
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8001 --reload
```

### 3. Frontend Setup
```bash
# In a separate terminal
cd frontend

# Install Node dependencies
npm ci

# Start Vite React development server (Port 5173)
npm run dev
```

Visit `http://localhost:5173` to access the application.

### Local data and health

The API uses Supabase for its relational database and private evidence storage. If the Supabase client is unavailable, the backend can start in a limited mode with in-memory sessions and demo data. Claims in that mode may be mirrored to a local JSON file. `seed_db.py` creates a standalone SQLite seed database for older scripts. The running API does not read it.

`GET /` reports that the process is alive. `GET /ready` probes the Supabase policy table and returns HTTP 503 when the database is unavailable.

### Deployment routing

The Vercel frontend proxies HTTP API and catalog requests to Render. The browser UI uses authenticated HTTP for claims chat. WebSocket clients connect directly to `wss://claimspro-api.onrender.com/ws/chat/{session_id}` using the `Authorization: Bearer <access_token>` handshake header. Create the session through `POST /api/chat/start` first and connect as its owner. The local Vite server proxies the same path to the local backend.

### Local startup

Use `python -m scripts.run_dev` to start the API on `http://127.0.0.1:8001` and Vite on `http://127.0.0.1:5173`. Use `--backend-port` to choose an alternate API port. The runner passes the selected address to Vite.

Use verified Supabase sessions for the hosted app. For local test personas without Supabase, bind the backend to loopback, leave `SUPABASE_URL` empty, and set `ALLOW_DEV_AUTH=true`, a private `DEV_AUTH_PASSWORD`, and `VITE_ALLOW_DEV_AUTH=true`. Use the configured password with a seeded email such as `admin@example.com`, `agent1@example.com`, or `customer1@example.com`. Production browser builds disable this mode.

---

## 🧪 Testing & Evaluation Harness

The codebase includes comprehensive verification suites:

### 1. End-to-End Persona Verification (Customer, Agent, Admin)
Executes realistic flows across all 3 user roles:
```bash
python tests/test_all_personas.py
```
- **Customer**: Retrieves orders, verifies refund countdowns, starts claim, submits defect description, uploads photo evidence.
- **Support Agent**: Inspects queue, locks case, reviews evidence & EXIF radar, sends live specialist message, approves refund.
- **Administrator**: Fetches real analytics, lists agents, toggles active status, updates policy thresholds, creates catalog product, reviews immutable audit trail.

### 2. Security Hardening Suite
Verifies payload constraints, magic-bytes, and rate limiting:
```bash
python tests/test_security_hardening.py
```
- Rejection of corrupt / disguised files via magic bytes (HTTP 400).
- Rejection of oversized payloads &gt; 8 MB (HTTP 413).
- Path traversal sanitization (HTTP 400).
- Rate-limiting sliding window throughput.

### 3. Vision Forensics Benchmark Harness
Evaluates anti-hallucination accuracy on curated test cases:
```bash
python scripts/run_eval.py
```

---

## 🔒 Security & Data Integrity
- **Magic-Byte File Format Verification**: Uploaded evidence must have valid binary headers (`\xFF\xD8\xFF`, `\x89PNG`, `RIFF...WEBP`). Disguised executables or scripts are rejected.
- **Maximum Upload Cap**: Enforces an 8 MB strict ceiling on binary uploads.
- **Sliding-Window Rate Limiting**: Enforces 120 requests/minute per client IP to safeguard LLM and vision inference budgets.
- **Immutable Audit Logging**: Every administrative policy change, agent adjudication, product addition, and status toggle is cryptographically committed with actor timestamp and before/after state diffs.
- **Fail-Closed Fallback**: Vision models degrade to `UNKNOWN` on network timeout or low-confidence inference rather than hallucinating approvals.
