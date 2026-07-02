# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os
import sys
from dotenv import load_dotenv

load_dotenv()

from google.adk.agents import LlmAgent
from google.adk.workflow import Workflow
from google.adk.apps import App
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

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

# Define an LlmAgent node that executes the data-fetch step using the MCP tools
data_fetcher = LlmAgent(
    name="data_fetcher",
    model="gemini-flash-latest",
    instruction="""You are a marketplace data fetcher. 
For the provided product ASIN, you must retrieve all relevant product details, price history, BSR history, fees, and check gating restrictions using your tools.
Summarize all retrieved data cleanly for the user. Do not make up any data.""",
    tools=[mcp_toolset],
)

root_agent = Workflow(
    name="arbitrage_workflow",
    edges=[("START", data_fetcher)],
)

app = App(
    root_agent=root_agent,
    name="app",
)
