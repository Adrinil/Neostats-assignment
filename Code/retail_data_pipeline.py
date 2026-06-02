"""
Retail Sales Data Engineering Pipeline

This script ingests raw retail transaction CSV exports and a product dimension,
cleans and validates the records, masks PII, enriches transactions with product
metadata, calculates business KPIs, and writes curated datasets for reporting.

Expected folder layout when run from the project root:
    Data/raw/USECASE - Data Engineering.xlsx - PRODUCT DETAILS.csv
    Data/raw/USECASE - Data Engineering.xlsx - RETAIL DATA 1.csv
    Data/raw/USECASE - Data Engineering.xlsx - RETAIL DATA 2.csv

Outputs:
    Data/curated/retail_sales_curated.csv
    Data/curated/product_dim_clean.csv
    Data/curated/data_quality_summary.csv
    Data/aggregates/*.csv
"""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "Data" / "raw"
CURATED_DIR = PROJECT_ROOT / "Data" / "curated"
AGG_DIR = PROJECT_ROOT / "Data" / "aggregates"

PRODUCT_FILE = RAW_DIR / "USECASE - Data Engineering.xlsx - PRODUCT DETAILS.csv"
RETAIL_FILES = [
    RAW_DIR / "USECASE - Data Engineering.xlsx - RETAIL DATA 1.csv",
    RAW_DIR / "USECASE - Data Engineering.xlsx - RETAIL DATA 2.csv",
]

EXPECTED_TRANSACTION_COLUMNS = [
    "transaction_id",
    "customer_id",
    "customer_name",
    "product_id",
    "price",
    "product_name",
    "category",
    "purchase_location",
    "city",
    "transaction_date",
    "quantity",
    "payment_method",
    "discount",
    "email",
    "phone",
    "payment_status",
]


def configure_logging() -> None:
    """Configure console and file logging for pipeline observability."""
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "pipeline.log", mode="w", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def find_header_row(path: Path, first_column_name: str) -> int:
    """Find the row index containing the real CSV header."""
    preview = pd.read_csv(path, header=None, dtype=str, keep_default_na=False)
    matches = preview.index[preview.apply(lambda row: first_column_name in row.values, axis=1)]
    if matches.empty:
        raise ValueError(f"Could not find header row containing {first_column_name!r} in {path}")
    return int(matches[0])


def load_product_dim(path: Path) -> pd.DataFrame:
    """Load and standardize the product dimension table."""
    header_row = find_header_row(path, "product_id")
    product_dim = pd.read_csv(path, header=header_row)
    product_dim = product_dim.dropna(how="all")
    product_dim.columns = [str(col).strip().lower() for col in product_dim.columns]
    product_dim = product_dim[["product_id", "product_name", "category", "price"]]

    product_dim["product_id"] = pd.to_numeric(product_dim["product_id"], errors="coerce").astype("Int64")
    product_dim["standard_product_price"] = pd.to_numeric(product_dim["price"], errors="coerce")
    product_dim["product_name_standard"] = product_dim["product_name"].astype(str).str.strip().str.title()
    product_dim["category_standard"] = product_dim["category"].astype(str).str.strip().str.title()

    product_dim = product_dim.drop(columns=["product_name", "category", "price"])
    product_dim = product_dim.dropna(subset=["product_id"]).drop_duplicates("product_id")
    logging.info("Loaded product dimension: %s rows", len(product_dim))
    return product_dim


def load_retail_source(path: Path, source_system: str) -> pd.DataFrame:
    """Load one retail source CSV, handling title/blank rows before the header."""
    header_row = find_header_row(path, "transaction_id")
    df = pd.read_csv(path, header=header_row)
    df = df.dropna(how="all")
    df.columns = [str(col).strip().lower() for col in df.columns]
    missing = set(EXPECTED_TRANSACTION_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"{path.name} is missing expected columns: {sorted(missing)}")
    df = df[EXPECTED_TRANSACTION_COLUMNS]
    df["source_system"] = source_system
    logging.info("Loaded %s: %s rows", source_system, len(df))
    return df


def normalize_text(value: object, title_case: bool = True) -> object:
    """Trim whitespace and normalize repeated spaces for string fields."""
    if pd.isna(value):
        return value
    text = re.sub(r"\s+", " ", str(value).strip())
    return text.title() if title_case else text


def hash_value(value: object) -> object:
    """Hash PII with SHA-256 so records can still be grouped without exposing raw values."""
    if pd.isna(value) or str(value).strip() == "":
        return np.nan
    normalized = str(value).strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def mask_email(value: object) -> object:
    """Create a readable masked email for operational review without exposing the address."""
    if pd.isna(value) or "@" not in str(value):
        return np.nan
    local, domain = str(value).strip().split("@", 1)
    return f"{local[:2]}***@{domain.lower()}"


def mask_phone(value: object) -> object:
    """Mask phone numbers while retaining the final four digits."""
    digits = re.sub(r"\D", "", str(value)) if not pd.isna(value) else ""
    if not digits:
        return np.nan
    return f"******{digits[-4:]}"


def clean_transactions(raw_df: pd.DataFrame, product_dim: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply validation, standardization, enrichment, deduplication, and KPI columns."""
    df = raw_df.copy()
    initial_rows = len(df)

    for col in ["customer_name", "product_name", "category", "purchase_location", "city", "payment_method", "payment_status"]:
        df[col] = df[col].apply(normalize_text)
    df["email"] = df["email"].astype(str).str.strip().str.lower()

    numeric_columns = ["transaction_id", "customer_id", "product_id", "price", "quantity", "discount"]
    for col in numeric_columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["transaction_date"] = pd.to_datetime(df["transaction_date"], errors="coerce", dayfirst=False)
    df["quantity"] = df["quantity"].where(df["quantity"] > 0)
    df["discount"] = df["discount"].fillna(0).clip(lower=0, upper=1)

    df = df.merge(product_dim, how="left", on="product_id", validate="many_to_one")
    df["price_source"] = np.where(df["price"].notna(), "source", "product_dim_imputed")
    df["unit_price"] = df["price"].fillna(df["standard_product_price"])
    df["product_name_clean"] = df["product_name_standard"].fillna(df["product_name"])
    df["category_clean"] = df["category_standard"].fillna(df["category"])

    df["email_hash"] = df["email"].apply(hash_value)
    df["phone_hash"] = df["phone"].apply(hash_value)
    df["email_masked"] = df["email"].apply(mask_email)
    df["phone_masked"] = df["phone"].apply(mask_phone)

    duplicate_mask = df.duplicated(subset=["transaction_id"], keep="first")
    invalid_mask = (
        df["transaction_id"].isna()
        | df["product_id"].isna()
        | df["transaction_date"].isna()
        | df["quantity"].isna()
        | df["unit_price"].isna()
    )

    dq_summary = pd.DataFrame(
        [
            {"metric": "raw_rows", "value": initial_rows},
            {"metric": "duplicate_transaction_rows_removed", "value": int(duplicate_mask.sum())},
            {"metric": "invalid_rows_quarantined", "value": int((invalid_mask & ~duplicate_mask).sum())},
            {"metric": "missing_price_values_imputed_from_product_dim", "value": int((df["price"].isna() & df["unit_price"].notna()).sum())},
            {"metric": "rows_with_missing_product_dimension_match", "value": int(df["standard_product_price"].isna().sum())},
        ]
    )

    clean_df = df.loc[~duplicate_mask & ~invalid_mask].copy()
    clean_df["gross_revenue"] = clean_df["unit_price"] * clean_df["quantity"]
    clean_df["discount_amount"] = clean_df["gross_revenue"] * clean_df["discount"]
    clean_df["net_revenue"] = clean_df["gross_revenue"] - clean_df["discount_amount"]
    clean_df["order_month"] = clean_df["transaction_date"].dt.to_period("M").astype(str)
    clean_df["order_date"] = clean_df["transaction_date"].dt.date.astype(str)

    reporting_columns = [
        "transaction_id",
        "customer_id",
        "customer_name",
        "email_masked",
        "phone_masked",
        "email_hash",
        "phone_hash",
        "product_id",
        "product_name_clean",
        "category_clean",
        "purchase_location",
        "city",
        "order_date",
        "order_month",
        "quantity",
        "unit_price",
        "discount",
        "gross_revenue",
        "discount_amount",
        "net_revenue",
        "payment_method",
        "payment_status",
        "source_system",
        "price_source",
    ]
    clean_df = clean_df[reporting_columns].sort_values("transaction_id")
    logging.info("Cleaned transactions: %s curated rows", len(clean_df))
    return clean_df, dq_summary


def write_aggregates(clean_df: pd.DataFrame) -> None:
    """Create aggregation-ready KPI CSVs for BI consumption."""
    AGG_DIR.mkdir(parents=True, exist_ok=True)

    summary = pd.DataFrame(
        [
            {"kpi": "Total Revenue", "value": clean_df["net_revenue"].sum()},
            {"kpi": "Gross Revenue", "value": clean_df["gross_revenue"].sum()},
            {"kpi": "Total Transactions", "value": clean_df["transaction_id"].nunique()},
            {"kpi": "Units Sold", "value": clean_df["quantity"].sum()},
            {"kpi": "Average Order Value", "value": clean_df["net_revenue"].sum() / clean_df["transaction_id"].nunique()},
            {"kpi": "Distinct Customers", "value": clean_df["customer_id"].nunique()},
            {"kpi": "Discount Amount", "value": clean_df["discount_amount"].sum()},
        ]
    )
    summary.to_csv(AGG_DIR / "kpi_summary.csv", index=False)

    groupings = {
        "revenue_by_category.csv": "category_clean",
        "revenue_by_city.csv": "city",
        "revenue_by_product.csv": "product_name_clean",
        "revenue_by_month.csv": "order_month",
        "revenue_by_channel.csv": "purchase_location",
        "revenue_by_payment_status.csv": "payment_status",
    }
    for filename, column in groupings.items():
        agg = (
            clean_df.groupby(column, dropna=False)
            .agg(
                total_revenue=("net_revenue", "sum"),
                gross_revenue=("gross_revenue", "sum"),
                transactions=("transaction_id", "nunique"),
                units_sold=("quantity", "sum"),
                average_order_value=("net_revenue", "mean"),
            )
            .reset_index()
            .sort_values("total_revenue", ascending=False)
        )
        agg.to_csv(AGG_DIR / filename, index=False)


def main() -> None:
    configure_logging()
    CURATED_DIR.mkdir(parents=True, exist_ok=True)
    AGG_DIR.mkdir(parents=True, exist_ok=True)

    product_dim = load_product_dim(PRODUCT_FILE)
    raw_transactions = pd.concat(
        [load_retail_source(path, f"retail_data_{idx}") for idx, path in enumerate(RETAIL_FILES, start=1)],
        ignore_index=True,
    )

    clean_df, dq_summary = clean_transactions(raw_transactions, product_dim)
    clean_df.to_csv(CURATED_DIR / "retail_sales_curated.csv", index=False)
    product_dim.to_csv(CURATED_DIR / "product_dim_clean.csv", index=False)
    dq_summary.to_csv(CURATED_DIR / "data_quality_summary.csv", index=False)
    write_aggregates(clean_df)
    logging.info("Pipeline completed successfully. Outputs written under %s", PROJECT_ROOT / "Data")


if __name__ == "__main__":
    main()
