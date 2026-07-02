from typing import Any

import pytest
from google.adk.events import Event, RequestInput
from google.genai import types

from app.agent import (
    decision_router,
    eligibility_gate,
)
from app.tools.compute_margin import compute_margin


class MockRiskAssessment:
    def __init__(self, risk_level: str) -> None:
        self.risk_level = risk_level


class MockDecisionContext:
    def __init__(
        self, state: dict[str, Any], resume_inputs: dict[str, Any] | None = None
    ) -> None:
        self.state = state
        self.resume_inputs = resume_inputs or {}


@pytest.fixture(autouse=True)
def reset_state():
    # Isolates test executions by using clean mock contexts
    yield


def test_compute_margin_known_inputs() -> None:
    # Known inputs test case:
    # buy_cost = 10.0, sale_price = 20.0
    # referral_fee = 20.0 * 0.15 = 3.0
    # fba_fee = 3.0, inbound_shipping = 1.0
    # net_profit = 20.0 - (10.0 + 3.0 + 3.0 + 1.0) = 3.0
    # roi_pct = 3.0 / 10.0 * 100 = 30.0%
    # break_even_price = 10.0 + 3.0 + 3.0 + 1.0 = 17.0
    res = compute_margin(
        buy_cost=10.0,
        sale_price=20.0,
        referral_fee_pct=0.15,
        fba_fee=3.0,
        inbound_shipping=1.0,
    )
    assert res["net_profit"] == 3.0
    assert res["roi_pct"] == 30.0
    assert res["break_even_price"] == 17.0


def test_gated_asin_routes_to_gated() -> None:
    # Test that a gated ASIN (restricted = True in tool events) routes to "gated"
    event_gating = Event(
        author="check_gating",
        content=types.Content(
            role="tool",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        name="check_gating",
                        response={"restricted": True},
                    )
                )
            ],
        ),
    )

    class MockSessionContext:
        def __init__(self) -> None:
            class MockSession:
                def __init__(self) -> None:
                    self.events = [event_gating]

            self.session = MockSession()

    ctx = MockSessionContext()
    res = eligibility_gate("test_input", ctx)
    assert res.actions.route == "gated"


@pytest.mark.asyncio
async def test_unprofitable_deal_routes_to_pass() -> None:
    # ROI too low -> routes to "pass"
    ctx = MockDecisionContext(
        state={
            "roi_pct": 15.0,
            "net_profit": 5.0,
            "buy_cost": 50.0,
            "risk_assessment": MockRiskAssessment("low"),
        }
    )
    events = [item async for item in decision_router("test_input", ctx)]
    assert len(events) == 1
    assert events[0].actions.route == "pass"


@pytest.mark.asyncio
async def test_strong_deal_routes_to_buy() -> None:
    # Strong deal: ROI >= 30%, Low risk, low cost (< 200) -> routes to "buy"
    ctx = MockDecisionContext(
        state={
            "roi_pct": 40.0,
            "net_profit": 20.0,
            "buy_cost": 50.0,
            "risk_assessment": MockRiskAssessment("low"),
        }
    )
    events = [item async for item in decision_router("test_input", ctx)]
    assert len(events) == 1
    assert events[0].actions.route == "buy"


@pytest.mark.asyncio
async def test_high_capital_deal_routes_to_escalate() -> None:
    # High-capital deal: buy_cost >= 200 -> routes to ESCALATE (yields RequestInput)
    ctx = MockDecisionContext(
        state={
            "roi_pct": 40.0,
            "net_profit": 100.0,
            "buy_cost": 250.0,
            "risk_assessment": MockRiskAssessment("low"),
        }
    )
    events = [item async for item in decision_router("test_input", ctx)]
    assert len(events) == 1
    assert isinstance(events[0], RequestInput)
    assert events[0].interrupt_id == "escalation_approval"
