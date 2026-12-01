"""Inspect and report evaluation metrics from all registered ML models."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import build_engine
from app.models.ml import ModelRegistry


def evaluate_registry(database_url: str | None = None) -> list[dict]:
    eng = build_engine(database_url)
    with Session(eng) as db:
        rows = db.scalars(select(ModelRegistry).order_by(ModelRegistry.model_name, ModelRegistry.trained_at.desc())).all()
        report = [
            {
                "model_name": r.model_name,
                "algorithm": r.algorithm,
                "version": r.version,
                "is_active": r.is_active,
                "training_rows": r.training_rows,
                "metrics": r.metrics_json,
            }
            for r in rows
        ]
    eng.dispose()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Print evaluation metrics for all trained models.")
    parser.add_argument("--database-url", type=str, default=None)
    args = parser.parse_args()
    print(json.dumps(evaluate_registry(database_url=args.database_url), indent=2))
