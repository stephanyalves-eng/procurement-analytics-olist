# Power BI dashboard: Olist Supplier Lens

**Live report:** [open in Power BI](https://app.powerbi.com/view?r=eyJrIjoiN2UxODU2YzQtNDk1ZS00MGEzLWJkNjItZjk4YWQ4M2RiYThhIiwidCI6ImQ2OTBkMjc5LTMyY2YtNDFhMi04NGI5LTVjYWNmNWQxZTNkOSJ9) (published to the web, no sign-in).

Seven pages: Home, Spend & Concentration, Dispatch & Delivery, Supplier Scorecard, Score Weights, Action Matrix and Methodology. Score Weights recomputes score, tiers and priority with six what-if sliders (calculated parameter tables, `parameters:` in model_spec.yaml); the Scorecard and Action Matrix pages keep the pipeline's default weights so they match the notebooks. Same generators, frame and theme as the P1 (should-cost) and P4 (mine-to-port) reports: `LAYOUT_STANDARD.md`, `tokens.json`. Nothing in the report is edited by hand.

| Part | Source | Generator |
|---|---|---|
| Data | `data/processed/*.csv` | `python scripts/export_dashboard.py` → `dashboard/data` |
| Tables, columns, relationships | `model/model_spec.yaml` | `build_powerquery.py`, `build_tmdl.py` |
| Measures | `dax/measures.dax` | `build_tmdl.py` |
| Pages and visuals | `report/pages.yaml` (Home in `build_chrome.py`) | `build_pages.py`, called by `build_tmdl.py` |
| Theme | `tokens.json` | `build_theme.py` |
| Home cover | `assets/olist-hero-source.png` (supplied by the author) | `build_cover.py` → `assets/brand/home-hero.jpg` |

## Build and open

```powershell
python scripts/export_dashboard.py
python dashboard/powerbi/build_cover.py
python dashboard/powerbi/build_theme.py
python dashboard/powerbi/build_powerquery.py
python dashboard/powerbi/build_tmdl.py --data-root "C:\dev\procurement-analytics-olist\dashboard\data"
```

Open `dashboard/powerbi/pbip/OlistSupplierLens.pbip` in Power BI Desktop and click **Refresh now** (twice if a banner says tables are incomplete). The `pbip/` folder is git-ignored. Expected values for the measures: `VALIDATION.md`.

## Screenshots

| | |
|---|---|
| ![Home](screenshots/01_home.jpg) | ![Spend & Concentration](screenshots/02_spend.jpg) |
| ![Dispatch & Delivery](screenshots/03_delivery.jpg) | ![Supplier Scorecard](screenshots/04_scorecard.jpg) |
| ![Score Weights](screenshots/05_weights.jpg) | ![Action Matrix](screenshots/06_action.jpg) |

Design and QA checks: [DESIGN_QA_CHECKLIST.md](DESIGN_QA_CHECKLIST.md).
