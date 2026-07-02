"""Module for generating realistic synthetic Amazon marketplace data.

Data generation is deterministic per ASIN by using a seeded random number
generator based on a hash of the ASIN.
"""

import hashlib
import random
from dataclasses import dataclass
from typing import List, Dict, Any


@dataclass
class MarketplaceData:
    """Represents synthetic marketplace data for a product (ASIN)."""
    asin: str
    category: str
    current_price: float
    price_history: List[float]
    current_bsr: int
    bsr_history: List[int]
    referral_fee_percent: float
    fba_fulfillment_fee: float
    restricted: bool

    def to_dict(self) -> Dict[str, Any]:
        """Convert the dataclass instance to a dictionary."""
        return {
            "asin": self.asin,
            "category": self.category,
            "current_price": self.current_price,
            "price_history": self.price_history,
            "current_bsr": self.current_bsr,
            "bsr_history": self.bsr_history,
            "referral_fee_percent": self.referral_fee_percent,
            "fba_fulfillment_fee": self.fba_fulfillment_fee,
            "restricted": self.restricted,
        }


def _get_rng_for_asin(asin: str) -> random.Random:
    """Creates a deterministic random number generator seeded with the ASIN hash."""
    hasher = hashlib.sha256(asin.upper().strip().encode("utf-8"))
    seed_int = int(hasher.hexdigest(), 16) & 0xFFFFFFFF  # Limit to 32-bit int for stability
    return random.Random(seed_int)


def generate_marketplace_data(asin: str) -> MarketplaceData:
    """Generates realistic synthetic marketplace data deterministically for a given ASIN.

    Args:
        asin: The Amazon Standard Identification Number (product ID).

    Returns:
        MarketplaceData: An object containing the generated product details.
    """
    rng = _get_rng_for_asin(asin)

    # 1. Categories and Gating
    categories = [
        "Electronics",
        "Books",
        "Toys & Games",
        "Clothing, Shoes & Jewelry",
        "Home & Kitchen",
        "Beauty & Personal Care",
    ]
    category = rng.choice(categories)

    # Toys & Games and Shoes (Clothing, Shoes & Jewelry) are restricted more often
    if category in ["Toys & Games", "Clothing, Shoes & Jewelry"]:
        restricted = rng.random() < 0.60
    else:
        restricted = rng.random() < 0.15

    # 2. Base Price and 90-day Price History
    # Base price range depends on category to be more realistic
    if category == "Electronics":
        base_price = rng.uniform(40.0, 300.0)
    elif category == "Books":
        base_price = rng.uniform(10.0, 40.0)
    elif category == "Clothing, Shoes & Jewelry":
        base_price = rng.uniform(25.0, 120.0)
    else:
        base_price = rng.uniform(15.0, 80.0)

    price_history = []
    current_val = base_price
    for _ in range(90):
        # Generate a small daily walk (-1.5% to +1.5%)
        pct_change = rng.uniform(-0.015, 0.015)
        current_val = current_val * (1 + pct_change)
        # Clip prices to sensible bounds
        current_val = max(5.0, min(current_val, base_price * 1.5))
        price_history.append(round(current_val, 2))

    current_price = price_history[-1]

    # 3. 90-day Best Seller Rank (BSR) History
    # Draw base rank from a power-law distribution
    # Lower ranks are rarer (more popular products)
    # Ranks range from ~100 to 1,000,000
    u = rng.uniform(0.02, 1.0)
    base_bsr = int(200.0 / (u ** 3.0))

    bsr_history = []
    current_bsr_val = base_bsr
    for _ in range(90):
        # Daily BSR fluctuation (up to +/- 15% rank shift)
        fluctuation = rng.uniform(0.85, 1.15)
        current_bsr_val = int(current_bsr_val * fluctuation)
        current_bsr_val = max(1, min(current_bsr_val, 1500000))
        bsr_history.append(current_bsr_val)

    current_bsr = bsr_history[-1]

    # 4. Referral Fee percentage (based on Amazon standard 2026 categories)
    # Electronics is usually 8%, Books is 15%, other standard categories are 15%
    if category == "Electronics":
        referral_fee_percent = 0.08
    else:
        referral_fee_percent = 0.15

    # 5. FBA Fulfillment Fee (standard per-unit rates depending on size/weight)
    size_tier = rng.choice(["Small Standard", "Large Standard"])
    if size_tier == "Small Standard":
        # Base per-unit fee for small standard items
        fba_fulfillment_fee = round(rng.uniform(3.50, 4.20), 2)
    else:
        # Base per-unit fee for large standard items
        fba_fulfillment_fee = round(rng.uniform(4.80, 7.50), 2)

    return MarketplaceData(
        asin=asin.upper().strip(),
        category=category,
        current_price=current_price,
        price_history=price_history,
        current_bsr=current_bsr,
        bsr_history=bsr_history,
        referral_fee_percent=referral_fee_percent,
        fba_fulfillment_fee=fba_fulfillment_fee,
        restricted=restricted,
    )
