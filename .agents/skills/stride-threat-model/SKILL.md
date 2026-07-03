---
name: stride-threat-model
description: Performs a systematic STRIDE threat-modeling assessment of the arbitrage agent's code and architecture. Use when starting a new implementation phase, reviewing components, or when asked to assess security or produce a threat model.
---

# STRIDE Threat Modeling

Copy into the repo at: `.agents/skills/stride-threat-model/SKILL.md`

## Goal

Analyze the workspace (agent nodes, MCP tools, data flows, configuration) and produce a structured `threat_model.md` in the project root.

## Instructions

1. Map system boundaries: entry points (MCP tools, agent nodes, user input) and data stores (workflow state, synthetic data).
2. Evaluate the system against the six STRIDE pillars:
   - **Spoofing**: Are caller and tool identities verified before sensitive actions?
   - **Tampering**: Can inputs, parameters, or state be manipulated?
   - **Repudiation**: Are decisions and their rationale logged?
   - **Information Disclosure**: Any risk of leaking keys, PII, or raw stack traces?
   - **Denial of Service**: Are there limits on expensive MCP or model calls?
   - **Elevation of Privilege**: Can an unauthorized path reach a privileged action?
3. For each finding, record: pillar, description, severity (Low / Medium / High), and a concrete mitigation.
4. Write the full assessment to `threat_model.md` at the project root.

## Constraints

- Base findings on the actual code in this workspace, not generic templates.
- Do not include any real secrets or keys in the output.
