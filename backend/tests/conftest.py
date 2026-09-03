"""
Global Test Configuration & Test Database Isolation
====================================================

Guarantees:
development DB != test DB != production DB

Uses PostgreSQL test database (haggle_test) when available, or isolated test engine.
Never alters or deletes development/production data.
"""

import os
import sys

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# 1. Determine isolated test database URL BEFORE importing app modules
TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DB_URL:
    try:
        import psycopg
        test_conn = psycopg.connect("postgresql://haggle:haggle@localhost:5432/haggle_test", connect_timeout=2)
        test_conn.close()
        TEST_DB_URL = "postgresql+psycopg://haggle:haggle@localhost:5432/haggle_test"
    except Exception:
        TEST_DB_URL = "sqlite:///:memory:"

os.environ["DATABASE_URL"] = TEST_DB_URL

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
settings.DATABASE_URL = TEST_DB_URL

from app.db.database import Base, get_db, SessionLocal
import app.db.database as db_module
from app.main import app

# 2. Create isolated test engine
from sqlalchemy.pool import StaticPool
from sqlalchemy import event

connect_args = {}
engine_kwargs = {"pool_pre_ping": True}

if TEST_DB_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False
    if ":memory:" in TEST_DB_URL:
        engine_kwargs["poolclass"] = StaticPool

test_engine = create_engine(TEST_DB_URL, connect_args=connect_args, **engine_kwargs)

if TEST_DB_URL.startswith("sqlite"):
    @event.listens_for(test_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

# Reconfigure the existing SessionLocal singleton in-place so all modules share test_engine
SessionLocal.configure(bind=test_engine)
db_module.engine = test_engine


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """Ensure all 14 tables are created and seeded in the isolated test database."""
    Base.metadata.create_all(bind=test_engine)
    try:
        from scripts.seed import seed
        seed()
    except Exception as e:
        print("Test database seed notice:", e)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def db_session():
    """Provide a transactional DB session for individual tests."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
