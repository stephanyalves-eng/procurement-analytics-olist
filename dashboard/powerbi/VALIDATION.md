# Validation: expected values

Python reference computed from dashboard/data (scripts/export_dashboard.py output). With no slicer selected, each DAX measure in Power BI Desktop must show the value below. Checked against docs/findings.md where it states the figure.

| Measure | Expected |
|---|---|
| Spend | 13,449,529.6800 |
| Orders | 99245 |
| Active Sellers | 3029 |
| Sellers for 80% of Spend | 537 |
| Dispatch On Time % | 0.9099 |
| Customer On Time % | 0.9312 |
| Avg Review | 4.1224 |
| Freight Ratio | 0.1661 |
| Median Month Dispatch | 0.9215 |
| Nov 2017 dispatch | 0.8703 |
| Weighted HHI | 788.1975 |
| Spend at Risk % | 0.0373 |
| Categories at Risk | 2 |
| Scored Sellers | 633 |
| Scored Spend % | 0.7712 |
| Avg Score | 51.4551 |
| Tier A Sellers | 127 |
| Median Seller Dispatch | 0.9500 |
| Escalate Sellers | 160 |
| Priority Sellers | 60 |
| Priority Spend % | 0.1466 |
| Priority Median Dispatch | 0.7775 |
| Priority Median Lead P90 | 8.6302 |

Status (pages 1 to 6): confirmed in Power BI Desktop on 2026-12-01 (DAX query against the refreshed model; all values match).

## Score Weights page (what-if)

Python reference with the same rules as notebooks/04 (score over the sum of weights, tier cuts at the 20th and 80th percentile of all scored sellers, priority = spend percentile >= 50 and tier C).

| Weights (dispatch, review, freight, lead, cancel, negative) | Priority sellers | Default priority kept | Default top 20 kept | Tier C below |
|---|---|---|---|---|
| 35, 30, 15, 10, 5, 5 (default) | 60 | 100% | 100% | 33.4 |
| 60, 10, 10, 10, 5, 5 | 56 | 82% | 80% (Desktop: 73%, ties at 20th place included) | 28.0 |
| 20, 50, 10, 10, 5, 5 | 61 | 95% | 70% | 31.4 |

With the default weights, WI Score must equal Score for every seller (the CSV rounds percentiles to 6 decimals, so differences stay below 0.00001). Status: confirmed in Power BI Desktop on 2026-12-01 for the default and the 60/10/10/10/5/5 weights.
