# 🔎 Lost & Found Detective

**Lost & Found Detective** is a multi-agent AI campus platform that matches lost-item reports with found-item submissions using multimodal vision analysis, weighted 5-signal forensic scoring, privacy-preserving ownership verification, real-time WebSocket agent telemetry, and QR-verified safe handovers.

- **Live App (Vercel Frontend):** https://hackathon-eta-rouge-34.vercel.app
- **Live API & WebSocket (Render Backend):** https://lost-found-detective-7xxi.onrender.com
- **GitHub Repository:** https://github.com/jsrikanth032007-cell/lost-found-detective

---

## Architecture

```mermaid
flowchart TB
    User["Campus User / Staff (React + Vite + Tailwind Case Board)"]
    WS["WebSocket /ws/agents (Live Agent Timeline)"]
    API["FastAPI + SQLAlchemy (SQLite)"]
    Orch["6. Orchestrator (Async State Machine + Retries)"]

    subgraph Agents["Multi-Agent Pipeline (Typed Pydantic v2 Contracts)"]
        A1["1. Intake Agent\nGemini Vision OCR, PII Redaction, Embeddings"]
        A2["2. Matcher Agent\n0.35 Text + 0.25 Vision + 0.20 Zone Graph + 0.10 Time + 0.10 Category"]
        A3["3. Verifier Agent\n3 Private Qs + Finder Secret Q, Fuzzy+Semantic Grade, 3-Attempt Limit"]
        A4["4. Notifier Agent\nIn-App + SMTP Mock + Telegram Alerts (Masked PII)"]
        A5["5. Handover Agent\nSVG QR Pass + Safe Security Desk + Audit Log"]
    end

    AI["Gemini API (google-genai)\nor Deterministic Offline Mock Fallback"]

    User <-->|"REST / Multipart Upload"| API
    Orch -->|"Live Step Events"| WS
    WS --> User
    API --> Orch
    Orch --> A1 --> A2 --> A3 --> A4 --> A5
    A1 & A2 & A3 --> AI
```

---

## 3-Command Setup

> Works out-of-the-box **without** an API key (deterministic mock mode), or add `GEMINI_API_KEY` to `.env` for live Gemini Vision + Embeddings + Semantic Grading.

```bash
# 1. Configure environment & install backend dependencies
cp .env.example .env && python -m venv .venv && .\.venv\Scripts\pip install -r backend\requirements.txt

# 2. Install frontend dependencies & start FastAPI backend (Terminal 1)
cd frontend && npm install && cd .. && .\.venv\Scripts\uvicorn app.main:app --app-dir backend --reload --port 8000

# 3. Start React Detective Case Board UI (Terminal 2)
cd frontend && npm run dev
```

Open **http://localhost:5173** in your browser.

### Running Tests

```bash
.\.venv\Scripts\pytest backend/tests -v
```

---

## Repository Structure

```text
├── .env.example
├── README.md
├── backend/
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py              # FastAPI app, WebSocket /ws/agents, static uploads
│   │   ├── config.py            # Environment config & thresholds
│   │   ├── database.py          # SQLAlchemy SQLite setup
│   │   ├── models.py            # ORM models (Items, Matches, Verification, Handover, Audit, Trace)
│   │   ├── schemas.py           # Pydantic v2 typed agent I/O & REST schemas
│   │   ├── campus_graph.py      # 10-zone campus BFS proximity graph & safe desks
│   │   ├── ai_client.py         # google-genai SDK wrapper + deterministic mock fallback
│   │   ├── ws_manager.py        # Realtime WebSocket broadcaster
│   │   ├── seed.py              # 20 realistic campus items + SVG evidence thumbnails
│   │   ├── agents/
│   │   │   ├── intake.py        # Vision extraction, PII redaction, embeddings
│   │   │   ├── matcher.py       # 5-signal weighted scorer + duplicate detector
│   │   │   ├── verifier.py      # Ownership Qs, fuzzy+semantic grading, 3-attempt limit
│   │   │   ├── notifier.py      # Privacy-safe In-App / SMTP Mock / Telegram alerts
│   │   │   ├── handover.py      # QR SVG pass, safe desk routing, audit logging
│   │   │   └── orchestrator.py  # Async state machine with retries & trace streaming
│   │   └── routers/
│   │       ├── items.py         # Report lost/found + image upload + campus graph
│   │       ├── matches.py       # Match list + verify start/answer + QR handover
│   │       ├── staff.py         # KPIs, duplicates, manual override, force match, audit
│   │       └── demo.py          # One-click POST /api/demo/run
│   └── tests/
│       ├── test_matcher.py
│       └── test_verifier.py
└── frontend/
    └── src/
        ├── App.tsx
        ├── api.ts
        ├── types.ts
        └── components/
            ├── Header.tsx
            ├── CaseBoard.tsx
            ├── ReportForm.tsx
            ├── ClaimModal.tsx
            ├── AgentTimeline.tsx
            └── StaffDashboard.tsx
```

---

## 5 Pitch Bullets

- **Problem:** Campus lost-and-found relies on fragmented bulletin boards, unsearchable spreadsheets, and social media posts that either fail to reconnect owners with items or leak sensitive student IDs, card numbers, and contact info.
- **Solution:** **Lost & Found Detective** turns campus recovery into an intelligent detective case board—automatically extracting visual clues from item photos, computing explainable 5-signal matches across a campus zone graph, and verifying true ownership before any contact or pickup pass unlocks.
- **Agentic Workflow:** Six specialized Pydantic-typed agents (**Intake → Matcher → Verifier → Notifier → Handover** coordinated by an async **Orchestrator** state machine) collaborate with automatic retries and stream every decision live over WebSockets.
- **Privacy & Abuse Protection:** Card digits, student IDs, emails, phone numbers, and face portraits are redacted on intake; private details never appear in public listings; claims are graded against 3 AI-generated secret questions plus a finder's secret question with copy-paste/gibberish detection and a strict 3-attempt lockout before staff escalation.
- **Impact:** Cuts manual staff triage, prevents fraudulent claims, detects duplicate reports automatically, and accelerates safe item recovery at designated staffed campus security desks with auditable QR pickup passes.

---

## 2-Minute Demo Script

1. **0:00 – 0:25 | Set the Scene (Case Board + Light/Dark Theme)**
   - Open `http://localhost:5173`. Show the corkboard Case Board pre-populated with 20 realistic campus items (IDs, Bellroy wallets, iPhones, AirPods, MIT Press textbooks, car key fobs) and point out the `PII REDACTED` badges on student IDs and bank cards.
   - Toggle Dark Mode briefly to highlight the detective noir theme and return to Light Mode.
2. **0:25 – 0:55 | Live Multi-Agent Pipeline (`Run Demo` or Manual Report)**
   - Click **Run Demo** in the header (or submit a Lost + Found pair via **Report Lost** / **Report Found** with a photo).
   - Point to the right-hand **Agent Activity Log** streaming live over WebSocket: *Orchestrator → Intake (redacted email/phone, extracted brand & sticker) → Matcher (5-signal confidence bars) → Verifier (4 questions generated) → Notifier (In-App, SMTP, Telegram)*.
3. **0:55 – 1:30 | Ownership Verification & QR Handover**
   - Click **Verify & Claim** on the top Sony WF-1000XM5 Earbuds match.
   - Show the 3 AI-extracted evidence questions + Finder Secret Question (`"What animal is on the holographic sticker?"`), enter `"astronaut cat"` and the hidden `"MIRA-22"` detail, and submit.
   - Watch the Verifier pass, unlock owner/finder contacts, and issue the **QR Pickup Pass** at **Student Union Lost & Found Booth**. Click **Confirm Item Handed Over at Desk** to close the case.
4. **1:30 – 2:00 | Staff Ops & Abuse Protection**
   - Switch to **Staff Ops**: show updated recovery KPIs (`Items Matched`, `Handed Over`, `Average Recovery Time`), the **Duplicate Report Detection** alert (`CASE-L102 ↔ CASE-L107`), the multi-channel **Notifier Log** (In-App, SMTP Mock, Telegram), and the immutable **Security Audit Trail**.

