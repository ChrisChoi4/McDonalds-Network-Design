"""Distribution network design MIP (simplified from Tang et al. 2025, Appendix).

Decide which candidate distribution centers (DCs) to open, which DC serves each
city, and how many cases each factory ships to each open DC, at minimum yearly cost.

Sets
    F factories (5), I candidate DCs (20), D cities (80)

Decision variables
    z[i]   = 1 if DC i is open                                  (binary)
    y[i,d] = 1 if DC i serves city d                            (binary)
    x[f,i] = cases per year shipped from factory f to DC i      (continuous, >= 0)

Objective (USD per year)
    min  sum_fi a*c[f,i]*x[f,i]                      inbound freight
       + sum_id D[d]*(b*t[i,d] + h[i])*y[i,d]        outbound freight + DC handling
       + sum_i  g*fixed[i]*z[i]                      DC fixed cost
    (a, b, g are the app's freight and fixed cost multipliers; D includes demand growth)

Constraints
    (1) sum_i y[i,d] = 1                        every city is served by exactly one DC
    (2) sum_f x[f,i] = sum_d D[d]*y[i,d]        a DC ships out what it receives
    (3) sum_i x[f,i] <= S[f]                    factory capacity
    (4) sum_d D[d]*y[i,d] <= C[i]*z[i]          DC capacity, and only open DCs ship
    (5) y[i,d] <= z[i]                          tighter link (same answer, faster solve)
    (6) z[i] = 1 or 0 for DCs the user forces open or closed

Solver: HiGHS through scipy.optimize.milp.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import coo_matrix

LONG_DISTANCE_KM = 300  # the paper's long-distance delivery KPI


@dataclass(frozen=True)
class Scenario:
    """Inputs a manager can change in the app."""
    demand_growth: float = 0.0        # 0.10 = +10% demand in every city
    inbound_freight_mult: float = 1.0  # multiplies factory-to-DC freight rates
    outbound_freight_mult: float = 1.0  # multiplies DC-to-city freight rates
    fixed_cost_mult: float = 1.0       # multiplies DC fixed operating cost
    force_open: tuple = field(default_factory=tuple)    # DC ids
    force_closed: tuple = field(default_factory=tuple)  # DC ids


def scenario_data(m: dict, s: Scenario) -> dict:
    """Apply a scenario's multipliers to the base data."""
    return {
        "demand": m["city_demand_cases"] * (1 + s.demand_growth),
        "restaurants": m["city_restaurant_count"],
        "factory_cap": m["factory_capacity_cases"],
        "dc_cap": m["dc_capacity_cases"],
        "inbound_cost": m["inbound_cost_usd_per_case"] * s.inbound_freight_mult,
        "outbound_cost": m["outbound_cost_usd_per_case"] * s.outbound_freight_mult,
        "handling": m["dc_handling_usd_per_case"],
        "fixed": m["dc_fixed_cost_usd_year"] * s.fixed_cost_mult,
        "inbound_km": m["inbound_distance_km"],
        "outbound_km": m["outbound_distance_km"],
        "dc_ids": m["dc_ids"],
        "factory_ids": m["factory_ids"],
        "city_ids": m["city_ids"],
    }


# ---------------------------------------------------------------- the MIP

def solve_network(m: dict, s: Scenario = Scenario(), time_limit: float = 20) -> dict:
    """Build and solve the MIP. Returns a result dict (see evaluate_network)."""
    p = scenario_data(m, s)
    nF, nI, nD = len(p["factory_ids"]), len(p["dc_ids"]), len(p["city_ids"])
    dem = p["demand"]

    problem = _precheck(p, s)
    if problem:
        return {"status": "infeasible", "message": problem}

    # Variable layout: [ z (nI) | y (nI*nD) | x (nF*nI) ]
    z0, y0, x0 = 0, nI, nI + nI * nD
    n_vars = x0 + nF * nI

    def zi(i): return z0 + i
    def yi(i, d): return y0 + i * nD + d
    def xi(f, i): return x0 + f * nI + i

    # Objective
    c = np.zeros(n_vars)
    c[z0:y0] = p["fixed"]
    c[y0:x0] = (dem[None, :] * (p["outbound_cost"] + p["handling"][:, None])).ravel()
    c[x0:] = p["inbound_cost"].ravel()

    rows, cols, vals, lo, hi = [], [], [], [], []
    r = 0

    def add(entries, lower, upper):
        nonlocal r
        for col, val in entries:
            rows.append(r); cols.append(col); vals.append(val)
        lo.append(lower); hi.append(upper)
        r += 1

    for d in range(nD):                                    # (1) assign each city once
        add([(yi(i, d), 1.0) for i in range(nI)], 1.0, 1.0)
    for i in range(nI):                                    # (2) DC flow balance
        add([(xi(f, i), 1.0) for f in range(nF)] +
            [(yi(i, d), -dem[d]) for d in range(nD)], 0.0, 0.0)
    for f in range(nF):                                    # (3) factory capacity
        add([(xi(f, i), 1.0) for i in range(nI)], -np.inf, p["factory_cap"][f])
    for i in range(nI):                                    # (4) DC capacity if open
        add([(yi(i, d), dem[d]) for d in range(nD)] + [(zi(i), -p["dc_cap"][i])], -np.inf, 0.0)
    for i in range(nI):                                    # (5) y <= z
        for d in range(nD):
            add([(yi(i, d), 1.0), (zi(i), -1.0)], -np.inf, 0.0)

    A = coo_matrix((vals, (rows, cols)), shape=(r, n_vars)).tocsr()

    lb, ub = np.zeros(n_vars), np.ones(n_vars)             # (6) forced DCs via bounds
    ub[x0:] = np.inf
    for dc in s.force_open:
        lb[zi(p["dc_ids"].index(dc))] = 1
    for dc in s.force_closed:
        ub[zi(p["dc_ids"].index(dc))] = 0

    integrality = np.zeros(n_vars)
    integrality[:x0] = 1                                   # z and y are binary

    res = milp(c, constraints=LinearConstraint(A, lo, hi), integrality=integrality,
               bounds=Bounds(lb, ub),
               options={"time_limit": time_limit, "mip_rel_gap": 1e-4, "disp": False})

    if res.x is None:
        return {"status": "infeasible",
                "message": f"The solver found no feasible plan ({res.message.strip()})."}

    v = res.x
    open_dc = np.round(v[z0:y0]).astype(int)
    assign = np.round(v[y0:x0]).reshape(nI, nD).argmax(axis=0)   # DC index for each city
    result = evaluate_network(m, s, open_dc, assign)
    result.update({
        "status": "optimal" if res.status == 0 else "time limit (best found)",
        "solver_objective": float(res.fun),
        "mip_gap": float(getattr(res, "mip_gap", 0.0) or 0.0),
        "n_variables": int(n_vars),
        "n_constraints": int(r),
    })
    return result


def _precheck(p: dict, s: Scenario) -> str | None:
    """Return a plain-English reason if the scenario cannot be feasible."""
    total = p["demand"].sum()
    if set(s.force_open) & set(s.force_closed):
        return "A DC cannot be forced open and closed at the same time."
    if p["factory_cap"].sum() < total:
        return (f"Demand ({total:,.0f} cases) is more than total factory capacity "
                f"({p['factory_cap'].sum():,.0f} cases). Lower demand growth.")
    allowed = [i for i, dc in enumerate(p["dc_ids"]) if dc not in s.force_closed]
    if p["dc_cap"][allowed].sum() < total:
        return "The DCs that are not forced closed do not have enough capacity for total demand."
    return None


# ------------------------------------------------- cost of any given network

def optimal_inbound(p: dict, dc_load: np.ndarray) -> np.ndarray | None:
    """Cheapest factory-to-DC shipments for fixed DC loads (a transportation LP)."""
    nF, nI = p["inbound_cost"].shape
    A_eq = np.zeros((nI, nF * nI))
    A_ub = np.zeros((nF, nF * nI))
    for f in range(nF):
        for i in range(nI):
            A_eq[i, f * nI + i] = 1
            A_ub[f, f * nI + i] = 1
    res = linprog(p["inbound_cost"].ravel(), A_ub=A_ub, b_ub=p["factory_cap"],
                  A_eq=A_eq, b_eq=dc_load, bounds=(0, None), method="highs")
    return res.x.reshape(nF, nI) if res.status == 0 else None


def evaluate_network(m: dict, s: Scenario, open_dc, assign) -> dict:
    """Cost and KPIs of a network where open DCs and city assignments are fixed.

    Used for the baseline and for the MIP answer, so both are costed the same way.
    `assign[d]` is the DC index that serves city d.
    """
    p = scenario_data(m, s)
    nI, nD = len(p["dc_ids"]), len(p["city_ids"])
    dem = p["demand"]
    open_dc = np.asarray(open_dc, dtype=int)
    assign = np.asarray(assign, dtype=int)
    cities = np.arange(nD)

    dc_load = np.bincount(assign, weights=dem, minlength=nI)
    x = optimal_inbound(p, dc_load)
    if x is None:
        return {"status": "infeasible",
                "message": "Factories cannot supply these DC loads (factory capacity)."}

    dist = p["outbound_km"][assign, cities]
    far = dist > LONG_DISTANCE_KM
    costs = {
        "Inbound freight": float((p["inbound_cost"] * x).sum()),
        "Outbound freight": float((dem * p["outbound_cost"][assign, cities]).sum()),
        "DC handling": float((dem * p["handling"][assign]).sum()),
        "DC fixed cost": float((p["fixed"] * open_dc).sum()),
    }
    over_cap = [p["dc_ids"][i] for i in range(nI) if dc_load[i] > p["dc_cap"][i] + 1e-6]

    return {
        "status": "evaluated",
        "open_dc": open_dc,
        "assign": assign,
        "inbound_flows": x,
        "dc_load": dc_load,
        "costs": costs,
        "total_cost": sum(costs.values()),
        "n_open": int(open_dc.sum()),
        "cities_over_300km": int(far.sum()),
        "restaurants_over_300km": int(p["restaurants"][far].sum()),
        "avg_outbound_km": float((dem * dist).sum() / dem.sum()),
        "case_km": float((p["inbound_km"] * x).sum() + (dem * dist).sum()),
        "over_capacity_dcs": over_cap,
    }


def baseline_assignment(m: dict, s: Scenario = Scenario()):
    """The manual 'before' rule: send each city to its nearest open DC that has room.

    Starts from the 13 legacy DCs and places cities largest first. At today's demand
    every city fits at its nearest legacy DC, which reproduces
    data/baseline_assignments.csv exactly. With demand growth, a city that does not
    fit goes to the next-nearest open DC with room. If that DC is more than 300 km
    away and a closer closed DC has room, the planner opens the closer DC instead.
    """
    p = scenario_data(m, s)
    dem, cap, km = p["demand"], p["dc_cap"], p["outbound_km"]
    open_dc = m["baseline_open_dc"].copy()
    room = cap.astype(float).copy()
    assign = np.full(len(dem), -1)
    for d in np.argsort(-dem, kind="stable"):
        by_distance = np.argsort(km[:, d], kind="stable")
        usual = next(i for i in by_distance if m["baseline_open_dc"][i])  # nearest legacy DC
        with_room = [i for i in by_distance if room[i] >= dem[d] - 1e-6]
        if not with_room:
            return None, None
        open_with_room = [i for i in with_room if open_dc[i]]
        if usual in with_room:
            i = usual                                   # normal case: nearest legacy DC
        elif open_with_room and (km[open_with_room[0], d] <= LONG_DISTANCE_KM
                                 or open_with_room[0] == with_room[0]):
            i = open_with_room[0]                       # overflow to the next open DC
        else:
            i = with_room[0]                            # open the nearest DC with room
        assign[d] = i
        room[i] -= dem[d]
        open_dc[i] = 1
    return open_dc, assign


def evaluate_baseline(m: dict, s: Scenario = Scenario()) -> dict:
    """Cost and KPIs of the 'before' network (13 legacy DCs, nearest-DC rule)."""
    open_dc, assign = baseline_assignment(m, s)
    if open_dc is None:
        return {"status": "infeasible", "message": "The manual rule cannot fit all demand into DC capacity."}
    result = evaluate_network(m, s, open_dc, assign)
    if result["status"] == "evaluated":
        result["status"] = "baseline"
        result["extra_dcs_opened"] = [m["dc_ids"][i] for i in range(len(open_dc))
                                      if open_dc[i] and not m["baseline_open_dc"][i]]
    return result


if __name__ == "__main__":
    import sys
    import time
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from data.load_data import load_model_inputs

    m = load_model_inputs()
    t = time.time()
    opt = solve_network(m)
    secs = time.time() - t
    base = evaluate_baseline(m)
    print(f"Solved in {secs:.1f} s, status: {opt['status']}, "
          f"{opt['n_variables']} variables, {opt['n_constraints']} constraints")
    print(f"{'':22}{'Baseline':>15}{'Optimized':>15}")
    for k in base["costs"]:
        print(f"{k:22}{base['costs'][k]:>15,.0f}{opt['costs'][k]:>15,.0f}")
    print(f"{'Total USD/year':22}{base['total_cost']:>15,.0f}{opt['total_cost']:>15,.0f}")
    print(f"{'DCs open':22}{base['n_open']:>15}{opt['n_open']:>15}")
    print(f"{'Restaurants >300 km':22}{base['restaurants_over_300km']:>15}{opt['restaurants_over_300km']:>15}")
    saving = base["total_cost"] - opt["total_cost"]
    print(f"Savings: {saving:,.0f} USD/year ({saving / base['total_cost']:.1%})")
    print("Open DCs:", [m["dc_ids"][i] for i in np.flatnonzero(opt["open_dc"])])
