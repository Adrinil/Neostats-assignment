# Retail Sales Data Engineering Solution

This repository-style submission contains a complete local data engineering pipeline for the ABC Retail Solutions use case.

## Folder Structure

- `Code/retail_data_pipeline.py`: Ingestion, cleaning, validation, PII masking, transformation, enrichment, and aggregation pipeline.
- `Data/raw/`: Provided source CSV exports.
- `Data/curated/`: Cleaned reporting-ready transaction fact table, product dimension, and data quality summary.
- `Data/aggregates/`: KPI and business aggregate CSVs for validation and BI reporting.
- `Documentation/`: Word documentation covering architecture, data flow, data model, assumptions, cleaning logic, and insights.
- `Power BI/`: DAX measures, report blueprint, and dashboard screenshot/reference image.

## How to Run

From the project root:

```bash
python Code/retail_data_pipeline.py
```

The script writes curated data and aggregate KPI files under `Data/`.

## Notes

The assessment requests a Power BI `.pbix` file. This environment does not include Power BI Desktop, so the Power BI folder includes everything needed to build the `.pbix`: curated data, model guidance, report page blueprint, DAX measures, and a dashboard screenshot/reference.
