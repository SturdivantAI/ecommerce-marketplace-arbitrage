import os
import re
import sys

from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from google.adk.workflow import Edge, FunctionNode, Workflow
from google.genai import types
from mcp import StdioServerParameters
from pydantic import BaseModel, Field, ValidationError

from app.tools.compute_margin import compute_margin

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
    model="gemini-flash-latest",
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
                    if isinstance(parsed, dict):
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

    return Event(
        output=node_input,
        actions=EventActions(
            state_delta={
                "net_profit": metrics["net_profit"],
                "roi_pct": metrics["roi_pct"],
                "break_even_price": metrics["break_even_price"],
            }
        ),
    )


def eligible_item_handler(node_input, ctx) -> Event:
    """Terminal node for eligible items that returns the data summary and margins."""
    net_profit = ctx.state.get("net_profit", 0.0)
    roi_pct = ctx.state.get("roi_pct", 0.0)
    break_even_price = ctx.state.get("break_even_price", 0.0)
    buy_cost = ctx.state.get("buy_cost", 0.0)
    inbound_shipping = ctx.state.get("inbound_shipping", 0.0)

    margin_summary = (
        f"\n\n---\n"
        f"### 📈 **Programmatic Profitability Metrics**\n"
        f"* **Buy Cost:** ${buy_cost:.2f}\n"
        f"* **Inbound Shipping:** ${inbound_shipping:.2f}\n"
        f"* **Net Profit:** ${net_profit:.2f}\n"
        f"* **ROI:** {roi_pct:.2f}%\n"
        f"* **Break Even Price:** ${break_even_price:.2f}"
    )

    final_output = f"{node_input}{margin_summary}"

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
gated_item_handler_node = FunctionNode(func=gated_item_handler)
eligible_item_handler_node = FunctionNode(func=eligible_item_handler)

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
        (calculate_profitability_node, eligible_item_handler_node),
    ],
)

app = App(
    root_agent=root_agent,
    name="app",
)
