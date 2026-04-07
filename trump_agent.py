"""
TACO Agent — LangChain-based Macro-Economic Intelligence Pipeline

Architecture:
    1. Tool: get_latest_taco_metrics  → queries AlloyDB for VIX/WTI/US10Y
    2. Tool: fetch_live_metrics       → real-time yfinance data (fallback)
    3. Tool: search_macro_news        → Google Search for top 5 geopolitical headlines
    4. Agent: combines tools → structured Pydantic JSON output
    5. API:   FastAPI on /api/latest-trump-summary

TACO Theory = "Trump Always Chickens Out"
A framework for predicting geopolitical de-escalation based on market stress:
  - Phase 1: Aggressive escalation & brinkmanship (tariffs, military threats)
  - Phase 2: Market panic & liquidity extraction (VIX > 30, WTI > $110, S&P correction)
  - Phase 3: Shadow diplomatic deal (back-channel negotiations)
  - Phase 4: De-escalation, claim victory, relief rally (S&P +2.91%, VIX -17.5%)

System Breaking Point: VIX >= 30 AND WTI >= $110 AND US10Y >= 4.40%
  → When all three hit simultaneously, de-escalation is imminent.
"""

import os
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# =============================================================================
# Pydantic Models — Strict JSON Output Schema
# =============================================================================


class MetricsData(BaseModel):
    """Step 1: Current TACO macro metrics."""
    vix_value: Optional[float] = Field(None, description="CBOE Volatility Index value")
    wti_value: Optional[float] = Field(None, description="WTI Crude Oil price (USD/barrel)")
    us10y_value: Optional[float] = Field(None, description="US 10-Year Treasury Yield (%)")
    is_vix_extreme: bool = Field(False, description="VIX >= 30 (Extreme Fear)")
    is_wti_extreme: bool = Field(False, description="WTI >= $110 (Oil supply shock)")
    is_us10y_extreme: bool = Field(False, description="US 10Y >= 4.40% (Capital flight)")
    system_breaking_point: bool = Field(
        False,
        description="All three thresholds breached — TACO de-escalation imminent"
    )
    data_source: str = Field("unknown", description="Where the data came from: 'database' or 'live_fetch'")


class TacoPhase(BaseModel):
    """One of the 4 TACO cycle phases."""
    phase_number: int = Field(description="1-4")
    phase_name: str = Field(description="Name of the current phase")
    description: str = Field(description="What is happening in this phase")
    confidence: float = Field(description="0.0 to 1.0 confidence the market is in this phase")


class TacoState(BaseModel):
    """Step 2: TACO Theory state evaluation."""
    current_phase: TacoPhase = Field(description="Which TACO phase the market is currently in")
    system_pressure_level: str = Field(
        description="One of: low, moderate, elevated, critical, breaking_point"
    )
    deescalation_probability: float = Field(
        description="0.0 to 1.0 probability of imminent de-escalation"
    )
    taco_signal: str = Field(
        description="Brief one-line TACO signal for traders, e.g. 'ACCUMULATE — breaking point reached'"
    )
    reasoning: str = Field(description="2-3 sentence explanation of the TACO state evaluation")


class NewsItem(BaseModel):
    """A single macro geopolitical news headline."""
    headline: str
    source: str = ""
    relevance: str = Field(description="How this news relates to TACO Theory")


class MacroNews(BaseModel):
    """Step 3: Top macro geopolitical news."""
    headlines: list[NewsItem] = Field(description="Top 5 macro geopolitical headlines from last 24h")
    overall_sentiment: str = Field(description="One of: risk_on, risk_off, mixed, neutral")
    geopolitical_tension_level: str = Field(description="One of: low, moderate, elevated, high, critical")


class TrumpSummary(BaseModel):
    """Step 4: Final synthesized summary."""
    executive_summary: str = Field(description="3-5 sentence executive summary")
    market_outlook: str = Field(description="Short-term market outlook (1-2 weeks)")
    risk_assessment: str = Field(description="Key risks and what to watch")
    indonesia_impact: str = Field(description="Specific implications for Indonesian markets (IHSG, IDR)")
    actionable_signal: str = Field(description="Clear actionable signal for investors/traders")


class TacoAnalysisResponse(BaseModel):
    """The complete TACO analysis payload returned by the API."""
    timestamp: str = Field(description="ISO 8601 timestamp of this analysis")
    step_1_metrics: MetricsData
    step_2_taco_state: TacoState
    step_3_macro_news: MacroNews
    step_4_summary: TrumpSummary


# =============================================================================
# LangChain Tools
# =============================================================================

def _get_metrics_from_db() -> dict | None:
    """Query latest row from taco_macro_metrics in AlloyDB."""
    try:
        from db import get_latest_taco_metrics
        return get_latest_taco_metrics()
    except Exception as e:
        logger.warning("DB metrics fetch failed: %s", e)
        return None


def _get_metrics_live() -> dict:
    """Fetch live metrics via yfinance."""
    from data_fetcher import fetch_and_store_metrics
    return fetch_and_store_metrics()


def get_current_taco_metrics() -> str:
    """Get the latest TACO macro metrics (VIX, WTI, US 10-Year Treasury Yield).

    First tries the database; if empty or unavailable, fetches live from Yahoo Finance.
    Returns a JSON string with current values and threshold flags.
    """
    # Try database first
    db_data = _get_metrics_from_db()
    if db_data:
        db_data["data_source"] = "database"
        return json.dumps(db_data, indent=2)

    # Fallback to live fetch
    live_data = _get_metrics_live()
    live_data["data_source"] = "live_fetch"
    return json.dumps(live_data, indent=2, default=str)


def search_macro_news() -> str:
    """Search for the top 5 macro geopolitical news headlines from the last 24 hours.

    Uses the Google GenAI client with Google Search grounding to find
    the latest macro-economic and geopolitical news.
    """
    try:
        from google import genai
        from google.genai import types

        project_id = os.environ.get("GOOGLE_CLOUD_PROJECT", "tokyo-vigil-490600-m4")
        location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")

        client = genai.Client(vertexai=True, project=project_id, location=location)

        search_tool = types.Tool(google_search=types.GoogleSearch())

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=(
                "Find the top 5 most important macro-economic and geopolitical news "
                "headlines from the last 24 hours. Focus on: Trump trade/tariff policy, "
                "US-Iran tensions, oil price movements, Federal Reserve policy, "
                "stock market moves (S&P 500, Nasdaq), and any major geopolitical "
                "developments. For each headline, provide the source name. "
                "Format as a numbered list."
            ),
            config=types.GenerateContentConfig(
                tools=[search_tool],
            ),
        )

        # Extract sources
        sources = []
        if response.candidates and response.candidates[0].grounding_metadata:
            chunks = response.candidates[0].grounding_metadata.grounding_chunks
            if chunks:
                seen = set()
                for chunk in chunks:
                    if chunk.web and chunk.web.uri not in seen:
                        sources.append({"title": chunk.web.title, "url": chunk.web.uri})
                        seen.add(chunk.web.uri)

        return json.dumps({
            "news_text": response.text,
            "sources": sources[:10],
        }, indent=2)

    except Exception as e:
        logger.error("News search failed: %s", e)
        return json.dumps({"error": str(e), "news_text": "", "sources": []})


# =============================================================================
# TACO Theory Knowledge Base (extracted from trump/ folder images)
# =============================================================================

TACO_THEORY_KNOWLEDGE = """
## TACO Theory — "Trump Always Chickens Out"

### Definition
TACO (Trump Always Chickens Out) is a Rational Retreat Theory. Trump uses maximum
brinkmanship (aggressive threats) but always pulls back the de-escalation trigger
BEFORE the domestic stock market suffers permanent destruction.

### The 4-Phase TACO Cycle
1. **Phase 1 — Escalation & Aggressive Threats (Brinkmanship)**
   - Extreme military rhetoric ("Stone Age" threats)
   - Tariff escalation, sanctions, energy blockade
   - Oil (WTI) surges past $110-115/barrel
   - Market effect: Fear premium injected, risk-off mode

2. **Phase 2 — Market Panic & Liquidity Extraction**
   - VIX spikes above 30.00 (Extreme Fear)
   - S&P 500 corrects below ~6,430 (−4.3%)
   - Retail investors panic-sell; institutions accumulate at bottom
   - Energy costs spike, inflation expectations soar
   - "No Kings" protests (8 million Americans)

3. **Phase 3 — Shadow Deal / Resolution (Back-channel diplomacy)**
   - Secret negotiations (e.g. "Oman Protocol")
   - Strait of Hormuz reopening via Yuan-based toll
   - Government quietly relaxes immigration & tariff enforcement
   - Market tolerance threshold reached

4. **Phase 4 — De-Escalation & Relief Rally**
   - De-escalation announcement → S&P 500 jumps +2.91% in one day
   - VIX drops 17.5% (from >30 to ~23.93-25.25)
   - WTI normalizes to $75-$80/barrel
   - Troop withdrawal framed as "successful mission"
   - $1.7 trillion market cap recovery in minutes

### System Breaking Point Thresholds (Q1-Q2 2026 data)
| Metric          | Normal Zone     | Crisis Peak (Mar 2026) | De-escalation (Apr 2026) |
|-----------------|-----------------|------------------------|--------------------------|
| VIX             | < 20            | > 30.00 (Extreme)      | ~23.93 - 25.25           |
| WTI Oil         | $70-$80/barrel  | > $111.84/barrel       | $75-$80 target           |
| US 10Y Yield    | ~3.80%          | 4.43%                  | normalizing              |
| S&P 500 (SPX)   | > 6,500         | < 6,430 (correction)   | ~6,589 (rally)           |
| Fed Rate        | cuts to 3.50%   | hold at 4.50%          | hawkish hold             |

### TACO Trade Signals
- **ACCUMULATE**: When all 3 metrics are extreme (breaking point) — de-escalation is imminent
- **HOLD**: 1-2 metrics extreme — escalation phase, but not yet at breaking point
- **OBSERVE**: No metrics extreme — calm period, monitor for Phase 1 triggers
- **RELIEF_RALLY**: Post de-escalation — ride the rally, but don't chase

### Key Insight
The core of TACO is a mathematical calculation: the president will use maximum threats
(brinkmanship) but will ALWAYS pull the de-escalation trigger before the domestic
capital market is permanently destroyed. Institutions exploit this predictable pattern.
"""


# =============================================================================
# Agent Pipeline — Orchestrated LLM calls with structured output
# =============================================================================

def run_taco_analysis() -> dict:
    """Execute the full TACO analysis pipeline.

    Steps:
        1. Fetch current TACO metrics (DB or live)
        2. Search for macro geopolitical news
        3. Send both to Gemini with TACO Theory context
        4. Get structured JSON response via Pydantic schema

    Returns:
        dict matching TacoAnalysisResponse schema
    """
    from google import genai
    from google.genai import types

    project_id = os.environ.get("GOOGLE_CLOUD_PROJECT", "tokyo-vigil-490600-m4")
    location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")

    client = genai.Client(vertexai=True, project=project_id, location=location)

    # --- Step 1: Get metrics ---
    logger.info("Step 1: Fetching TACO metrics...")
    metrics_json = get_current_taco_metrics()
    metrics_data = json.loads(metrics_json)

    # --- Step 2: Get macro news ---
    logger.info("Step 2: Searching macro geopolitical news...")
    news_json = search_macro_news()
    news_data = json.loads(news_json)

    # --- Step 3: Build the analysis prompt ---
    analysis_prompt = f"""You are a TACO Theory analyst. Analyze the current market state using the TACO framework.

## TACO Theory Reference
{TACO_THEORY_KNOWLEDGE}

## Current Market Metrics (Real-Time Data)
{json.dumps(metrics_data, indent=2)}

## Latest Macro Geopolitical News (Last 24 Hours)
{news_data.get('news_text', 'No news available.')}

## News Sources
{json.dumps(news_data.get('sources', []), indent=2)}

---

Based on the TACO Theory framework, the current market metrics, and the latest news,
produce a comprehensive analysis. You MUST return a valid JSON object matching this exact structure:

{{
  "timestamp": "<ISO 8601 timestamp>",
  "step_1_metrics": {{
    "vix_value": <float or null>,
    "wti_value": <float or null>,
    "us10y_value": <float or null>,
    "is_vix_extreme": <bool>,
    "is_wti_extreme": <bool>,
    "is_us10y_extreme": <bool>,
    "system_breaking_point": <bool>,
    "data_source": "<database or live_fetch>"
  }},
  "step_2_taco_state": {{
    "current_phase": {{
      "phase_number": <1-4>,
      "phase_name": "<Escalation|Market Panic|Shadow Deal|De-escalation>",
      "description": "<what is currently happening>",
      "confidence": <0.0-1.0>
    }},
    "system_pressure_level": "<low|moderate|elevated|critical|breaking_point>",
    "deescalation_probability": <0.0-1.0>,
    "taco_signal": "<brief trading signal>",
    "reasoning": "<2-3 sentence explanation>"
  }},
  "step_3_macro_news": {{
    "headlines": [
      {{"headline": "...", "source": "...", "relevance": "..."}},
      ...  (up to 5 items)
    ],
    "overall_sentiment": "<risk_on|risk_off|mixed|neutral>",
    "geopolitical_tension_level": "<low|moderate|elevated|high|critical>"
  }},
  "step_4_summary": {{
    "executive_summary": "<3-5 sentence summary>",
    "market_outlook": "<short-term outlook, 1-2 weeks>",
    "risk_assessment": "<key risks and what to watch>",
    "indonesia_impact": "<specific implications for IHSG, IDR, Indonesian commodities>",
    "actionable_signal": "<clear actionable signal for investors/traders>"
  }}
}}

Return ONLY the JSON object. No markdown fencing, no explanation outside the JSON.
Use the ACTUAL metric values from the data provided — do not make up numbers.
"""

    # --- Step 4: Call Gemini with structured output ---
    logger.info("Step 3-4: Running TACO analysis via Gemini...")

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=analysis_prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=TacoAnalysisResponse,
        ),
    )

    # Parse the response
    try:
        raw = response.text.strip()
        result = json.loads(raw)

        # Ensure timestamp is set
        if not result.get("timestamp"):
            result["timestamp"] = datetime.now(timezone.utc).isoformat()

        # Validate with Pydantic
        validated = TacoAnalysisResponse(**result)
        return validated.model_dump()

    except json.JSONDecodeError:
        logger.error("Failed to parse Gemini response as JSON: %s", response.text[:500])
        # Return a fallback with the raw text
        return _build_fallback_response(metrics_data, news_data, response.text)
    except Exception as e:
        logger.error("Validation error: %s", e)
        raw = response.text.strip()
        try:
            return json.loads(raw)
        except Exception:
            return _build_fallback_response(metrics_data, news_data, raw)


def _build_fallback_response(metrics: dict, news: dict, raw_text: str) -> dict:
    """Build a fallback response when structured output parsing fails."""
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "step_1_metrics": {
            "vix_value": metrics.get("vix_value") or metrics.get("vix"),
            "wti_value": metrics.get("wti_value") or metrics.get("wti"),
            "us10y_value": metrics.get("us10y_value") or metrics.get("us10y"),
            "is_vix_extreme": metrics.get("is_vix_extreme", False),
            "is_wti_extreme": metrics.get("is_wti_extreme", False),
            "is_us10y_extreme": metrics.get("is_us10y_extreme", False),
            "system_breaking_point": metrics.get("system_breaking_point", False),
            "data_source": metrics.get("data_source", "unknown"),
        },
        "step_2_taco_state": {
            "current_phase": {
                "phase_number": 0,
                "phase_name": "Analysis Error",
                "description": "Structured output parsing failed — raw response attached",
                "confidence": 0.0,
            },
            "system_pressure_level": "unknown",
            "deescalation_probability": 0.0,
            "taco_signal": "ERROR — manual review needed",
            "reasoning": f"LLM response could not be parsed. Raw text: {raw_text[:300]}",
        },
        "step_3_macro_news": {
            "headlines": [],
            "overall_sentiment": "unknown",
            "geopolitical_tension_level": "unknown",
        },
        "step_4_summary": {
            "executive_summary": "Analysis pipeline encountered an error. Please retry.",
            "market_outlook": "N/A",
            "risk_assessment": "N/A",
            "indonesia_impact": "N/A",
            "actionable_signal": "HOLD — system error, do not act on this data",
        },
    }


# =============================================================================
# FastAPI Application
# =============================================================================

def create_fastapi_app():
    """Create and configure the FastAPI application for the TACO agent."""
    from fastapi import FastAPI, HTTPException
    from fastapi.middleware.cors import CORSMiddleware

    api = FastAPI(
        title="TACO Theory — Macro Intelligence API",
        description=(
            "Real-time macro-economic analysis using the TACO (Trump Always Chickens Out) "
            "framework. Fetches VIX, WTI, US10Y metrics, evaluates TACO Theory state, "
            "synthesizes geopolitical news, and returns strict JSON."
        ),
        version="1.0.0",
    )

    api.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @api.get("/")
    async def root():
        return {
            "service": "taco_agent",
            "description": "TACO Theory Macro Intelligence API",
            "endpoints": {
                "GET /api/latest-trump-summary": "Full TACO analysis pipeline",
                "POST /api/latest-trump-summary": "Full TACO analysis pipeline",
                "POST /api/fetch-metrics": "Fetch and store latest metrics",
                "GET /api/metrics/latest": "Get latest metrics from database",
                "GET /api/metrics/history": "Get metrics history",
                "GET /health": "Health check",
            },
        }

    @api.get("/health")
    async def health():
        return {
            "status": "healthy",
            "service": "taco_agent",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    @api.get("/api/latest-trump-summary", response_model=TacoAnalysisResponse)
    @api.post("/api/latest-trump-summary", response_model=TacoAnalysisResponse)
    async def latest_trump_summary():
        """Full TACO analysis pipeline.

        1. Fetches latest TACO metrics (VIX, WTI, US10Y)
        2. Searches for macro geopolitical news (last 24h)
        3. Evaluates TACO Theory phase and system pressure
        4. Returns strict JSON with structured analysis
        """
        try:
            result = run_taco_analysis()
            return result
        except Exception as e:
            logger.error("TACO analysis failed: %s", e, exc_info=True)
            raise HTTPException(status_code=500, detail=str(e))

    @api.post("/api/fetch-metrics")
    async def fetch_metrics():
        """Fetch live metrics from yfinance and store in database."""
        try:
            result = _get_metrics_live()
            return result
        except Exception as e:
            logger.error("Metrics fetch failed: %s", e, exc_info=True)
            raise HTTPException(status_code=500, detail=str(e))

    @api.get("/api/metrics/latest")
    async def get_latest_metrics():
        """Get the most recent metrics row from the database."""
        data = _get_metrics_from_db()
        if data is None:
            raise HTTPException(status_code=404, detail="No metrics in database. POST /api/fetch-metrics first.")
        return data

    @api.get("/api/metrics/history")
    async def get_metrics_history(limit: int = 50):
        """Get recent metrics history from the database."""
        try:
            from db import get_taco_metrics_history
            return {"metrics": get_taco_metrics_history(limit=min(limit, 200))}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    return api


# Create the FastAPI app instance
app = create_fastapi_app()


# =============================================================================
# Standalone runner
# =============================================================================

if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    port = int(os.environ.get("TACO_PORT", 8081))
    print(f"Starting TACO Agent API on port {port}")
    uvicorn.run(app, host="0.0.0.0", port=port)
