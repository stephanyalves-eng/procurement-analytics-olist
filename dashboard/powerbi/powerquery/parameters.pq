// Power Query parameter. DataRoot: absolute folder of the exported CSVs, e.g.
//   C:\path\to\olist-supplier-lens-planning\dashboard\data
// Build it with: python scripts/export_dashboard.py
"<REPO>\dashboard\data" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]
