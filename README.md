# Sahulat AI — Multi-Agent Household Concierge

An interactive multi-agent household concierge built for **FemHack 2026 (Option 4)** that handles Karachi home service bookings, health appointments, and grounded policy/support queries in **English and Roman Urdu**, backed by explicit user confirmation, a **PKR 25,000** per-session spend cap, SQLite persistence, PII-redacted tracing, and a 10-scenario evaluation suite.

- **Author:** Palwasha Sheikh Mushtaq Ahmed (GR: `772040`)
- **Live Demo:** [https://sahulat-ai-household-concierge-8m7tvo55l9uavcm5ewy7xx.streamlit.app/](https://sahulat-ai-household-concierge-8m7tvo55l9uavcm5ewy7xx.streamlit.app/)

---

## Screenshots & UI Walkthrough

All screenshots below are stored inside the `assets/` folder so they render cleanly in project documentation:

| Screenshot | File Path | What It Shows |
| :--- | :--- | :--- |
| Command Center Dashboard | `assets/dashboard.png` | Welcome state with KPI cards (`Active Area`, `Session Spend`, `Persisted Bookings`, `Guardrail Status`), quick demo buttons, and sidebar controls. |
| Booking Proposal & Confirmation | `assets/01_home_service_proposal_and_confirmation.png` | `Home Services` specialist recommends a verified provider, slot, and price quote with an explicit confirmation guardrail before execution. |
| Booking Confirmed & Spend Updated | `assets/02_booking_confirmed_and_spend_updated.png` | Confirmed booking ID (`B100152`), `Confirmed Tool Execution` trace badge, and updated sidebar spend (`PKR 6,000` spent / `PKR 19,000` left). |
| Persisted Bookings Table | `assets/03_persisted_bookings_sqlite_table.png` | SQLite-backed booking records (`sahulat_concierge.db`) surviving app restarts alongside area and language controls. |
| Agent & Tool Traces | `assets/04_agent_and_tool_traces_json.png` | Structured routing, specialist handoff, and tool call trace records with sensitive PII redacted. |
| 10-Scenario Evaluation Suite | `assets/05_eval_10_scenarios_100_percent_pass.png` | Automated benchmark passing `10/10` (`100.0%`) scenarios with latency and estimated cost metrics. |

### Visual Preview

![Sahulat AI Command Center Dashboard](assets/dashboard.png)

![Home Service Proposal and Confirmation Guardrail](assets/01_home_service_proposal_and_confirmation.png)

![Booking Confirmed and Session Spend Updated](assets/02_booking_confirmed_and_spend_updated.png)

![Persisted Bookings in SQLite](assets/03_persisted_bookings_sqlite_table.png)

![Agent Handoffs and Tool Traces](assets/04_agent_and_tool_traces_json.png)

![10-Scenario Evaluation Results](assets/05_eval_10_scenarios_100_percent_pass.png)

---

## Project Structure

```text
sahulat_concierge/
├── app.py                          # Streamlit UI, KPI cards, tabs, confirmation buttons, and session state
├── agents.py                       # Orchestrator, specialist routing, bilingual/area detection, and safety guardrails
├── tools.py                        # Service/provider lookup, policy search, spend-cap check, and booking/cancel tools
├── llm_client.py                   # Gemini API client with multi-key rotation, model failover, and fallback replies
├── config.py                       # Environment/secrets key & model chain loader, supported areas, and spend cap
├── storage.py                      # SQLite database persistence, session memory, and PII-masked event logging
├── eval_suite.py                   # 10-scenario evaluation runner measuring pass rate, latency, and cost
├── requirements.txt                # Python dependencies
├── .env.example                    # Template for local environment variables
├── .gitignore                      # Ignores secrets, virtual envs, local SQLite DB, and runtime logs
├── sahulat_concierge.db            # Local SQLite database storing persisted bookings, sessions, and traces
├── assets/                         # UI screenshots embedded in this README
│   ├── dashboard.png
│   ├── 01_home_service_proposal_and_confirmation.png
│   ├── 02_booking_confirmed_and_spend_updated.png
│   ├── 03_persisted_bookings_sqlite_table.png
│   ├── 04_agent_and_tool_traces_json.png
│   └── 05_eval_10_scenarios_100_percent_pass.png
├── data/                           # Domain datasets and grounded policy FAQ
│   ├── bookings.csv
│   ├── customers.csv
│   ├── provider_availability.csv
│   ├── providers.json
│   ├── sahulat_policies_faq.md
│   └── services.csv
└── logs/                           # Runtime JSONL trace log output
    └── trace_events.jsonl
```

---

## File-by-File Responsibilities

- **`app.py`**: Renders the Streamlit command center, sidebar controls (Karachi household area, language mode, customer ID, spend progress bar, optional per-session API key overrides, and failover model chain), four tabs (`Concierge Chat`, `Persisted Bookings`, `Agent & Tool Traces`, `10-Scenario Eval`), and explicit **Confirm & Execute / Reject / Cancel** controls.
- **`agents.py`**: Implements `SahulatConciergeAgent` as the central coordinator that detects language (`English` / `Roman Urdu`) and Karachi area, checks emergency/safety boundaries, hands off requests to domain specialists, prepares pending actions for confirmation, and formats responses.
- **`tools.py`**: Implements `SahulatTools` to query service catalogs, provider ratings/availability, and `data/sahulat_policies_faq.md`, enforce the `PKR 25,000` session spend guardrail, and execute confirmed booking creation or cancellation.
- **`llm_client.py`**: Implements `GeminiRouterClient` to polish replies naturally across rotated API keys and fallback Gemini models (`gemini-3.6-flash` -> `gemini-2.5-flash` -> `gemini-2.5-flash-lite`), falling back gracefully to deterministic responses if API calls fail.
- **`config.py`**: Centralizes configuration constants (`MAX_SESSION_SPEND_PKR = 25000`, `SUPPORTED_AREAS`), reads API keys from environment variables or Streamlit secrets, and builds the ordered model failover chain.
- **`storage.py`**: Implements `SahulatStorage` using SQLite (`sahulat_concierge.db`) and `logs/trace_events.jsonl` to persist bookings across restarts, maintain session memory, and redact sensitive PII (such as phone numbers, emails, and CNICs) before logging.
- **`eval_suite.py`**: Runs 10 end-to-end test scenarios (`S01`–`S10`) covering happy paths, Roman Urdu prompts, missing details, confirmation guardrails, cancellation/refund/payment policies, medical emergencies, and adversarial/out-of-scope inputs.
- **`data/`**: Contains seed bookings, customer records, provider profiles and slots, service catalog pricing, and `sahulat_policies_faq.md` for grounded policy answers.

---

## Multi-Agent Architecture & Roles

| Agent / Component | Role & Responsibility | Trigger / Handoff |
| :--- | :--- | :--- |
| **Orchestrator** (`agents.py`) | Entry point for every user turn; updates session memory (`area`, `preferred_language`, `customer_id`), enforces emergency/safety rules, logs routing events, and delegates to a specialist. | Receives all user messages from `app.py`. |
| **Home Services Specialist** | Handles household maintenance and care requests (e.g., AC repair/deep cleaning, electrician, plumber, deep cleaning, carpenter, pest control), selects matching providers/slots/prices, and requests confirmation before booking. | Handed off from Orchestrator for home service intents. |
| **Health Appointments Specialist** | Handles health and wellness bookings (e.g., GP consultation, lab test at home, physiotherapy session, dental check-up) with area-aware slot recommendations and confirmation guardrails. | Handed off from Orchestrator for health appointment intents. |
| **Policy & Support Specialist** | Answers policy, cancellation, late fee, refund timeline, and payment questions grounded in `sahulat_policies_faq.md`, and handles booking cancellation confirmations. | Handed off from Orchestrator for policy, support, or cancellation intents. |
| **Guardrails & Tool Layer** (`tools.py`, `storage.py`) | Blocks unconfirmed state mutations, enforces the `PKR 25,000` per-session spend cap, masks PII in traces, and persists confirmed records to SQLite. | Invoked prior to any booking write, cancellation, or trace log. |

---

## How the Application Works End-to-End

1. **Session & Memory Initialization**: When a user opens the app, `app.py` creates or resumes a session in SQLite (`storage.py`) with default Karachi area, language mode, customer ID, and a `PKR 25,000` spend cap.
2. **Intent, Language & Safety Routing**: `agents.handle_turn()` inspects the prompt for emergencies (e.g., urgent medical distress -> immediate emergency guidance such as `1122`) or unsafe requests, detects English vs. Roman Urdu and any mentioned Karachi locality, and routes to the matching specialist.
3. **Grounded Tool & Policy Retrieval**: Specialists call `tools.py` to match services, providers, availability slots, and price quotes from `data/` or retrieve rules from `sahulat_policies_faq.md`.
4. **Explicit Confirmation & Spend Guardrail**: Instead of writing bookings immediately, `agents.py` returns a `pending_action` summary. Clicking **Confirm & Execute** checks the remaining session budget (`PKR 25,000` hard cap) and persists the booking or cancellation to SQLite.
5. **LLM Failover & PII-Safe Observability**: Responses are styled via `llm_client.py` with automatic key/model failover, while every step is recorded with PII redaction in SQLite and `logs/trace_events.jsonl`.

---

## Local Setup & Run Instructions

1. **Navigate to the project directory**:
   ```bash
   cd sahulat_concierge
   ```

2. **Create and activate a virtual environment**:
   ```bash
   python -m venv venv
   # Windows PowerShell:
   .\venv\Scripts\Activate.ps1
   # macOS / Linux:
   source venv/bin/activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**:
   Copy `.env.example` to `.env` and add your Gemini API keys (or paste optional session keys directly in the sidebar UI):
   ```env
   GOOGLE_API_KEY_1=your_first_gemini_api_key
   GOOGLE_API_KEY_2=your_second_gemini_api_key
   GEMINI_MODEL=gemini-3.6-flash
   ```

5. **Run the Streamlit app**:
   ```bash
   streamlit run app.py
   ```

---

## Market Value & Real-World Usefulness

- **Bilingual Accessibility for Urban Households**: Supports both English and Roman Urdu so customers can book services naturally without rigid forms or English-only barriers.
- **Higher Trust Through Explicit Guardrails**: Prevents accidental bookings or runaway charges via explicit pre-execution confirmation and a `PKR 25,000` session spend ceiling.
- **Grounded Policy & Safety Compliance**: Reduces hallucinations on refunds, cancellations, and payments by grounding answers in `sahulat_policies_faq.md`, while handling medical emergencies and unsafe inputs safely.
- **Operational Visibility & Reliability**: Multi-key/model LLM failover keeps responses resilient under rate limits, while SQLite persistence, PII-masked traces, and the 10-scenario evaluation suite provide auditability for real-world operations.