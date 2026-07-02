"""Pure functions for calculating marketplace arbitrage profitability metrics."""


def compute_margin(
    buy_cost: float,
    sale_price: float,
    referral_fee_pct: float,
    fba_fee: float,
    inbound_shipping: float,
) -> dict[str, float]:
    """Computes marketplace arbitrage profitability metrics.

    Args:
        buy_cost: The cost to purchase the product. Must be greater than zero
          to calculate ROI.
        sale_price: The selling price of the product on the marketplace.
        referral_fee_pct: Referral fee percentage (e.g. 0.15 for 15%).
        fba_fee: FBA fulfillment fee.
        inbound_shipping: Shipping cost to send the product to FBA.

    Returns:
        dict: A dictionary containing:
            - net_profit (float): Rounded to 2 decimal places.
            - roi_pct (float): Rounded to 2 decimal places.
            - break_even_price (float): Rounded to 2 decimal places.
    """
    referral_fee = sale_price * referral_fee_pct
    net_profit = sale_price - (buy_cost + referral_fee + fba_fee + inbound_shipping)

    # Guard against division by zero
    if buy_cost <= 0:
        roi_pct = 0.0
    else:
        roi_pct = (net_profit / buy_cost) * 100

    break_even_price = buy_cost + referral_fee + fba_fee + inbound_shipping

    return {
        "net_profit": round(net_profit, 2),
        "roi_pct": round(roi_pct, 2),
        "break_even_price": round(break_even_price, 2),
    }
