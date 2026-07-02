# STRIDE Threat Modeling Assessment

This document provides a security assessment of the Marketplace Arbitrage Agent's code and architecture under the **STRIDE** methodology.

## System Architecture & Entry Points

The agent architecture is composed of a workflow graph with a set of specialized nodes and tool connections:
1. **User Prompts** (Input Entry Point): Raw text from the operator requesting product evaluations.
2. **Input Validation Node** (`validate_input`): Extracts parameters via regex and validates them using Pydantic.
3. **MCP Server Connection** (Tool Entry Point): Runs `mcp_server/server.py` locally via stdio connection pipes.
4. **LLM Node** (`risk_scorer`): Calls external Google Gemini API.
5. **Human-in-the-Loop Node** (`decision_router`): Interrupts execution for human operator review and approval on borderline deals.

---

## STRIDE Evaluation

| Category | Threat Description | Severity | Impact | Mitigation |
| :--- | :--- | :---: | :--- | :--- |
| **Spoofing** | Attackers hijacking or replacing the local `server.py` file to act as the MCP server. | **Medium** | The agent could receive fraudulent product pricing/gating details. | Dynamic directory resolution uses absolute paths. Restrict write access to `mcp_server/` folder in deployment. |
| **Tampering** | Man-in-the-middle tampering of MCP tool outputs or state variables. | **Medium** | Attackers could modify gating status to bypass safety checks. | Stdio communication channels are isolated. Implement signature/hash checks on responses if connecting via network MCP. |
| **Repudiation** | Lack of accountability or audit trail for automated buy/pass actions. | **Low** | Inability to diagnose why a bad purchase was recommended or approved. | ADK session persistence automatically logs all event histories, tool outputs, and human approvals. |
| **Information Disclosure** | Leakage of Gemini API credentials or customer marketplace data. | **High** | Compromised Google GenAI API keys leading to resource theft. | Verified that `.env` is fully ignored in `.gitignore`. Sanitize output traces to prevent logging sensitive keys. |
| **Denial of Service** | Malformed input prompts, extremely large numbers, or zero values crashing execution. | **Low** | Workflow crashes due to division by zero or model parsing errors. | Strict Pydantic parsing in `validate_input` and explicit division-by-zero guards in `compute_margin.py`. |
| **Elevation of Privilege** | Code execution exploits via unvalidated model outputs. | **High** | Remote code execution on the host machine running the agent. | Margin math and routing logic are programmatically hardcoded in Python; model outputs are never passed to shell or `eval()`. |
