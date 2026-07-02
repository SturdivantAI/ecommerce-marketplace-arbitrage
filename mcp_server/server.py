"""Model Context Protocol (MCP) server for Amazon marketplace data.

This server runs in demo-mode and returns synthetic data generated on the fly.
In a production deployment, the helper `synthetic_data.py` could be replaced
with a real data provider client (such as a Keepa API client) behind the same
tool interface.
"""

import sys
import os
from typing import List, Dict, Any
from pydantic import BaseModel, Field, ValidationError
from mcp.server.fastmcp import FastMCP

# Ensure the parent directory is in python path so that mcp_server can import synthetic_data
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcp_server.synthetic_data import generate_marketplace_data

# Initialize the FastMCP server
mcp = FastMCP("marketplace-arbitrage-server")


class AsinModel(BaseModel):
    """Pydantic model to validate that ASIN is a valid 10-character alphanumeric string."""

    asin: str = Field(..., min_length=10, max_length=10, pattern=r"^[A-Za-z0-9]{10}$")


# Mapping of categories to demo product titles
CATEGORIES_TITLES = {
    "Electronics": "Premium Wireless Noise-Canceling Headphones",
    "Books": "The Art of Retail Arbitrage: 2026 Edition",
    "Toys & Games": "Interactive STEM Robotic Toy Kit",
    "Clothing, Shoes & Jewelry": "Classic Leather Waterproof Boots",
    "Home & Kitchen": "Professional Grade Espresso and Coffee Maker",
    "Beauty & Personal Care": "Organic Anti-Aging Face Serum with Vitamin C",
}


def validate_asin(asin: str) -> str:
    """Helper function to validate the ASIN argument and return the standardized uppercase version."""
    try:
        validated = AsinModel(asin=asin)
        return validated.asin.upper().strip()
    except ValidationError as e:
        raise ValueError(f"Invalid ASIN: {e}")


@mcp.tool()
def get_product(asin: str) -> Dict[str, Any]:
    """Get basic product details (title, category, current price) for a given ASIN.

    Args:
        asin: The 10-character Amazon Standard Identification Number.
    """
    valid_asin = validate_asin(asin)
    data = generate_marketplace_data(valid_asin)
    title = CATEGORIES_TITLES.get(data.category, "Generic Marketplace Item")
    return {
        "title": title,
        "category": data.category,
        "current_price": data.current_price,
    }


@mcp.tool()
def get_price_history(asin: str) -> List[float]:
    """Get the 90-day price history list for a given ASIN.

    Args:
        asin: The 10-character Amazon Standard Identification Number.
    """
    valid_asin = validate_asin(asin)
    data = generate_marketplace_data(valid_asin)
    return data.price_history


@mcp.tool()
def get_bsr_history(asin: str) -> List[int]:
    """Get the 90-day Best Seller Rank (BSR) history list for a given ASIN.

    Args:
        asin: The 10-character Amazon Standard Identification Number.
    """
    valid_asin = validate_asin(asin)
    data = generate_marketplace_data(valid_asin)
    return data.bsr_history


@mcp.tool()
def get_fees(asin: str) -> Dict[str, Any]:
    """Get the referral fee percentage and FBA fulfillment fee for a given ASIN.

    Args:
        asin: The 10-character Amazon Standard Identification Number.
    """
    valid_asin = validate_asin(asin)
    data = generate_marketplace_data(valid_asin)
    return {
        "referral_fee_percent": data.referral_fee_percent,
        "fba_fulfillment_fee": data.fba_fulfillment_fee,
    }


@mcp.tool()
def check_gating(asin: str) -> Dict[str, Any]:
    """Check if the ASIN is restricted/gated and provide a reason.

    Args:
        asin: The 10-character Amazon Standard Identification Number.
    """
    valid_asin = validate_asin(asin)
    data = generate_marketplace_data(valid_asin)
    reason = (
        f"Brand gating or category safety restriction for {data.category}."
        if data.restricted
        else "No active gating restrictions for this category."
    )
    return {"restricted": data.restricted, "reason": reason}


if __name__ == "__main__":
    mcp.run()
