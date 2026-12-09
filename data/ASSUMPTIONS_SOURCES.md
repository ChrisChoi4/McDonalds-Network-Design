# Assumptions and source audit

| Input / method | Current value | Classification | Origin / why |
|---|---|---|---|
| Paper | Tang et al. (2025), McDonald's China | Published | https://doi.org/10.1287/inte.2024.0179 |
| Number of factories / DCs / cities | 5 / 20 / 80 | Instructor-designed size | Professor's Presentation 2 project description |
| City coordinates | Approximate U.S. city centers | Manually approximated geography | Inline table in `generate_data.py`; no verified geocoding dataset |
| Relative city market size | Demand tier 1–10 | Subjective synthetic assumption | Manual tiers in `generate_data.py`, **not Census population** |
| Restaurant count | max(5, round(4 + 6.6*tier + Gaussian(0,4))) | Synthetic | Illustrative density varies with demand tier |
| Annual product demand | 18,000 aggregate cases per synthetic restaurant | Synthetic | Illustrative volume, not McDonald's operating statistic |
| Factory capacity | Factory shares 25%,25%,28%,26%,24% of total demand | Synthetic | Supply slack allows feasible network; 128% aggregate demand |
| DC capacity | Baseline loads + 3% minimum, variable, alternatives at least ~8.5% of system demand | Synthetic | Baseline feasible; several centers run relatively tight |
| Road distance approximation | 1.18 × Haversine great-circle km | Synthetic heuristic | Road network not queried; nearest-center and 300-km metric approximate |
| Inbound rate | USD 0.04 + USD 0.00115 × estimated km per aggregate case | Synthetic | Linear distance-based freight proxy |
| Outbound rate | USD 0.08 + USD 0.00265 × estimated km per aggregate case | Synthetic | Linear distance-based freight proxy |
| Annual fixed operating DC cost | Sampled USD 1.6–3.4 million | Synthetic | Varying opening trade-offs |
| DC handling rate | Sampled USD 0.11–0.23 per case | Synthetic | Throughput-related cost |
| Legacy-style baseline | 13 predetermined DCs, nearest-open-site assignments | Synthetic | Benchmark comparison, **not actual McDonald's historic DC footprint** |
| Long-distance threshold | > 300 km | From paper / instructor | Paper tracks stores >300 km from assigned DC: https://doi.org/10.1287/inte.2024.0179 |
| Randomness | NumPy Generator seed 42 | Reproducible methodology | Input generator can be rerun identically |

## Cautions to state aloud

- We are **reconstructing the decision problem**, not claiming access to McDonald's confidential operating data.
- We model **one product category**, one year, and **city-level** demand; we omit inventory, real roads and multiyear planning.
- The number of restaurants >300 km is an **approximation** obtained by treating every simulated restaurant in a city as located at the city center.
- The published paper's annual savings and emissions changes should not be directly compared numerically with our simulated U.S. network savings.
- Six of the baseline assignments are between 280 and 320 km; changes in assumed distance multipliers might change their long-distance classification.
