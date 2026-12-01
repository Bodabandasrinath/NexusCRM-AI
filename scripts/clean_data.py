"""CLI runner for the automated CRM data cleaning pipeline."""

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.analytics.cleaning import run_cleaning_pipeline


if __name__ == "__main__":
    reports = run_cleaning_pipeline(
        raw_dir=PROJECT_ROOT / "data" / "raw",
        processed_dir=PROJECT_ROOT / "data" / "processed",
    )
    print(json.dumps(reports, indent=2))
