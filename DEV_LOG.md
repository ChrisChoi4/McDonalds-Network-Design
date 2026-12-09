# Development log: errors and fixes

What went wrong while building the model and app, how each problem was found, and what was changed. Built with Claude (Anthropic). Every fix was re-tested before moving on.


## Changes to the data package

- No numbers in the six CSVs were changed. Regenerating with `data/generate_data.py` gives byte-identical files, and `data/quality_check.py` still passes 27/27.
- `model_inputs.py` was renamed `data/load_data.py` and now also loads factory-to-DC distances (needed for the case-km measure).
- START_HERE.md, MODEL_APP_INTERFACE.md, DATA_PRESENTATION_NOTES.md and network_locations.png were left out of the repo. Their content is now in the README (the speaker notes are for slides, not code).


## Differences from the one-page plan

- The plan had continuous DC-to-city flows. The data team's handoff asked for each city to be served by exactly one DC, so y[i,d] is binary. This also matches the paper, which found each city is almost always served by a single DC.
- The plan named ChatGPT, GurobiPy and Google Colab. This build uses SciPy's HiGHS solver and Streamlit Community Cloud, as the group asked.


## Loop 1: model

1. PuLP no longer works the way it does in class.
   Found: the first test solve failed. PuLP 4 (the version pip installs today) no longer includes the CBC solver, and `LpVariable(..., cat="Integer")` throws an error because the API was rewritten.
   Risk: code written in class style would have crashed on Streamlit Cloud, which always installs the newest version.
   Fix: the model uses `scipy.optimize.milp` (HiGHS solver). SciPy was already in the data team's requirements and has a stable API.

2. The baseline overloaded DCs when demand grew.
   Found: in a test of 11 scenarios, the nearest-DC baseline broke DC capacity at up to 7 DCs (+28% demand). That made the baseline look cheaper than any real plan, and "savings" came out negative (-1.4%).
   Fix: the baseline became a capacity-aware manual rule. If a city's nearest legacy DC is full, the city goes to the next one with room.

3. My first fix shipped cities across the country.
   Found: printing which cities moved showed Savannah sent 4,542 km to Portland. Savings at +28% jumped to 25.6%, which overstated the model's value.
   Fix: if the next open DC with room is more than 300 km away and a closer closed DC has room, the planner opens the closer DC.

4. My second fix broke the base case.
   Found: the check that the baseline matches `baseline_assignments.csv` failed. Many cities are already more than 300 km from their nearest legacy DC, so the new rule opened 7 extra DCs at today's demand. Savings jumped to a wrong 10.3%.
   Fix: the 300 km rule now applies only when the city's usual DC is full. The baseline matches the CSV exactly again (2.7% savings at default settings).

Checks passed after loop 1: the solver's objective equals the separately computed cost (difference 0.00) in every scenario; DC and factory capacities hold; demand is fully met; no city is served by a closed DC; the small-case check matches brute force in both cases (1,670 and 1,874, also checked by hand).


## Loop 2: app

5. A deprecated Streamlit argument.
   Found: the headless app test printed warnings that `use_container_width` would be removed after 2025-12-31. It was on all 8 tables and the map, so a future Streamlit update could have broken the app before grades are posted.
   Fix: switched to `width="stretch"`.

6. Infeasible inputs hid the other tabs.
   Found: setting demand growth to +30% showed the error message, but `st.stop()` also blanked the Model, Small-case check and Data tabs.
   Fix: replaced `st.stop()` with an if/else. Re-tested: all 4 tabs render, with 6 formulas and 4 tables.

7. The map was blank in testing.
   Found: a browser screenshot showed an empty map. Logging failed requests showed the US outline file (cdn.plot.ly/un/usa_110m.json) was blocked by the build sandbox's network rules.
   Fix: none needed in the code, since normal browsers can reach it. Verified the map by loading the same file from the npm package `sane-topojson`. Noted in the README that the app needs internet access.


## Loop 3: visual review and stress test

8. The map hid some DCs.
   Found: in the screenshot, factory squares sat on top of the DCs in the same city (Chicago, Atlanta, Dallas, Los Angeles), so you could not tell those DCs were open. Closed DCs (light hollow circles) looked like city dots.
   Fix: factories are drawn first and larger, DCs on top. Closed DCs are a dark grey X.

9. The Model tab showed raw text like `z_i` and `y_id`.
   Fix: written as math ($z_i$, $y_{id}$).

10. The small-case "match" column was a faint, greyed-out checkbox.
    Fix: shows Yes/No, plus expandable sections with the small-case data and the 5 cheapest brute-force answers.

11. Some slider combinations made the solver run for a full minute.
    Found: a stress test over 64 extreme combinations. One hit the 60-second limit because the optimality gap (0.0001%) was stricter than needed.
    Fix: gap set to 0.01% (about USD 17,000 on a USD 166 million network) and the time limit to 20 seconds. Three odd combinations (inbound freight x2 with outbound freight x0.5) still hit the limit, with a best plan within 0.4% to 2.2% of optimal. Adding a total-capacity constraint helped very little, so it was removed to keep the formulation simple. The app now says when it stopped early and how close the plan is to optimal.

12. Negative savings were formatted as "$-6.08M".
    Fix: now "-$6.08M".

13. A wrong claim in the README draft.
    Found: checking each README number against the data. I had written that about half of all restaurants are more than 300 km from any DC. That is only true for the 13 legacy DCs (1,774). Against the nearest of all 20 sites it is 1,306 of 3,537 (37%).
    Fix: corrected the README.

14. Final install test.
    Installed `requirements.txt` in a fresh virtual environment (as Streamlit Cloud does) and ran every command in the README: data check PASS, model solves in under 1 second, small-case check ALL MATCH, app runs with no errors at default and +10% demand.
