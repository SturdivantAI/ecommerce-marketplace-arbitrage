---
name: profitability-validator
description: Forces the agent to compute unit economics by running compute_margin.py when asked to evaluate a deal, check if an item is profitable, compute ROI, or make buy/pass decisions.
---
# Profitability Validator Skill

## Goal
Ensure the agent programmatically calculates unit economics using the pure python logic in `app/tools/compute_margin.py` rather than estimating margins or performing arithmetic in natural language.

## Instructions
1. Whenever you need to evaluate a deal, check if a product is profitable, or compute ROI, do not estimate margins or do arithmetic manually.
2. Retrieve the required parameters: `buy_cost`, `sale_price`, `referral_fee_pct`, `fba_fee`, and `inbound_shipping`.
3. Invoke the programmatic profitability logic in `app/tools/compute_margin.py` by calling `compute_margin()`.
4. Report the exact returned values for `net_profit`, `roi_pct`, and `break_even_price`.

## Constraints
1. **Never recommend buying a gated/restricted item**. If the gating check tool reports `restricted=True`, immediately route to the gated block and recommend PASS.
2. **Never recommend buying when net_profit <= 0** or when ROI is negative or zero.
