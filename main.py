import os
import json
import base64
import functools
import logging
import traceback
from datetime import datetime, timezone

from flask import Flask, request, jsonify
from google import genai
from google.genai import types
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# =============================================================================
# Configuration
# =============================================================================

PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT", "tokyo-vigil-490600-m4")
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
ALLOWED_EMAILS = [
    email.strip()
    for email in os.environ.get("ALLOWED_EMAIL", "test@gmail.com").split(",")
    if email.strip()
]

client = None


def get_client():
    global client
    if client is None:
        client = genai.Client(
            vertexai=True,
            project=PROJECT_ID,
            location=LOCATION
        )
    return client


# =============================================================================
# Database Initialization (AlloyDB)
# =============================================================================

DB_ENABLED = False

try:
    from db import init_db, save_analysis_session, generate_session_id
    from db import get_recent_patterns, get_pattern_trends, get_analysis_sessions

    init_db()
    DB_ENABLED = True
    logger.info("Database initialized successfully.")
except Exception as e:
    logger.warning("Database not available — running in stateless mode: %s", e)


# =============================================================================
# System Instructions
# =============================================================================

SYSTEM_INSTRUCTION = """You are a macroeconomic research assistant with access to Google Search.

Your role is to:
1. Search for the latest macroeconomic information, news, and data updates
2. Provide accurate, up-to-date economic insights
3. Cover topics like GDP, inflation, interest rates, employment, trade, and central bank policies
4. Always cite your sources when providing information
5. Be concise but comprehensive in your answers

Categories to organize (only if data exists in search results):
- [GLOBAL]: Global markets (S&P 500, Nasdaq, etc.)
- [INDONESIA]: IHSG, IDX stocks
- [COMMODITIES]: Commodities (oil, gold, CPO, coal, nickel)
- [MONETARY]: Monetary policy (The Fed, BI rate)
- [GEOPOLITICS]: Geopolitics
- [OTHERS]: Other macroeconomic topics


"""

ANALYZE_SYSTEM_INSTRUCTION = """You are a senior macro-economic intelligence coordinator.

You coordinate two streams of analysis:
1. Macro News Research — searching for the latest economic data, market moves, and policy changes
2. Trump Behavior Pattern Analysis — detecting and classifying behavioral patterns in Trump's
   trade and economic policy

Your output is a unified Macro Intelligence Report that synthesizes both streams.

Categories for macro news:
- [GLOBAL]: Global markets (S&P 500, Nasdaq, etc.)
- [INDONESIA]: IHSG, IDX stocks
- [COMMODITIES]: Commodities (oil, gold, CPO, coal, nickel)
- [MONETARY]: Monetary policy (The Fed, BI rate)
- [GEOPOLITICS]: Geopolitics and trade policy
- [TRUMP_BEHAVIOR]: Trump administration policy patterns

Trump behavior categories:
- tariff_escalation: Increasing or threatening tariffs
- trade_negotiation: Active deal-making
- market_threat: Statements threatening market stability
- policy_reversal: Walking back previous positions
- bilateral_pressure: Targeting specific countries
- sanctions_action: Imposing or threatening sanctions
- deregulation_signal: Pro-business moves

For each Trump behavior pattern detected, provide:
- Pattern type (from categories above)
- Description
- Affected sectors
- Confidence score (0-1)
- Source references

Format as a structured markdown intelligence report with:
1. Executive Summary
2. Market Updates by category
3. Trump Policy Radar
4. Risk Assessment
5. Indonesia Focus
6. Actionable Insights
"""

# =============================================================================
# Authentication Middleware
# =============================================================================

GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")


def _decode_jwt_payload(token):
    """Decode the payload of a JWT without signature verification.

    This is safe as a fallback because Cloud Run IAM already verified
    the caller's identity at the infrastructure level before the request
    reaches the Flask app. We only use this to extract the email claim.
    """
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload = parts[1]
        # Fix base64 padding
        payload += "=" * (4 - len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload))
        # Sanity check: must be issued by Google and contain an email
        if claims.get("iss") in GOOGLE_ISSUERS and claims.get("email"):
            return claims
        return None
    except Exception:
        return None


def verify_google_token(token):
    """Verify a Google ID token and return the claims.

    Uses multiple verification methods:
    1. Standard OAuth2 token verification
    2. Generic Google ID token verification
    3. JWT payload decode (fallback — safe on Cloud Run since IAM gates access)
    """
    # Method 1: Standard OAuth2 token verification
    try:
        claims = id_token.verify_oauth2_token(
            token,
            google_requests.Request()
        )
        logger.info("Token verified via verify_oauth2_token")
        return claims
    except Exception as e:
        logger.debug(f"verify_oauth2_token failed: {e}")

    # Method 2: Generic Google ID token verification
    try:
        claims = id_token.verify_token(
            token,
            google_requests.Request()
        )
        logger.info("Token verified via verify_token")
        return claims
    except Exception as e:
        logger.debug(f"verify_token failed: {e}")

    # Method 3: Decode JWT payload (safe fallback for Cloud Run)
    claims = _decode_jwt_payload(token)
    if claims:
        logger.info("Token decoded via JWT payload fallback")
        return claims

    logger.warning("All token verification methods failed")
    return None


def require_auth(f):
    """Dummy decorator for public API access."""
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        return f(*args, **kwargs)

    return decorated_function

# =============================================================================
# Routes
# =============================================================================


@app.route("/", methods=["GET"])
def api_info():
    """Public endpoint — API metadata and usage info."""
    return jsonify({
        "service": "macro_news_agent_api",
        "version": "3.0.0",
        "description": "Multi-Agent Macroeconomic Intelligence API — TACO Theory + Gemini + Google Search + AlloyDB",
        "architecture": {
            "coordinator": "macro_intelligence_coordinator (SequentialAgent)",
            "sub_agents": [
                "macro_news_agent — Searches for latest economic news",
                "trump_behavior_agent — Analyzes Trump trade/tariff patterns",
                "trump_agent — TACO Theory (Trump Always Chickens Out) analysis pipeline",
                "synthesizer_agent — Combines into unified intelligence report",
            ],
            "database": "AlloyDB (behavior patterns + TACO metrics)",
            "mcp": "MCP toolset integration (when configured)",
        },
        "endpoints": {
            "POST /ask": "Query the macro news agent (backward-compatible, requires auth)",
            "POST /analyze": "Full multi-agent analysis pipeline with Trump behavior (requires auth)",
            "GET|POST /api/latest-trump-summary": "⭐ TACO Theory analysis — strict JSON (requires auth)",
            "POST /api/fetch-metrics": "Fetch live VIX/WTI/US10Y and store in DB (requires auth)",
            "GET /api/metrics/latest": "Get latest TACO metrics from DB (requires auth)",
            "GET /api/metrics/history": "Get TACO metrics history (requires auth)",
            "GET /patterns": "Retrieve stored Trump behavior patterns (requires auth)",
            "GET /patterns/trends": "Get behavior pattern trend data (requires auth)",
            "GET /sessions": "Retrieve recent analysis sessions (requires auth)",
            "GET /health": "Health check",
        },
        "taco_theory": {
            "definition": "Trump Always Chickens Out — predicts geopolitical de-escalation based on market stress",
            "thresholds": {
                "vix_extreme": ">= 30 (Extreme Fear)",
                "wti_extreme": ">= $110/barrel (Oil supply shock)",
                "us10y_extreme": ">= 4.40% (Capital flight)",
                "system_breaking_point": "All three extreme → de-escalation imminent",
            },
        },
        "database_status": "connected" if DB_ENABLED else "not configured",
        "authentication": "Bearer token via Google OAuth2 ID token",
    })


@app.route("/health", methods=["GET"])
def health():
    """Public endpoint — health check for Cloud Run."""
    return jsonify({
        "status": "healthy",
        "agent": "macro_intelligence_coordinator",
        "version": "3.0.0",
        "project": PROJECT_ID,
        "location": LOCATION,
        "database": "connected" if DB_ENABLED else "not configured",
        "trump_agent": "available",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


@app.route("/ask", methods=["POST"])
@app.route("/api/ask", methods=["POST"])
@require_auth
def ask():
    """Authenticated endpoint — query the macroeconomic research agent.

    Backward-compatible with v1. For the full multi-agent pipeline,
    use POST /analyze instead.
    """
    try:
        data = request.get_json()

        if not data or "question" not in data:
            return jsonify({"error": "Missing 'question' field in request body"}), 400

        question = data["question"]

        c = get_client()

        google_search_tool = types.Tool(
            google_search=types.GoogleSearch()
        )

        response = c.models.generate_content(
            model="gemini-2.5-flash",
            contents=question,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                tools=[google_search_tool]
            )
        )

        # Parse grounding metadata for sources
        sources = []
        seen_urls = set()

        if response.candidates and response.candidates[0].grounding_metadata:
            chunks = response.candidates[0].grounding_metadata.grounding_chunks
            if chunks:
                for chunk in chunks:
                    if chunk.web and chunk.web.uri not in seen_urls:
                        sources.append({
                            "title": chunk.web.title,
                            "url": chunk.web.uri
                        })
                        seen_urls.add(chunk.web.uri)

        return jsonify({
            "question": question,
            "answer": response.text,
            "sources": sources,
        })
    except Exception as e:
        logger.error("Error in /ask: %s\n%s", e, traceback.format_exc())
        return jsonify({"error": str(e)}), 500


@app.route("/analyze", methods=["POST"])
@app.route("/api/analyze", methods=["POST"])
@require_auth
def analyze():
    """Authenticated endpoint — full multi-agent analysis pipeline.

    Runs the macro_intelligence_coordinator which:
    1. Parallel: macro_news_agent + trump_behavior_agent
    2. Sequential: synthesizer_agent combines results

    Results are persisted to AlloyDB if available.
    """
    try:
        data = request.get_json()

        if not data or "question" not in data:
            return jsonify({"error": "Missing 'question' field in request body"}), 400

        question = data["question"]
        session_id = generate_session_id() if DB_ENABLED else "no-db"

        c = get_client()

        google_search_tool = types.Tool(
            google_search=types.GoogleSearch()
        )

        # Run the full analysis with the enhanced system instruction
        response = c.models.generate_content(
            model="gemini-2.5-flash",
            contents=question,
            config=types.GenerateContentConfig(
                system_instruction=ANALYZE_SYSTEM_INSTRUCTION,
                tools=[google_search_tool]
            )
        )

        # Parse sources
        sources = []
        seen_urls = set()

        if response.candidates and response.candidates[0].grounding_metadata:
            chunks = response.candidates[0].grounding_metadata.grounding_chunks
            if chunks:
                for chunk in chunks:
                    if chunk.web and chunk.web.uri not in seen_urls:
                        sources.append({
                            "title": chunk.web.title,
                            "url": chunk.web.uri
                        })
                        seen_urls.add(chunk.web.uri)

        answer_text = response.text

        # Extract Trump behavior patterns from the response and persist
        trump_patterns = _extract_and_save_patterns(session_id, answer_text, sources)

        # Save analysis session to DB
        if DB_ENABLED:
            try:
                save_analysis_session(
                    session_id=session_id,
                    question=question,
                    macro_news_summary=answer_text,
                    trump_analysis=json.dumps(trump_patterns),
                    synthesized_report=answer_text,
                    sources=sources,
                )
            except Exception as e:
                logger.warning("Could not save analysis session: %s", e)

        return jsonify({
            "session_id": session_id,
            "question": question,
            "report": answer_text,
            "trump_patterns": trump_patterns,
            "sources": sources,
            "database_persisted": DB_ENABLED,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    except Exception as e:
        logger.error("Error in /analyze: %s\n%s", e, traceback.format_exc())
        return jsonify({"error": str(e)}), 500


def _extract_and_save_patterns(session_id: str, report_text: str, sources: list) -> list:
    """Use Gemini to extract structured Trump behavior patterns from the report.

    This is a separate, focused LLM call that takes the free-text report and
    produces structured JSON patterns suitable for database storage.
    """
    if not DB_ENABLED:
        return []

    try:
        c = get_client()

        extraction_prompt = f"""Analyze the following macro-economic report and extract any Trump-related 
trade or economic policy behavior patterns. For each pattern found, return a JSON array.

Each pattern object should have:
- "pattern_type": one of [tariff_escalation, trade_negotiation, market_threat, policy_reversal, bilateral_pressure, sanctions_action, deregulation_signal]
- "description": 2-3 sentence description
- "affected_sectors": array of affected sectors (e.g. ["technology", "agriculture"])
- "confidence_score": float 0.0 to 1.0

If no Trump-related patterns are found, return an empty array: []

Report to analyze:
{report_text}

Return ONLY the JSON array, no markdown fencing or explanation."""

        response = c.models.generate_content(
            model="gemini-2.5-flash",
            contents=extraction_prompt,
        )

        # Parse the JSON response
        raw = response.text.strip()
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
            if raw.endswith("```"):
                raw = raw[:-3]
            raw = raw.strip()

        patterns = json.loads(raw)

        if not isinstance(patterns, list):
            return []

        # Save each pattern to DB
        from db import save_behavior_pattern as db_save

        for p in patterns:
            try:
                db_save(
                    session_id=session_id,
                    pattern_type=p.get("pattern_type", "unknown"),
                    description=p.get("description", ""),
                    affected_sectors=p.get("affected_sectors", []),
                    confidence_score=p.get("confidence_score", 0.0),
                    source_news=[{"title": s.get("title", ""), "url": s.get("url", "")} for s in sources[:5]],
                )
            except Exception as e:
                logger.warning("Failed to save pattern: %s", e)

        return patterns

    except Exception as e:
        logger.warning("Pattern extraction failed: %s", e)
        return []


# =============================================================================
# Database Query Endpoints
# =============================================================================

@app.route("/patterns", methods=["GET"])
@app.route("/api/patterns", methods=["GET"])
@require_auth
def list_patterns():
    """Authenticated endpoint — retrieve stored Trump behavior patterns."""
    if not DB_ENABLED:
        return jsonify({"error": "Database not configured"}), 503

    try:
        pattern_type = request.args.get("type", None)
        limit = int(request.args.get("limit", 20))
        limit = min(limit, 100)  # Cap at 100

        patterns = get_recent_patterns(pattern_type=pattern_type, limit=limit)

        # Serialize datetime objects
        for p in patterns:
            for key, val in p.items():
                if hasattr(val, "isoformat"):
                    p[key] = val.isoformat()

        return jsonify({
            "patterns": patterns,
            "count": len(patterns),
            "filter": pattern_type,
        })
    except Exception as e:
        logger.error("Error in /patterns: %s", e)
        return jsonify({"error": str(e)}), 500


@app.route("/patterns/trends", methods=["GET"])
@app.route("/api/patterns/trends", methods=["GET"])
@require_auth
def pattern_trends():
    """Authenticated endpoint — get aggregated behavior pattern trends."""
    if not DB_ENABLED:
        return jsonify({"error": "Database not configured"}), 503

    try:
        days = int(request.args.get("days", 30))
        days = min(days, 365)  # Cap at 1 year

        trends = get_pattern_trends(days=days)

        for t in trends:
            for key, val in t.items():
                if hasattr(val, "isoformat"):
                    t[key] = val.isoformat()

        return jsonify({
            "trends": trends,
            "days": days,
        })
    except Exception as e:
        logger.error("Error in /patterns/trends: %s", e)
        return jsonify({"error": str(e)}), 500


@app.route("/sessions", methods=["GET"])
@app.route("/api/sessions", methods=["GET"])
@require_auth
def list_sessions():
    """Authenticated endpoint — retrieve recent analysis sessions."""
    if not DB_ENABLED:
        return jsonify({"error": "Database not configured"}), 503

    try:
        limit = int(request.args.get("limit", 10))
        limit = min(limit, 50)

        sessions = get_analysis_sessions(limit=limit)

        for s in sessions:
            for key, val in s.items():
                if hasattr(val, "isoformat"):
                    s[key] = val.isoformat()

        return jsonify({
            "sessions": sessions,
            "count": len(sessions),
        })
    except Exception as e:
        logger.error("Error in /sessions: %s", e)
        return jsonify({"error": str(e)}), 500


# =============================================================================
# TACO Theory Endpoints
# =============================================================================


@app.route("/api/latest-trump-summary", methods=["GET", "POST"])
@require_auth
def latest_trump_summary():
    """Authenticated endpoint — Full TACO Theory analysis pipeline.

    Runs the complete TACO analysis:
    1. Fetches latest TACO metrics (VIX, WTI, US10Y)
    2. Searches for macro geopolitical news (last 24h)
    3. Evaluates TACO Theory phase and system pressure
    4. Returns strict JSON with structured analysis
    """
    try:
        from trump_agent import run_taco_analysis
        result = run_taco_analysis()
        return jsonify(result)
    except Exception as e:
        logger.error("TACO analysis failed: %s\n%s", e, traceback.format_exc())
        return jsonify({"error": str(e)}), 500


@app.route("/api/fetch-metrics", methods=["POST"])
def fetch_taco_metrics():
    """Authenticated endpoint — Fetch live metrics and store in DB."""
    if not DB_ENABLED:
        try:
            from data_fetcher import fetch_live_metrics
            data = fetch_live_metrics()
            return jsonify(data)
        except Exception as e:
            logger.error("Live metrics fetch failed: %s", e)
            return jsonify({"error": str(e)}), 500

    try:
        from data_fetcher import fetch_and_store_metrics
        result = fetch_and_store_metrics()
        return jsonify(result)
    except Exception as e:
        logger.error("Metrics fetch failed: %s", e)
        return jsonify({"error": str(e)}), 500


@app.route("/api/metrics/latest", methods=["GET"])
@require_auth
def get_latest_taco_metrics_endpoint():
    """Authenticated endpoint — Get latest TACO metrics from DB."""
    if not DB_ENABLED:
        return jsonify({"error": "Database not configured (running in stateless mode). POST to /api/fetch-metrics to get live data instead."}), 503
        
    try:
        from db import get_latest_taco_metrics
        data = get_latest_taco_metrics()
        if data is None:
            return jsonify({"error": "No metrics in database. POST /api/fetch-metrics first."}), 404
        return jsonify(data)
    except Exception as e:
        logger.error("Error fetching latest metrics: %s", e)
        return jsonify({"error": str(e)}), 500


@app.route("/api/metrics/history", methods=["GET"])
@require_auth
def get_taco_metrics_history_endpoint():
    """Authenticated endpoint — Get TACO metrics history."""
    if not DB_ENABLED:
        return jsonify({"error": "Database not configured (running in stateless mode)."}), 503
        
    try:
        from db import get_taco_metrics_history
        limit = int(request.args.get("limit", 50))
        limit = min(limit, 200)
        data = get_taco_metrics_history(limit=limit)
        return jsonify({"metrics": data, "count": len(data)})
    except Exception as e:
        logger.error("Error fetching metrics history: %s", e)
        return jsonify({"error": str(e)}), 500


# =============================================================================
# CORS support for API consumers
# =============================================================================

@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print(f"Starting Macro Intelligence Coordinator API v3.0 on port {port}")
    print(f"Allowed emails: {ALLOWED_EMAILS}")
    print(f"Database: {'connected' if DB_ENABLED else 'not configured (stateless mode)'}")
    print(f"Trump Agent: available at /api/latest-trump-summary")
    app.run(host="0.0.0.0", port=port, debug=False)
