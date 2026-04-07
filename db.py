"""
AlloyDB connection management for macro_news_agent_api.

Uses google-cloud-alloydb-connector with pg8000 driver for secure,
IAM-authorized connections from Cloud Run. Falls back to a standard
PostgreSQL connection string for local development.
"""

import os
import uuid
import json
import logging
from datetime import datetime, timezone
from contextlib import contextmanager

import sqlalchemy
from sqlalchemy import (
    Column, String, Text, Float, DateTime, Integer, Numeric, Boolean,
    MetaData, Table, create_engine, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ALLOYDB_INSTANCE_URI = os.environ.get("ALLOYDB_INSTANCE_URI", "")
ALLOYDB_DB_USER = os.environ.get("ALLOYDB_DB_USER", "macro_agent")
ALLOYDB_DB_PASSWORD = os.environ.get("ALLOYDB_DB_PASSWORD", "")
ALLOYDB_DB_NAME = os.environ.get("ALLOYDB_DB_NAME", "macro_intelligence")
ALLOYDB_IAM_AUTH = os.environ.get("ALLOYDB_IAM_AUTH", "false").lower() == "true"

# Fallback: standard connection string for local dev (e.g. local PostgreSQL)
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# ---------------------------------------------------------------------------
# Schema definition
# ---------------------------------------------------------------------------

metadata_obj = MetaData()

trump_behavior_patterns = Table(
    "trump_behavior_patterns",
    metadata_obj,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("session_id", String(36), nullable=False, index=True),
    Column("pattern_type", String(100), nullable=False, index=True),
    Column("description", Text, nullable=False),
    Column("affected_sectors", JSONB, default=[]),
    Column("confidence_score", Float, default=0.0),
    Column("source_news", JSONB, default=[]),
    Column("metadata_extra", JSONB, default={}),
    Column("created_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
)

analysis_sessions = Table(
    "analysis_sessions",
    metadata_obj,
    Column("id", String(36), primary_key=True),
    Column("question", Text, nullable=False),
    Column("macro_news_summary", Text, default=""),
    Column("trump_analysis", Text, default=""),
    Column("synthesized_report", Text, default=""),
    Column("sources", JSONB, default=[]),
    Column("created_at", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
)

# TACO Theory metrics: VIX, WTI Crude, US 10-Year Treasury Yield
# Boolean threshold columns are GENERATED in PostgreSQL (see db_init.sql);
# here we define them as server_default=False so SQLAlchemy can read them.
taco_macro_metrics = Table(
    "taco_macro_metrics",
    metadata_obj,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("timestamp", DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)),
    Column("vix_value", Numeric(10, 4)),
    Column("wti_value", Numeric(10, 4)),
    Column("us10y_value", Numeric(10, 4)),
    # These are GENERATED ALWAYS AS columns in PostgreSQL.
    # SQLAlchemy sees them as read-only after INSERT.
    Column("is_vix_extreme", Boolean, server_default=text("false")),
    Column("is_wti_extreme", Boolean, server_default=text("false")),
    Column("is_us10y_extreme", Boolean, server_default=text("false")),
    Column("system_breaking_point", Boolean, server_default=text("false")),
)

# ---------------------------------------------------------------------------
# Engine singleton
# ---------------------------------------------------------------------------

_engine = None
_connector = None


def _create_alloydb_engine():
    """Create engine via AlloyDB Python Connector (for Cloud Run)."""
    global _connector
    from google.cloud.alloydb.connector import Connector

    _connector = Connector()

    connect_kwargs = {
        "user": ALLOYDB_DB_USER,
        "db": ALLOYDB_DB_NAME,
    }

    if ALLOYDB_IAM_AUTH:
        connect_kwargs["enable_iam_auth"] = True
    else:
        connect_kwargs["password"] = ALLOYDB_DB_PASSWORD

    def getconn():
        return _connector.connect(
            ALLOYDB_INSTANCE_URI,
            "pg8000",
            **connect_kwargs,
        )

    engine = create_engine(
        "postgresql+pg8000://",
        creator=getconn,
        pool_size=3,
        max_overflow=5,
        pool_pre_ping=True,
        pool_recycle=180,
    )
    logger.info("AlloyDB engine created via Connector (instance=%s)", ALLOYDB_INSTANCE_URI)
    return engine


def _create_standard_engine():
    """Create engine via standard DATABASE_URL (for local dev)."""
    if not DATABASE_URL:
        raise RuntimeError(
            "Neither ALLOYDB_INSTANCE_URI nor DATABASE_URL is set. "
            "Cannot initialise database connection."
        )
    engine = create_engine(
        DATABASE_URL,
        pool_size=3,
        max_overflow=5,
        pool_pre_ping=True,
    )
    logger.info("Standard PostgreSQL engine created (url=%s)", DATABASE_URL[:40] + "...")
    return engine


def get_engine():
    """Return the singleton SQLAlchemy engine, creating it on first call."""
    global _engine
    if _engine is None:
        if ALLOYDB_INSTANCE_URI:
            _engine = _create_alloydb_engine()
        else:
            _engine = _create_standard_engine()
    return _engine


@contextmanager
def get_connection():
    """Yield a managed database connection."""
    engine = get_engine()
    with engine.connect() as conn:
        yield conn


def init_db():
    """Create tables if they don't exist. Safe to call on every startup."""
    engine = get_engine()
    metadata_obj.create_all(engine)
    logger.info("Database tables created / verified.")


# ---------------------------------------------------------------------------
# Data‑access helpers
# ---------------------------------------------------------------------------

def generate_session_id() -> str:
    return str(uuid.uuid4())


def save_analysis_session(
    session_id: str,
    question: str,
    macro_news_summary: str = "",
    trump_analysis: str = "",
    synthesized_report: str = "",
    sources: list | None = None,
):
    """Persist an analysis session row."""
    with get_connection() as conn:
        conn.execute(
            analysis_sessions.insert().values(
                id=session_id,
                question=question,
                macro_news_summary=macro_news_summary,
                trump_analysis=trump_analysis,
                synthesized_report=synthesized_report,
                sources=json.dumps(sources or []),
                created_at=datetime.now(timezone.utc),
            )
        )
        conn.commit()
    logger.info("Saved analysis session %s", session_id)


def save_behavior_pattern(
    session_id: str,
    pattern_type: str,
    description: str,
    affected_sectors: list | None = None,
    confidence_score: float = 0.0,
    source_news: list | None = None,
    metadata_extra: dict | None = None,
):
    """Insert a Trump behavior pattern row."""
    with get_connection() as conn:
        conn.execute(
            trump_behavior_patterns.insert().values(
                session_id=session_id,
                pattern_type=pattern_type,
                description=description,
                affected_sectors=json.dumps(affected_sectors or []),
                confidence_score=confidence_score,
                source_news=json.dumps(source_news or []),
                metadata_extra=json.dumps(metadata_extra or {}),
                created_at=datetime.now(timezone.utc),
            )
        )
        conn.commit()
    logger.info("Saved behavior pattern: type=%s, session=%s", pattern_type, session_id)


def get_recent_patterns(pattern_type: str | None = None, limit: int = 20) -> list[dict]:
    """Retrieve recent behavior patterns, optionally filtered by type."""
    with get_connection() as conn:
        query = "SELECT * FROM trump_behavior_patterns"
        params = {}
        if pattern_type:
            query += " WHERE pattern_type = :ptype"
            params["ptype"] = pattern_type
        query += " ORDER BY created_at DESC LIMIT :lim"
        params["lim"] = limit

        result = conn.execute(text(query), params)
        rows = result.mappings().all()
        return [dict(r) for r in rows]


def get_pattern_trends(days: int = 30) -> list[dict]:
    """Aggregate pattern counts over the given number of days."""
    with get_connection() as conn:
        query = text("""
            SELECT
                pattern_type,
                COUNT(*) as count,
                AVG(confidence_score) as avg_confidence,
                DATE(created_at) as date
            FROM trump_behavior_patterns
            WHERE created_at >= NOW() - INTERVAL ':days days'
            GROUP BY pattern_type, DATE(created_at)
            ORDER BY date DESC, count DESC
        """)
        result = conn.execute(query, {"days": days})
        rows = result.mappings().all()
        return [dict(r) for r in rows]


def get_analysis_sessions(limit: int = 10) -> list[dict]:
    """Retrieve recent analysis sessions."""
    with get_connection() as conn:
        query = text(
            "SELECT * FROM analysis_sessions ORDER BY created_at DESC LIMIT :lim"
        )
        result = conn.execute(query, {"lim": limit})
        rows = result.mappings().all()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# TACO Macro Metrics helpers
# ---------------------------------------------------------------------------

def insert_taco_metrics(vix: float, wti: float, us10y: float):
    """Insert a new row of TACO macro metrics.

    The boolean threshold columns (is_vix_extreme, is_wti_extreme,
    is_us10y_extreme, system_breaking_point) are computed automatically
    by PostgreSQL GENERATED columns.
    """
    with get_connection() as conn:
        conn.execute(text("""
            INSERT INTO taco_macro_metrics (timestamp, vix_value, wti_value, us10y_value)
            VALUES (NOW(), :vix, :wti, :us10y)
        """), {"vix": vix, "wti": wti, "us10y": us10y})
        conn.commit()
    logger.info("Inserted TACO metrics: VIX=%.2f, WTI=%.2f, US10Y=%.4f", vix, wti, us10y)


def get_latest_taco_metrics() -> dict | None:
    """Return the most recent row from taco_macro_metrics."""
    with get_connection() as conn:
        result = conn.execute(text("""
            SELECT id, timestamp, vix_value, wti_value, us10y_value,
                   is_vix_extreme, is_wti_extreme, is_us10y_extreme,
                   system_breaking_point
            FROM taco_macro_metrics
            ORDER BY timestamp DESC
            LIMIT 1
        """))
        row = result.mappings().first()
        if row is None:
            return None
        d = dict(row)
        # Serialize Decimal / datetime for JSON
        for k, v in d.items():
            if hasattr(v, "isoformat"):
                d[k] = v.isoformat()
            elif hasattr(v, "__float__"):
                d[k] = float(v)
        return d


def get_taco_metrics_history(limit: int = 50) -> list[dict]:
    """Return the most recent N rows from taco_macro_metrics."""
    with get_connection() as conn:
        result = conn.execute(text("""
            SELECT id, timestamp, vix_value, wti_value, us10y_value,
                   is_vix_extreme, is_wti_extreme, is_us10y_extreme,
                   system_breaking_point
            FROM taco_macro_metrics
            ORDER BY timestamp DESC
            LIMIT :lim
        """), {"lim": limit})
        rows = result.mappings().all()
        out = []
        for row in rows:
            d = dict(row)
            for k, v in d.items():
                if hasattr(v, "isoformat"):
                    d[k] = v.isoformat()
                elif hasattr(v, "__float__"):
                    d[k] = float(v)
            out.append(d)
        return out
