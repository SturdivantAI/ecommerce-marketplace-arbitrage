# Kaggle Writeup — Marketplace Arbitrage Decision Agent

**Track:** Agents for Business
**Repo:** [FILL — GitHub URL]
**Demo video:** https://youtu.be/0yjnugojFk8

## The problem

Resellers earn margin by buying products cheaply and reselling them on a marketplace. They source deals wherever products are underpriced. Clearance shelves, store closings, liquidation lots, wholesale suppliers, and yard sales. The work that decides success is not the buying. It is the per-product judgment of whether an item will sell, and sell profitably, before any money is spent. That judgment blends price, marketplace fees, demand, competition, and selling restrictions. Most resellers make it manually, one product at a time, under time pressure.

The same decision burdens retail and online arbitrage flippers, wholesale buyers, eBay and Walmart resellers, and small procurement teams. The pain is consistent. Manual evaluation is slow, so most candidate products never get reviewed. Profit math is error-prone, so apparent winners turn into losses. Gated items get bought and cannot be sold. Fee changes quietly erase margin. Demand is uncertain. Wrong buys tie up capital in dead stock. And human judgment is inconsistent and leaves no audit trail. The net effect is low decision throughput and low decision quality at the same time.

## The solution

We built an autonomous marketplace arbitrage decision agent. Given a product identifier, it returns BUY, PASS, or ESCALATE. It runs as a multi-step graph in the Agent Development Kit (ADK) 2.0. It fetches price history, sales-rank history, fees, and restriction status from a Model Context Protocol (MCP) data layer. It computes unit economics with a deterministic tool rather than by estimation. It scores demand risk with a Gemini model acting as a judge. It then routes each product through explicit rules, pausing for human approval on borderline or high-capital decisions. The marketplace is pluggable, with Amazon as the first adapter.

## Why agents

This problem does not reduce to a single prompt. It requires a sequence of dependent steps: fetch data, check eligibility, compute profit exactly, judge demand, then decide. It needs deterministic computation for the money math, a reasoning judgment for demand stability, and human oversight on the riskiest calls. A multi-step agent with tools and a human-in-the-loop matches that shape. A chatbot does not.

## Architecture

The graph runs validate_input, fetch_market_data, eligibility_gate, profitability, risk_scorer, and decision_router, terminating in BUY, PASS, or a human-in-the-loop ESCALATE pause. Input is validated against a strict Pydantic schema. Market data comes from five MCP tools. Gated items short-circuit to PASS. Profit is computed by `compute_margin.py`, never by the model. Demand risk is scored by an `LlmAgent` with a structured output schema. The router applies named thresholds and escalates high-capital or borderline deals using ADK `RequestInput`.

## Concepts demonstrated

Multi-agent system (ADK 2.0) in `app/agent.py`. MCP Server in `mcp_server/server.py`. Two Agent Skills, `profitability-validator` and `stride-threat-model`, in `.agents/skills/`. Security through Pydantic validation, a Semgrep pre-commit hook that blocks hardcoded secrets, an agent tool-use guard, and a generated STRIDE threat model. Deployability via an Agent Runtime dry-run. [Adjust to the concepts you complete.]

## Data and ethics

Demo mode uses synthetic, deterministic marketplace data. There is no live scraping and no Terms-of-Service exposure. The MCP interface is designed so a licensed provider can be substituted without changing the agent. The agent refuses to recommend buying restricted items and surfaces the exact figures behind every decision.

## Results

[FILL AFTER BUILD — e.g. the agent matched expected decisions on 9 of 10 evaluation scenarios, including correctly passing all gated items and escalating all high-capital deals.]

## The journey and what we learned

[FILL — 3 to 5 sentences. What was hard, what surprised you, what you would do next. Mention building it in Antigravity with Agents CLI and ADK 2.0, and the decision to make profit math deterministic and demand judgment model-driven.]

## Future work

A real provider adapter, a Vertex AI model for sales-rank stability prediction, more marketplace adapters, and a deployed manager review dashboard for the escalation queue.
