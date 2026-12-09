"""Load the six data CSVs into arrays the model can use.

Every array is lined up by ID (factory, DC, city), so the model never depends
on the row order of the CSV files.

Units: cases per year for demand, capacity and flows; USD per case for freight
and handling; USD per year for fixed DC cost; kilometers for distance.

Usage:
    from data.load_data import load_model_inputs
    m = load_model_inputs()
    m["outbound_cost_usd_per_case"][i, d]   # DC i to city d
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent


def _matrix(df, rows, cols, row_key, col_key, value):
    table = df.pivot(index=row_key, columns=col_key, values=value).reindex(index=rows, columns=cols)
    if table.isna().any().any():
        raise ValueError(f"Missing {value} for some {row_key}-{col_key} pairs")
    return table.to_numpy(dtype=float)


def load_model_inputs(path: Path | str = DATA_DIR) -> dict:
    path = Path(path)
    factories = pd.read_csv(path / "factories.csv")
    dcs = pd.read_csv(path / "distribution_centers.csv")
    cities = pd.read_csv(path / "cities.csv")
    inbound = pd.read_csv(path / "factory_to_dc.csv")
    outbound = pd.read_csv(path / "dc_to_city.csv")
    baseline = pd.read_csv(path / "baseline_assignments.csv")

    fids = factories.factory_id.tolist()
    dids = dcs.dc_id.tolist()
    cids = cities.city_id.tolist()

    return {
        "factory_ids": fids,
        "dc_ids": dids,
        "city_ids": cids,
        "factory_capacity_cases": factories.annual_capacity_cases.to_numpy(dtype=float),
        "dc_capacity_cases": dcs.annual_capacity_cases.to_numpy(dtype=float),
        "city_demand_cases": cities.annual_demand_cases.to_numpy(dtype=float),
        "city_restaurant_count": cities.restaurant_count.to_numpy(dtype=int),
        "inbound_cost_usd_per_case": _matrix(inbound, fids, dids, "factory_id", "dc_id", "usd_per_case"),
        "inbound_distance_km": _matrix(inbound, fids, dids, "factory_id", "dc_id", "distance_km"),
        "outbound_cost_usd_per_case": _matrix(outbound, dids, cids, "dc_id", "city_id", "usd_per_case"),
        "outbound_distance_km": _matrix(outbound, dids, cids, "dc_id", "city_id", "distance_km"),
        "dc_handling_usd_per_case": dcs.handling_cost_usd_per_case.to_numpy(dtype=float),
        "dc_fixed_cost_usd_year": dcs.fixed_operating_cost_usd.to_numpy(dtype=float),
        "baseline_open_dc": dcs.baseline_open.to_numpy(dtype=int),
        "baseline_dc_by_city": baseline.set_index("city_id").reindex(cids).dc_id.tolist(),
        "factories": factories,
        "dcs": dcs,
        "cities": cities,
    }


if __name__ == "__main__":
    m = load_model_inputs()
    print("factory-to-DC cost matrix:", m["inbound_cost_usd_per_case"].shape)
    print("DC-to-city cost matrix:", m["outbound_cost_usd_per_case"].shape)
    print(f"total demand: {m['city_demand_cases'].sum():,.0f} cases/year")
    print(f"factory capacity: {m['factory_capacity_cases'].sum():,.0f} cases/year")
    print(f"baseline DCs open: {m['baseline_open_dc'].sum()}")
