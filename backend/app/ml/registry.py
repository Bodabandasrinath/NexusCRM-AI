"""Model versioning, joblib persistence, and ModelRegistry database management."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import joblib
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ml import ModelRegistry


def get_models_root() -> Path:
    root = Path(get_settings().MODELS_DIR)
    root.mkdir(parents=True, exist_ok=True)
    return root


def save_model_artifact(
    db: Session,
    *,
    model_obj: Any,
    domain_dir: str,
    model_name: str,
    model_type: str,
    algorithm: str,
    metrics: dict[str, Any],
    feature_names: list[str],
    training_rows: int,
    activate: bool = True,
    created_by_id: Optional[int] = None,
) -> ModelRegistry:
    """Serialize a trained ML pipeline/artifact via joblib and register it in PostgreSQL."""
    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S_%f")[:21]
    target_dir = get_models_root() / domain_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = target_dir / f"{model_name}_{algorithm}_{version}.joblib"

    joblib.dump(model_obj, artifact_path)

    if activate:
        db.execute(
            update(ModelRegistry)
            .where(ModelRegistry.model_name == model_name)
            .values(is_active=False)
        )

    record = ModelRegistry(
        model_name=model_name,
        model_type=model_type,
        algorithm=algorithm,
        version=version,
        artifact_path=str(artifact_path),
        metrics_json=metrics,
        feature_names_json=feature_names,
        training_rows=training_rows,
        is_active=activate,
        created_by_id=created_by_id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def get_active_model_record(db: Session, model_name: str) -> Optional[ModelRegistry]:
    """Fetch the currently active ModelRegistry entry for a named task."""
    return db.scalar(
        select(ModelRegistry)
        .where(ModelRegistry.model_name == model_name, ModelRegistry.is_active.is_(True))
        .order_by(ModelRegistry.trained_at.desc())
    )


def load_active_model(db: Session, model_name: str) -> tuple[ModelRegistry, Any]:
    """Load the serialized joblib artifact for the active version of model_name."""
    record = get_active_model_record(db, model_name)
    if record is None:
        raise FileNotFoundError(
            f"No active trained model found for '{model_name}'. Run training first."
        )
    artifact_file = Path(record.artifact_path)
    if not artifact_file.exists():
        raise FileNotFoundError(f"Model artifact file missing on disk: {artifact_file}")
    return record, joblib.load(artifact_file)


def activate_model_version(db: Session, model_id: int) -> ModelRegistry:
    """Promote a specific trained model version to active status."""
    record = db.get(ModelRegistry, model_id)
    if record is None:
        raise ValueError(f"ModelRegistry id={model_id} not found.")
    db.execute(
        update(ModelRegistry)
        .where(ModelRegistry.model_name == record.model_name)
        .values(is_active=False)
    )
    record.is_active = True
    db.commit()
    db.refresh(record)
    return record
