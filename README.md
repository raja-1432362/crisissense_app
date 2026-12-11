# CRISISSENSE // INDIA

> **Multilingual, Offline-First AI Emergency Triage & Disaster Coordination Platform for India**
>
> *Decision-support prototype — not a replacement for **112** or official emergency services. AI proposes; human operators retain full authority for verification, priority overrides, and referrals.*

[![Backend Tests](https://img.shields.io/badge/pytest-42%20passed-10b981?style=flat-square)](#verification)
[![Frontend](https://img.shields.io/badge/React%2018-TypeScript%20%2B%20Tailwind-AFDDFF?style=flat-square)](#tech-stack)
[![Backend](https://img.shields.io/badge/FastAPI-Python%203.12-009688?style=flat-square)](#tech-stack)
[![Database](https://img.shields.io/badge/MongoDB%20Atlas-SQLAlchemy-47A248?style=flat-square)](#tech-stack)
[![Auth](https://img.shields.io/badge/Firebase%20Auth-TOTP%20MFA-FFCA28?style=flat-square)](#security--governance-srs-v11)

**Live Deployment:**
- **Frontend (Vercel):** https://crisissense-app.vercel.app
- **Backend API (Render):** https://crisissense-api.onrender.com/docs

---

## Why CrisisSense?

During floods, cyclones, earthquakes, and urban emergencies across India, control rooms are flooded with **short, code-mixed, incomplete messages** in Bengali, Hindi, Banglish, and English—often sent over **2G/intermittent networks** without exact GPS coordinates.

**CrisisSense** converts noisy citizen reports into **structured, evidence-backed, human-verifiable incident records** without inventing coordinates, suppressing urgent reports, or allowing unreviewed AI downgrades.

---

## System Architecture

```mermaid
flowchart TB
  subgraph Client["Browser / Citizen PWA & Control Room (React 18 + Vite + Tailwind)"]
    HERO["/ Hero Landing<br/>Design System (#000 / #AFDDFF)"]
    PWA["/report Citizen PWA<br/>IndexedDB Outbox · Voice · TTS · 4 Languages"]
    CTRL["/control Incident Command<br/>KPI Strip · Copilot · SitRep · Simulate Night · SMS"]
    MAP["/map Situational Atlas<br/>OpenStreetMap + Live GPS + Nominatim India"]
    TRUST["/trust Governance Center<br/>Confusion Matrix · Simulator · Hash-Chained Audit"]
  end

  subgraph API["FastAPI Modular Monolith (Python 3.12)"]
    AUTH["Auth & RBAC<br/>Firebase Google SSO · TOTP MFA · 30m Sessions · Break-Glass"]
    GUARD["Pre-Pipeline Security Guard<br/>PII Masker (Phone/Aadhaar/UPI/Email) · 11-Pattern Injection Scan"]
    INGEST["Persist-First Ingestion<br/>Idempotent Receipt · JPEG EXIF Strip · Background Pipeline"]
    LOC["Grounded Location Resolver<br/>All-India Gazetteer · Reporter vs Incident Separation"]
    AI["Extractor & Prioritizer<br/>Gemini 2.5 Flash ⇄ 3-Failure Circuit Breaker + Rules Fallback"]
    OPS["Supervision & Governance<br/>Claim/Release · Four-Eyes Approvals · Handovers · Legal Hold"]
    CMD["Command Copilot · SitRep · Weather (Open-Meteo) · gTTS · SSE"]
  end

  subgraph Storage["Persistence & Cloud Services"]
    SQL[("SQLAlchemy<br/>PostgreSQL / SQLite")]
    MONGO[("MongoDB Atlas<br/>crisissense.reports")]
    GEMINI[["Google Gemini API<br/>gemini-2.5-flash"]]
    FB[["Firebase Auth<br/>ID Token Verification"]]
  end

  PWA -->|Offline Sync + Idempotency Key| INGEST
  CTRL & MAP & TRUST -->|Bearer JWT + Refresh Cookie| AUTH
  INGEST --> GUARD --> LOC --> AI --> OPS
  AI <-->|15s timeout + Schema Validation| GEMINI
  AUTH <-->|RS256 Verify| FB
  INGEST & OPS --> SQL
  INGEST -->|Real-time Mirror| MONGO
  CMD --> SQL
```

---

## Triage, Location & Four-Eyes Safety Flow

```mermaid
flowchart LR
  R["Citizen Report<br/>(Voice / Text / SMS)"] --> P["1. Persist First<br/>UUID + Receipt Token"]
  P --> G["2. Security Guard<br/>Mask PII + Flag Injection"]
  G --> L{"3. Location Role"}
  L -->|Reporting for Self| L1["GPS / Gazetteer Candidate"]
  L -->|Reporting for Other| L2["Reporter GPS Never Overwrites Incident"]
  G --> T["4. Deterministic Life-Safety Floor<br/>Trapped / Life-Threatening = CRITICAL"]
  T --> V["5. Evidence Verifier<br/>No Results = Unverified (Never False)"]
  V --> Q["6. Control Room Queue<br/>SLA: 15m / 1h / 4h / 12h"]
  Q -->|Downgrade Critical/High| FE["Four-Eyes Approval<br/>Requires 2nd Supervisor"]
```

---

## Key Capabilities

### 1. Citizen PWA (`/report`)
- **Offline-First Outbox:** Reports and audio blobs persist in **IndexedDB** before any network call, with truthful states (`Saved on this device` → `Waiting` → `Uploading` → `Received by server` → `Processing`).
- **4-Language Inclusion:** Instant switching across **English**, **বাংলা (Bengali)**, **Banglish**, and **हिन्दी (Hindi)** without losing typed input.
- **Voice & Accessibility:** Browser `MediaRecorder` audio capture + playback, Web Speech API live dictation (`en-IN`, `bn-IN`, `hi-IN`), and multilingual **Read Aloud** via server-side `/api/v1/tts` (`gTTS`) with `speechSynthesis` fallback.
- **Privacy & Citizen Self-Service:** One-tap guided hazard chips, **Low-data mode**, **Quick Exit** local wipe, inline **Check status**, control-room clarification replies, **"I am safe"** versioned updates, JSON data export, and per-report deletion (respecting legal holds).

### 2. Control Room (`/control`)
- **Live KPI Strip & Weather:** Real-time counts for `ACTIVE_QUEUE`, `CRITICAL_SLA_15M`, `NEEDS_VERIFY`, plus live **Open-Meteo** coastal/regional weather and **One-Click SitRep** generator.
- **AI Command Copilot:** Natural-language operational Q&A (`/api/v1/command/chat`) strictly grounded in live database state.
- **Simulate Night Replay:** 11-event scripted cyclone/high-tide timeline (`18:00 → 02:00 IST`) with `Step +1`, `Run Night`, and `Reset` (strictly segregated with `is_simulated=true`).
- **SMS Gateway Intake:** Ingests raw SMS alerts through the full PII-masking and triage pipeline.
- **Accountable Workflow:** Claim/release locks, optimistic concurrency (`version` checks), unified timeline, **Four-Eyes Approvals** for Critical/High downgrades, **Shift Handovers**, and **Resources** freshness tracking.

### 3. All-India Situational Map (`/map`)
- Interactive dark-mode **OpenStreetMap** (`Leaflet` with canvas rendering) covering all of India (`gazetteer.json` with 48+ major cities and coastal/disaster hubs).
- Distinguishes confirmed point pins from dashed approximate `radius_m` areas.
- Includes **`⌖ My GPS Location`** and **OpenStreetMap Nominatim** All-India city/village search.

### 4. Trust & Governance Center (`/trust`)
- **Disaster Scenario Simulator** & **Release Readiness Gate** (`critical_recall == 1.0`, `fabricated_locations == 0`, `false_duplicate_suggestions == 0`).
- **4×4 Priority Confusion Matrix** + per-language exact triage accuracy, PII leak count (`0`), injection bypass count (`0`), and p95 latency.
- **Tamper-Evident Audit Log:** Append-only SHA-256 hash-chained events with live chain verification.

### 5. Security & Governance (SRS v1.1)
- **Authentication:** **Firebase Google Sign-In**, invitation-only staff accounts, mandatory TOTP **MFA**, 10 single-use recovery codes, **30-minute sessions** with refresh-token rotation + reuse detection, step-up MFA, and **1-click Break-Glass** elevation for Administrators (who have no default read access to incident content).
- **Data Protection:** Server-side **PII masking** (Indian phone, Aadhaar, email, UPI, URL), 11-pattern multilingual prompt-injection scanner, **JPEG EXIF GPS stripping**, and legal-hold-aware retention.

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | React 18, TypeScript, Vite 5, Tailwind CSS 3, React Router, Lucide Icons, Leaflet |
| **Backend** | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic v2, Uvicorn |
| **Databases** | MongoDB Atlas (`pymongo`) + PostgreSQL / SQLite |
| **AI & Speech** | Google Gen AI SDK (`gemini-2.5-flash`) with 3-failure circuit breaker + `gTTS` + Web Speech API |
| **Auth** | Firebase Authentication (`google-auth` ID token verification) + TOTP + scrypt |
| **Testing & Lint** | Pytest (42 acceptance/unit tests), Ruff, TypeScript (`tsc`), Lighthouse |

---

## Repository Structure

```text
crisissense/
├── backend/
│   ├── app/
│   │   ├── api.py              # Core reports, locations, incidents, resources, audit, quality
│   │   ├── auth_routes.py      # Firebase SSO, login, MFA, refresh rotation, invitations, break-glass
│   │   ├── command_routes.py   # SSE stream, AI Command Copilot, SitRep, Weather, SMS Gateway
│   │   ├── ops_routes.py       # Claim/release, four-eyes, clarifications, handovers, TTS, privacy
│   │   ├── mongo_store.py      # MongoDB Atlas connection & real-time document mirroring
│   │   ├── models.py           # SQLAlchemy ORM models (SRS v1.1 Section 23)
│   │   └── services/           # extractor, priority, location, dedupe, verification, security_guard, night_sim, trust_eval
│   └── tests/                  # 42 automated tests (SRS Scenarios 1-30 + Promptwars + Firebase)
├── frontend/
│   ├── src/
│   │   ├── pages/              # LandingPage, ReportPage, ControlPage, MapPage, TrustPage
│   │   ├── components/         # TopNav, GridLines, PageShell, StaffLoginCard
│   │   └── lib/                # api.ts (30m session + refresh), firebase.ts, outbox.ts, i18n.ts
│   └── vercel.json             # Vercel SPA routing
├── data/                       # All-India gazetteer, safety guidance, known misinformation seed
├── Dockerfile                  # Multi-stage Docker build (React + FastAPI)
└── render.yaml                 # Render Blueprint configuration
```

---

## Quick Start (Local)

### 1. Configure Environment
Copy `.env.example` to `.env` at the project root:
```env
SECRET_KEY=replace-with-a-long-random-secret-key
CRISISSENSE_DEMO=0
MONGO_URI=mongodb+srv://<user>:<password>@<cluster>.mongodb.net/
MONGO_DB=crisissense
FIREBASE_PROJECT_ID=your-firebase-project-id
GEMINI_API_KEY=your-gemini-api-key
BOOTSTRAP_ADMINS=admin@example.com:StrongPassphrase12
```

And `frontend/.env` for Vite:
```env
VITE_FIREBASE_API_KEY=...
VITE_FIREBASE_AUTH_DOMAIN=...
VITE_FIREBASE_PROJECT_ID=...
VITE_FIREBASE_APP_ID=...
```

### 2. Build Frontend & Run Backend
```powershell
# Build React app
cd frontend
npm install
npm run build

# Run FastAPI server
cd ..\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080
```
Open **http://localhost:8080/** (API docs at **http://localhost:8080/docs**).

---

## Verification

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q      # 42 passed
.\.venv\Scripts\python.exe -m ruff check .    # All checks passed
```

- **Automated Backend Suite:** `42 passed` covering SRS v1.0 & v1.1 Acceptance Scenarios (`1–30`), PII masking, prompt-injection defense, Simulate Night, Trust evaluation, and Firebase token verification.
- **Lighthouse Audit (Vercel):** `100` Accessibility · `100` SEO · `96–100` Best Practices · `94` Performance (`/report`).

---

## Operational Safety Notice

This software is an engineering and hackathon prototype. It is **not** certified for live emergency dispatch. Production deployment requires field usability testing, native-speaker translation sign-off, domain-approved triage thresholds, and formal agreements with Indian disaster-response authorities.
