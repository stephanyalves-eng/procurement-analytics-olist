# Procurement Analytics: Olist portfolio video: narration script

Video: `procurement-analytics-olist-portfolio.mp4` (1920x1080, 30 fps, H.264 High + AAC,
`+faststart`; duration in `procurement-analytics-olist-portfolio.render.json`). Narration:
ElevenLabs voice "Stephany's clone" (`eleven_multilingual_v2`, speed 1.12), one continuous take
per scene; subtitles placed with the take's character timestamps. Subtitles:
`procurement-analytics-olist-portfolio.en.srt` and `.en.vtt` (also burned in). Thumbnail:
`procurement-analytics-olist-portfolio-thumbnail.png`. Source of truth for the spoken text:
`source/narration.json` (one scene = one take, one cue = one subtitle). Render instructions:
`source/README.md`.

Angle: supplier intelligence. A buyer's question (which suppliers deserve action first), the data
and the method, then the published Power BI report read one decision at a time: spend
concentration, supplier performance at the hand-off, the scorecard and the action shortlist.

**Data.** Brazilian E-Commerce Public Dataset by Olist (Kaggle, CC BY-NC-SA 4.0), 9 tables,
January 2017 to August 2018, 99,092 orders. It is public marketplace data, not procurement data:
the project reads Olist as the buying organization, its sellers as suppliers, item price as
spend, the seller's shipping limit as the delivery commitment and the customer review as
perceived quality. Sellers are not contracted suppliers and there are no purchase orders or
negotiated prices; the video says so on screen. Nothing is synthetic. Every screen carries a
"Public data · Olist, Kaggle" chip.

**Dashboard images.** The panels show the Power BI page screenshots committed in
`dashboard/powerbi/screenshots/`, unchanged (taken in a pt-BR locale, so the report shows decimal
commas). Bronze boxes are drawn over them to point at the figure being spoken.

## Script

| # | Scene | Narration | On screen |
|---|---|---|---|
| 01 | Question | Olist is a Brazilian marketplace with about three thousand sellers. | "Which suppliers deserve action first?"; card mapping the data to the procurement lens (Olist → buying organization, 3,029 sellers → supplier base, item price BRL 13.4M → spend, shipping limit → delivery commitment, review → perceived quality) |
| 02 | Question | Read as a supply base, which suppliers deserve action first? | Note: sellers are not contracted suppliers; no purchase orders or negotiated prices |
| 03 | Data & method | The data is public: ninety-nine thousand orders, with sellers as suppliers and item price as spend. | Rows tagged Public (99,092 orders, Jan 2017 to Aug 2018), Adapted (sellers as suppliers, item price as spend), Real only (no synthetic records); source card |
| 04 | Data & method | DuckDB SQL, Python and thirty-eight tests feed a Power BI report. | Cards: SQL in three layers (raw, staging, marts); 20 + 18 tests pass, VALIDATION.md, public Power BI link |
| 05 | Spend | Eighteen percent of sellers hold eighty percent of spend. | Spend & Concentration page; KPI 537 and the cumulative share curve highlighted. Left: 17.7%, 537 of 3,029 sellers |
| 06 | Spend | Single-source risk is narrow: two categories, under four percent of spend. | HHI table, Computers and Office furniture rows highlighted. Left: 3.7% of spend; top seller 75% and 64% |
| 07 | Dispatch | Delivery dates hide supplier failures. | Dispatch & Delivery page; monthly dispatch vs delivery chart highlighted |
| 08 | Dispatch | Seventy-nine percent of late dispatches still arrived on time, so each seller is measured at the hand-off it controls. | "Seller late" bar (78.8% delivered on time) and the 12-day slack note highlighted. Left: 78.8%, 12 days |
| 09 | Scorecard | Six weighted metrics score six hundred thirty-three sellers within their category. | Supplier Scorecard page; KPIs 633 and 77.1% and the score-band chart highlighted. Left: the six weights as bars |
| 10 | Scorecard | The ranking holds under alternative weights. | Crossfade to the Score Weights page, sliders highlighted. Left: Spearman 0.95 to 0.97 |
| 11 | Action | Crossing score with spend leaves sixty priority sellers. | Action Matrix page; scatter, then KPIs 60 and 14.7% highlighted. Left: 60 sellers, 14.7% of scored spend, dispatch is the main gap for 80% |
| 12 | Action | Their gap is reliability, not cost: a median of seventy-eight percent dispatched on time, against ninety-five for all scored sellers. | KPI 77.7% highlighted. Left: 77.7% vs 95.0%; freight ratio 18.2% vs 21.0% |
| 13 | Close | Procurement Analytics on Olist. Signal and Structure. | End card with the SA monogram |
| 14 | Close | The findings are associations in public data, not realized savings. | Repository link, live report note and the data statement |

About 150 words.

## Evidence for each figure

`check_narration` in `source/build_video.py` recomputes these values from the committed files and
stops the build if a spoken or on-screen figure no longer matches (17 checks).
`P` = `data/processed/`, `D` = `dashboard/data/`.

| Figure | Value in the data | Source |
|---|---|---|
| About three thousand sellers | 3,029 sellers with item spend in the window (3,068 in the seller table) | `P/scorecard_sellers.csv` (`spend_brl > 0`); `docs/findings.md` Q1 |
| Ninety-nine thousand orders | 99,092 valid orders, Jan 2017 to Aug 2018 | `README.md`, Data and method |
| Thirty-eight tests | 20 staging + 18 marts | `README.md`; `tests/` |
| A Power BI report | public link, seven pages | `README.md`, Power BI dashboard |
| Eighteen percent of sellers hold eighty percent of spend | 537 of 3,029 sellers = 17.7% of BRL 13.4M item spend | `P/scorecard_sellers.csv` (cumulative spend); `findings.md` Q1; figure `01_pareto_spend.png` |
| Two single-source categories, under four percent of spend | computers (top seller 75%, HHI 5,796) and office furniture (64%, HHI 4,284), 3.7% of spend; spend-weighted HHI 788 | `P/category_concentration.csv` (material = at least 1% of spend); `findings.md` Q1 |
| Seventy-nine percent of late dispatches still arrived on time | 78.8% (customer late 21.2% vs 5.5% when the seller is on time) | `D/delay_matrix.csv`; `findings.md` Q3 |
| 12 days (on screen) | median slack between delivery and the estimated date | `findings.md` Q3 |
| Six weighted metrics | dispatch on time 35%, review (Bayesian) 30%, freight ratio 15%, lead time p90 10%, cancellation 5%, 1-2 star reviews 5% | `P/scorecard_parameters.csv`; `findings.md` Q5 |
| Six hundred thirty-three sellers within their category | 633 sellers with 30+ orders, percentiles within main category; 77.1% of spend | `P/scorecard_sellers.csv` (`eligible`); `findings.md` Q5 |
| The ranking holds under alternative weights | Spearman 0.95 to 0.97 against three alternative weightings; top 20 overlap 70% to 85% | `findings.md` Q5 (notebook 04) |
| Sixty priority sellers | 60 sellers in the Escalate quadrant and tier C, 14.7% of scored spend; main gap dispatch for 80% | `P/scorecard_sellers.csv` (`priority`); `findings.md` Q5 |
| Reliability, not cost | median freight ratio 18.2% for priority sellers vs 21.0% for all scored sellers | same |
| Seventy-eight percent vs ninety-five | median dispatch on time 77.7% vs 95.0% | same |

## What the video does not claim

- No realized savings or business impact: the output is a shortlist for review, and the end
  card states that no savings are claimed.
- No causes: all relationships are associations in observational data.
- Not procurement data: sellers are marketplace sellers read as suppliers; the scorecard covers
  sellers with 30+ orders (77.1% of spend), not the long tail.
