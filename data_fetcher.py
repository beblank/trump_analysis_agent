"""
Data Fetcher — TACO Macro Metrics Ingestion Service

Fetches live market data for the three TACO Theory indicators:
  - ^VIX   (CBOE Volatility Index)
  - CL=F   (WTI Crude Oil Futures)
  - ^TNX   (US 10-Year Treasury Yield)

Designed to run on Google Cloud Run as a scheduled job (Cloud Scheduler)
or called on-demand before an analysis request.

Usage:
    # As a standalone script
    python data_fetcher.py

    # Imported in the API
    from data_fetcher import fetch_and_store_metrics
    result = fetch_and_store_metrics()
"""

import logging
import sys
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Yahoo Finance tickers for TACO Theory metrics
# ---------------------------------------------------------------------------
TACO_TICKERS = {
    "vix": "^VIX",
    "wti": "CL=F",
    "us10y": "^TNX",
}

# TACO Theory thresholds (from trump/ infographics — Q1 2026 crisis data)
THRESHOLDS = {
    "vix": 30.0,      # >= 30 = Extreme Fear
    "wti": 110.0,     # >= $110/barrel = Oil supply shock
    "us10y": 4.40,    # >= 4.40% = Capital flight / hawkish hold
}


def fetch_live_metrics() -> dict:
    """Fetch current values for VIX, WTI, and US 10-Year Treasury Yield.

    Returns:
        dict with keys: vix, wti, us10y, timestamp, and threshold flags
    """
    import yfinance as yf

    results = {}
    errors = []

    for key, ticker_symbol in TACO_TICKERS.items():
        try:
            ticker = yf.Ticker(ticker_symbol)
            # Use fast_info for current price (faster than history)
            price = None

            # Try fast_info.last_price first
            try:
                price = ticker.fast_info.last_price
            except Exception:
                pass

            # Fallback: use 1-day history
            if price is None or price == 0:
                hist = ticker.history(period="1d")
                if not hist.empty:
                    price = float(hist["Close"].iloc[-1])

            if price is not None and price > 0:
                results[key] = round(float(price), 4)
                logger.info("Fetched %s (%s): %.4f", key, ticker_symbol, results[key])
            else:
                errors.append(f"{key} ({ticker_symbol}): no price data")
                results[key] = None

        except Exception as e:
            errors.append(f"{key} ({ticker_symbol}): {e}")
            results[key] = None
            logger.error("Failed to fetch %s: %s", ticker_symbol, e)

    # Add threshold evaluations
    results["is_vix_extreme"] = (
        results.get("vix") is not None and results["vix"] >= THRESHOLDS["vix"]
    )
    results["is_wti_extreme"] = (
        results.get("wti") is not None and results["wti"] >= THRESHOLDS["wti"]
    )
    results["is_us10y_extreme"] = (
        results.get("us10y") is not None and results["us10y"] >= THRESHOLDS["us10y"]
    )
    results["system_breaking_point"] = all([
        results["is_vix_extreme"],
        results["is_wti_extreme"],
        results["is_us10y_extreme"],
    ])

    results["timestamp"] = datetime.now(timezone.utc).isoformat()
    results["errors"] = errors

    return results


def fetch_and_store_metrics() -> dict:
    """Fetch live metrics and persist to AlloyDB.

    Returns the fetched data dict. If DB is unavailable, still returns
    the live data (stateless mode).
    """
    metrics = fetch_live_metrics()

    # Only attempt DB write if all three values were fetched
    if all(metrics.get(k) is not None for k in ("vix", "wti", "us10y")):
        try:
            from db import insert_taco_metrics
            insert_taco_metrics(
                vix=metrics["vix"],
                wti=metrics["wti"],
                us10y=metrics["us10y"],
            )
            metrics["db_persisted"] = True
            logger.info("Metrics persisted to AlloyDB")
        except Exception as e:
            metrics["db_persisted"] = False
            logger.warning("Could not persist metrics: %s", e)
    else:
        metrics["db_persisted"] = False
        logger.warning("Skipping DB write — incomplete data: %s", metrics.get("errors"))

    return metrics


# ---------------------------------------------------------------------------
# Standalone entry point (for Cloud Run Jobs or testing)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import json

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    print("Fetching TACO macro metrics...")
    result = fetch_and_store_metrics()

    print("\n" + "=" * 60)
    print("TACO MACRO METRICS")
    print("=" * 60)
    print(f"  VIX:   {result.get('vix', 'N/A'):>10}  {'🔴 EXTREME' if result.get('is_vix_extreme') else '🟢 Normal'}")
    print(f"  WTI:   {result.get('wti', 'N/A'):>10}  {'🔴 EXTREME' if result.get('is_wti_extreme') else '🟢 Normal'}")
    print(f"  US10Y: {result.get('us10y', 'N/A'):>10}  {'🔴 EXTREME' if result.get('is_us10y_extreme') else '🟢 Normal'}")
    print(f"\n  System Breaking Point: {'⚠️  YES — TACO imminent' if result.get('system_breaking_point') else '✅ No'}")
    print(f"  DB persisted: {result.get('db_persisted')}")
    print(f"  Timestamp: {result.get('timestamp')}")

    if result.get("errors"):
        print(f"\n  ⚠️  Errors: {result['errors']}")

    print("=" * 60)
    sys.exit(0)
