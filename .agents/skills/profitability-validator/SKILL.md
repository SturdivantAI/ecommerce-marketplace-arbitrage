---
name: profitability-validator
description: Use this skill whenever a buy or pass decision is being evaluated for a product, or when the user asks to "evaluate a deal", "is this profitable", "compute ROI", or "should I buy this". It forces deterministic profit math via a script instead of estimation.
---

# Profitability Validator

Copy into the repo at: `.agents/skills/profitability-validator/SKILL.md`

## Goal

Produce accurate, auditable unit economics for an arbitrage deal so the agent never recommends an unprofitable or restricted purchase.

## Instructions

1. Never estimate or calculate profit in natural language. Always use the tool.
2. Call `compute_margin` from `tools/compute_margin.py` with the deal inputs: `buy_cost`, `sale_price`, `referral_fee_pct`, `fba_fee`, and `inbound_shipping`.
3. Read the returned `net_profit`, `roi_pct`, and `break_even_price`.
4. Apply the decision rules below and report the exact figures with the recommendation.

## Decision rules

- BUY only when `net_profit > 0` AND `roi_pct >= 30` AND the item is not gated AND `buy_cost < 200`.
- ESCALATE to a human when the deal is borderline (close to thresholds) or when `buy_cost >= 200`.
- PASS otherwise.

## Constraints

- Never recommend buying when `net_profit <= 0`.
- Never recommend buying a gated or restricted item, regardless of ROI.
- Always surface the exact `net_profit`, `roi_pct`, and `break_even_price` used.
