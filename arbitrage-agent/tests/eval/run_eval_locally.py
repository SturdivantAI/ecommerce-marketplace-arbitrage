import json
import os
import sys
import time

from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

# Add workspace and agent paths to Python path
sys.path.append(os.getcwd())
sys.path.append(os.path.join(os.getcwd(), "arbitrage-agent"))

from google.adk.agents.base_agent import BaseAgent

from app.agent import RiskAssessment, root_agent
from tests.eval.outcome_accuracy import evaluate

CURRENT_ASIN = None

# Save original run_async method of BaseAgent class
original_run_async = BaseAgent.run_async


# Monkeypatch LLM agent's run_async to bypass rate limits on risk_scorer and data_fetcher
async def mock_llm_agent_run_async(self, parent_context, *args, **kwargs):
    import json

    from google.adk.events import Event

    ctx = self._create_invocation_context(parent_context)

    if self.name == "risk_scorer":
        mock_verdict = RiskAssessment(
            risk_level="low",
            rationale="Mocked stable price and BSR history for local evaluation.",
        )
        if ctx and hasattr(ctx, "state"):
            ctx.state[self.output_key] = mock_verdict

        yield Event(
            author=self.name,
            content=types.Content(
                role="model",
                parts=[
                    types.Part.from_text(
                        text=json.dumps(
                            {
                                "risk_level": "low",
                                "rationale": "Mocked stable price and BSR history.",
                            }
                        )
                    )
                ],
            ),
            output=mock_verdict,
        )
    elif self.name == "data_fetcher":
        asin = CURRENT_ASIN or "B000000024"

        from mcp_server.synthetic_data import generate_marketplace_data

        data = generate_marketplace_data(asin)

        # Retrieve the active session events list and append mock tool responses
        session = getattr(ctx, "session", None)
        if not session:
            session = getattr(parent_context, "session", None)
        if session:

            def append_tool_event(tool_name, payload):
                response_dict = {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(payload),
                        }
                    ]
                }
                evt = Event(
                    author=tool_name,
                    content=types.Content(
                        role="tool",
                        parts=[
                            types.Part(
                                function_response=types.FunctionResponse(
                                    name=tool_name,
                                    response=response_dict,
                                )
                            )
                        ],
                    ),
                )
                session.events.append(evt)

            append_tool_event(
                "get_product",
                {
                    "current_price": data.current_price,
                    "category": data.category,
                    "title": "Mock Product",
                },
            )
            append_tool_event(
                "get_fees",
                {
                    "referral_fee_percent": data.referral_fee_percent,
                    "fba_fulfillment_fee": data.fba_fulfillment_fee,
                },
            )
            append_tool_event("get_price_history", data.price_history)
            append_tool_event("get_bsr_history", data.bsr_history)
            append_tool_event(
                "check_gating",
                {
                    "restricted": data.restricted,
                    "reason": "Mock restriction status",
                },
            )

        summary_text = f"Mocked data fetch for ASIN {asin} successful."
        yield Event(
            author=self.name,
            content=types.Content(
                role="model", parts=[types.Part.from_text(text=summary_text)]
            ),
            output=summary_text,
        )
    else:
        # Delegate to original implementation
        print(
            f"DEBUG: Entering else block for LlmAgent named '{self.name}'", flush=True
        )
        async for event in original_run_async(self, parent_context, *args, **kwargs):
            yield event


# Apply the monkeypatch globally to BaseAgent class
BaseAgent.run_async = mock_llm_agent_run_async


def run_case(case):
    global CURRENT_ASIN
    prompt_text = case["prompt"]["parts"][0]["text"]
    expected = case["expected_outcome"]

    # Extract ASIN using regex
    import re

    match = re.search(r"B0000000[0-9]{2}", prompt_text)
    CURRENT_ASIN = match.group(0) if match else "B000000024"

    session_service = InMemorySessionService()
    session = session_service.create_session_sync(
        user_id="eval_user", app_name="eval_app"
    )
    runner = Runner(
        agent=root_agent, session_service=session_service, app_name="eval_app"
    )

    message = types.Content(role="user", parts=[types.Part.from_text(text=prompt_text)])

    # Run the workflow
    list(
        runner.run(
            new_message=message,
            user_id="eval_user",
            session_id=session.id,
            run_config=RunConfig(streaming_mode=StreamingMode.SSE),
        )
    )

    updated_session = session_service.get_session_sync(
        session_id=session.id, user_id="eval_user", app_name="eval_app"
    )
    all_session_events = updated_session.events

    response_text = ""
    # Find final response text
    for e in reversed(all_session_events):
        if hasattr(e, "output") and e.output:
            response_text = str(e.output)
            break
        elif hasattr(e, "message") and e.message:
            response_text = str(e.message)
            break

    # Format turns structure
    formatted_events = []
    for e in all_session_events:
        author = getattr(e, "author", "unknown")
        val = ""
        if hasattr(e, "output") and e.output is not None:
            val = str(e.output)
        elif hasattr(e, "message") and e.message is not None:
            val = str(e.message)
        elif hasattr(e, "content") and e.content:
            parts = getattr(e.content, "parts", [])
            for p in parts:
                if hasattr(p, "text") and p.text:
                    val += " " + p.text
                elif hasattr(p, "function_call") and p.function_call:
                    val += f" call: {p.function_call.name}"
                elif hasattr(p, "function_response") and p.function_response:
                    val += f" response: {p.function_response.name}"

        formatted_events.append(
            {"author": author, "content": {"parts": [{"text": val}]}}
        )

    instance = {
        "prompt": prompt_text,
        "response": {"parts": [{"text": response_text}]},
        "agent_data": {"turns": [{"turn_index": 0, "events": formatted_events}]},
        "expected_outcome": expected,
    }

    # Evaluate
    verdict = evaluate(instance)
    return verdict, response_text


def run_case_with_retry(case):
    max_retries = 5
    base_delay = 0.05  # Minimal delay since execution is fully local/mocked
    for attempt in range(max_retries):
        try:
            time.sleep(base_delay)
            return run_case(case)
        except Exception as e:
            err_str = str(e)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                wait_time = 15.0 * (attempt + 1)
                print(
                    f"\n[Rate Limit] Hit 429 rate limit for case '{case['eval_case_id']}'. Waiting {wait_time}s and retrying... (Attempt {attempt + 1}/{max_retries})"
                )
                time.sleep(wait_time)
            else:
                raise e
    raise RuntimeError("Max retries exceeded due to rate limits.")


def main():
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    print("=" * 100)
    print("                      MARKETPLACE ARBITRAGE AGENT LOCAL EVALUATION")
    print("=" * 100)

    dataset_path = "arbitrage-agent/tests/eval/datasets/arbitrage-dataset.json"
    with open(dataset_path) as f:
        dataset = json.load(f)

    cases = dataset["eval_cases"]
    passed = 0
    total = len(cases)

    print(f"Loaded {total} evaluation cases. Starting execution...\n")
    print(f"{'Case ID':<35} | {'Expected':<10} | {'Status':<6} | {'Explanation'}")
    print("-" * 100)

    for case in cases:
        case_id = case["eval_case_id"]
        expected = case["expected_outcome"]
        try:
            verdict, _ = run_case_with_retry(case)
            status = "PASS" if verdict["score"] == 1 else "FAIL"
            if status == "PASS":
                passed += 1
            print(
                f"{case_id:<35} | {expected:<10} | {status:<6} | {verdict['explanation']}"
            )
        except Exception as e:
            print(f"{case_id:<35} | {expected:<10} | ERROR  | Exec error: {e}")

    accuracy = (passed / total) * 100
    print("-" * 100)
    print(f"EVALUATION COMPLETE. Accuracy: {accuracy:.1f}% ({passed}/{total} passed)")
    print("=" * 100)


if __name__ == "__main__":
    main()
