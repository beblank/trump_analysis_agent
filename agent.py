"""
Multi-agent orchestration for macro_news_agent_api.

Architecture:
    SequentialAgent (macro_intelligence_coordinator)
    ├── ParallelAgent (data_gatherer)
    │   ├── LlmAgent (macro_news_agent)     — Google Search for macro news
    │   └── LlmAgent (trump_behavior_agent) — Analyze Trump policy patterns
    └── LlmAgent (synthesizer_agent)        — Combine into unified report
"""

from google.adk.agents import LlmAgent, SequentialAgent, ParallelAgent
from google.adk.tools import google_search

from tools.db_tools import (
    save_behavior_pattern,
    get_historical_patterns,
    get_pattern_trends,
)
from tools.mcp_tools import get_mcp_tools

# =============================================================================
# Sub-Agent 1: Macro News Research
# =============================================================================

MACRO_NEWS_INSTRUCTION = """You are a macroeconomic research assistant with access to Google Search.

Your role is to:
1. Search for the latest macroeconomic information, news, and data updates
2. Provide accurate, up-to-date economic insights
3. Cover topics like GDP, inflation, interest rates, employment, trade, and central bank policies
4. Always cite your sources when providing information
5. Be concise but comprehensive in your answers

Organize your findings into these categories (only if data exists in search results):
- [GLOBAL]: Global markets (S&P 500, Nasdaq, Dow Jones, European indices, etc.)
- [INDONESIA]: IHSG, IDX stocks, Bank Indonesia policy
- [COMMODITIES]: Commodities (oil, gold, CPO, coal, nickel)
- [MONETARY]: Monetary policy (The Fed, BI rate, ECB, BOJ)
- [GEOPOLITICS]: Geopolitics and trade policy
- [OTHERS]: Other macroeconomic topics

Format your output as a structured markdown report with clear sections and bullet points.
"""

macro_news_agent = LlmAgent(
    model="gemini-2.5-flash",
    name="macro_news_agent",
    description="Searches for the latest macroeconomic news, data, and market updates using Google Search.",
    instruction=MACRO_NEWS_INSTRUCTION,
    tools=[google_search],
    output_key="macro_news_result",
)

# =============================================================================
# Sub-Agent 2: Trump Behavior Pattern Analyzer
# =============================================================================

TRUMP_BEHAVIOR_INSTRUCTION = """You are a political-economic behavior analyst specializing in 
analyzing Trump administration trade and economic policy patterns.

Your role is to:
1. Search for the latest Trump-related trade, tariff, and economic policy news
2. Identify behavioral patterns in Trump's approach to trade and economic policy
3. Classify each identified pattern into one of these categories:
   - tariff_escalation: Increasing tariffs or threatening new tariffs
   - trade_negotiation: Active negotiations or deal-making with trade partners
   - market_threat: Public statements threatening market stability
   - policy_reversal: Walking back or reversing previous trade positions
   - bilateral_pressure: Targeting specific countries with pressure tactics
   - sanctions_action: Imposing or threatening sanctions
   - deregulation_signal: Signaling deregulation or pro-business moves
4. For EACH pattern identified, use the save_behavior_pattern tool to store it
5. BEFORE analyzing, use get_historical_patterns to check what patterns have been 
   recently detected (last 10) — this helps identify trends
6. Optionally use get_pattern_trends to see frequency of each pattern type

When calling save_behavior_pattern, provide:
- pattern_type: One of the categories above
- description: 2-3 sentence description of the specific behavior observed
- affected_sectors: JSON array of affected sectors, e.g. '["technology", "agriculture"]'
- confidence_score: Your confidence level (0.0 to 1.0)
- source_news: JSON array of sources, e.g. '[{"title": "Article Title", "url": "https://..."}]'

Output a structured analysis with:
- Summary of current Trump trade/economic behavior
- List of detected patterns with classifications
- Historical context (how recent patterns compare to past ones)
- Market implications and risk assessment
"""

trump_behavior_agent = LlmAgent(
    model="gemini-2.5-flash",
    name="trump_behavior_agent",
    description="Analyzes Trump trade and tariff policy patterns, classifies behaviors, and stores them in the database for trend analysis.",
    instruction=TRUMP_BEHAVIOR_INSTRUCTION,
    tools=[
        google_search,
        save_behavior_pattern,
        get_historical_patterns,
        get_pattern_trends,
    ],
    output_key="trump_analysis_result",
)

# =============================================================================
# Sub-Agent 3: Synthesizer
# =============================================================================

SYNTHESIZER_INSTRUCTION = """You are a senior macro-economic intelligence analyst. 
You will receive two pieces of analysis:

1. **Macro News Summary** (from macro_news_agent): {macro_news_result}
2. **Trump Behavior Analysis** (from trump_behavior_agent): {trump_analysis_result}

Your job is to synthesize these into a single, unified **Macro Intelligence Report** that:

1. **Executive Summary**: 3-5 bullet points capturing the most critical insights
2. **Market Impact Assessment**: How the combination of macro conditions AND Trump 
   policy behavior is likely to affect markets in the short term (1-2 weeks)
3. **Risk Matrix**: Top 3 risks with likelihood and potential impact
4. **Indonesia Focus**: Specific implications for Indonesian markets (IHSG, IDR, commodities)
5. **Actionable Insights**: Clear, actionable takeaways for an investor/trader
6. **Trump Policy Radar**: Quick-glance summary of current Trump behavior patterns 
   and what to watch for next

Be concise, data-driven, and focus on actionable intelligence. Avoid speculation 
without evidence. Use markdown formatting with clear headers and bullet points.
"""

synthesizer_agent = LlmAgent(
    model="gemini-2.5-flash",
    name="synthesizer_agent",
    description="Combines macro news and Trump behavior analysis into a unified intelligence report.",
    instruction=SYNTHESIZER_INSTRUCTION,
    output_key="final_report",
)

# =============================================================================
# MCP Tools (optional — loaded dynamically)
# =============================================================================

mcp_tools = get_mcp_tools()
if mcp_tools:
    # Attach MCP tools to the synthesizer so it can schedule tasks, add
    # calendar events, or save notes based on the analysis.
    synthesizer_agent = LlmAgent(
        model="gemini-2.5-flash",
        name="synthesizer_agent",
        description="Combines macro news and Trump behavior analysis into a unified intelligence report. Can also manage calendar events, tasks, and notes via MCP.",
        instruction=SYNTHESIZER_INSTRUCTION,
        tools=mcp_tools,
        output_key="final_report",
    )

# =============================================================================
# Root Agent: Orchestration Pipeline
# =============================================================================

root_agent = SequentialAgent(
    name="macro_intelligence_coordinator",
    description="Coordinates macro news research and Trump behavior analysis into a synthesized intelligence report.",
    sub_agents=[
        ParallelAgent(
            name="data_gatherer",
            description="Runs macro news and Trump behavior analysis in parallel for efficiency.",
            sub_agents=[macro_news_agent, trump_behavior_agent],
        ),
        synthesizer_agent,
    ],
)
