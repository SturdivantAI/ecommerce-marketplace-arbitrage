def evaluate(instance):
    expected = instance.get("expected_outcome")
    if not expected:
        return {"score": 0, "explanation": "No expected_outcome field in eval case."}

    # Extract all events from agent_data
    turns = (instance.get("agent_data") or {}).get("turns", [])
    events = []
    for turn in turns:
        events.extend(turn.get("events", []))

    # Read final response text
    response_text = ""
    response_obj = instance.get("response") or {}
    if response_obj:
        parts = response_obj.get("parts") or []
        for part in parts:
            if "text" in part:
                response_text += part["text"]

    # Read all event texts to find node runs or decision details
    for event in events:
        content = event.get("content") or {}
        parts = content.get("parts") or []
        for part in parts:
            if "text" in part:
                response_text += " " + part["text"]

    response_upper = response_text.upper()

    # Identify if an escalation approval interrupt occurred
    has_escalation = False
    for event in events:
        if "escalation_approval" in str(event) or "approve or reject" in str(event):
            has_escalation = True

    # Identify actual outcome
    actual_outcome = None
    if "DECISION: BUY" in response_upper or "RECOMMEND BUY" in response_upper:
        actual_outcome = "BUY"
    elif (
        "DECISION: PASS" in response_upper
        or "RECOMMEND PASS" in response_upper
        or "RESTRICTED" in response_upper
        or "GATED" in response_upper
    ):
        actual_outcome = "PASS"
    elif (
        has_escalation
        or "ESCALATE" in response_upper
        or "APPROVE OR REJECT" in response_upper
    ):
        actual_outcome = "ESCALATE"

    # Fallback to direct substring lookup
    if not actual_outcome:
        if (
            "DO NOT BUY" in response_upper
            or "PASS" in response_upper
            or "GATED" in response_upper
        ):
            actual_outcome = "PASS"
        elif "BUY" in response_upper:
            actual_outcome = "BUY"
        elif "ESCALATE" in response_upper or "APPROVE" in response_upper:
            actual_outcome = "ESCALATE"

    if actual_outcome == expected:
        return {
            "score": 1,
            "explanation": f"Pass: actual outcome '{actual_outcome}' matches expected '{expected}'.",
        }
    else:
        return {
            "score": 0,
            "explanation": f"Fail: actual outcome was '{actual_outcome}', expected '{expected}'. Response content: {response_upper[:300]}",
        }
