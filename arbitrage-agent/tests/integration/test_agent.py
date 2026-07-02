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

from typing import Any

import pytest
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.events import RequestInput
from google.adk.events.event import Event
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.agent import (
    calculate_profitability,
    calculate_volatility,
    decision_router,
    eligibility_gate,
    format_risk_prompt,
    root_agent,
)
from app.tools.compute_margin import compute_margin


def test_agent_stream() -> None:
    """
    Integration test for the agent stream functionality.
    Tests that the agent returns valid streaming responses.
    """

    session_service = InMemorySessionService()

    session = session_service.create_session_sync(user_id="test_user", app_name="test")
    runner = Runner(agent=root_agent, session_service=session_service, app_name="test")

    message = types.Content(
        role="user", parts=[types.Part.from_text(text="Why is the sky blue?")]
    )

    events = list(
        runner.run(
            new_message=message,
            user_id="test_user",
            session_id=session.id,
            run_config=RunConfig(streaming_mode=StreamingMode.SSE),
        )
    )
    assert len(events) > 0, "Expected at least one message"

    has_text_content = False
    for event in events:
        if (
            event.content
            and event.content.parts
            and any(part.text for part in event.content.parts)
        ):
            has_text_content = True
            break
    assert has_text_content, "Expected at least one message with text content"


class MockContext:
    def __init__(self, events: list) -> None:
        class MockSession:
            def __init__(self, events: list) -> None:
                self.events = events

        self.session = MockSession(events)


def test_eligibility_gate_gated() -> None:
    # Event representing check_gating tool response with restricted=True
    event = Event(
        author="check_gating",
        content=types.Content(
            role="tool",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        name="check_gating",
                        response={"restricted": True, "reason": "Brand restriction"},
                    )
                )
            ],
        ),
    )
    ctx = MockContext(events=[event])
    res = eligibility_gate("some_summary", ctx)
    assert res.actions.route == "gated"


def test_eligibility_gate_eligible() -> None:
    # Event representing check_gating tool response with restricted=False
    event = Event(
        author="check_gating",
        content=types.Content(
            role="tool",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        name="check_gating",
                        response={"restricted": False, "reason": "No restriction"},
                    )
                )
            ],
        ),
    )
    ctx = MockContext(events=[event])
    res = eligibility_gate("some_summary", ctx)
    assert res.actions.route == "eligible"


def test_compute_margin_logic() -> None:
    # 1. Standard calculation
    res = compute_margin(
        buy_cost=10.0,
        sale_price=20.0,
        referral_fee_pct=0.15,
        fba_fee=3.0,
        inbound_shipping=1.0,
    )
    # referral_fee = 20 * 0.15 = 3
    # net_profit = 20 - (10 + 3 + 3 + 1) = 3
    # roi_pct = 3 / 10 * 100 = 30
    # break_even_price = 10 + 3 + 3 + 1 = 17
    assert res["net_profit"] == 3.0
    assert res["roi_pct"] == 30.0
    assert res["break_even_price"] == 17.0

    # 2. Guard against division by zero
    res_zero = compute_margin(
        buy_cost=0.0,
        sale_price=20.0,
        referral_fee_pct=0.15,
        fba_fee=3.0,
        inbound_shipping=1.0,
    )
    assert res_zero["roi_pct"] == 0.0
    assert res_zero["net_profit"] == 13.0


def test_calculate_profitability_node() -> None:
    event_product = Event(
        author="get_product",
        content=types.Content(
            role="tool",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        name="get_product",
                        response={"current_price": 20.0},
                    )
                )
            ],
        ),
    )
    event_fees = Event(
        author="get_fees",
        content=types.Content(
            role="tool",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        name="get_fees",
                        response={
                            "referral_fee_percent": 0.15,
                            "fba_fulfillment_fee": 3.0,
                        },
                    )
                )
            ],
        ),
    )

    class FullMockContext:
        def __init__(self) -> None:
            class MockSession:
                def __init__(self) -> None:
                    self.events = [event_product, event_fees]

            self.session = MockSession()
            self.state = {"buy_cost": 10.0, "inbound_shipping": 1.0}

    ctx = FullMockContext()
    res = calculate_profitability("test_summary", ctx)

    assert res.output == "test_summary"
    assert res.actions.state_delta["net_profit"] == 3.0
    assert res.actions.state_delta["roi_pct"] == 30.0
    assert res.actions.state_delta["break_even_price"] == 17.0


def test_calculate_volatility() -> None:
    # Stable prices -> standard deviation is 0.0 -> CV = 0.0
    assert calculate_volatility([10.0, 10.0, 10.0]) == 0.0

    # Volatile prices (10.0 and 20.0) -> mean = 15.0
    # variance = ( (10-15)**2 + (20-15)**2 ) / 2 = (25 + 25) / 2 = 25
    # std_dev = 5.0
    # CV = 5.0 / 15.0 * 100 = 33.33%
    assert calculate_volatility([10.0, 20.0]) == 33.33

    # Empty list
    assert calculate_volatility([]) == 0.0


def test_format_risk_prompt_node() -> None:
    class MockStateContext:
        def __init__(self) -> None:
            self.state = {
                "bsr_history": [1000, 2000, 1500],
                "price_volatility": 12.34,
            }

    ctx = MockStateContext()
    res = format_risk_prompt("test_summary", ctx)
    assert res.output is not None
    assert "[1000, 2000, 1500]" in str(res.output)
    assert "12.34%" in str(res.output)


class MockRiskAssessment:
    def __init__(self, risk_level: str) -> None:
        self.risk_level = risk_level


class MockDecisionContext:
    def __init__(
        self, state: dict[str, Any], resume_inputs: dict[str, Any] | None = None
    ) -> None:
        self.state = state
        self.resume_inputs = resume_inputs or {}


@pytest.mark.asyncio
async def test_decision_router_automatic_pass() -> None:
    # 1. Low ROI
    ctx1 = MockDecisionContext(
        state={
            "roi_pct": 10.0,
            "net_profit": 5.0,
            "buy_cost": 50.0,
            "risk_assessment": MockRiskAssessment("low"),
        }
    )
    events1 = [item async for item in decision_router("test_input", ctx1)]
    assert len(events1) == 1
    assert isinstance(events1[0], Event)
    assert events1[0].actions.route == "pass"

    # 2. Non-positive net profit
    ctx2 = MockDecisionContext(
        state={
            "roi_pct": 50.0,
            "net_profit": 0.0,
            "buy_cost": 50.0,
            "risk_assessment": MockRiskAssessment("low"),
        }
    )
    events2 = [item async for item in decision_router("test_input", ctx2)]
    assert len(events2) == 1
    assert isinstance(events2[0], Event)
    assert events2[0].actions.route == "pass"


@pytest.mark.asyncio
async def test_decision_router_automatic_buy() -> None:
    ctx = MockDecisionContext(
        state={
            "roi_pct": 45.0,
            "net_profit": 15.0,
            "buy_cost": 50.0,
            "risk_assessment": MockRiskAssessment("low"),
        }
    )
    events = [item async for item in decision_router("test_input", ctx)]
    assert len(events) == 1
    assert isinstance(events[0], Event)
    assert events[0].actions.route == "buy"


@pytest.mark.asyncio
async def test_decision_router_escalate_first_run() -> None:
    # Cost is >= 200 (violates MAX_BUY_COST) -> escalate
    ctx = MockDecisionContext(
        state={
            "roi_pct": 45.0,
            "net_profit": 100.0,
            "buy_cost": 250.0,
            "risk_assessment": MockRiskAssessment("low"),
        }
    )
    events = [item async for item in decision_router("test_input", ctx)]
    assert len(events) == 1
    assert isinstance(events[0], RequestInput)
    assert events[0].interrupt_id == "escalation_approval"
    assert events[0].message is not None
    assert "Escalation Review Required" in str(events[0].message)


@pytest.mark.asyncio
async def test_decision_router_escalate_resume_approve() -> None:
    # Cost is >= 200, but has resume input with approved=True
    ctx = MockDecisionContext(
        state={
            "roi_pct": 45.0,
            "net_profit": 100.0,
            "buy_cost": 250.0,
            "risk_assessment": MockRiskAssessment("low"),
        },
        resume_inputs={
            "escalation_approval": {"approved": True, "feedback": "Special approval"}
        },
    )
    events = [item async for item in decision_router("test_input", ctx)]
    assert len(events) == 1
    assert isinstance(events[0], Event)
    assert events[0].actions.route == "buy"
    assert ctx.state["escalation_approved"] is True
    assert ctx.state["escalation_feedback"] == "Special approval"


@pytest.mark.asyncio
async def test_decision_router_escalate_resume_reject() -> None:
    # Cost is >= 200, has resume input with approved=False
    ctx = MockDecisionContext(
        state={
            "roi_pct": 45.0,
            "net_profit": 100.0,
            "buy_cost": 250.0,
            "risk_assessment": MockRiskAssessment("low"),
        },
        resume_inputs={
            "escalation_approval": {"approved": False, "feedback": "Capital limit"}
        },
    )
    events = [item async for item in decision_router("test_input", ctx)]
    assert len(events) == 1
    assert isinstance(events[0], Event)
    assert events[0].actions.route == "pass"
    assert ctx.state["escalation_approved"] is False
    assert ctx.state["escalation_feedback"] == "Capital limit"
