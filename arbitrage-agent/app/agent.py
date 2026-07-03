import math
import os
import re
import sys
from collections.abc import AsyncGenerator
from typing import Any, Literal

from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from google.adk.events.request_input import RequestInput
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from google.adk.workflow import Edge, FunctionNode, Workflow
from google.genai import types
from mcp import StdioServerParameters
from pydantic import BaseModel, Field, ValidationError

from app.tools.compute_margin import compute_margin

# Decision Threshold Constants
MIN_ROI_PCT = 30.0
MAX_BUY_COST = 200.0


class EscalationDecision(BaseModel):
    """Pydantic model for structured human escalation response."""

    approved: bool = Field(
        ..., description="True if the purchase is approved, False if rejected"
    )
    feedback: str = Field(
        default="", description="Optional review notes or feedback from the human"
    )


class RiskAssessment(BaseModel):
    """Pydantic model for structured risk assessment output."""

    risk_level: Literal["low", "medium", "high"] = Field(
        ..., description="The overall risk rating of the product"
    )
    rationale: str = Field(
        ...,
        description="Extremely concise rationale explaining the demand stability or price risk",
    )


load_dotenv()

# Resolve absolute path to the MCP server file dynamically
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(os.path.dirname(current_dir))
server_path = os.path.join(project_root, "mcp_server", "server.py")

# Wire the MCP server as a toolset
mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[server_path],
        )
    ),
    tool_filter=[
        "get_product",
        "get_price_history",
        "get_bsr_history",
        "get_fees",
        "check_gating",
    ],
)


class ProductRequest(BaseModel):
    """Pydantic model for a product request, requiring a strict 10-char alphanumeric ASIN."""

    asin: str = Field(
        ..., pattern=r"^[A-Z0-9]{10}$", description="10-char alphanumeric ASIN"
    )
    buy_cost: float = Field(default=10.0, description="Cost to purchase the product")
    inbound_shipping: float = Field(default=1.0, description="Shipping cost to FBA")


def validate_input(node_input) -> Event:
    """Validates that the user's input request contains a valid ASIN.

    If valid, stores the ASIN in the session state and routes to data_fetcher.
    If invalid, routes to the error handler.
    """
    if hasattr(node_input, "parts") and node_input.parts:
        text = "".join([part.text for part in node_input.parts if part.text])
    elif hasattr(node_input, "text"):
        text = node_input.text
    else:
        text = str(node_input)

    text_cleaned = text.strip()

    # Try to extract a standard 10-character alphanumeric ASIN
    match = re.search(r"\b[A-Za-z0-9]{10}\b", text_cleaned)
    asin_candidate = match.group(0).upper() if match else ""

    # Parse buy cost if present
    buy_cost_match = re.search(
        r"(?:buy_cost|buy cost|cost|buy)\D*(\d+(?:\.\d+)?)",
        text_cleaned,
        re.IGNORECASE,
    )
    buy_cost_val = float(buy_cost_match.group(1)) if buy_cost_match else 10.0

    # Parse inbound shipping if present
    shipping_match = re.search(
        r"(?:inbound_shipping|shipping|ship)\D*(\d+(?:\.\d+)?)",
        text_cleaned,
        re.IGNORECASE,
    )
    shipping_val = float(shipping_match.group(1)) if shipping_match else 1.0

    try:
        # Validate using Pydantic model
        request = ProductRequest(
            asin=asin_candidate,
            buy_cost=buy_cost_val,
            inbound_shipping=shipping_val,
        )
        # Store in state and route to valid path using explicit EventActions
        return Event(
            output=request.asin,
            actions=EventActions(
                route="valid",
                state_delta={
                    "asin": request.asin,
                    "buy_cost": request.buy_cost,
                    "inbound_shipping": request.inbound_shipping,
                },
            ),
        )
    except ValidationError as e:
        return Event(output=str(e), actions=EventActions(route="invalid"))


def invalid_input_handler(node_input) -> Event:
    """Terminal node that returns a clear validation error to the user."""
    error_msg = (
        "Error: The provided input is not a valid ASIN. "
        "Please provide a valid 10-character Amazon Standard Identification Number (ASIN)."
    )
    # Yield content for the Web UI/Playground and set final output
    return Event(
        content=types.Content(
            role="model", parts=[types.Part.from_text(text=error_msg)]
        ),
        output=error_msg,
    )


# Define an LlmAgent node that executes the data-fetch step using the MCP tools
data_fetcher = LlmAgent(
    name="data_fetcher",
    model="gemini-2.5-flash",
    instruction="""You are a marketplace data fetcher.
For the provided product ASIN, you must retrieve all relevant product details, price history, BSR history, fees, and check gating restrictions using your tools.
Summarize all retrieved data cleanly for the user. Do not make up any data.
Rule: You must never recommend buying a gated/restricted item.""",
    tools=[mcp_toolset],
)


def get_tool_result_dict(resp) -> dict:
    """Helper to extract the actual dictionary from structured tool responses."""
    if not isinstance(resp, dict):
        return {}

    # 1. Try structuredContent -> result
    sc = resp.get("structuredContent")
    if isinstance(sc, dict):
        result = sc.get("result")
        if isinstance(result, dict):
            return result

    # 2. Try content -> text parsing
    content_list = resp.get("content")
    if isinstance(content_list, list) and len(content_list) > 0:
        text_part = content_list[0]
        if isinstance(text_part, dict):
            text_str = text_part.get("text")
            if text_str:
                import json

                try:
                    parsed = json.loads(text_str)
                    if isinstance(parsed, (dict, list)):
                        return parsed
                except Exception:
                    pass

    # 3. Fall back to the dict itself
    return resp


def eligibility_gate(node_input, ctx) -> Event:
    """Checks if the gating tool reported the product as restricted.

    If restricted, routes to the gated item handler.
    Otherwise, routes to the eligible item handler.
    """
    restricted = False

    # Inspect the session event history for any gating check responses
    if ctx.session and ctx.session.events:
        for event in ctx.session.events:
            if event.content and event.content.parts:
                for part in event.content.parts:
                    # Check for function response
                    fr = getattr(part, "function_response", None)
                    if fr is not None:
                        name = getattr(fr, "name", None) or (
                            fr.get("name") if isinstance(fr, dict) else None
                        )
                        if name == "check_gating":
                            resp = getattr(fr, "response", None) or (
                                fr.get("response") if isinstance(fr, dict) else None
                            )
                            result = get_tool_result_dict(resp)
                            if result.get("restricted") is True:
                                restricted = True
                                break

    if restricted:
        return Event(output=node_input, actions=EventActions(route="gated"))
    else:
        return Event(output=node_input, actions=EventActions(route="eligible"))


def gated_item_handler(node_input) -> Event:
    """Terminal node that explains the item is restricted and must not be bought."""
    error_msg = (
        "Notice: This item is gated/restricted on the marketplace. "
        "Under our safety policies, you must not purchase or list restricted items."
    )
    return Event(
        content=types.Content(
            role="model", parts=[types.Part.from_text(text=error_msg)]
        ),
        output=error_msg,
    )


def extract_fetched_metrics(events: list) -> tuple[float, float, float]:
    sale_price = 0.0
    referral_fee_pct = 0.0
    fba_fee = 0.0

    for event in events:
        if event.content and event.content.parts:
            for part in event.content.parts:
                fr = getattr(part, "function_response", None)
                if fr is not None:
                    name = getattr(fr, "name", None) or (
                        fr.get("name") if isinstance(fr, dict) else None
                    )
                    resp = getattr(fr, "response", None) or (
                        fr.get("response") if isinstance(fr, dict) else None
                    )
                    result = get_tool_result_dict(resp)
                    if name == "get_product":
                        sale_price = float(
                            result.get("current_price")
                            or result.get("currentPrice")
                            or 0.0
                        )
                    elif name == "get_fees":
                        referral_fee_pct = float(
                            result.get("referral_fee_percent")
                            or result.get("referralFeePercent")
                            or 0.0
                        )
                        fba_fee = float(
                            result.get("fba_fulfillment_fee")
                            or result.get("fbaFulfillmentFee")
                            or 0.0
                        )
    return sale_price, referral_fee_pct, fba_fee


def calculate_volatility(prices: list[float]) -> float:
    """Computes price volatility as the coefficient of variation (%)."""
    if not prices:
        return 0.0
    mean = sum(prices) / len(prices)
    if mean <= 0:
        return 0.0
    variance = sum((p - mean) ** 2 for p in prices) / len(prices)
    std_dev = math.sqrt(variance)
    return round((std_dev / mean) * 100, 2)


def extract_history_metrics(events: list) -> tuple[list[float], list[int]]:
    """Extracts price history and BSR history from tool response events."""
    price_history = []
    bsr_history = []

    for event in events:
        if event.content and event.content.parts:
            for part in event.content.parts:
                fr = getattr(part, "function_response", None)
                if fr is not None:
                    name = getattr(fr, "name", None) or (
                        fr.get("name") if isinstance(fr, dict) else None
                    )
                    resp = getattr(fr, "response", None) or (
                        fr.get("response") if isinstance(fr, dict) else None
                    )
                    result = get_tool_result_dict(resp)
                    if name == "get_price_history":
                        if isinstance(result, list):
                            price_history = [float(p) for p in result]
                    elif name == "get_bsr_history":
                        if isinstance(result, list):
                            bsr_history = [int(b) for b in result]
    return price_history, bsr_history


def calculate_profitability(node_input, ctx) -> Event:
    """Calculates profitability metrics using compute_margin and saves to state."""
    buy_cost = float(ctx.state.get("buy_cost", 10.0))
    inbound_shipping = float(ctx.state.get("inbound_shipping", 1.0))

    sale_price, referral_fee_pct, fba_fee = extract_fetched_metrics(ctx.session.events)

    metrics = compute_margin(
        buy_cost=buy_cost,
        sale_price=sale_price,
        referral_fee_pct=referral_fee_pct,
        fba_fee=fba_fee,
        inbound_shipping=inbound_shipping,
    )

    price_history, bsr_history = extract_history_metrics(ctx.session.events)
    price_volatility = calculate_volatility(price_history)

    return Event(
        output=node_input,
        actions=EventActions(
            state_delta={
                "net_profit": metrics["net_profit"],
                "roi_pct": metrics["roi_pct"],
                "break_even_price": metrics["break_even_price"],
                "bsr_history": bsr_history,
                "price_volatility": price_volatility,
                "data_summary": node_input,
            }
        ),
    )


def format_risk_prompt(node_input, ctx) -> Event:
    """Formats the prompt for the risk scorer LlmAgent node using state."""
    bsr_history = ctx.state.get("bsr_history", [])
    price_volatility = ctx.state.get("price_volatility", 0.0)

    prompt = (
        f"Based on the following historical data for the product:\n"
        f"- 90-day Sales Rank (BSR) history: {bsr_history}\n"
        f"- Price Volatility (Coefficient of Variation): {price_volatility:.2f}%\n\n"
        f"Please analyze the demand stability and resale risk, and classify the overall risk."
    )
    return Event(output=prompt)


risk_scorer = LlmAgent(
    name="risk_scorer",
    model="gemini-2.5-flash",
    instruction="""You are a marketplace risk assessment analyst.
Analyze the provided Sales Rank (BSR) history and price volatility to determine the product's demand stability and resale risk.
Assign a risk level: 'low' if rank is low/stable and volatility is low, 'medium' if there are moderate fluctuations or minor trends, and 'high' if the rank is high/unstable or price is highly volatile.
Provide a clear, concise rationale for your classification.""",
    output_schema=RiskAssessment,
    output_key="risk_assessment",
)


async def decision_router(
    node_input: Any, ctx
) -> AsyncGenerator[Event | RequestInput, None]:
    """Decision router node that evaluates sourcing constraints and risk level.

    Routes immediately to BUY or PASS, or pauses execution using HITL escalation.
    """
    roi_pct = float(ctx.state.get("roi_pct", 0.0))
    net_profit = float(ctx.state.get("net_profit", 0.0))
    buy_cost = float(ctx.state.get("buy_cost", 0.0))

    risk_assessment = ctx.state.get("risk_assessment")
    risk_level = "unknown"
    if risk_assessment:
        if hasattr(risk_assessment, "risk_level"):
            risk_level = risk_assessment.risk_level
        elif isinstance(risk_assessment, dict):
            risk_level = risk_assessment.get("risk_level", "unknown")

    # 1. Automatic PASS condition:
    # ROI under MIN_ROI_PCT OR net profit is non-positive.
    if roi_pct < MIN_ROI_PCT or net_profit <= 0:
        yield Event(output=node_input, actions=EventActions(route="pass"))
        return

    # 2. Automatic BUY condition:
    # ROI >= MIN_ROI_PCT AND risk level is low AND buy cost < MAX_BUY_COST.
    if roi_pct >= MIN_ROI_PCT and risk_level == "low" and buy_cost < MAX_BUY_COST:
        yield Event(output=node_input, actions=EventActions(route="buy"))
        return

    # 3. ESCALATE condition:
    # Borderline ROI/risk, or high sourcing cost (>= MAX_BUY_COST)
    interrupt_id = "escalation_approval"
    response = ctx.resume_inputs.get(interrupt_id)

    if response is not None:
        # We resumed from human input. Decode the response.
        approved = False
        feedback = ""
        if isinstance(response, dict):
            approved = bool(response.get("approved", False))
            feedback = str(response.get("feedback", ""))
        elif hasattr(response, "approved"):
            approved = bool(response.approved)
            feedback = getattr(response, "feedback", "")

        # Save decision metadata in state for downstream presentation
        ctx.state["escalation_approved"] = approved
        ctx.state["escalation_feedback"] = feedback

        if approved:
            yield Event(output=node_input, actions=EventActions(route="buy"))
        else:
            yield Event(output=node_input, actions=EventActions(route="pass"))
    else:
        # Request operator review via ADK RequestInput interrupt
        prompt_message = (
            f"Escalation Review Required:\n"
            f"- ASIN: {ctx.state.get('asin')}\n"
            f"- ROI: {roi_pct:.2f}%\n"
            f"- Net Profit: ${net_profit:.2f}\n"
            f"- Buy Cost: ${buy_cost:.2f} (Max threshold: ${MAX_BUY_COST:.2f})\n"
            f"- Risk Level: {risk_level.upper()}\n\n"
            f"Please approve or reject the purchase."
        )
        yield RequestInput(
            interrupt_id=interrupt_id,
            message=prompt_message,
            response_schema=EscalationDecision,
        )


def buy_item_handler(node_input, ctx) -> Event:
    """Terminal node for items approved for purchase (either automatically or by human)."""
    net_profit = ctx.state.get("net_profit", 0.0)
    roi_pct = ctx.state.get("roi_pct", 0.0)
    break_even_price = ctx.state.get("break_even_price", 0.0)
    buy_cost = ctx.state.get("buy_cost", 0.0)
    inbound_shipping = ctx.state.get("inbound_shipping", 0.0)
    data_summary = ctx.state.get("data_summary", str(node_input))

    risk_assessment = ctx.state.get("risk_assessment")
    risk_level = "unknown"
    rationale = "No assessment available."
    if risk_assessment:
        if hasattr(risk_assessment, "risk_level"):
            risk_level = risk_assessment.risk_level
            rationale = risk_assessment.rationale
        elif isinstance(risk_assessment, dict):
            risk_level = risk_assessment.get("risk_level", "unknown")
            rationale = risk_assessment.get("rationale", "No rationale provided.")

    risk_icon = (
        "🟢" if risk_level == "low" else ("🟡" if risk_level == "medium" else "🔴")
    )

    escalation_text = ""
    if "escalation_approved" in ctx.state:
        feedback = ctx.state.get("escalation_feedback", "")
        feedback_str = f" (Feedback: {feedback})" if feedback else ""
        escalation_text = (
            f"\n\n👉 **Escalated Decision: Approved by Human**{feedback_str}"
        )

    margin_summary = (
        f"\n\n---\n"
        f"### 📈 **Programmatic Profitability Metrics**\n"
        f"* **Buy Cost:** ${buy_cost:.2f}\n"
        f"* **Inbound Shipping:** ${inbound_shipping:.2f}\n"
        f"* **Net Profit:** ${net_profit:.2f}\n"
        f"* **ROI:** {roi_pct:.2f}%\n"
        f"* **Break Even Price:** ${break_even_price:.2f}"
    )

    risk_summary = (
        f"\n\n---\n"
        f"### ⚠️ **Risk Assessment**\n"
        f"* **Risk Level:** {risk_icon} **{risk_level.upper()}**\n"
        f"* **Rationale:** {rationale}"
    )

    decision_summary = (
        f"\n\n---\n"
        f"### 🎯 **Final Sourcing Decision**\n"
        f"✅ **BUY RECOMMENDATION APPROVED**"
        f"{escalation_text}"
    )

    final_output = f"{data_summary}{margin_summary}{risk_summary}{decision_summary}"

    return Event(
        content=types.Content(
            role="model", parts=[types.Part.from_text(text=final_output)]
        ),
        output=final_output,
    )


def pass_item_handler(node_input, ctx) -> Event:
    """Terminal node for items rejected or passed."""
    net_profit = ctx.state.get("net_profit", 0.0)
    roi_pct = ctx.state.get("roi_pct", 0.0)
    data_summary = ctx.state.get("data_summary", str(node_input))

    reason = "Underperforming margin / profit thresholds."
    if roi_pct < MIN_ROI_PCT:
        reason = f"Programmatic ROI ({roi_pct:.2f}%) is below the minimum threshold ({MIN_ROI_PCT:.0f}%)."
    elif net_profit <= 0:
        reason = f"Net profit (${net_profit:.2f}) is non-positive."

    escalation_text = ""
    if "escalation_approved" in ctx.state:
        feedback = ctx.state.get("escalation_feedback", "")
        feedback_str = f" (Feedback: {feedback})" if feedback else ""
        reason = f"Rejected during human escalation review{feedback_str}."
        escalation_text = "\n\n👉 **Escalated Decision: Rejected by Human**"

    decision_summary = (
        f"\n\n---\n"
        f"### 🎯 **Final Sourcing Decision**\n"
        f"❌ **PASS - DO NOT BUY**\n"
        f"* **Reason:** {reason}"
        f"{escalation_text}"
    )

    final_output = f"{data_summary}{decision_summary}"

    return Event(
        content=types.Content(
            role="model", parts=[types.Part.from_text(text=final_output)]
        ),
        output=final_output,
    )


validate_input_node = FunctionNode(func=validate_input)
invalid_input_handler_node = FunctionNode(func=invalid_input_handler)
eligibility_gate_node = FunctionNode(func=eligibility_gate)
calculate_profitability_node = FunctionNode(func=calculate_profitability)
format_risk_prompt_node = FunctionNode(func=format_risk_prompt)
decision_router_node = FunctionNode(
    func=decision_router,
    name="decision_router",
    rerun_on_resume=True,
)
gated_item_handler_node = FunctionNode(func=gated_item_handler)
buy_item_handler_node = FunctionNode(func=buy_item_handler)
pass_item_handler_node = FunctionNode(func=pass_item_handler)

root_agent = Workflow(
    name="arbitrage_workflow",
    edges=[
        ("START", validate_input_node),
        Edge(from_node=validate_input_node, to_node=data_fetcher, route="valid"),
        Edge(
            from_node=validate_input_node,
            to_node=invalid_input_handler_node,
            route="invalid",
        ),
        (data_fetcher, eligibility_gate_node),
        Edge(
            from_node=eligibility_gate_node,
            to_node=gated_item_handler_node,
            route="gated",
        ),
        Edge(
            from_node=eligibility_gate_node,
            to_node=calculate_profitability_node,
            route="eligible",
        ),
        (calculate_profitability_node, format_risk_prompt_node),
        (format_risk_prompt_node, risk_scorer),
        (risk_scorer, decision_router_node),
        Edge(
            from_node=decision_router_node,
            to_node=buy_item_handler_node,
            route="buy",
        ),
        Edge(
            from_node=decision_router_node,
            to_node=pass_item_handler_node,
            route="pass",
        ),
    ],
)

app = App(
    root_agent=root_agent,
    name="app",
)
