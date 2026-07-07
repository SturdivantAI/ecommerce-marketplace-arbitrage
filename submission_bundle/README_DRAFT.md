# Marketplace Arbitrage Decision Agent

An autonomous agent that decides whether a reseller should buy a product to resell for profit. It returns one of three decisions for any product: **BUY**, **PASS**, or **ESCALATE** (pause for human approval). Built with Google Antigravity, Agents CLI, and the Agent Development Kit (ADK) 2.0, powered by Gemini models.

> Marketplace-agnostic by design. Amazon is the first adapter behind a Model Context Protocol (MCP) data layer; the same agent extends to Walmart, eBay, and others.

---

## 1. Problem

Resellers earn margin by buying products cheaply and reselling them for more on a marketplace. They source deals wherever products are underpriced. Clearance shelves, store closings, liquidation lots, wholesale suppliers, and yard sales. The hard part is the decision: for every candidate product, judging whether it will sell, and sell at a profit, before spending money. That call combines price, fees, demand, competition, and selling restrictions, and most resellers make it by hand, one product at a time, under time pressure.

The same problem applies to retail and online arbitrage flippers, wholesale buyers, eBay and Walmart resellers, liquidation resellers, and small e-commerce procurement teams. Any buyer making repeated buy or no-buy decisions under margin and demand uncertainty faces it.

**Pain points:** slow manual evaluation, error-prone profit math, hidden eligibility traps (gated items), silent fee erosion, demand uncertainty, capital risk from dead stock, and inconsistent unauditable judgment.

*(Full problem framing: see `Problem_Framing.md`.)*

## 2. Solution

A multi-step ADK 2.0 reasoning graph that automates the sourcing decision. It pulls market data from an MCP server, computes profit deterministically, scores demand risk with a Gemini judge, and routes each product to BUY, PASS, or ESCALATE, pausing for a human on borderline or high-capital calls.

## 3. Why agents

A single prompt or a spreadsheet cannot do this reliably. The decision needs sequential tool calls (fetch data, check gating, compute math, score risk), deterministic computation, a reasoning judgment on demand, and human oversight on the riskiest calls. A multi-step agent with tools and a human-in-the-loop is the right shape for the problem.

## 4. Architecture

![Architecture](architecture.png)

```
Product (ASIN) → validate_input → fetch_market_data (MCP tools)
   → eligibility_gate → profitability (deterministic) → risk_scorer (Gemini judge)
   → decision_router → BUY | PASS | ESCALATE (human-in-the-loop pause)
```

- **validate_input** — strict Pydantic schema check on the product request.
- **fetch_market_data** — calls the MCP server for price history, sales-rank (BSR) history, fees, and gating status.
- **eligibility_gate** — restricted items route straight to PASS.
- **profitability** — runs `tools/compute_margin.py` for net profit, ROI, and break-even. Never LLM arithmetic.
- **risk_scorer** — an `LlmAgent` with a Pydantic `output_schema` judging demand stability.
- **decision_router** — applies explicit thresholds; escalates borderline or high-capital deals to a human via ADK `RequestInput`.

## 5. Concepts demonstrated

| Concept | Where |
|---|---|
| Multi-agent system (ADK 2.0) | `app/agent.py` |
| MCP Server | `mcp_server/server.py` (5 tools) |
| Agent Skills | `.agents/skills/profitability-validator`, `.agents/skills/stride-threat-model` |
| Security | `.agents/CONTEXT.md`, Pydantic validation, `.pre-commit-config.yaml` (Semgrep), `.agents/hooks.json`, `threat_model.md`, `tests/` |
| Deployability *(if completed)* | `agents-cli deploy --dry-run` output / Agent Runtime |

## 6. Data

Demo mode serves realistic **synthetic** marketplace data from `mcp_server/synthetic_data.py` (deterministic per ASIN). No live scraping, no Terms-of-Service exposure. Production swaps a real provider (e.g. Keepa) behind the identical MCP tool interface with no change to the agent.

## 7. Setup and run

```bash
# Prerequisites: Python 3.11+, uv, git, Node.js 18+, Antigravity IDE
uvx google-agents-cli setup          # installs Agents CLI + skills

export GEMINI_API_KEY="your_key"     # from https://aistudio.google.com/app/apikey
export GOOGLE_GENAI_USE_ENTERPRISE=FALSE

cd arbitrage-agent                   # navigate to the agent directory
uv sync                              # install project dependencies
agents-cli lint                      # verify the graph compiles
agents-cli playground                # open http://127.0.0.1:8080/dev-ui/?app=app
```

Then in the playground, send a product request, e.g. `Evaluate ASIN B0EXAMPLE1`.

## 8. Evaluation

`agents-cli eval run` against a 10-scenario set covering gated, thin-margin, strong, and high-capital products.

**Result:** Matched expected decisions on 10/10 scenarios (100% accuracy).

## 9. Security

Secure-by-default: every tool validates inputs with Pydantic; secrets come only from environment variables; a Semgrep pre-commit hook blocks any commit containing a hardcoded key; `.agents/hooks.json` intercepts dangerous shell commands; a STRIDE threat model (`threat_model.md`) documents risks and mitigations.

## 10. Future work

Real provider adapter (Keepa), a Vertex AI model for sales-rank stability prediction, additional marketplace adapters (Walmart, eBay), and full deployment to Agent Runtime with a manager review dashboard on Cloud Run.

---

*Built for the Kaggle × Google AI Agents Intensive Vibe Coding Capstone, 2026.*
*Repo: [FILL — GitHub URL] · Demo video: https://youtu.be/0yjnugojFk8*
