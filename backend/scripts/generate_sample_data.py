"""Generate the sample datasets shipped with AETHER-X.

    python scripts/generate_sample_data.py

Creates:
  sample_data/customer_churn.csv            classification, balanced-ish target
  sample_data/customer_churn_drifted.csv    same schema, shifted production data
  sample_data/house_prices.csv              regression
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "sample_data"
SEED = 42


def churn_frame(n: int = 1200, seed: int = SEED, drift: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(seed + (1000 if drift else 0))

    tenure = rng.integers(1, 72, n)
    spend = rng.normal(72 if not drift else 96, 18 if not drift else 34, n).clip(8, 260)
    purchases = rng.poisson(6 if not drift else 3.2, n).clip(0, 30)
    support_calls = rng.poisson(1.6 if not drift else 3.4, n).clip(0, 15)
    satisfaction = rng.normal(7.4 if not drift else 6.1, 1.6, n).clip(1, 10)
    contract = rng.choice(["monthly", "yearly", "two_year"], n, p=[0.55, 0.3, 0.15])
    region = rng.choice(["north", "south", "east", "west"], n, p=[0.28, 0.26, 0.24, 0.22])
    payment = rng.choice(["card", "upi", "netbanking", "cash"], n, p=[0.4, 0.35, 0.15, 0.10])

    contract_weight = {"monthly": 0.85, "yearly": -0.15, "two_year": -0.65}
    logits = (
        -1.10
        + 0.30 * (support_calls - 1.6)
        - 0.40 * (satisfaction - 7.4)
        - 0.015 * (tenure - 36)
        + 0.004 * (spend - 72)
        - 0.05 * (purchases - 6)
        + np.array([contract_weight[c] for c in contract])
    )
    probability = 1 / (1 + np.exp(-logits))
    churn = (rng.random(n) < probability).astype(int)

    return pd.DataFrame(
        {
            "customer_id": [f"C{100000 + i}" for i in range(n)],
            "tenure_months": tenure,
            "monthly_spend": spend.round(2),
            "purchase_frequency": purchases,
            "support_calls": support_calls,
            "satisfaction_score": satisfaction.round(2),
            "contract_type": contract,
            "region": region,
            "payment_method": payment,
            "churn": churn,
        }
    )


def house_frame(n: int = 900, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed + 7)
    area = rng.normal(1450, 420, n).clip(380, 4200)
    bedrooms = rng.integers(1, 6, n)
    bathrooms = np.clip(bedrooms - rng.integers(0, 2, n), 1, 5)
    age = rng.integers(0, 45, n)
    tier = rng.choice(["tier_1", "tier_2", "tier_3"], n, p=[0.35, 0.4, 0.25])
    distance = rng.exponential(6.5, n).clip(0.2, 45)
    tier_premium = {"tier_1": 1.0, "tier_2": 0.55, "tier_3": 0.2}

    price = (
        2600 * area
        + 240000 * bedrooms
        + 180000 * bathrooms
        - 9500 * age
        - 12000 * distance
        + np.array([tier_premium[t] for t in tier]) * 900000
        + rng.normal(0, 220000, n)
    ).clip(400000, None)

    return pd.DataFrame(
        {
            "property_id": [f"P{5000 + i}" for i in range(n)],
            "area_sqft": area.round(0),
            "bedrooms": bedrooms,
            "bathrooms": bathrooms,
            "age_years": age,
            "distance_to_centre_km": distance.round(2),
            "location_tier": tier,
            "price": price.round(0),
        }
    )


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    churn = churn_frame()
    churn.to_csv(OUT / "customer_churn.csv", index=False)
    churn_frame(n=600, drift=True).to_csv(OUT / "customer_churn_drifted.csv", index=False)
    # Newly collected, fully labelled production data used by the retraining demo.
    churn_frame(n=700, seed=99, drift=True).to_csv(OUT / "customer_churn_new_labels.csv", index=False)
    house_frame().to_csv(OUT / "house_prices.csv", index=False)

    for name in (
        "customer_churn.csv",
        "customer_churn_drifted.csv",
        "customer_churn_new_labels.csv",
        "house_prices.csv",
    ):
        path = OUT / name
        rows = len(pd.read_csv(path))
        print(f"wrote {path.relative_to(ROOT)} ({rows} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
