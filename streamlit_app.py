"""ServiceMate — Premium Dark Streamlit Chatbot Interface."""
from __future__ import annotations

import os
import sys
import html
import json
from pathlib import Path
from datetime import date, timedelta
from collections import defaultdict
from tools.base import _fmt_time

# ── Package path ──────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("GEMINI_MODEL", "gemini-3.5-flash-lite")
os.environ.setdefault("SERVICEMATE_LLM", "mock")

import streamlit as st

st.set_page_config(
    page_title="ServiceMate | Smart Workplace",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Design system ─────────────────────────────────────────────────────────────
BG = "#0A0E1A"
SURFACE = "#111827"
SURFACE_2 = "#1A2338"
BORDER = "#1E2D45"
TEXT = "#F1F5F9"
MUTED = "#94A3B8"
BLUE = "#3B82F6"
ACCENT = "#6366F1"
PURPLE = "#A78BFA"

# ── Global CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

:root {
    --bg: #0A0E1A;
    --surface: #111827;
    --surface-2: #1A2338;
    --border: #1E2D45;
    --text: #F1F5F9;
    --muted: #94A3B8;
    --blue: #3B82F6;
    --accent: #6366F1;
}

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif !important;
}

.stApp {
    background: var(--bg);
    color: var(--text);
}

#MainMenu, footer {
    visibility: hidden;
}

/* Keep Streamlit's native header visible: it contains the sidebar
   expand/collapse control, including when the sidebar is hidden. */
[data-testid="stHeader"] {
    background: transparent;
}

[data-testid="stToolbar"] {
    right: 1rem;
}

.block-container {
    max-width: 1600px !important;
    padding: 1.5rem 2rem 6rem !important;
}

/* Scrollbar */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: var(--bg); }
::-webkit-scrollbar-thumb {
    background: #34445D;
    border-radius: 10px;
}

/* General text */
h1, h2, h3, h4, p, label {
    color: var(--text);
}

[data-testid="stCaptionContainer"] p {
    color: var(--muted);
}

/* ── Sidebar ─────────────────────────────────────────────────────────────── */
[data-testid="stSidebar"] {
    background: #0C1220 !important;
    border-right: 1px solid var(--border);
}

/* ── Main section boxes ───────────────────────────────────────────────────── */
div[data-testid="stVerticalBlockBorderWrapper"] {
    border: 1px solid var(--border) !important;
    border-radius: 14px !important;
    background: linear-gradient(145deg, #111827, #0C1220) !important;
    padding: 1rem 1.2rem !important;
}

[data-testid="stSidebar"] > div:first-child {
    padding-top: 1rem;
}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
    color: var(--muted);
}

[data-testid="stSidebar"] hr {
    border-color: var(--border);
    margin: 1.1rem 0;
}

[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {
    color: #A9B8CC !important;
    font-size: 0.8rem;
    font-weight: 500;
}

[data-testid="stSidebar"] .stButton button {
    background: #131E30 !important;
    color: #DCE7F5 !important;
    border: 1px solid var(--border) !important;
    border-radius: 9px !important;
    font-weight: 600;
    transition: all .2s ease;
}

[data-testid="stSidebar"] .stButton button:hover {
    border-color: var(--blue) !important;
    background: #1A2B45 !important;
    color: white !important;
}

[data-testid="stSidebar"] input,
[data-testid="stSidebar"] textarea,
[data-testid="stSidebar"] [data-baseweb="select"] > div {
    background: #111827 !important;
    border-color: var(--border) !important;
    color: var(--text) !important;
    border-radius: 9px !important;
}

[data-testid="stSidebar"] [data-testid="stAlert"] {
    border-radius: 9px;
}

/* ── Header ─────────────────────────────────────────────────────────────── */
.top-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 18px;
    padding: 17px 22px;
    margin-bottom: 24px;
    background: linear-gradient(115deg, #0F1829, #111827);
    border: 1px solid var(--border);
    border-radius: 15px;
    box-shadow: 0 8px 28px rgba(0,0,0,.18);
}

.brand-area {
    display: flex;
    align-items: center;
    gap: 13px;
}

.brand-icon {
    width: 45px;
    height: 45px;
    border-radius: 12px;
    background: linear-gradient(145deg, #2563EB, #1D4ED8);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 22px;
    box-shadow: 0 4px 14px rgba(37,99,235,.35);
}

.brand-title {
    font-size: 1.12rem;
    font-weight: 800;
    letter-spacing: -.5px;
    color: #F8FAFC;
}

.brand-subtitle {
    color: #94A3B8;
    font-size: .74rem;
    margin-top: 3px;
}

.header-meta {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 8px;
}

.meta-pill {
    padding: 7px 11px;
    border: 1px solid #1E2D45;
    border-radius: 8px;
    background: #0C1220;
    color: #B8C6D8;
    font-size: .72rem;
    white-space: nowrap;
}

.meta-pill strong {
    color: #F1F5F9;
}

/* ── Section titles ──────────────────────────────────────────────────────── */
.section-heading {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin: 0 0 12px;
}

.section-title {
    font-size: .91rem;
    font-weight: 700;
    color: #E7EDF7;
    letter-spacing: -.2px;
}

.section-subtitle {
    font-size: .73rem;
    color: #8191A8;
    margin-top: 3px;
}

/* ── Dashboard cards ─────────────────────────────────────────────────────── */
.panel-card {
    background: linear-gradient(145deg, #111827, #0C1220);
    border: 1px solid var(--border);
    border-radius: 13px;
    padding: 16px;
    margin-bottom: 13px;
    box-shadow: 0 5px 18px rgba(0,0,0,.13);
}

.panel-title {
    display: flex;
    align-items: center;
    gap: 9px;
    font-size: .83rem;
    font-weight: 700;
    color: #E5EDF8;
    padding-bottom: 12px;
    border-bottom: 1px solid #1E2D45;
    margin-bottom: 9px;
}

.panel-title-icon {
    width: 29px;
    height: 29px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #1A2B45;
    border-radius: 8px;
    font-size: 14px;
}

/* ── KPI cards ──────────────────────────────────────────────────────────── */
.kpi-card {
    padding: 15px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: linear-gradient(145deg, #131E30, #111827);
    min-height: 104px;
}

.kpi-label {
    font-size: .72rem;
    color: #93A4BA;
    margin-bottom: 9px;
}

.kpi-value {
    font-size: 1.55rem;
    font-weight: 800;
    color: #F8FAFC;
    letter-spacing: -.8px;
}

.kpi-note {
    color: #7F91A8;
    font-size: .68rem;
    margin-top: 4px;
}

/* ── Welcome card ───────────────────────────────────────────────────────── */
.welcome-card {
    position: relative;
    overflow: hidden;
    background:
        radial-gradient(ellipse at top right, rgba(99,102,241,.18), transparent 48%),
        linear-gradient(145deg, #131E30, #0C1220);
    border: 1px solid #1E2D45;
    border-radius: 13px;
    padding: 16px 20px;
    margin-bottom: 14px;
    text-align: center;
}

.welcome-icon {
    display: inline-flex;
    width: 38px;
    height: 38px;
    align-items: center;
    justify-content: center;
    border-radius: 10px;
    background: linear-gradient(145deg, #2563EB, #1D4ED8);
    font-size: 18px;
    box-shadow: 0 4px 14px rgba(37,99,235,.30);
    margin-bottom: 8px;
}

.welcome-title {
    color: #F8FAFC;
    font-size: 1rem;
    font-weight: 700;
    letter-spacing: -.3px;
    margin-bottom: 4px;
}

.welcome-desc {
    color: #9DACC0;
    font-size: .75rem;
    line-height: 1.5;
    max-width: 420px;
    margin: 0 auto 12px;
}

.welcome-features {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 7px;
    text-align: left;
}

.feature-card {
    background: rgba(16,29,47,.85);
    border: 1px solid #1E2D45;
    border-radius: 8px;
    padding: 9px 10px;
}

.feature-icon {
    font-size: 14px;
    margin-bottom: 4px;
}

.feature-name {
    color: #E4ECF7;
    font-size: .71rem;
    font-weight: 700;
    margin-bottom: 2px;
}

.feature-desc {
    color: #7A8FA8;
    font-size: .63rem;
    line-height: 1.4;
}

/* ── Chat messages ──────────────────────────────────────────────────────── */
[data-testid="stChatMessage"] {
    padding: 7px 3px !important;
    background: transparent !important;
    border: none !important;
}

/* Right-align user messages (avatar flips to right) */
[data-testid="stChatMessage"]:has(.role-user) {
    flex-direction: row-reverse !important;
}

/* Bot message bubble (default) */
[data-testid="stChatMessageContent"] {
    background: #131E30 !important;
    border: 1px solid #1E2D45 !important;
    border-radius: 14px !important;
    border-bottom-left-radius: 4px !important;
    padding: 13px 16px !important;
    color: #E2EAF5 !important;
    line-height: 1.7 !important;
    font-size: .88rem !important;
    box-shadow: 0 3px 12px rgba(0,0,0,.13);
}

[data-testid="stChatMessageContent"] p {
    color: inherit !important;
    margin-bottom: 0.4em !important;
}

[data-testid="stChatMessageContent"] ul,
[data-testid="stChatMessageContent"] ol {
    color: inherit !important;
    padding-left: 1.4em !important;
    margin: 0.3em 0 !important;
}

[data-testid="stChatMessageContent"] li {
    color: inherit !important;
    margin-bottom: 0.2em !important;
}

[data-testid="stChatMessageContent"] code {
    background: rgba(255,255,255,.08) !important;
    color: #93C5FD !important;
    border-radius: 4px !important;
    padding: 1px 5px !important;
    font-size: .84em !important;
}

[data-testid="stChatMessageContent"] pre {
    background: rgba(0,0,0,.35) !important;
    border: 1px solid #1E2D45 !important;
    border-radius: 8px !important;
    padding: 10px 14px !important;
    overflow-x: auto !important;
}

[data-testid="stChatMessageContent"] pre code {
    background: transparent !important;
    color: #BFDBFE !important;
    padding: 0 !important;
}

[data-testid="stChatMessageContent"] strong {
    color: inherit !important;
    font-weight: 600 !important;
}

[data-testid="stChatMessageContent"] a {
    color: #93C5FD !important;
}

[data-testid="stChatMessageContent"]:has(.role-user) code {
    background: rgba(255,255,255,.18) !important;
    color: #fff !important;
}

/* User message bubble */
[data-testid="stChatMessageContent"]:has(.role-user) {
    background: linear-gradient(135deg, #1D4ED8 0%, #2563EB 100%) !important;
    border-color: #3B82F6 !important;
    border-bottom-left-radius: 14px !important;
    border-bottom-right-radius: 4px !important;
    color: #fff !important;
    box-shadow: 0 4px 16px rgba(37,99,235,.30) !important;
}

[data-testid="stChatMessageContent"]:has(.role-user) p,
[data-testid="stChatMessageContent"]:has(.role-user) * {
    color: #fff !important;
}

/* Hide the marker element itself */
.role-user { display: none !important; }

[data-testid="chatAvatarIcon-assistant"] {
    background: #131E30 !important;
    border: 1px solid #3B82F6 !important;
    border-radius: 50% !important;
}

[data-testid="chatAvatarIcon-user"] {
    background: #2563EB !important;
    border: 1px solid #60A5FA !important;
    border-radius: 50% !important;
}

/* ── Chat input ─────────────────────────────────────────────────────────── */
[data-testid="stChatInputContainer"] {
    border: 1px solid #1E2D45 !important;
    border-radius: 14px !important;
    padding: 5px 8px !important;
    box-shadow: 0 2px 8px rgba(0,0,0,.2);
}

[data-testid="stChatInputContainer"]:focus-within {
    border-color: #3B82F6 !important;
    box-shadow: 0 0 0 3px rgba(59,130,246,.12) !important;
}

[data-testid="stChatInputContainer"] textarea,
[data-testid="stChatInputContainer"] input {
    caret-color: #60A5FA !important;
    font-size: .88rem !important;
    font-family: 'Inter', sans-serif !important;
}

[data-testid="stChatInputContainer"] textarea::placeholder,
[data-testid="stChatInputContainer"] input::placeholder {
    color: #6B7E99 !important;
}

[data-testid="stChatInputSubmitButton"] > button,
[data-testid="stChatInputContainer"] button {
    background: #2563EB !important;
    border-radius: 9px !important;
    color: white !important;
    border: none !important;
}

[data-testid="stChatInputSubmitButton"] > button:hover,
[data-testid="stChatInputContainer"] button:hover {
    background: #3B82F6 !important;
}

/* ── Back-to-home button ─────────────────────────────────────────────────── */
[data-testid="stButton"][data-key="btn_back_home"] > button {
    background: transparent !important;
    color: #94A3B8 !important;
    border: 1px solid #1E2D45 !important;
    border-radius: 8px !important;
    font-size: .78rem !important;
    font-weight: 500 !important;
    padding: 4px 12px !important;
    min-height: 30px !important;
    height: 30px !important;
    line-height: 1 !important;
    transition: all .15s ease !important;
}
[data-testid="stButton"][data-key="btn_back_home"] > button:hover {
    background: #111D2E !important;
    color: #F1F5F9 !important;
    border-color: #3B82F6 !important;
}

/* ── Quick actions ───────────────────────────────────────────────────────── */
div[data-testid="stButton"] > button {
    border-radius: 9px !important;
    transition: all .18s ease !important;
    font-weight: 600 !important;
}

[data-testid="stHorizontalBlock"] [data-testid="stButton"] > button {
    background: #111D2E !important;
    color: #B9C9DD !important;
    border: 1px solid #293C55 !important;
    font-size: .75rem !important;
    min-height: 40px !important;
    padding: 7px 8px !important;
}

[data-testid="stHorizontalBlock"] [data-testid="stButton"] > button:hover {
    background: #1A2B45 !important;
    border-color: #3B82F6 !important;
    color: #FFFFFF !important;
    transform: translateY(-2px);
}

/* ── Booking rows ───────────────────────────────────────────────────────── */
.booking-row {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    padding: 11px 0;
    border-bottom: 1px solid #1A2338;
}

.booking-row:last-child {
    border-bottom: none;
}

.booking-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-top: 6px;
    flex-shrink: 0;
}

.dot-green {
    background: #22C55E;
    box-shadow: 0 0 9px rgba(34,197,94,.45);
}

.dot-red {
    background: #EF4444;
    box-shadow: 0 0 8px rgba(239,68,68,.35);
}

.booking-room {
    color: #E3ECF8;
    font-size: .8rem;
    font-weight: 700;
}

.booking-time {
    color: #9BAAC0;
    font-size: .71rem;
    margin-top: 4px;
}

.booking-id {
    color: #657991;
    font-size: .66rem;
    margin-top: 3px;
    font-family: monospace;
}

.status-pill {
    margin-left: auto;
    font-size: .63rem;
    padding: 4px 7px;
    border-radius: 5px;
    white-space: nowrap;
    font-weight: 700;
}

.status-booked {
    color: #4ADE80;
    background: rgba(34,197,94,.1);
}

.status-other {
    color: #FCA5A5;
    background: rgba(239,68,68,.1);
}

/* ── Memory facts ───────────────────────────────────────────────────────── */
.fact-row {
    padding: 10px 0;
    display: flex;
    align-items: flex-start;
    gap: 8px;
    border-bottom: 1px solid #1A2338;
}

.fact-row:last-child {
    border-bottom: none;
}

.fact-key {
    color: #DCE7F5;
    font-size: .77rem;
    font-weight: 600;
    overflow-wrap: anywhere;
}

.fact-value {
    color: #8FA1B8;
    font-size: .72rem;
    margin-top: 4px;
    line-height: 1.5;
    overflow-wrap: anywhere;
}

.scope-tag {
    font-size: .61rem;
    font-weight: 700;
    padding: 4px 7px;
    border-radius: 5px;
    white-space: nowrap;
    margin-left: auto;
}

.scope-private {
    background: rgba(245,158,11,.11);
    color: #FBBF24;
    border: 1px solid rgba(245,158,11,.2);
}

.scope-shared {
    background: rgba(59,130,246,.12);
    color: #60A5FA;
    border: 1px solid rgba(59,130,246,.25);
}

.empty-state {
    color: #778BA5;
    text-align: center;
    font-size: .75rem;
    padding: 17px 5px;
}

/* ── Analytics ─────────────────────────────────────────────────────────── */
.model-row {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    padding: 11px 0;
    border-bottom: 1px solid #1A2338;
    font-size: .72rem;
}

.model-row:last-child {
    border-bottom: none;
}

.model-name {
    color: #A9B9CE;
    max-width: 65%;
    overflow-wrap: anywhere;
}

.model-metrics {
    text-align: right;
    color: #DCE7F5;
    line-height: 1.8;
}

.metric-blue { color: #60A5FA; }
.metric-purple { color: #C4B5FD; }

.small-note {
    font-size: .65rem;
    color: #74869E;
    line-height: 1.6;
    margin-top: 10px;
}

/* ── Expander and alerts ────────────────────────────────────────────────── */
[data-testid="stExpander"] {
    background: #0E1626 !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
}

[data-testid="stExpander"] summary {
    color: #CBD8E8 !important;
}

[data-testid="stAlert"] {
    border-radius: 10px !important;
}

/* ── Responsive ─────────────────────────────────────────────────────────── */
@media (max-width: 850px) {
    .block-container {
        padding: 1rem .8rem 6rem !important;
    }

    .top-header {
        flex-direction: column;
        align-items: flex-start;
    }

    .header-meta {
        justify-content: flex-start;
    }

    .welcome-features {
        grid-template-columns: repeat(2, 1fr);
    }
}

@media (max-width: 600px) {
    .welcome-card {
        padding: 24px 15px;
    }

    .meta-pill {
        font-size: .65rem;
    }
}
</style>
""", unsafe_allow_html=True)


# ── Helpers ───────────────────────────────────────────────────────────────────
def safe(value) -> str:
    """Escape dynamic values before inserting them into HTML."""
    return html.escape(str(value), quote=True)


@st.cache_resource
def _get_db_conn():
    from db.database import get_conn, ensure_seeded, _DB_FILE
    ensure_seeded()
    return get_conn(_DB_FILE)


def _member_name(conn, member_id: str) -> str:
    row = conn.execute(
        "SELECT name FROM members WHERE member_id=?",
        (member_id,)
    ).fetchone()
    return row["name"] if row else member_id


def _get_or_create_agent(member_id: str, session_date: str, backend: str):
    gemini_key = os.environ.get("GEMINI_API_KEY", "")
    gemini_model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    groq_key = os.environ.get("GROQ_API_KEY", "")
    groq_model = os.environ.get("GROQ_MODEL", "qwen/qwen3.8-27b")

    key = (
        f"{member_id}|{session_date}|{backend}|"
        f"{gemini_key}|{gemini_model}|{groq_key}|{groq_model}"
    )

    if st.session_state.get("agent_key") != key:
        from agent import start_session
        try:
            agent = start_session(
                member_id=member_id,
                session_date=session_date,
                backend=backend,
                conn=_get_db_conn(),
            )
        except ValueError as exc:
            st.error(f"Cannot start agent: {exc}")
            st.stop()

        st.session_state["agent"] = agent
        st.session_state["agent_key"] = key
        st.session_state.setdefault("history", [])

    return st.session_state["agent"]


def _memory_snapshot(conn, account_id: str, member_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT key, value, scope, member_id
           FROM memory_facts
           WHERE account_id=? AND (scope='shared' OR member_id=?)
           ORDER BY updated_at DESC""",
        (account_id, member_id),
    ).fetchall()
    return [dict(row) for row in rows]


def _bookings_snapshot(conn, member_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT booking_id, room_id, date, start, end, status
           FROM bookings
           WHERE member_id=?
           ORDER BY date DESC LIMIT 10""",
        (member_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def _render_bookings(bookings: list[dict]) -> str:
    if not bookings:
        return "<div class='empty-state'>📅 No bookings yet</div>"

    result = ""
    for booking in bookings:
        booked = booking["status"] == "booked"
        dot = "dot-green" if booked else "dot-red"
        status_class = "status-booked" if booked else "status-other"

        result += f"""
        <div class="booking-row">
            <div class="booking-dot {dot}"></div>
            <div style="flex:1;min-width:0;">
                <div class="booking-room">{safe(booking['room_id'])}</div>
                <div class="booking-time">
                    {safe(booking['date'])} ·
                    {_fmt_time(booking['start'])} – {_fmt_time(booking['end'])}
                </div>
                <div class="booking-id">{safe(booking['booking_id'])}</div>
            </div>
            <span class="status-pill {status_class}">
                {safe(booking['status']).upper()}
            </span>
        </div>
        """
    return result


def _render_facts(facts: list[dict]) -> str:
    if not facts:
        return "<div class='empty-state'>🧠 No memory facts yet</div>"

    result = ""
    for fact in facts:
        private = fact["scope"] == "private"
        tag_class = "scope-private" if private else "scope-shared"
        tag_label = "PRIVATE" if private else "SHARED"

        result += f"""
        <div class="fact-row">
            <div style="flex:1;min-width:0;">
                <div class="fact-key">{safe(fact['key'])}</div>
                <div class="fact-value">{safe(fact['value'])}</div>
            </div>
            <span class="scope-tag {tag_class}">{tag_label}</span>
        </div>
        """
    return result


@st.cache_data(ttl=5)
def _get_model_stats() -> dict:
    log_path = ROOT / "logs" / "run.log"

    if not log_path.exists():
        return {}

    per_model: dict = defaultdict(
        lambda: {"calls": 0, "ptok": 0, "ctok": 0, "lat": 0.0, "_last": 0}
    )

    try:
        lines = log_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}

    for index, line in enumerate(lines):
        try:
            record = json.loads(line)
        except (ValueError, TypeError):
            continue

        if record.get("kind") != "llm_call":
            continue

        model = str(record.get("model", "Unknown"))
        data = per_model[model]
        data["calls"] += 1
        data["ptok"] += record.get("prompt_tokens", 0)
        data["ctok"] += record.get("completion_tokens", 0)
        data["lat"] += record.get("latency_ms", 0.0)
        data["_last"] = index

    return dict(per_model)


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:

    st.html("""
    <div style="text-align:center;padding:14px 0 18px;">
        <div style="
            width:57px;height:57px;margin:auto;
            display:flex;align-items:center;justify-content:center;
            background:linear-gradient(145deg,#2563EB,#1D4ED8);
            border-radius:17px;font-size:29px;
            box-shadow:0 6px 20px rgba(37,99,235,.30);">
            🏢
        </div>
        <div style="font-size:1.2rem;font-weight:800;
                    color:#F1F5F9;margin-top:12px;">
            ServiceMate
        </div>
        <div style="font-size:.69rem;color:#8192AA;margin-top:4px;">
            OFFICE FACILITIES ASSISTANT
        </div>
        <div style="margin-top:11px;">
            <span style="
                background:rgba(59,130,246,.12);
                border:1px solid rgba(59,130,246,.25);
                color:#60A5FA;padding:5px 10px;
                border-radius:20px;font-size:.65rem;font-weight:700;">
                ● SYSTEM READY
            </span>
        </div>
    </div>
    """)

    st.divider()

    st.markdown("##### 👤 SESSION CONFIGURATION")

    # Auto-reset the stored session date if it drifted more than 1 day into the past
    # (happens when an old hardcoded default or a previous day's value was persisted).
    _stored = st.session_state.get("session_date")
    if _stored is not None and isinstance(_stored, date) and _stored < date.today():
        st.session_state["session_date"] = date.today()

    _db_members = {
        r["member_id"]: r["name"]
        for r in _get_db_conn().execute(
            "SELECT member_id, name FROM members ORDER BY member_id"
        ).fetchall()
    }
    member_id = st.selectbox(
        "Member",
        options=list(_db_members.keys()),
        format_func=lambda m: f"👤 {_db_members.get(m, m)} ({m})",
        key="member_select",
    )

    # Prevent cross-member conversation exposure
    previous_member = st.session_state.get("active_history_member")
    if previous_member != member_id:
        for key in ("agent", "agent_key", "history", "_pending_input"):
            st.session_state.pop(key, None)
        st.session_state["active_history_member"] = member_id

    session_date = st.date_input(
        "Session date",
        value=date.today(),
        min_value=date.today(),
        max_value=date(2030, 12, 31),
        key="session_date",
    ).strftime("%Y-%m-%d")

    st.divider()

    st.markdown("##### ⚡ AI CONFIGURATION")

    backend = st.radio(
        "LLM Backend",
        options=["mock", "gemini", "groq"],
        format_func=lambda b: {
            "mock": "⚙️ Mock · Offline",
            "gemini": "✨ Gemini · Google",
            "groq": "⚡ Groq · Fast LPU",
        }[b],
        key="backend_select",
        label_visibility="collapsed",
    )

    os.environ["SERVICEMATE_LLM"] = backend

    if backend == "gemini":
        st.markdown("**Gemini API Key**")
        api_key_input = st.text_input(
            "Paste your Gemini key",
            type="password",
            placeholder="Enter API key...",
            key="gemini_api_key_input",
            help="Get a key at aistudio.google.com/app/apikey",
        )
        applied_key = st.session_state.get("applied_gemini_key", "")

        if st.button("✓ Apply Gemini Key", use_container_width=True, key="apply_gemini_key_btn"):
            if api_key_input:
                clean_key = "".join(c for c in api_key_input if c.isprintable()).strip()
                os.environ["GEMINI_API_KEY"] = clean_key
                st.session_state["applied_gemini_key"] = clean_key
                st.session_state.pop("model_select", None)
                for k in ("agent", "agent_key"):
                    st.session_state.pop(k, None)
                st.rerun()
            else:
                st.warning("Please enter your API key first.")

        if applied_key:
            os.environ["GEMINI_API_KEY"] = applied_key
            st.success("Gemini key applied")
        else:
            st.info("API key required to chat")

        st.markdown("**Gemini Model**")
        gemini_models = [
            "gemini-3.5-flash-lite",
            "gemini-3.5-flash",
            "gemini-1.5-flash",
            "gemini-1.5-pro",
            "gemini-2.5-pro",
        ]
        if st.session_state.get("model_select") not in gemini_models:
            st.session_state.pop("model_select", None)
        gemini_model = st.selectbox(
            "Model", options=gemini_models, key="model_select",
            label_visibility="collapsed",
        )
        os.environ["GEMINI_MODEL"] = gemini_model

    elif backend == "groq":
        st.markdown("**Groq API Key**")
        groq_key_input = st.text_input(
            "Paste your Groq key",
            type="password",
            placeholder="Enter API key...",
            key="groq_api_key_input",
            help="Get a key at console.groq.com/keys",
        )
        applied_groq_key = st.session_state.get("applied_groq_key", "")

        if st.button("✓ Apply Groq Key", use_container_width=True, key="apply_groq_key_btn"):
            if groq_key_input:
                clean_key = "".join(c for c in groq_key_input if c.isprintable()).strip()
                os.environ["GROQ_API_KEY"] = clean_key
                st.session_state["applied_groq_key"] = clean_key
                st.session_state.pop("groq_model_select", None)
                for k in ("agent", "agent_key"):
                    st.session_state.pop(k, None)
                st.rerun()
            else:
                st.warning("Please enter your API key first.")

        if applied_groq_key:
            os.environ["GROQ_API_KEY"] = applied_groq_key
            st.success("Groq key applied")
        else:
            st.info("API key required to chat")

        st.markdown("**Groq Model**")
        groq_models = [
            "qwen/qwen3.8-27b",
            "openai/gpt-oss-20b",
            "openai/gpt-oss-120b",
            "gemma2-9b-it",
        ]
        if st.session_state.get("groq_model_select") not in groq_models:
            st.session_state.pop("groq_model_select", None)
        groq_model = st.selectbox(
            "Model", options=groq_models, key="groq_model_select",
            label_visibility="collapsed",
        )
        os.environ["GROQ_MODEL"] = groq_model

    st.divider()

    st.markdown("##### 🛠️ SESSION ACTIONS")

    if st.button("＋ New conversation", use_container_width=True):
        history = st.session_state.get("history", [])
        if history:
            import datetime
            preview = next(
                (m["text"][:45] for m in history if m["role"] == "user"),
                "Conversation",
            )
            ts = datetime.datetime.now().strftime("%b %d, %I:%M %p")
            past_list = st.session_state.setdefault("past_conversations", [])
            conv_id = f"conv_{len(past_list)}"
            past_list.insert(0, {
                "id": conv_id,
                "member_id": member_id,
                "timestamp": ts,
                "preview": preview,
                "messages": list(history),
            })
        for key in ("agent", "agent_key", "history", "_pending_input"):
            st.session_state.pop(key, None)
        st.rerun()

    # Past conversations
    past = [
        c for c in st.session_state.get("past_conversations", [])
        if c.get("member_id") == member_id
    ]
    if past:
        st.markdown(
            "<div style='font-size:.72rem;color:#8192AA;"
            "text-transform:uppercase;letter-spacing:.06em;"
            "margin:10px 0 4px;'>💬 Past Conversations</div>",
            unsafe_allow_html=True,
        )

        def _load_past(conv_id: str) -> None:
            selected_member = st.session_state.get("member_select")
            if selected_member != st.session_state.get("active_history_member"):
                return
            for c in st.session_state.get("past_conversations", []):
                if c["id"] == conv_id and c.get("member_id") == selected_member:
                    st.session_state["history"] = list(c["messages"])
                    st.session_state.pop("_pending_input", None)
                    break

        for conv in past:
            preview_text = conv["preview"][:32] + ("…" if len(conv["preview"]) > 32 else "")
            st.button(
                f"🕐 {preview_text}  ·  {conv['timestamp']}",
                key=f"load_{conv['id']}",
                use_container_width=True,
                on_click=_load_past,
                args=(conv["id"],),
            )

    if st.button("🗑️ Reset database", use_container_width=True):
        from db.database import reset_db, seed
        reset_db(_get_db_conn())
        seed(_get_db_conn())
        st.cache_resource.clear()
        for key in ("agent", "agent_key", "history", "_pending_input"):
            st.session_state.pop(key, None)
        st.rerun()

    st.divider()

    _acct = _get_db_conn().execute("SELECT account_id, label FROM accounts LIMIT 1").fetchone()
    _acct_label = f"{_acct['label']} · {_acct['account_id']}" if _acct else "ACC-100"
    st.html(f"""
    <div style="text-align:center;padding:10px 0;
                font-size:.67rem;line-height:1.9;color:#75879E;">
        <b style="color:#A7B7CC;">GROUP 110</b><br>
        AIMLCZG521<br>
        {_acct_label}<br>
        <span style="color:#60A5FA;">● Private memory isolation enabled</span>
    </div>
    """)


# ── Main application state ────────────────────────────────────────────────────
agent = _get_or_create_agent(member_id, session_date, backend)
conn = _get_db_conn()
member_name = _member_name(conn, member_id)

backend_label = (
    "Mock" if backend == "mock"
    else f"Groq · {os.environ.get('GROQ_MODEL', '')}"
    if backend == "groq"
    else f"Gemini · {os.environ.get('GEMINI_MODEL', '')}"
)


# ── Header ────────────────────────────────────────────────────────────────────
st.html(f"""
<div class="top-header">
    <div class="brand-area">
        <div class="brand-icon">🏢</div>
        <div>
            <div class="brand-title">ServiceMate</div>
            <div class="brand-subtitle">
                AI-Powered Workplace Management Assistant
            </div>
        </div>
    </div>
    <div class="header-meta">
        <div class="meta-pill">👤 <strong>{safe(member_name)}</strong></div>
        <div class="meta-pill">⚡ {safe(backend_label)}</div>
    </div>
</div>
""")


# ── Data snapshots ────────────────────────────────────────────────────────────
bookings = _bookings_snapshot(conn, member_id)
facts = _memory_snapshot(conn, agent.account_id, member_id)
model_stats = _get_model_stats()
total_calls = sum(data["calls"] for data in model_stats.values())

active_bookings = sum(b["status"] == "booked" for b in bookings)
shared_count = sum(f["scope"] == "shared" for f in facts)
private_count = sum(f["scope"] == "private" for f in facts)


# ── Main two-column layout ────────────────────────────────────────────────────
import datetime as _dt


def _go_home():
    """Save the current chat, then return to the ServiceMate welcome page."""
    h = st.session_state.get("history", [])
    if h:
        preview = next(
            (m["text"][:45] for m in h if m["role"] == "user"),
            "Conversation",
        )
        ts = _dt.datetime.now().strftime("%b %d, %I:%M %p")
        past_list = st.session_state.setdefault("past_conversations", [])
        conv_id = f"conv_{len(past_list)}"
        past_list.insert(0, {
            "id": conv_id,
            "member_id": st.session_state.get("member_select"),
            "timestamp": ts,
            "preview": preview,
            "messages": list(h),
        })
    for key in ("agent", "agent_key", "history", "_pending_input"):
        st.session_state.pop(key, None)


# Always available, including on the welcome screen.
st.button("⌂  Home", key="btn_back_home", on_click=_go_home)

chat_col, panel_col = st.columns([2.5, 1], gap="medium")

# ── Chat section ──────────────────────────────────────────────────────────────
with chat_col:
    with st.container(border=True):
        st.html("""
        <div class="section-heading">
            <div>
                <div class="section-title">💬 Assistant Conversation</div>
                <div class="section-subtitle">
                    Book rooms, manage facilities and personalise your experience
                </div>
            </div>
        </div>
        """)

        history: list[dict] = st.session_state.get("history", [])

        # Welcome screen
        if not history:
            st.html(f"""
            <div class="welcome-card">
                <div class="welcome-icon">🏢</div>
                <div class="welcome-title">Hello, {safe(member_name)}!</div>
                <div class="welcome-desc">
                    Welcome to your smart workplace assistant.
                    Manage meeting rooms, maintenance requests
                    and personalised preferences through one
                    intelligent conversational platform.
                </div>
                </div>
            """)

        else:
            for msg in history:
                role = "user" if msg["role"] == "user" else "assistant"
                with st.chat_message(role, avatar="🏢" if role == "assistant" else "👤"):
                    if role == "user":
                        st.markdown(
                            f'<span class="role-user"></span>{safe(msg["text"])}',
                            unsafe_allow_html=True,
                        )
                    else:
                        st.markdown(msg["text"])

            # Process pending message
            if st.session_state.get("_pending_input"):
                pending_text = st.session_state.pop("_pending_input")
                with st.chat_message("assistant", avatar="🏢"):
                    with st.spinner("ServiceMate is thinking..."):
                        reply = agent.handle_turn(pending_text)
                    st.markdown(reply)
                st.session_state.setdefault("history", []).append({
                    "role": "bot",
                    "text": reply,
                })
                st.rerun()

        # Quick actions — welcome screen only
        if not history:
            st.html("""
            <div style="margin:18px 0 9px;">
                <div class="section-title" style="font-size:.79rem;">
                    ✨ QUICK ACTIONS
                </div>
                <div class="section-subtitle">
                    Start with one of these common requests
                </div>
            </div>
            """)

            _sd = session_date if isinstance(session_date, date) else date.fromisoformat(str(session_date))
            _next_day = (_sd + timedelta(days=1)).strftime("%Y-%m-%d")
            _now_h = _dt.datetime.now().hour
            _start_h = (_now_h + 1) % 24
            _end_h   = (_start_h + 1) % 24
            def _fmt_ampm(h: int) -> str:
                suffix = "am" if h < 12 else "pm"
                return f"{h % 12 or 12}{suffix}"
            _slot = f"{_fmt_ampm(_start_h)} to {_fmt_ampm(_end_h)}"
            suggestions = [
                ("🔍 Check rooms",   f"Check room availability for today from {_slot}"),
                ("📅 Book Kestrel",  f"Book Kestrel on {_next_day} from {_slot}"),
                ("📋 My bookings",   "What are my bookings?"),
                ("🔧 Raise ticket",  "I need to raise a maintenance ticket"),
            ]

            first_row  = st.columns(2)
            second_row = st.columns(2)
            action_columns = first_row + second_row

            for index, (label, message) in enumerate(suggestions):
                with action_columns[index]:
                    if st.button(label, key=f"chip_{index}", use_container_width=True):
                        missing_key = (
                            backend == "gemini" and not st.session_state.get("applied_gemini_key")
                        ) or (
                            backend == "groq" and not st.session_state.get("applied_groq_key")
                        )
                        if missing_key:
                            st.toast("Please apply your API key in the sidebar.")
                        else:
                            # Quick actions always start fresh — clear any stale pending
                            ag = st.session_state.get("agent")
                            if ag and ag.pending:
                                from pending import pending_clear
                                ag.pending = None
                                pending_clear(ag.conn, ag.account_id, ag.member_id)
                            st.session_state.setdefault("history", []).append({
                                "role": "user", "text": message,
                            })
                            st.session_state["_pending_input"] = message
                            st.rerun()

            # Save a user-provided fact directly to this member's long-term memory.
            with st.expander("🧠 Save something to my memory"):
                st.caption(
                    "Tell ServiceMate something you want it to remember. "
                    "It will be stored privately for the selected member."
                )
                with st.form("quick_memory_form", clear_on_submit=True):
                    memory_note = st.text_area(
                        "What should I remember?",
                        placeholder="e.g. I prefer quiet rooms away from the elevator.",
                        max_chars=500,
                        key="quick_memory_note",
                    )
                    save_memory_clicked = st.form_submit_button(
                        "💾 Save to my memory",
                        use_container_width=True,
                    )
                if save_memory_clicked:
                    if not memory_note.strip():
                        st.warning("Please enter something to remember.")
                    else:
                        from memory.store import MemoryStore
                        memory_store = MemoryStore(conn, agent.account_id, member_id)
                        memory_store.save_note(memory_note)
                        st.success("Saved to your private memory.")
                        st.rerun()

    # Chat input — sits below the chat box
    if prompt := st.chat_input(
        "Message ServiceMate...  (e.g. Is Kestrel free tomorrow 2–3pm?)"
    ):
        missing_key = (
            backend == "gemini" and not st.session_state.get("applied_gemini_key")
        ) or (
            backend == "groq" and not st.session_state.get("applied_groq_key")
        )
        if missing_key:
            st.toast("Enter your API key in the sidebar and apply it first.")
        else:
            st.session_state.setdefault("history", []).append({
                "role": "user", "text": prompt,
            })
            st.session_state["_pending_input"] = prompt
            st.rerun()


# ── Right information panel ───────────────────────────────────────────────────
with panel_col:
    with st.container(border=True):
        st.markdown("#### 📅 My Bookings")

        booked_count    = sum(b["status"] == "booked"    for b in bookings)
        cancelled_count = sum(b["status"] == "cancelled" for b in bookings)

        b1, b2 = st.columns(2)
        b1.metric("Booked",    booked_count)
        b2.metric("Cancelled", cancelled_count)

        booking_filter = st.selectbox(
            "Booking status",
            ["All", "Booked", "Cancelled"],
            key="booking_status_filter",
        )

        booking_search = st.text_input(
            "Search bookings",
            placeholder="Room or booking ID",
            key="booking_search",
        )

        filtered_bookings = [
            b for b in bookings
            if (
                booking_filter == "All"
                or b["status"].lower() == booking_filter.lower()
            ) and (
                booking_search.lower() in str(b["room_id"]).lower()
                or booking_search.lower() in str(b["booking_id"]).lower()
            )
        ]

        st.caption(f"Showing {len(filtered_bookings)} of {len(bookings)} recent bookings")

        st.html(f"""
        <div class="panel-card">
            {_render_bookings(filtered_bookings)}
        </div>
        """)

        # Memory facts
        st.html(f"""
        <div class="panel-card">
            <div class="panel-title">
                <span class="panel-title-icon">🧠</span>
                Memory Facts
            </div>
            {_render_facts(facts)}
        </div>
        """)

        # Model analytics
        if model_stats:
            analytics_html = ""
            for model, data in sorted(
                model_stats.items(),
                key=lambda item: item[1]["_last"],
                reverse=True,
            ):
                calls = data["calls"]
                average_ms = data["lat"] / calls if calls else 0
                total_tokens = data["ptok"] + data["ctok"]
                analytics_html += f"""
                <div class="model-row">
                    <div class="model-name">{safe(model)}</div>
                    <div class="model-metrics">
                        <div>{calls} calls</div>
                        <div class="metric-blue">{total_tokens:,} tokens</div>
                        <div class="metric-purple">{average_ms:.0f} ms avg.</div>
                    </div>
                </div>
                """

            st.html(f"""
            <div class="panel-card">
                <div class="panel-title">
                    <span class="panel-title-icon">⚡</span>
                    Model Analytics
                    <span style="margin-left:auto;font-size:.72rem;
                                 color:#60A5FA;font-weight:600;">
                        {total_calls} calls
                    </span>
                </div>
                {analytics_html}
                <div class="small-note">
                    Source: logs/run.log<br>
                    Tokens = prompt + completion<br>
                    Latency = average milliseconds per call
                </div>
            </div>
            """)
        else:
            st.html("""
            <div class="panel-card">
                <div class="panel-title">
                    <span class="panel-title-icon">⚡</span>
                    Model Analytics
                </div>
                <div class="empty-state">No model usage data yet.</div>
            </div>
            """)

        # Debug expander
        state = agent.state
        with st.expander("⚙️ Advanced Debug Information", expanded=False):
            st.json({
                "turn": state.turn,
                "pending": str(state.pending) if state.pending else None,
                "slots": state.slots,
            })
