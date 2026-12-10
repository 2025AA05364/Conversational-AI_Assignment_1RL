"""
streamlit_app.py — User Interface
Group 110 | Variant V03 | AIMLCZG521

Streamlit chat UI for ServiceMate.

Run:
    cd ServiceMate
    streamlit run streamlit_app.py

Author: Dinesh B M (2025AA05364)
"""
from __future__ import annotations

import streamlit as st
from app import Agent, get_conn, reset_db, seed

st.set_page_config(page_title="ServiceMate", page_icon="🏢", layout="centered")

st.title("🏢 ServiceMate")
st.caption("Office Facilities Desk — Group 110, Variant V03")

# ── session state ──────────────────────────────────────────────────────────────
if "agent" not in st.session_state:
    conn = get_conn(":memory:")
    reset_db(conn)
    seed(conn)
    st.session_state.agent = Agent(conn, session_date="2026-01-15")
    st.session_state.history: list[dict] = []

agent: Agent = st.session_state.agent

# ── render chat history ────────────────────────────────────────────────────────
for msg in st.session_state.history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ── input ──────────────────────────────────────────────────────────────────────
if prompt := st.chat_input("Ask about rooms, bookings, or maintenance…"):
    st.session_state.history.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    reply = agent.handle_turn(prompt)
    st.session_state.history.append({"role": "assistant", "content": reply})
    with st.chat_message("assistant"):
        st.markdown(reply)

# ── sidebar: token usage ───────────────────────────────────────────────────────
with st.sidebar:
    st.subheader("Token Usage")
    total_p = sum(c["prompt_tokens"]     for c in agent.call_log)
    total_c = sum(c["completion_tokens"] for c in agent.call_log)
    st.metric("Prompt tokens",     total_p)
    st.metric("Completion tokens", total_c)
    st.metric("Total tokens",      total_p + total_c)
    st.caption("Estimates via len//4 approximation")

    if st.button("Reset conversation"):
        conn = get_conn(":memory:")
        reset_db(conn)
        seed(conn)
        st.session_state.agent   = Agent(conn, session_date="2026-01-15")
        st.session_state.history = []
        st.rerun()
