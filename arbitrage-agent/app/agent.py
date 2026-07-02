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

from google.adk.workflow import Workflow
from google.adk.apps import App
from google.adk.events.event import Event
from google.genai import types


def echo_input(node_input):
    """A node that echoes the user's input.

    Args:
        node_input: The input message from the user.

    Yields:
        Event containing the echoed message.
    """
    if hasattr(node_input, "parts") and node_input.parts:
        text = "".join([part.text for part in node_input.parts if part.text])
    elif hasattr(node_input, "text"):
        text = node_input.text
    else:
        text = str(node_input)

    echoed_text = f"Echo: {text}"

    # Yield content for the Web UI/Playground
    yield Event(
        content=types.Content(
            role="model", parts=[types.Part.from_text(text=echoed_text)]
        )
    )
    # Yield output for the workflow's final output / downstream nodes
    yield Event(output=echoed_text)


root_agent = Workflow(
    name="arbitrage_workflow",
    edges=[("START", echo_input)],
)

app = App(
    root_agent=root_agent,
    name="app",
)

