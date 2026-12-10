"""tests/conftest.py — Shared fixtures for all test modules."""
import pytest
from db.database import get_conn, reset_db, seed
from agent import Agent


@pytest.fixture
def conn():
    c = get_conn(":memory:")
    reset_db(c)
    seed(c)
    yield c


@pytest.fixture
def agent(conn):
    return Agent(conn, account_id="ACC-100", member_id="MEM-1",
                 session_date="2026-01-15")
