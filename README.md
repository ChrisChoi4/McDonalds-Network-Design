# McDonald's distribution network design (MGMT 6460, Presentation 2)

A small working rebuild of the network design model in Tang et al. (2025), "McDonald's China Adopts Operations Research for Network Design," INFORMS Journal on Applied Analytics 55(1):36-47, https://doi.org/10.1287/inte.2024.0179.

The model decides which distribution centers (DCs) to open and which DC serves each city, at the lowest yearly cost. It runs on synthetic data for 5 factories, 20 candidate DCs and 80 US cities. A Streamlit app lets a manager change the inputs and re-solve.

Live app: (paste your Streamlit link here)


## Folder structure

```
mcdonalds-network-design/
  README.md
  DEV_LOG.md                 errors and fixes found while building
  requirements.txt
  data/
    factories.csv            5 factories and yearly capacity
    distribution_centers.csv 20 candidate DCs: capacity, fixed cost, handling cost, baseline flag
    cities.csv               80 cities: restaurants and yearly demand
    factory_to_dc.csv        100 inbound routes: km and USD per case
    dc_to_city.csv           1,600 outbound routes: km and USD per case
    baseline_assignments.csv the "before" network: each city's nearest legacy DC
    generate_data.py         rebuilds all six CSVs (random seed 42)
    quality_check.py         27 checks on the data
    load_data.py             loads the CSVs into arrays for the model
    ASSUMPTIONS_SOURCES.md   every assumption and where it came from
    DATA_DICTIONARY.csv      every column and its units
    summary.json             totals written by generate_data.py
    data_quality_report.json results written by quality_check.py
  model/
    network_model.py         the MIP, the baseline and the cost/KPI calculations
    small_case_check.py      tiny case solved by brute force and by the MIP
  app/
    streamlit_app.py         the live demo website
```


## How to run it on your computer

You need Python 3.10 or newer.

1. Download or clone the repo and open a terminal in the `mcdonalds-network-design` folder.

2. (Optional) Make a virtual environment:

```
python -m venv .venv
source .venv/bin/activate        Mac/Linux
.venv\Scripts\activate           Windows
```

3. Install the packages:

```
pip install -r requirements.txt
```

4. Check the data (should print PASS: 27 checks):

```
python data/quality_check.py
```

5. Run the model once from the terminal. It prints the baseline vs optimized costs:

```
python model/network_model.py
```

6. Run the small-case check (should end with ALL MATCH):

```
python model/small_case_check.py
```

7. Start the app. It opens in your browser at http://localhost:8501:

```
streamlit run app/streamlit_app.py
```

To rebuild the data from scratch, run `python data/generate_data.py`. It writes the same six CSVs again (same seed, same numbers).


## How to put the app online (Streamlit Community Cloud, free)

1. Push this folder to a public GitHub repo. Keep the folder structure as is.
2. Go to https://share.streamlit.io and sign in with GitHub.
3. Click "Create app", pick the repo and branch, and set the main file path to `app/streamlit_app.py`.
4. Click Deploy. It installs `requirements.txt` and gives you a public link.
5. Open the link in a private browser window to make sure it works without logging in.

Free apps go to sleep after some days with no visitors. Open the link the day before your presentation and again before grades are posted. If it is asleep, click the button to wake it up (takes about a minute).


## The model

It is a mixed-integer program (MIP): some decisions are yes/no, others are amounts. It is a facility location model with single sourcing, a course topic (integer programming on a network).

Sets: factories f (5), candidate DCs i (20), cities d (80).

Decision variables:

- z[i] = 1 if DC i is open, 0 if not (binary)
- y[i,d] = 1 if DC i serves city d (binary)
- x[f,i] = cases per year shipped from factory f to DC i (continuous, at least 0)

Data: D[d] demand of city d (cases/year), S[f] factory capacity, C[i] DC capacity, c[f,i] inbound freight per case, t[i,d] outbound freight per case, h[i] handling cost per case at DC i, F[i] yearly fixed cost of DC i.

Objective (minimize yearly cost in USD):

```
min  sum over f,i of c[f,i] * x[f,i]                 inbound freight
   + sum over i,d of D[d] * (t[i,d] + h[i]) * y[i,d]  outbound freight + handling
   + sum over i   of F[i] * z[i]                      DC fixed cost
```

Constraints:

```
(1) sum over i of y[i,d] = 1                for every city d      each city is served by one DC
(2) sum over f of x[f,i] = sum over d of D[d] * y[i,d]
                                            for every DC i        a DC ships out what it receives
(3) sum over i of x[f,i] <= S[f]            for every factory f   factory capacity
(4) sum over d of D[d] * y[i,d] <= C[i] * z[i]
                                            for every DC i        DC capacity, and closed DCs ship nothing
(5) y[i,d] <= z[i]                          for every i, d        same answer, solves faster
(6) z[i] = 1 or 0 for any DC the user forces open or closed
```

Size: 1,720 variables (20 + 1,600 binary, 100 continuous) and 1,725 constraints.

Solver: HiGHS, through `scipy.optimize.milp`. It usually solves in under 2 seconds. If it hits its 20-second limit (only seen with extreme slider combinations, such as inbound freight x2 with outbound freight x0.5), the app shows the best plan found and how close it is to optimal.

How it maps to the paper's appendix: our (1) is like the paper's demand constraint (A.6), (2) is the flow balance (A.5), (3) is factory capacity (A.7), (4) combines the Big-M link (A.4) and DC capacity (A.8). Our cost terms are the paper's z1 (inbound), z2 (outbound), z3 (handling) and z6 (fixed). Like the paper, we serve each city from one DC (the paper found this is almost always true in practice and removed the SKU index for the same reason).


## What we simplified and why

- One year instead of a five-year roadmap. This drops the paper's open/close timing constraints (A.1 to A.3) and keeps the model small enough to re-solve live.
- One combined product instead of about 150 SKU groups and three storage zones (frozen, chilled, dry). This drops the zone capacity detail but keeps the main trade-off.
- No storage cost (the paper's z4 with cycle stock and square-root safety stock) and no one-time build cost (z5). Our DC fixed cost stands in for both.
- 80 cities, 20 candidate DCs and 5 factories instead of about 350, 200 and 100+. This is the scale from the assignment.
- Deterministic demand, changed with a slider, instead of the paper's stochastic approach.
- Distances are straight-line km times 1.18, not real road routes.


## The baseline ("before")

The 13 legacy DCs are open and each city is served by its nearest legacy DC. This is the nearest-center rule the paper's optimization replaced. It matches `data/baseline_assignments.csv` exactly.

When demand growth fills a legacy DC, the rule sends the extra city to the next-nearest open DC with room. If that DC is more than 300 km away and a closer closed DC has room, the planner opens the closer one. Without this, the baseline would overload DCs and look cheaper than it really is.

The baseline is costed with the same code as the optimized plan, with factory shipments chosen at lowest cost (a small LP), so the comparison is fair.


## Small-case check

`model/small_case_check.py` builds a tiny network (2 factories, 3 DCs called A, B, C, 4 cities). There are only 3^4 = 81 ways to assign the cities, so the script tries all of them and keeps the cheapest. Then it runs the same MIP code as the app. Both must agree. The app shows this in the "Small-case check" tab.

Data (you can type this into Excel Solver too):

```
City demand (cases):        City 1 = 100, City 2 = 80, City 3 = 60, City 4 = 40

Outbound USD per case       City 1  City 2  City 3  City 4
  DC A                        1       2       4       5
  DC B                        3       1       2       4
  DC C                        5       4       1       1

            Inbound from F1  Inbound from F2  Handling/case  Fixed cost  Capacity
  DC A            1                3              0.5          500        200 (case 2: 150)
  DC B            2                2              0.6          300        150
  DC C            3                1              0.4          400        150

Factory capacity: 1,000 each (never binds)
```

Answers:

```
Case 1 (DC A capacity 200): cities 1,2 to A and 3,4 to C. Total cost 1,670.
  outbound 260 + 100, handling 90 + 40, inbound 180 + 100, fixed 500 + 400 = 1,670

Case 2 (DC A capacity 150): cities 1,4 to A and 2,3 to B. Total cost 1,874.
  outbound 300 + 200, handling 70 + 84, inbound 140 + 280, fixed 500 + 300 = 1,874
```

The MIP gives the same assignments and costs in both cases.


## Data

All six CSVs come from `data/generate_data.py` with NumPy random seed 42. Running it again gives identical files. `data/quality_check.py` runs 27 checks (IDs, complete routes, demand math, capacities, distance and freight formulas, baseline feasibility).

- 3,537 synthetic restaurants, 18,000 cases per restaurant per year, 63.7 million cases per year in total
- Factory capacity is 81.5 million cases, 28% above demand. So demand growth above +28% is infeasible, and the app says so.
- City locations are approximate city centers entered by hand. Restaurant counts, demand, capacities and all costs are synthetic assumptions, not McDonald's data.
- Freight: inbound USD 0.04 + 0.00115 per km per case, outbound USD 0.08 + 0.00265 per km per case.
- Fixed DC cost USD 1.6 to 3.4 million per year, handling USD 0.11 to 0.23 per case.
- The 5/20/80 scale comes from the assignment. The 300 km long-distance measure comes from the paper.

Full list of assumptions: `data/ASSUMPTIONS_SOURCES.md`. Column definitions: `data/DATA_DICTIONARY.csv`.


## Results at the default settings

```
                          Baseline        Optimized
Inbound freight         34,156,378       28,023,631
Outbound freight        53,897,944       57,239,975
DC handling              9,867,490       10,080,423
DC fixed cost           31,676,000       30,785,000
Total USD/year         129,597,812      126,129,029
DCs open                        13               13
Restaurants > 300 km         1,774            1,854
```

- Savings: USD 3.47 million a year (2.7%). Case-km (our stand-in for CO2) drops 8.9%.
- The model closes Kansas City and opens St. Louis instead, and moves volume to DCs that are cheaper to supply from the factories (average inbound cost falls from USD 0.54 to 0.44 per case). Inbound freight falls by USD 6.1 million while outbound rises by 3.3 million.
- Trade-off: 80 more restaurants end up more than 300 km from their DC.

The app has three tabs for the demo: "Before: today's network" (the baseline), "After: the model's answer", and "Cost and service details" (yearly cost, service and distance, and the DC table). The what-if settings are in the sidebar, in everyday words, and "Back to today's numbers" resets them.

What-ifs to show in the demo:

- Food ordered +10%: the legacy network runs out of room in the Northeast and the baseline has to open Charlotte. The model saves USD 7.5 million (5.2%) with 13 DCs.
- Delivery cost, DCs to restaurants +50%: same 13 DCs, but cities get reassigned. Savings 1.5%.
- Shut down Chicago (DC13): cost rises USD 6.1 million over the baseline. This shows what a manager's override costs.

Compared with the paper: McDonald's China reported average savings of USD 8.9 million a year and a 10.6% cut in CO2. Our numbers move in the same direction (lower cost, fewer case-km), but our data is synthetic and US-based, so the sizes are not comparable.


## Limits

- Synthetic data. The results show how the method works, not real McDonald's savings.
- One year, one product, deterministic demand.
- Straight-line distances. Six baseline routes sit between 280 and 320 km, so the 300 km count is sensitive to the 1.18 road factor.
- Every restaurant in a city is treated as being at the city center.
- With only 20 DC sites spread across the US, 1,306 of the 3,537 restaurants (37%) are more than 300 km from even the nearest site. No plan can bring the 300 km measure close to zero.
- The map outline in the app loads from Plotly's website (cdn.plot.ly), so the viewer needs internet access.
