"""Live demo: McDonald's-style distribution network design.

Run locally:  streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data.load_data import load_model_inputs  # noqa: E402
from model.network_model import Scenario, evaluate_baseline, solve_network  # noqa: E402
from model.small_case_check import CITIES, DCS, brute_force, run_check, small_case  # noqa: E402

st.set_page_config(page_title="DC Network Design", layout="wide")


# ---------------------------------------------------------------- cached work

@st.cache_data
def load():
    return load_model_inputs()


@st.cache_data(show_spinner="Re-planning the network...")
def solve(s: Scenario):
    return solve_network(load(), s)


@st.cache_data
def baseline(s: Scenario):
    return evaluate_baseline(load(), s)


@st.cache_data
def small_check():
    return run_check()


m = load()
dcs, cities, factories = m["dcs"], m["cities"], m["factories"]
dc_label = {r.dc_id: f"{r.dc_id} {r.name}" for r in dcs.itertuples()}


def money(x):
    return f"{'-' if x < 0 else ''}${abs(x) / 1e6:,.2f}M"


# ---------------------------------------------------------------- inputs

DEFAULTS = {"growth": 0, "inbound": 0, "outbound": 0, "fixed": 0, "force_open": [], "force_closed": []}
for k, v in DEFAULTS.items():
    st.session_state.setdefault(k, v)


def reset_inputs():
    for k, v in DEFAULTS.items():
        st.session_state[k] = v


st.sidebar.header("Try a what-if")
st.sidebar.caption("A distribution center (DC) is a warehouse. It takes food in from the factories "
                   "and delivers it to the restaurants in nearby cities.")

growth = st.sidebar.slider(
    "Food ordered by restaurants (% change)", -20, 30, step=1, format="%+d%%", key="growth",
    help="+10% means every restaurant orders 10% more food than today. The factories can make at "
         "most 28% more than today, so anything above that cannot be supplied.")
inbound = st.sidebar.slider(
    "Trucking cost, factories to DCs (% change)", -50, 100, step=10, format="%+d%%", key="inbound",
    help="The long truck trips that bring food from the factories to the DCs. Use this for fuel "
         "prices or carrier rates going up or down.")
outbound = st.sidebar.slider(
    "Delivery cost, DCs to restaurants (% change)", -50, 100, step=10, format="%+d%%", key="outbound",
    help="The regular delivery trucks from each DC to its restaurants.")
fixed = st.sidebar.slider(
    "Cost to keep a DC open for a year (% change)", -50, 100, step=10, format="%+d%%", key="fixed",
    help="Rent, staff, utilities and equipment. A DC costs this whether it is busy or not.")
force_open = st.sidebar.multiselect(
    "DCs that must stay open", m["dc_ids"], format_func=dc_label.get, key="force_open",
    help="For example, a site with a long lease. The plan has to keep these open.")
closed_pick = st.sidebar.multiselect(
    "DCs to shut down", m["dc_ids"], format_func=dc_label.get, key="force_closed",
    help="For example, a site being sold. The plan cannot use these.")
force_closed = [d for d in closed_pick if d not in force_open]
if len(force_closed) < len(closed_pick):
    st.sidebar.warning("A DC can't stay open and shut down at once. It is kept open.")

st.sidebar.button("Back to today's numbers", on_click=reset_inputs, width="stretch")
st.sidebar.caption("Every change re-plans both networks. The model is re-solved from scratch.")

scenario = Scenario(growth / 100, 1 + inbound / 100, 1 + outbound / 100, 1 + fixed / 100,
                    tuple(sorted(force_open)), tuple(sorted(force_closed)))
opt = solve(scenario)
base = baseline(scenario)
base_ok = base["status"] != "infeasible"
opt_ok = opt["status"] != "infeasible"


def describe(s: Scenario) -> str:
    parts = []
    for value, text in [(growth, "food ordered"), (inbound, "factory-to-DC trucking cost"),
                        (outbound, "delivery cost"), (fixed, "cost to keep a DC open")]:
        if value:
            parts.append(f"{text} {value:+d}%")
    if s.force_open:
        parts.append("must stay open: " + ", ".join(dc_label[d] for d in s.force_open))
    if s.force_closed:
        parts.append("shut down: " + ", ".join(dc_label[d] for d in s.force_closed))
    return "What-if: " + "; ".join(parts) if parts else "Today's numbers (no what-if)"


# ---------------------------------------------------------------- map

def network_map(shown: dict, key: str):
    fig = go.Figure()
    lat, lon, far_lat, far_lon = [], [], [], []
    for d, i in enumerate(shown["assign"]):
        far = m["outbound_distance_km"][i, d] > 300
        la, lo = (far_lat, far_lon) if far else (lat, lon)
        la += [dcs.latitude[i], cities.latitude[d], None]
        lo += [dcs.longitude[i], cities.longitude[d], None]
    fig.add_trace(go.Scattergeo(lat=lat, lon=lon, mode="lines", line=dict(width=1.5, color="#4C78A8"),
                                name="Served within 300 km", hoverinfo="skip"))
    fig.add_trace(go.Scattergeo(lat=far_lat, lon=far_lon, mode="lines",
                                line=dict(width=1.2, color="#E45756", dash="dot"),
                                name="Served from > 300 km", hoverinfo="skip"))
    fig.add_trace(go.Scattergeo(
        lat=cities.latitude, lon=cities.longitude, mode="markers", name="Cities",
        marker=dict(size=4 + cities.annual_demand_cases / 1.5e5, color="#9D9D9D", opacity=0.8),
        text=[f"{r.name}<br>{r.annual_demand_cases:,.0f} cases/yr<br>served by {dc_label[m['dc_ids'][i]]}"
              for r, i in zip(cities.itertuples(), shown["assign"])], hoverinfo="text"))
    fig.add_trace(go.Scattergeo(
        lat=factories.latitude, lon=factories.longitude, mode="markers", name="Factory",
        marker=dict(size=20, color="#F58518", symbol="square", line=dict(width=1, color="#333")),
        text=[f"Factory {r.factory_id} {r.name}" for r in factories.itertuples()], hoverinfo="text"))
    is_open = shown["open_dc"].astype(bool)
    load_pct = shown["dc_load"] / m["dc_capacity_cases"]
    for flag, name, color, symbol in [(True, "Open DC", "#2CA02C", "circle"),
                                      (False, "Closed DC", "#555555", "x")]:
        sel = is_open == flag
        fig.add_trace(go.Scattergeo(
            lat=dcs.latitude[sel], lon=dcs.longitude[sel], mode="markers", name=name,
            marker=dict(size=12 if flag else 9, color=color, symbol=symbol,
                        line=dict(width=1.5, color="#333" if flag else color)),
            text=[f"{dc_label[r.dc_id]}<br>{'open' if flag else 'closed'}, {p:.0%} of capacity used"
                  for r, p in zip(dcs[sel].itertuples(), load_pct[sel])], hoverinfo="text"))
    fig.update_layout(geo=dict(scope="usa", projection_type="albers usa", showland=True,
                               landcolor="#F4F4F4"),
                      height=520, margin=dict(l=0, r=0, t=10, b=0),
                      legend=dict(orientation="h", y=-0.02))
    st.plotly_chart(fig, width="stretch", key=key)


# ---------------------------------------------------------------- header

st.title("Where should the distribution centers be?")
st.write("A small rebuild of the network design model in Tang et al. (2025), "
         "*McDonald's China Adopts Operations Research for Network Design*. "
         "5 factories, 20 candidate DCs and 80 US cities, all with synthetic data.")
st.info(describe(scenario))

tab_base, tab_opt, tab_detail, tab_model, tab_check, tab_data = st.tabs(
    ["Before: today's network", "After: the model's answer", "Cost and service details",
     "Model", "Small-case check", "Data"])

# ---------------------------------------------------------------- baseline tab

with tab_base:
    st.subheader("Before: the nearest-DC rule")
    st.write("13 legacy DCs are open and every city gets its food from the nearest one. This is the "
             "simple rule the paper's optimization replaced. It is costed with the same formulas "
             "as the model's answer, so the two are a fair comparison.")
    if not base_ok:
        st.warning(f"The nearest-DC rule has no workable plan for these inputs: {base['message']}")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total cost per year", money(base["total_cost"]))
        c2.metric("DCs open", base["n_open"])
        c3.metric("Restaurants > 300 km from their DC", f"{base['restaurants_over_300km']:,}")
        c4.metric("Average delivery distance", f"{base['avg_outbound_km']:,.0f} km")
        if base.get("extra_dcs_opened"):
            st.info("At this demand the 13 legacy DCs run out of room, so the rule also opens: "
                    + ", ".join(dc_label[d] for d in base["extra_dcs_opened"]) + ".")
        network_map(base, "map_base")

# ---------------------------------------------------------------- model answer tab

with tab_opt:
    st.subheader("After: the model's plan")
    st.write("The model chooses which DCs to open and which DC serves each city so that the total "
             "yearly cost (trucking, delivery, handling and running the DCs) is as low as possible, "
             "without going over any factory's or DC's capacity.")
    if not opt_ok:
        st.error(f"No workable network for these inputs. {opt['message']}")
    else:
        if opt["status"] != "optimal":
            st.warning("The solver stopped at its 20-second limit. The plan shown is the best it "
                       f"found, within {opt['mip_gap']:.1%} of the lowest possible cost.")
        c1, c2, c3, c4 = st.columns(4)
        if base_ok:
            saving = base["total_cost"] - opt["total_cost"]
            c1.metric("Total cost per year", money(opt["total_cost"]),
                      f"{-saving / 1e6:,.2f}M vs before", delta_color="inverse")
            c2.metric("Savings vs before", f"{saving / base['total_cost']:.1%}", money(saving) + "/yr",
                      delta_color="off")
            c3.metric("DCs open", opt["n_open"], f"{opt['n_open'] - base['n_open']:+d} vs before",
                      delta_color="off")
            c4.metric("Restaurants > 300 km from their DC", f"{opt['restaurants_over_300km']:,}",
                      f"{opt['restaurants_over_300km'] - base['restaurants_over_300km']:+,d} vs before",
                      delta_color="inverse")

            opened = [dc_label[d] for d, o, b in zip(m["dc_ids"], opt["open_dc"], base["open_dc"]) if o and not b]
            closed = [dc_label[d] for d, o, b in zip(m["dc_ids"], opt["open_dc"], base["open_dc"]) if b and not o]
            moved = int((opt["assign"] != base["assign"]).sum())
            changes = []
            if opened:
                changes.append("Opens " + ", ".join(opened) + ".")
            if closed:
                changes.append("Closes " + ", ".join(closed) + ".")
            changes.append(f"{moved} of {len(m['city_ids'])} cities get their food from a different DC.")
            st.markdown("**What changes from before:** " + " ".join(changes))
        else:
            c1.metric("Total cost per year", money(opt["total_cost"]))
            c3.metric("DCs open", opt["n_open"])
            c4.metric("Restaurants > 300 km from their DC", f"{opt['restaurants_over_300km']:,}")
        network_map(opt, "map_opt")

# ---------------------------------------------------------------- details tab

with tab_detail:
    if not opt_ok:
        st.error(f"No workable network for these inputs. {opt['message']}")
    else:
        b = base if base_ok else None
        left, right = st.columns([3, 2])
        with left:
            st.subheader("Yearly cost, USD")
            rows = {"Optimized": opt["costs"] | {"Total": opt["total_cost"]}}
            if b:
                rows = {"Baseline": b["costs"] | {"Total": b["total_cost"]}} | rows
            table = pd.DataFrame(rows)
            if b:
                table["Change"] = table["Optimized"] - table["Baseline"]
            st.dataframe(table.style.format("{:,.0f}"), width="stretch")
        with right:
            st.subheader("Service and distance")
            kpis = {
                "DCs open": "n_open",
                "Cities > 300 km from DC": "cities_over_300km",
                "Restaurants > 300 km from DC": "restaurants_over_300km",
                "Avg outbound km per case": "avg_outbound_km",
                "Case-km (millions)": "case_km",
            }
            k = {"Optimized": [opt[v] for v in kpis.values()]}
            if b:
                k = {"Baseline": [b[v] for v in kpis.values()]} | k
            kt = pd.DataFrame(k, index=list(kpis))
            kt.loc["Case-km (millions)"] = kt.loc["Case-km (millions)"] / 1e6
            st.dataframe(kt.style.format("{:,.0f}"), width="stretch")

        if b:
            saving = b["total_cost"] - opt["total_cost"]
            km_cut = 1 - opt["case_km"] / b["case_km"]
            st.subheader("Compared with the paper")
            st.write(
                f"The paper reports average savings of USD 8.9 million a year and a 10.6% cut in CO2 "
                f"from fewer ton-kilometers. Here the model saves **{saving / b['total_cost']:.1%}** "
                f"of yearly cost and changes case-km (our CO2 proxy) by **{-km_cut:+.1%}**. "
                "Our data is synthetic and US-based, so compare the direction, not the size.")

        st.subheader("Distribution centers")
        dc_table = pd.DataFrame({
            "DC": [dc_label[d] for d in m["dc_ids"]],
            "Baseline": np.where(b["open_dc"], "open", "closed") if b else "",
            "Optimized": np.where(opt["open_dc"], "open", "closed"),
            "Cities served": np.bincount(opt["assign"], minlength=len(m["dc_ids"])),
            "Cases/yr shipped": opt["dc_load"].round(),
            "Capacity used": opt["dc_load"] / m["dc_capacity_cases"],
            "Fixed cost/yr": m["dc_fixed_cost_usd_year"] * scenario.fixed_cost_mult,
        })
        st.dataframe(dc_table.style.format({"Cases/yr shipped": "{:,.0f}", "Capacity used": "{:.0%}",
                                            "Fixed cost/yr": "${:,.0f}"}),
                     width="stretch", hide_index=True)
        st.caption(f"Solver: HiGHS MIP, {opt['n_variables']:,} variables, {opt['n_constraints']:,} "
                   f"constraints, status {opt['status']}.")

# ---------------------------------------------------------------- model tab

with tab_model:
    st.subheader("Decision variables")
    st.markdown(
        "- $z_i$ = 1 if DC $i$ is open (binary)\n"
        "- $y_{id}$ = 1 if DC $i$ serves city $d$ (binary)\n"
        "- $x_{fi}$ = cases per year shipped from factory $f$ to DC $i$ (continuous, at least 0)")
    st.subheader("Objective: minimize yearly cost")
    st.latex(r"\min \sum_{f,i} c_{fi}\,x_{fi} + \sum_{i,d} D_d\,(t_{id}+h_i)\,y_{id} + \sum_i F_i\,z_i")
    st.markdown("Inbound freight + outbound freight + DC handling + DC fixed cost. "
                "$c$ and $t$ are freight cost per case, $h$ is handling cost per case, $F$ is the "
                "fixed cost per year, $D$ is city demand in cases per year, $S$ is factory capacity "
                "and $C$ is DC capacity.")
    st.subheader("Constraints")
    st.latex(r"\sum_i y_{id} = 1 \quad \forall d \qquad \text{(every city served by one DC)}")
    st.latex(r"\sum_f x_{fi} = \sum_d D_d\,y_{id} \quad \forall i \qquad \text{(DC ships out what it receives)}")
    st.latex(r"\sum_i x_{fi} \le S_f \quad \forall f \qquad \text{(factory capacity)}")
    st.latex(r"\sum_d D_d\,y_{id} \le C_i\,z_i \quad \forall i \qquad \text{(DC capacity, only open DCs ship)}")
    st.latex(r"y_{id} \le z_i \quad \forall i,d \qquad \text{(tighter link, faster solve)}")
    st.markdown("Forced DCs are set with $z_i = 1$ or $z_i = 0$.")
    st.subheader("How the what-if settings enter the model")
    st.markdown(
        "- Food ordered: every city's demand $D_d$ is multiplied by (1 + the % change).\n"
        "- Trucking cost, factories to DCs: every $c_{fi}$ is multiplied by (1 + the % change).\n"
        "- Delivery cost, DCs to restaurants: every $t_{id}$ is multiplied by (1 + the % change).\n"
        "- Cost to keep a DC open: every $F_i$ is multiplied by (1 + the % change).\n"
        "- DCs that must stay open or shut down: $z_i$ is fixed at 1 or 0.")
    st.subheader("What we simplified from the paper")
    st.markdown(
        "- One year instead of a five-year roadmap with open and close years.\n"
        "- One combined product instead of about 150 SKU groups and three storage zones.\n"
        "- No safety stock or cycle stock cost (the paper uses a square-root rule).\n"
        "- 80 cities, 20 candidate DCs, 5 factories instead of about 350, 200 and 100+.\n"
        "- Deterministic demand, changed with a slider, instead of a stochastic model.\n"
        "- Distances are straight-line km x 1.18, not real road routes.")
    st.subheader("The baseline (\"before\")")
    st.write("13 legacy DCs open, every city served by its nearest legacy DC. This is the "
             "nearest-center rule. When demand growth fills a DC, the city goes to the next "
             "nearest open DC with room, and the planner opens a closer DC if the next open "
             "one is more than 300 km away. The baseline is costed with the same formulas as the "
             "model, with factory shipments chosen at lowest cost.")

# ---------------------------------------------------------------- check tab

with tab_check:
    st.write("A 2-factory, 3-DC, 4-city case small enough to solve by listing all 81 ways to "
             "assign cities to DCs. The same MIP code used above must give the same answer.")
    check = small_check()
    st.dataframe(check.assign(match=np.where(check["match"], "Yes", "No")),
                 width="stretch", hide_index=True)
    st.caption("Assignment A-A-C-C means cities 1 and 2 go to DC A, cities 3 and 4 go to DC C.")
    with st.expander("Small-case data (type these into Excel Solver to check by hand)"):
        sc = small_case()
        st.write("City demand (cases): 100, 80, 60, 40")
        st.write("Outbound freight, USD per case (rows = DC, columns = city)")
        st.dataframe(pd.DataFrame(sc["outbound_cost_usd_per_case"], index=DCS, columns=CITIES),
                     width="content")
        st.write("DC costs and capacity")
        st.dataframe(pd.DataFrame({
            "Inbound from F1": sc["inbound_cost_usd_per_case"][0],
            "Inbound from F2": sc["inbound_cost_usd_per_case"][1],
            "Handling per case": sc["dc_handling_usd_per_case"],
            "Fixed cost": sc["dc_fixed_cost_usd_year"],
            "Capacity (case 1)": sc["dc_capacity_cases"],
        }, index=DCS), width="content")
        st.write("Case 2 is the same except DC A capacity is 150. Factory capacity is 1,000 each, "
                 "so it never binds.")
    with st.expander("Cheapest 5 assignments found by brute force"):
        for cap_a in (200, 150):
            st.write(f"DC A capacity {cap_a}")
            st.dataframe(brute_force(small_case(cap_a))[2].head(5), width="content", hide_index=True)

# ---------------------------------------------------------------- data tab

with tab_data:
    st.write("All operating numbers are synthetic assumptions (random seed 42). "
             "City locations are approximate city centers. See data/ASSUMPTIONS_SOURCES.md.")
    st.write("**Cities**")
    st.dataframe(cities, width="stretch", hide_index=True)
    st.write("**Candidate distribution centers**")
    st.dataframe(dcs, width="stretch", hide_index=True)
    st.write("**Factories**")
    st.dataframe(factories, width="stretch", hide_index=True)
