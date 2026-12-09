"""Small-case check: the MIP must match an answer found without the solver.

Tiny network: 2 factories, 3 DCs (A, B, C), 4 cities. With 3 DCs and 4 cities there
are only 3^4 = 81 ways to assign cities to DCs, so we can list every one, cost it by
hand-style arithmetic and pick the cheapest. Factory capacity is large here, so each
DC simply buys from its cheapest factory. The same numbers can be typed into Excel
Solver (see README).

Case 1 uses roomy DCs. Case 2 shrinks DC A's capacity so the capacity constraint binds.

Run:  python model/small_case_check.py
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model.network_model import Scenario, solve_network  # noqa: E402

DCS = ["A", "B", "C"]
CITIES = ["City 1", "City 2", "City 3", "City 4"]


def small_case(dc_a_capacity: float = 200) -> dict:
    """Hand-sized data in the same format as data/load_data.py returns."""
    outbound = np.array([[1, 2, 4, 5],     # DC A to cities 1-4, USD per case
                         [3, 1, 2, 4],     # DC B
                         [5, 4, 1, 1]],    # DC C
                        dtype=float)
    return {
        "factory_ids": ["F1", "F2"],
        "dc_ids": DCS,
        "city_ids": CITIES,
        "factory_capacity_cases": np.array([1000.0, 1000.0]),
        "dc_capacity_cases": np.array([dc_a_capacity, 150.0, 150.0]),
        "city_demand_cases": np.array([100.0, 80.0, 60.0, 40.0]),
        "city_restaurant_count": np.array([10, 8, 6, 4]),
        "inbound_cost_usd_per_case": np.array([[1, 2, 3],    # F1 to A, B, C
                                               [3, 2, 1]],   # F2 to A, B, C
                                              dtype=float),
        "inbound_distance_km": np.full((2, 3), 100.0),
        "outbound_cost_usd_per_case": outbound,
        "outbound_distance_km": outbound * 100,
        "dc_handling_usd_per_case": np.array([0.5, 0.6, 0.4]),
        "dc_fixed_cost_usd_year": np.array([500.0, 300.0, 400.0]),
        "baseline_open_dc": np.array([1, 1, 1]),
        "baseline_dc_by_city": ["A", "B", "C", "C"],
    }


def brute_force(m: dict):
    """Try all 81 assignments; return (best cost, best assignment, all options table)."""
    dem, cap = m["city_demand_cases"], m["dc_capacity_cases"]
    inbound_per_case = m["inbound_cost_usd_per_case"].min(axis=0)   # cheapest factory per DC
    rows = []
    for assign in itertools.product(range(len(DCS)), repeat=len(CITIES)):
        load = np.zeros(len(DCS))
        cost = 0.0
        for d, i in enumerate(assign):
            load[i] += dem[d]
            cost += dem[d] * (m["outbound_cost_usd_per_case"][i, d] + m["dc_handling_usd_per_case"][i])
        if (load > cap).any():
            continue                                   # breaks DC capacity
        used = load > 0
        cost += (load * inbound_per_case).sum() + m["dc_fixed_cost_usd_year"][used].sum()
        rows.append({"assignment": "-".join(DCS[i] for i in assign),
                     "open DCs": "".join(DCS[i] for i in range(len(DCS)) if used[i]),
                     "total cost": round(cost, 2)})
    table = pd.DataFrame(rows).sort_values("total cost").reset_index(drop=True)
    return table.loc[0, "total cost"], table.loc[0, "assignment"], table


def run_check() -> pd.DataFrame:
    """Solve both cases with brute force and with the MIP; return a comparison table."""
    out = []
    for label, cap_a in [("Case 1: roomy DCs", 200), ("Case 2: DC A capacity 150", 150)]:
        m = small_case(cap_a)
        bf_cost, bf_assign, _ = brute_force(m)
        mip = solve_network(m, Scenario())
        mip_assign = "-".join(DCS[i] for i in mip["assign"])
        out.append({"case": label,
                    "brute force cost": bf_cost, "brute force assignment": bf_assign,
                    "MIP cost": round(mip["total_cost"], 2), "MIP assignment": mip_assign,
                    "match": bool(np.isclose(bf_cost, mip["total_cost"]) and bf_assign == mip_assign)})
    return pd.DataFrame(out)


if __name__ == "__main__":
    pd.set_option("display.width", 140)
    for cap_a in (200, 150):
        _, _, table = brute_force(small_case(cap_a))
        print(f"\nDC A capacity {cap_a}: cheapest 5 of {len(table)} feasible assignments "
              f"(cities 1-2-3-4 served by)")
        print(table.head(5).to_string(index=False))
    result = run_check()
    print("\n" + result.to_string(index=False))
    print("\nALL MATCH" if result["match"].all() else "\nMISMATCH: check the model")
