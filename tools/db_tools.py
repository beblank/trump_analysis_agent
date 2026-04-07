"""
ADK-compatible tool functions for the Trump Behavior Agent.

These are plain Python functions decorated so that ADK's LlmAgent can
invoke them during reasoning. They read/write to AlloyDB via the db module.
"""

import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# The session_id is injected at request time via the shared agent state.
# Tools read it from the tool_context.state dict.
# ---------------------------------------------------------------------------


def save_behavior_pattern(
    pattern_type: str,
    description: str,
    affected_sectors: str = "[]",
    confidence_score: float = 0.0,
    source_news: str = "[]",
) -> str:
    """Save a newly detected Trump behavior pattern to the database.

    Args:
        pattern_type: Category of behavior. One of: tariff_escalation,
            trade_negotiation, market_threat, policy_reversal,
            bilateral_pressure, sanctions_action, deregulation_signal.
        description: Detailed description of the behavior pattern observed.
        affected_sectors: JSON array string of affected market sectors,
            e.g. '["technology", "agriculture", "automotive"]'.
        confidence_score: Confidence level from 0.0 to 1.0.
        source_news: JSON array string of source article references,
            e.g. '[{"title": "...", "url": "..."}]'.

    Returns:
        Confirmation message with the saved pattern details.
    """
    from db import save_behavior_pattern as db_save, generate_session_id

    try:
        sectors = json.loads(affected_sectors) if isinstance(affected_sectors, str) else affected_sectors
        sources = json.loads(source_news) if isinstance(source_news, str) else source_news
    except json.JSONDecodeError:
        sectors = []
        sources = []

    # Use a shared session id if available, else generate one
    session_id = generate_session_id()

    try:
        db_save(
            session_id=session_id,
            pattern_type=pattern_type,
            description=description,
            affected_sectors=sectors,
            confidence_score=confidence_score,
            source_news=sources,
        )
        return (
            f"✅ Behavior pattern saved successfully.\n"
            f"  Type: {pattern_type}\n"
            f"  Confidence: {confidence_score}\n"
            f"  Sectors: {sectors}\n"
            f"  Session: {session_id}"
        )
    except Exception as e:
        logger.error("Failed to save behavior pattern: %s", e)
        return f"⚠️ Could not save pattern to database: {e}. Analysis continues without persistence."


def get_historical_patterns(
    pattern_type: Optional[str] = None,
    limit: int = 10,
) -> str:
    """Retrieve recent Trump behavior patterns from the database.

    Use this to check historical patterns before making a new analysis,
    so you can identify trends and compare with past behavior.

    Args:
        pattern_type: Optional filter by pattern category. If not provided,
            returns all types.
        limit: Maximum number of records to return (default 10).

    Returns:
        JSON string of historical behavior patterns.
    """
    from db import get_recent_patterns

    try:
        patterns = get_recent_patterns(pattern_type=pattern_type, limit=limit)
        if not patterns:
            return "No historical behavior patterns found in the database."

        # Convert datetime objects to strings for JSON serialization
        for p in patterns:
            for key, val in p.items():
                if hasattr(val, "isoformat"):
                    p[key] = val.isoformat()

        return json.dumps(patterns, indent=2, default=str)
    except Exception as e:
        logger.error("Failed to retrieve patterns: %s", e)
        return f"⚠️ Could not retrieve historical patterns: {e}. Proceeding without historical context."


def get_pattern_trends(days: int = 30) -> str:
    """Get aggregated trends of Trump behavior patterns over time.

    Useful for understanding whether certain behaviors (e.g. tariff
    escalation) are becoming more or less frequent.

    Args:
        days: Number of days to look back (default 30).

    Returns:
        JSON string of aggregated trend data grouped by pattern type and date.
    """
    from db import get_pattern_trends as db_trends

    try:
        trends = db_trends(days=days)
        if not trends:
            return "No trend data available yet. More analysis sessions needed."

        for t in trends:
            for key, val in t.items():
                if hasattr(val, "isoformat"):
                    t[key] = val.isoformat()

        return json.dumps(trends, indent=2, default=str)
    except Exception as e:
        logger.error("Failed to retrieve trends: %s", e)
        return f"⚠️ Could not retrieve trend data: {e}"
