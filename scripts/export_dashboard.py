"""Write the Power BI dashboard tables (dashboard/data/*.csv) from data/processed.

    python scripts/export_dashboard.py

Reads the pipeline outputs (scorecard_sellers, seller_monthly, category_concentration) and writes
six tables for the semantic model in dashboard/powerbi/model/model_spec.yaml. Ratios that the
report aggregates are written as counts (on-time orders, review points) so that the DAX can sum
them and divide, the same weighting the notebooks use. Nothing is recomputed from raw data: the
scorecard, tiers and quadrants are the pipeline's own values.

Booleans are written as lowercase true/false and missing values as empty fields, the form Power
Query types without errors.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "processed"
OUT = ROOT / "dashboard" / "data"
WINDOW = ("2017-01-01", "2018-08-01")
MATERIAL = 0.01  # a category is material with 1% or more of item spend

ACTION_GROUPS = {  # label, sort order (order sets the theme colour: forest, sage, ochre, red)
    "Protect": ("Protect", 1),
    "Maintain": ("Maintain or monitor", 2),
    "Monitor": ("Maintain or monitor", 2),
    "Escalate": ("Escalate, tier B", 3),
}
DRIVERS = {
    "dispatch_on_time": "Dispatch on time",
    "review_bayes": "Review score",
    "freight_ratio": "Freight ratio",
    "lead_p90": "Dispatch lead time",
    "cancel": "Cancellation",
    "negative_reviews": "Negative reviews",
}

# Order-level results from notebooks/03_delivery.ipynb (docs/findings.md, Q3). The seller-level
# exports do not hold order-level delay pairs, so the customer outcome by seller dispatch status is
# carried as stated: of orders the seller dispatched late, 21.2% reached the customer late (78.8%
# on time); of orders dispatched on time, 5.5% did.
DELAY_MATRIX = [  # seller dispatch, order, customer outcome, order, share of orders
    ("Seller late", 1, "Delivered late", 1, 0.212),
    ("Seller late", 1, "Delivered on time", 2, 0.788),
    ("Seller on time", 2, "Delivered late", 1, 0.055),
    ("Seller on time", 2, "Delivered on time", 2, 0.945),
]


def _bool(s: pd.Series) -> pd.Series:
    return s.map({True: "true", False: "false", "True": "true", "False": "false"})


def sellers(sc: pd.DataFrame) -> pd.DataFrame:
    df = sc.copy()
    df["eligible"] = df["eligible"].astype(bool)
    df["priority"] = df["priority"].fillna(False).astype(bool)
    group = df["action_quadrant"].map(lambda q: ACTION_GROUPS.get(q, (None, None)))
    df["action_group"] = [g[0] for g in group]
    df["action_group_order"] = [g[1] for g in group]
    df.loc[df["priority"], ["action_group", "action_group_order"]] = ["Priority, tier C", 4]
    df["main_driver_label"] = df["main_driver"].map(DRIVERS)
    df["seller_short"] = df["seller_id"].str[:8]
    df["category"] = df["main_category"].fillna("unknown")
    band = (df["score_default"] // 10).clip(upper=9) * 10
    df["score_band"] = band.map(lambda b: f"{int(b)} to {int(b) + 10}" if pd.notna(b) else None)
    df["score_band_order"] = band
    for col in ("action_group_order", "score_band_order"):
        df[col] = df[col].astype("Int64")
    df["eligible"] = _bool(df["eligible"])
    df["priority"] = _bool(df["priority"])
    return df


def monthly(m: pd.DataFrame) -> pd.DataFrame:
    m = m.copy()
    m["month"] = pd.to_datetime(m["month"]).dt.strftime("%Y-%m-%d")
    m = m[(m["month"] >= WINDOW[0]) & (m["month"] <= WINDOW[1])]
    has_d = m["dispatch_on_time_rate"].notna()
    has_c = m["customer_on_time_rate"].notna()
    m["dispatch_obs"] = np.where(has_d, m["n_dispatch_obs"], 0)
    m["dispatch_on_time"] = (m["dispatch_on_time_rate"].fillna(0) * m["dispatch_obs"]).round(6)
    # the export has no customer-side count: on-time deliveries are weighted by dispatch
    # observations, the same approximation documented on the Methodology page
    m["customer_obs"] = np.where(has_c, m["n_dispatch_obs"], 0)
    m["customer_on_time"] = (m["customer_on_time_rate"].fillna(0) * m["customer_obs"]).round(6)
    m["review_points"] = (m["review_mean"].fillna(0) * m["review_n"]).round(6)
    m["review_n"] = np.where(m["review_mean"].notna(), m["review_n"], 0)
    m["cancelled_orders"] = (m["cancel_rate"].fillna(0) * m["n_orders"]).round(6)
    keep = ["seller_id", "month", "n_orders", "spend_brl", "freight_brl", "dispatch_obs",
            "dispatch_on_time", "customer_obs", "customer_on_time", "review_n", "review_points",
            "cancelled_orders"]
    return m[keep]


def categories(c: pd.DataFrame, sc: pd.DataFrame) -> pd.DataFrame:
    c = c.copy()
    total = c["spend_brl"].sum()
    c["spend_share"] = c["spend_brl"] / total
    c["material"] = c["spend_share"] >= MATERIAL
    c["single_source_risk"] = c["single_source_risk"].astype(str).str.lower() == "true"
    c["at_risk"] = c["material"] & c["single_source_risk"]
    c["top1_share"] = c["top1_share_pct"] / 100
    c["label"] = c["category"].str.replace("_", " ").str.capitalize()
    if "unknown" in set(sc["main_category"].fillna("unknown")) and "unknown" not in set(c["category"]):
        c = pd.concat([c, pd.DataFrame([{"category": "unknown", "label": "Unknown",
                                         "concentration_level": "n/a"}])], ignore_index=True)
    c["n_sellers"] = c["n_sellers"].astype("Int64")
    for col in ("material", "single_source_risk", "at_risk"):
        c[col] = _bool(c[col].fillna(False))
    keep = ["category", "label", "spend_brl", "spend_share", "n_sellers", "top1_share", "hhi",
            "concentration_level", "material", "single_source_risk", "at_risk"]
    return c[keep]


def pareto(sc: pd.DataFrame) -> pd.DataFrame:
    spend = sc["spend_brl"].fillna(0).sort_values(ascending=False).to_numpy()
    cum = spend.cumsum() / spend.sum()
    n = len(spend)
    rows = []
    for p in range(1, 101):
        k = int(np.ceil(n * p / 100))
        rows.append({"seller_pct": p / 100, "cum_spend_share": round(float(cum[k - 1]), 6),
                     "sellers": k})
    return pd.DataFrame(rows)


def main() -> None:
    sc = pd.read_csv(SRC / "scorecard_sellers.csv")
    m = pd.read_csv(SRC / "seller_monthly.csv")
    c = pd.read_csv(SRC / "category_concentration.csv")
    OUT.mkdir(parents=True, exist_ok=True)
    tables = {
        "dim_seller": sellers(sc),
        "fact_seller_month": monthly(m),
        "dim_category": categories(c, sc),
        "pareto": pareto(sc),
        "delay_matrix": pd.DataFrame(
            DELAY_MATRIX,
            columns=["seller_dispatch", "seller_order", "outcome", "outcome_order", "share"],
        ),
        # axis for the main-gap chart on the Score Weights page (labels as in dim_seller)
        "gap_axis": pd.DataFrame(
            [(label, i + 1) for i, label in enumerate(DRIVERS.values())], columns=["gap", "gap_order"]
        ),
    }
    for name, df in tables.items():
        df.to_csv(OUT / f"{name}.csv", index=False, float_format="%.6f")
        print(f"{name}: {len(df)} rows")


if __name__ == "__main__":
    main()
