---
name: stride-threat-model
description: Trigger this skill when asked to run a STRIDE threat-modeling assessment, check security risk, evaluate agent threats, or analyze security of the agent.
---
# STRIDE Threat Modeling Skill

## Goal
Perform a comprehensive STRIDE (Spoofing, Tampering, Repudiation, Information Disclosure, Denial of Service, Elevation of Privilege) threat-modeling assessment of the arbitrage agent's code and architecture, and write a structured `threat_model.md` file to the project root.

## Instructions
1. Identify and map the system's entry points (e.g., prompt validation node, MCP server connection parameters, downstream tool APIs).
2. Evaluate the agent's code and workflow configuration against each of the 6 STRIDE pillars:
   - **Spoofing**: Attackers pretending to be a valid user or MCP server.
   - **Tampering**: Modifying state variables (`roi_pct`, `risk_assessment`) or tool results in transit.
   - **Repudiation**: Users or agents denying actions they took (audit trail limits).
   - **Information Disclosure**: Accidental leaks of `.env` files, API keys, or raw market data.
   - **Denial of Service**: Crashing the workflow using extreme numbers/inputs or causing endless loop conditions.
   - **Elevation of Privilege**: Running arbitrary code via model tool parameters or shell executions.
3. For each threat found, document the Severity (Low, Medium, High), Potential Impact, and Specific Mitigation.
4. Write the final formatted report directly to `threat_model.md` in the project root.
