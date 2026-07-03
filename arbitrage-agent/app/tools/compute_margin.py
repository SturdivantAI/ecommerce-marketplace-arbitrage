"""Deterministic unit-economics for marketplace arbitrage decisions.

All profit math for the arbitrage agent lives here. The agent MUST call these
functions instead of estimating figures in natural language. Deterministic
computation keeps every buy/pass/escalate decision accurate and auditable.

Copy this file into the agent repo at: tools/compute_margin.py
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MarginResult:
    """Result of a unit-economics calculation for a single deal."""

    net_profit: float
    roi_pct: float
    break_even_price: float


def compute_margin(
    buy_cost: float,
    sale_price: float,
    referral_fee_pct: float,
    fba_fee: float,
    inbound_shipping: float = 0.0,
) -> MarginResult:
    """Compute net profit, ROI percentage, and break-even price for a deal.

    Args:
        buy_cost: Acquisition cost per unit. Must be positive.
        sale_price: Expected marketplace selling price per unit.
        referral_fee_pct: Marketplace referral fee as a fraction in [0, 1),
            e.g. 0.15 for 15 percent.
        fba_fee: Per-unit fulfillment fee.
        inbound_shipping: Per-unit cost to ship into the marketplace warehouse.

    Returns:
        MarginResult with net_profit, roi_pct, and break_even_price, each
        rounded to 2 decimal places.

    Raises:
        ValueError: If buy_cost is not positive, any fee or price is negative,
            or referral_fee_pct is not in [0, 1).

    Notes:
        break_even_price is the minimum SALE price at which net profit is zero.
        Because the referral fee scales with sale price, it is solved as:
            P = (buy_cost + fba_fee + inbound_shipping) / (1 - referral_fee_pct)
        rather than a simple sum of costs.
    """
    if buy_cost <= 0:
        raise ValueError("buy_cost must be positive")
    if min(sale_price, fba_fee, inbound_shipping) < 0:
        raise ValueError("prices and fees must be non-negative")
    if not 0.0 <= referral_fee_pct < 1.0:
        raise ValueError("referral_fee_pct must be in [0, 1)")

    referral_fee = sale_price * referral_fee_pct
    total_cost = buy_cost + referral_fee + fba_fee + inbound_shipping
    net_profit = sale_price - total_cost
    roi_pct = (net_profit / buy_cost) * 100.0
    break_even_price = (buy_cost + fba_fee + inbound_shipping) / (
        1.0 - referral_fee_pct
    )

    return MarginResult(
        net_profit=round(net_profit, 2),
        roi_pct=round(roi_pct, 2),
        break_even_price=round(break_even_price, 2),
    )


if __name__ == "__main__":
    # Manual sanity check.
    result = compute_margin(
        buy_cost=10.0,
        sale_price=29.99,
        referral_fee_pct=0.15,
        fba_fee=4.75,
        inbound_shipping=0.50,
    )
    print(result)
