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

    try:
        # Validate using Pydantic model
        request = ProductRequest(asin=asin_candidate)
        # Store in state and route to valid path using explicit EventActions
        return Event(
            output=request.asin,
            actions=EventActions(route="valid", state_delta={"asin": request.asin}),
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
                            if (
                                isinstance(resp, dict)
                                and resp.get("restricted") is True
                            ):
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


def eligible_item_handler(node_input) -> Event:
    """Terminal node for eligible items that returns the data summary."""
    return Event(
        content=types.Content(
            role="model", parts=[types.Part.from_text(text=str(node_input))]
        ),
        output=node_input,
    )


validate_input_node = FunctionNode(func=validate_input)
invalid_input_handler_node = FunctionNode(func=invalid_input_handler)
eligibility_gate_node = FunctionNode(func=eligibility_gate)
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
            to_node=eligible_item_handler_node,
            route="eligible",
        ),
    ],
)

app = App(
    root_agent=root_agent,
    name="app",
)
