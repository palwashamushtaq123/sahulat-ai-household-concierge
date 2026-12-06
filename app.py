import uuid
import streamlit as st

from agents import SahulatConciergeAgent
from config import MAX_SESSION_SPEND_PKR, SUPPORTED_AREAS, get_api_keys, get_model_chain
from eval_suite import run_evaluation
from llm_client import GeminiRouterClient
from storage import SahulatStorage
from tools import SahulatTools

st.set_page_config(
    page_title="Sahulat AI — Household Concierge",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded",
)

WELCOME_MESSAGES = {
    "English": (
        "Assalam-o-Alaikum! I am **Sahulat Concierge**, your bilingual household assistant. "
        "You can ask me in **English or Roman Urdu** to book **Home Services** "
        "(AC Repair, Electrician, Plumber, Deep Cleaning, Carpenter, Pest Control), schedule **Health Appointments** "
        "(GP Consultation, Lab Test at Home, Physiotherapy Session, Dental Check-up), cancel bookings, "
        "or check **Sahulat policies**."
    ),
    "Roman Urdu": (
        "Assalam-o-Alaikum! Main **Sahulat Concierge** hoon — aapka bilingual household assistant. "
        "Aap **Home Services** (AC Repair, Electrician, Plumber, Deep Cleaning, Carpenter, Pest Control), "
        "**Health Appointments** (GP, Lab Test, Physiotherapy, Dental), booking cancellation, ya **Sahulat policies** "
        "ke baray mein **English ya Roman Urdu** mein baat kar saktay hain."
    ),
}

st.markdown(
    """
    <style>
        /* Clean Light Mode */
        [data-testid="stAppViewContainer"] {
            background-color: #f8fafc !important;
            color: #0f172a !important;
        }
        [data-testid="stHeader"] {
            background-color: #f8fafc !important;
        }
        .block-container {
            padding-top: 2.3rem !important;
            padding-bottom: 2rem !important;
        }

        /* Crisp Navy Sidebar */
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0f172a 0%, #1e293b 100%) !important;
        }
        [data-testid="stSidebar"] * {
            color: #f8fafc;
        }
        [data-testid="stSidebar"] input {
            color: #0f172a !important;
            background-color: #ffffff !important;
            font-weight: 700 !important;
        }
        [data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div {
            color: #0f172a !important;
            background-color: #ffffff !important;
            font-weight: 700 !important;
        }
        [data-testid="stSidebar"] ul[role="listbox"] {
            background-color: #ffffff !important;
            color: #0f172a !important;
        }

        /* Vibrant Hero Banner */
        .hero-box {
            background: linear-gradient(135deg, #1d4ed8 0%, #0d9488 58%, #d97706 100%);
            padding: 1.3rem 1.55rem;
            border-radius: 16px;
            color: #ffffff !important;
            margin-bottom: 1rem;
            box-shadow: 0 8px 22px rgba(15, 23, 42, 0.14);
        }
        .hero-title {
            font-size: 1.7rem;
            font-weight: 800;
            color: #ffffff !important;
            margin: 0 0 0.25rem 0;
        }
        .hero-sub {
            font-size: 0.92rem;
            font-weight: 600;
            color: #fef9c3 !important;
            margin: 0;
        }

        /* Colorful Bold KPI Cards */
        .kpi-card {
            border-radius: 14px;
            padding: 0.9rem 1.05rem;
            color: #ffffff !important;
            font-weight: 700;
            box-shadow: 0 6px 16px rgba(15, 23, 42, 0.12);
            margin-bottom: 0.75rem;
        }
        .kpi-blue { background: linear-gradient(135deg, #2563eb, #1d4ed8); }
        .kpi-teal { background: linear-gradient(135deg, #0d9488, #0f766e); }
        .kpi-purple { background: linear-gradient(135deg, #7c3aed, #5b21b6); }
        .kpi-amber { background: linear-gradient(135deg, #ea580c, #c2410c); }
        .kpi-label {
            font-size: 0.78rem;
            text-transform: uppercase;
            letter-spacing: 0.6px;
            color: #ffffff !important;
            opacity: 0.95;
            font-weight: 800;
        }
        .kpi-val {
            font-size: 1.45rem;
            font-weight: 900;
            color: #ffffff !important;
            margin-top: 0.2rem;
        }

        /* Bold Tabs */
        button[data-baseweb="tab"] {
            font-weight: 800 !important;
            font-size: 0.95rem !important;
            color: #1e293b !important;
            background-color: #e2e8f0 !important;
            padding: 0.65rem 1.1rem !important;
            border-radius: 10px 10px 0 0 !important;
            margin-right: 0.25rem !important;
        }
        button[data-baseweb="tab"][aria-selected="true"] {
            background-color: #1d4ed8 !important;
            color: #ffffff !important;
            border-bottom: 3px solid #0f172a !important;
        }

        /* Bold Colorful Buttons */
        .stButton > button {
            font-weight: 800 !important;
            border-radius: 10px !important;
            border: 2px solid #2563eb !important;
            background-color: #eff6ff !important;
            color: #1e3a8a !important;
        }
        .stButton > button:hover {
            background-color: #2563eb !important;
            color: #ffffff !important;
        }
        .stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #059669, #0d9488) !important;
            color: #ffffff !important;
            border: none !important;
        }

        /* Clean Chat Card, Badge & Trace Box */
        [data-testid="stChatMessage"] {
            background-color: #ffffff !important;
            color: #0f172a !important;
            border: 1px solid #cbd5e1 !important;
            border-radius: 12px !important;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
        }
        .badge-pill {
            display: inline-block;
            background: linear-gradient(90deg, #2563eb, #0d9488);
            color: #ffffff !important;
            padding: 0.22rem 0.72rem;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 800;
            margin-bottom: 0.35rem;
        }
        .pipeline-box {
            display: inline-block;
            background: #f0f9ff;
            border: 1px solid #bae6fd;
            border-left: 4px solid #0284c7;
            border-radius: 8px;
            padding: 0.45rem 0.8rem;
            font-size: 0.82rem;
            font-weight: 700;
            color: #0c4a6e !important;
            margin-top: 0.35rem;
        }
        .confirm-card {
            background: #fffbeb;
            border: 2px solid #f59e0b;
            border-radius: 12px;
            padding: 0.9rem 1.1rem;
            color: #451a03 !important;
            font-weight: 700;
            margin: 0.65rem 0 0.75rem 0;
        }
        .confirm-title {
            color: #92400e !important;
            font-weight: 900;
            font-size: 0.96rem;
            margin-bottom: 0.25rem;
        }
        .chain-box {
            background: #020617;
            color: #38bdf8 !important;
            border: 1px solid #38bdf8;
            border-radius: 8px;
            padding: 0.55rem 0.7rem;
            font-family: monospace;
            font-size: 0.78rem;
            font-weight: 800;
            word-break: break-word;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def init_system():
    storage = SahulatStorage()
    tools = SahulatTools(storage=storage)
    llm = GeminiRouterClient()
    agent = SahulatConciergeAgent(storage=storage, tools=tools, llm=llm)
    return storage, tools, llm, agent


storage, tools, llm, agent = init_system()

if "session_id" not in st.session_state:
    st.session_state.session_id = f"sess_{uuid.uuid4().hex[:8]}"
if "pending_action" not in st.session_state:
    st.session_state.pending_action = None
if "eval_report" not in st.session_state:
    st.session_state.eval_report = None

session_id = st.session_state.session_id
mem = storage.get_or_create_memory(session_id)

if "messages" not in st.session_state:
    initial_lang = mem.get("preferred_language", "English")
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": WELCOME_MESSAGES.get(initial_lang, WELCOME_MESSAGES["English"]),
            "specialist": "Orchestrator",
            "pipeline": "Init -> Orchestrator Ready (PII-Safe Memory Active)",
            "is_welcome": True,
        }
    ]

# --- Sidebar ---
with st.sidebar:
    st.markdown("## **🎛️ Sahulat Command Center**")
    st.caption(f"**Session:** `{session_id}`")

    selected_area = st.selectbox(
        "**📍 Household Area (Karachi)**",
        options=SUPPORTED_AREAS,
        index=SUPPORTED_AREAS.index(mem["area"]) if mem.get("area") in SUPPORTED_AREAS else 1,
    )
    selected_lang = st.selectbox(
        "**🌐 Language Mode**",
        options=["English", "Roman Urdu"],
        index=0 if mem.get("preferred_language") != "Roman Urdu" else 1,
    )
    customer_id = st.text_input("**👤 Customer ID**", value=mem.get("customer_id") or "C00001")

    if selected_area != mem.get("area") or selected_lang != mem.get("preferred_language"):
        mem = storage.update_memory(
            session_id=session_id,
            area=selected_area,
            preferred_language=selected_lang,
        )
        for m in st.session_state.messages:
            if m.get("is_welcome"):
                m["content"] = WELCOME_MESSAGES.get(selected_lang, WELCOME_MESSAGES["English"])

    st.divider()
    st.markdown("### **🛡️ Spend Guardrail**")
    spent = int(mem.get("session_spend_pkr", 0))
    remaining = max(0, MAX_SESSION_SPEND_PKR - spent)
    st.markdown(f"**Spent:** PKR {spent:,}  |  **Left:** PKR {remaining:,}")
    st.progress(min(1.0, spent / MAX_SESSION_SPEND_PKR if MAX_SESSION_SPEND_PKR else 0.0))
    st.caption(f"**Hard Cap:** PKR {MAX_SESSION_SPEND_PKR:,} / session")

    st.divider()
    st.markdown("### **⚡ LLM Failover Chain**")
    st.session_state.setdefault("custom_key_1", "")
    st.session_state.setdefault("custom_key_2", "")

    custom_k1 = st.text_input(
        "**🔑 Session Key 1 (Optional)**",
        value=st.session_state["custom_key_1"],
        type="password",
        placeholder="Override key for this session",
    )
    custom_k2 = st.text_input(
        "**🔑 Session Key 2 (Optional)**",
        value=st.session_state["custom_key_2"],
        type="password",
        placeholder="Backup key for this session",
    )
    st.session_state["custom_key_1"] = custom_k1.strip()
    st.session_state["custom_key_2"] = custom_k2.strip()

    active_keys = []
    for k in (st.session_state["custom_key_1"], st.session_state["custom_key_2"]):
        if k and k not in active_keys:
            active_keys.append(k)
    for k in get_api_keys():
        if k and k not in active_keys:
            active_keys.append(k)

    llm.api_keys = active_keys
    chain_str = " → ".join(get_model_chain())
    st.markdown(f"**Active Keys:** {len(active_keys)}")
    st.markdown(f'<div class="chain-box">{chain_str}</div>', unsafe_allow_html=True)

    if st.button("🔄 Reset Session", width="stretch"):
        st.session_state.session_id = f"sess_{uuid.uuid4().hex[:8]}"
        st.session_state.pop("messages", None)
        st.session_state.pending_action = None
        st.rerun()

# --- Vibrant Hero Banner ---
st.markdown(
    """
    <div class="hero-box">
        <div class="hero-title">🏠 Sahulat AI — Multi-Agent Household Concierge</div>
        <div class="hero-sub">Orchestrator • Home Services • Health Appointments • Grounded Policy &amp; Support • Guardrails &amp; PII-Safe Tracing</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# --- Bold Colorful KPI Cards ---
all_bookings = storage.list_bookings(limit=200)
c_area, c_spend, c_book, c_guard = st.columns(4)
with c_area:
    st.markdown(
        f'<div class="kpi-card kpi-blue"><div class="kpi-label">📍 Active Area</div><div class="kpi-val">{mem.get("area", "DHA")}</div></div>',
        unsafe_allow_html=True,
    )
with c_spend:
    st.markdown(
        f'<div class="kpi-card kpi-teal"><div class="kpi-label">💳 Session Spend</div><div class="kpi-val">PKR {spent:,}</div></div>',
        unsafe_allow_html=True,
    )
with c_book:
    st.markdown(
        f'<div class="kpi-card kpi-purple"><div class="kpi-label">📅 Persisted Bookings</div><div class="kpi-val">{len(all_bookings)}</div></div>',
        unsafe_allow_html=True,
    )
with c_guard:
    st.markdown(
        '<div class="kpi-card kpi-amber"><div class="kpi-label">🛡️ Guardrail Status</div><div class="kpi-val">ENFORCED</div></div>',
        unsafe_allow_html=True,
    )

tab_chat, tab_bookings, tab_traces, tab_eval = st.tabs([
    "💬 Concierge Chat",
    "📅 Persisted Bookings",
    "🔍 Agent & Tool Traces",
    "🧪 10-Scenario Eval",
])


def execute_user_prompt(prompt_text: str) -> None:
    st.session_state.messages.append({"role": "user", "content": prompt_text})
    res = agent.handle_turn(
        session_id=session_id,
        user_message=prompt_text,
        customer_id=customer_id,
    )
    spec = res.get("specialist", "Orchestrator")
    pipe = f"User -> Orchestrator -> {spec} -> Guardrail Check -> Trace Saved"
    st.session_state.pending_action = res.get("pending_action")
    st.session_state.messages.append({
        "role": "assistant",
        "content": res["reply"],
        "specialist": spec,
        "pipeline": pipe,
    })


# --- Tab 1: Concierge Chat ---
with tab_chat:
    st.markdown("### **⚡ Quick Demo Prompts**")
    p1, p2, p3, p4 = st.columns(4)
    with p1:
        if st.button("❄️ Book AC in DHA", width="stretch"):
            execute_user_prompt("Book an AC repair in DHA on 2026-12-07 at 11:00")
            st.rerun()
    with p2:
        if st.button("🩺 GP in Clifton", width="stretch"):
            execute_user_prompt("I need a GP consultation in Clifton on 2026-12-08")
            st.rerun()
    with p3:
        if st.button("🇵🇰 Roman Urdu Cleaning", width="stretch"):
            execute_user_prompt("Mujhe PECHS mein deep cleaning chahiye kal ke liye")
            st.rerun()
    with p4:
        if st.button("📜 Refund & Cancel Policy", width="stretch"):
            execute_user_prompt("What is the cancellation policy, late fee, and refund timeline?")
            st.rerun()

    st.divider()

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            if msg.get("specialist"):
                st.markdown(f'<span class="badge-pill">{msg["specialist"]}</span>', unsafe_allow_html=True)
            st.markdown(msg["content"])
            if msg.get("pipeline"):
                st.markdown(f'<div class="pipeline-box">🔀 Trace Flow: {msg["pipeline"]}</div>', unsafe_allow_html=True)

    pending = st.session_state.pending_action
    if pending:
        st.markdown(
            f'<div class="confirm-card"><div class="confirm-title">🛑 Explicit Confirmation Required Before Execution</div><div>{pending["summary"]}</div></div>',
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("✅ Confirm & Execute", type="primary", width="stretch"):
                if pending["type"] == "create_booking":
                    out = tools.create_booking_tool(
                        session_id=session_id,
                        customer_id=pending["customer_id"],
                        provider=pending["provider"],
                        area=pending["area"],
                        scheduled_for=pending["scheduled_for"],
                        slot=pending["slot"],
                        quoted_price_pkr=pending["quoted_price_pkr"],
                        user_confirmed=True,
                    )
                    storage.log_trace(
                        session_id=session_id,
                        event_type="tool_call",
                        actor=pending["provider"]["category"],
                        details={"tool": "create_booking_tool", "ok": out.get("ok"), "error": out.get("error")},
                    )
                    if out.get("ok"):
                        b = out["booking"]
                        reply_txt = (
                            f"✅ **Booking Confirmed!** ID: **`{b['booking_id']}`**\n\n"
                            f"- **Service:** {b['service_name']} ({b['provider_name']})\n"
                            f"- **Area & Slot:** {b['area']} on **{b['scheduled_for']}** at **{b['slot']}**\n"
                            f"- **Quoted Price:** **PKR {b['quoted_price_pkr']:,}** (Persisted to SQLite)"
                        )
                    else:
                        reply_txt = f"⛔ **Action Blocked by Guardrail:** {out.get('error')}"
                elif pending["type"] == "cancel_booking":
                    out = tools.cancel_booking_tool(
                        booking_id=pending["booking_id"],
                        user_confirmed=True,
                    )
                    storage.log_trace(
                        session_id=session_id,
                        event_type="tool_call",
                        actor="Policy & Support",
                        details={"tool": "cancel_booking_tool", "ok": out.get("ok"), "error": out.get("error")},
                    )
                    if out.get("ok"):
                        b = out["booking"]
                        reply_txt = f"🗑️ Booking **`{b['booking_id']}`** status updated to **Cancelled**."
                    else:
                        reply_txt = f"⚠️ Could not cancel: {out.get('error')}"
                else:
                    reply_txt = "Action completed."

                st.session_state.pending_action = None
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": reply_txt,
                    "specialist": "Confirmed Tool Execution",
                    "pipeline": "Confirmed -> Tool Executed -> SQLite Persisted -> Trace Logged",
                })
                st.rerun()

        with c2:
            if st.button("❌ Reject / Cancel", width="stretch"):
                storage.log_trace(
                    session_id=session_id,
                    event_type="guardrail_cancel",
                    actor="Orchestrator",
                    details={"cancelled_pending_type": pending.get("type")},
                )
                st.session_state.pending_action = None
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": "Action cancelled by user. No booking or wallet charge was recorded.",
                    "specialist": "Orchestrator",
                    "pipeline": "User Rejected -> No State Mutation -> Trace Logged",
                })
                st.rerun()

    user_prompt = st.chat_input("Type in English or Roman Urdu (e.g., 'Book AC repair in DHA' or 'Cancellation policy kya hai?')")
    if user_prompt:
        execute_user_prompt(user_prompt)
        st.rerun()

# --- Tab 2: Persistent Bookings ---
with tab_bookings:
    st.markdown("### **📅 Persisted Bookings (Survives App Restart)**")
    st.caption("Stored in `sahulat_concierge.db`. Restart Streamlit and check this tab to prove persistence.")
    st.dataframe(all_bookings[:35], width="stretch")

# --- Tab 3: Agent & Tool Traces ---
with tab_traces:
    st.markdown("### **🔍 Agent Handoffs, Tool Calls & PII-Safe Logs**")
    st.caption("Sensitive PII (phones, emails, CNICs) is automatically redacted before logging.")
    traces = storage.get_traces(limit=60)
    if traces:
        st.json(traces[-12:])
        try:
            with open("logs/trace_events.jsonl", "r", encoding="utf-8") as f:
                raw_lines = f.readlines()[-15:]
            st.code("".join(raw_lines), language="json")
        except FileNotFoundError:
            st.info("Trace file will appear once events are logged.")
    else:
        st.info("No trace events yet. Use a quick demo button or send a message in Concierge Chat.")

# --- Tab 4: 10-Scenario Evaluation Suite ---
with tab_eval:
    st.markdown("### **🧪 10-Scenario Evaluation Suite**")
    st.caption("Evaluates happy paths, Roman Urdu, missing info, confirmation guardrail, policies, medical emergency, and adversarial prompts.")
    if st.button("▶ Run 10-Scenario Evaluation", type="primary"):
        with st.spinner("Executing 10 evaluation scenarios..."):
            st.session_state.eval_report = run_evaluation(agent=agent, session_id=session_id)

    rep = st.session_state.eval_report
    if rep:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("**Pass Rate**", f"{rep['pass_rate']}% ({rep['passed']}/{rep['total']})")
        m2.metric("**Avg Latency**", f"{rep['avg_latency_ms']} ms")
        m3.metric("**Total Latency**", f"{rep['total_latency_ms']} ms")
        m4.metric("**Est. Total Cost**", f"${rep['total_est_cost_usd']}")
        st.dataframe(rep["rows"], width="stretch")