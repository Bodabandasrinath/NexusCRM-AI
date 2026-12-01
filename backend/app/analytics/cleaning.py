"""Automated data cleaning pipeline transforming raw CSV/CRM datasets into processed datasets."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

STANDARD_INDUSTRIES = {
    "technology": "Technology",
    "tech": "Technology",
    "fintech": "FinTech",
    "healthcare": "Healthcare",
    "e-commerce": "E-Commerce",
    "ecommerce": "E-Commerce",
    "manufacturing": "Manufacturing",
    "logistics": "Logistics",
    "education": "Education",
}


@dataclass
class CleaningReport:
    dataset_name: str
    raw_rows: int
    duplicates_removed: int
    invalid_records_removed: int
    missing_values_before: int
    missing_values_after: int
    outliers_capped: int
    processed_rows: int
    output_path: str


def clean_customers_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean raw customer dataset: deduplicate, standardize categories, impute missing, cap revenue outliers."""
    raw_rows = len(df)
    missing_before = int(df.isna().sum().sum())

    cleaned = df.copy()
    cleaned = cleaned.drop_duplicates(subset=["customer_code"], keep="first")
    duplicates_removed = raw_rows - len(cleaned)

    # Remove invalid records without customer_code or name
    valid_mask = cleaned["customer_code"].notna() & cleaned["name"].notna()
    invalid_removed = int((~valid_mask).sum())
    cleaned = cleaned.loc[valid_mask].copy()

    # Standardize categorical fields
    if "industry" in cleaned.columns:
        cleaned["industry"] = (
            cleaned["industry"]
            .fillna("Unknown")
            .astype(str)
            .str.strip()
            .str.lower()
            .map(lambda v: STANDARD_INDUSTRIES.get(v, v.title()))
        )

    # Impute missing text fields safely
    if "email" in cleaned.columns:
        cleaned["email"] = cleaned["email"].fillna("missing@unknown.crm").astype(str).str.strip().str.lower()
    if "phone" in cleaned.columns:
        cleaned["phone"] = cleaned["phone"].fillna("Unknown")
    if "location" in cleaned.columns:
        cleaned["location"] = cleaned["location"].fillna("Unknown")

    # IQR outlier capping on total_revenue (retain normalized z-score column separately)
    outliers_capped = 0
    if "total_revenue" in cleaned.columns and len(cleaned) > 0:
        rev = pd.to_numeric(cleaned["total_revenue"], errors="coerce").fillna(0.0)
        q1, q3 = rev.quantile(0.25), rev.quantile(0.75)
        iqr = q3 - q1
        upper = q3 + 3.0 * iqr if iqr > 0 else rev.max()
        outliers_capped = int((rev > upper).sum())
        cleaned["total_revenue_capped"] = np.clip(rev, 0.0, upper)
        std = cleaned["total_revenue_capped"].std(ddof=0)
        cleaned["total_revenue_zscore"] = (
            (cleaned["total_revenue_capped"] - cleaned["total_revenue_capped"].mean()) / std
            if std > 0
            else 0.0
        )

    missing_after = int(cleaned.isna().sum().sum())
    return cleaned, {
        "raw_rows": raw_rows,
        "duplicates_removed": duplicates_removed,
        "invalid_records_removed": invalid_removed,
        "missing_values_before": missing_before,
        "missing_values_after": missing_after,
        "outliers_capped": outliers_capped,
        "processed_rows": len(cleaned),
    }


def clean_leads_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean raw leads dataset: deduplicate, standardize strings, median-impute budget by industry."""
    raw_rows = len(df)
    missing_before = int(df.isna().sum().sum())

    cleaned = df.copy()
    cleaned = cleaned.drop_duplicates(subset=["lead_code"], keep="first")
    duplicates_removed = raw_rows - len(cleaned)

    valid_mask = cleaned["lead_code"].notna() & cleaned["full_name"].notna()
    invalid_removed = int((~valid_mask).sum())
    cleaned = cleaned.loc[valid_mask].copy()

    if "industry" in cleaned.columns:
        cleaned["industry"] = (
            cleaned["industry"]
            .fillna("Unknown")
            .astype(str)
            .str.strip()
            .str.lower()
            .map(lambda v: STANDARD_INDUSTRIES.get(v, v.title()))
        )
    if "email" in cleaned.columns:
        cleaned["email"] = cleaned["email"].fillna("unknown@lead.crm").astype(str).str.strip().str.lower()

    outliers_capped = 0
    if "budget" in cleaned.columns:
        budget = pd.to_numeric(cleaned["budget"], errors="coerce")
        if "industry" in cleaned.columns:
            cleaned["budget"] = budget.fillna(budget.groupby(cleaned["industry"]).transform("median"))
        cleaned["budget"] = cleaned["budget"].fillna(float(budget.median()) if budget.notna().any() else 5000.0)
        q1, q3 = cleaned["budget"].quantile(0.25), cleaned["budget"].quantile(0.75)
        iqr = q3 - q1
        upper = q3 + 3.0 * iqr if iqr > 0 else cleaned["budget"].max()
        outliers_capped = int((cleaned["budget"] > upper).sum())
        cleaned["budget_winsorized"] = np.clip(cleaned["budget"], 0.0, upper)

    missing_after = int(cleaned.isna().sum().sum())
    return cleaned, {
        "raw_rows": raw_rows,
        "duplicates_removed": duplicates_removed,
        "invalid_records_removed": invalid_removed,
        "missing_values_before": missing_before,
        "missing_values_after": missing_after,
        "outliers_capped": outliers_capped,
        "processed_rows": len(cleaned),
    }


def run_cleaning_pipeline(raw_dir: Path, processed_dir: Path) -> list[dict[str, Any]]:
    """Process all raw CSV exports into data/processed/ and return quality reports."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    reports: list[dict[str, Any]] = []

    cust_raw = raw_dir / "customers_raw.csv"
    if cust_raw.exists():
        df_c = pd.read_csv(cust_raw)
        clean_c, stats_c = clean_customers_dataframe(df_c)
        out_c = processed_dir / "customers_clean.csv"
        clean_c.to_csv(out_c, index=False)
        reports.append(asdict(CleaningReport(dataset_name="customers", output_path=str(out_c), **stats_c)))

    lead_raw = raw_dir / "leads_raw.csv"
    if lead_raw.exists():
        df_l = pd.read_csv(lead_raw)
        clean_l, stats_l = clean_leads_dataframe(df_l)
        out_l = processed_dir / "leads_clean.csv"
        clean_l.to_csv(out_l, index=False)
        reports.append(asdict(CleaningReport(dataset_name="leads", output_path=str(out_l), **stats_l)))

    tx_raw = raw_dir / "transactions_raw.csv"
    if tx_raw.exists():
        df_t = pd.read_csv(tx_raw)
        raw_rows = len(df_t)
        missing_before = int(df_t.isna().sum().sum())
        clean_t = df_t.drop_duplicates(subset=["transaction_code"], keep="first").copy()
        dups = raw_rows - len(clean_t)
        valid = clean_t["amount"].notna() & (pd.to_numeric(clean_t["amount"], errors="coerce") >= 0)
        invalid = int((~valid).sum())
        clean_t = clean_t.loc[valid].copy()
        clean_t["payment_method"] = clean_t["payment_method"].fillna("Unknown")
        out_t = processed_dir / "transactions_clean.csv"
        clean_t.to_csv(out_t, index=False)
        reports.append(
            asdict(
                CleaningReport(
                    dataset_name="transactions",
                    raw_rows=raw_rows,
                    duplicates_removed=dups,
                    invalid_records_removed=invalid,
                    missing_values_before=missing_before,
                    missing_values_after=int(clean_t.isna().sum().sum()),
                    outliers_capped=0,
                    processed_rows=len(clean_t),
                    output_path=str(out_t),
                )
            )
        )

    return reports
