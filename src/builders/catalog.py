"""Genera el catálogo runtime (`data/normalized/dataset_catalog.json`).

Este es el único archivo que lee la librería pública (`colombia_open.core`).
Fusiona el registro estático (`data/registry/datasets.json`) con la metadata
de extracción y el resultado de validación de cada dataset.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import UTC, datetime
from typing import Any

from src.registry import DatasetSpec
from src.validation import ValidationResult

from ._shared import CATALOG_PATH, ensure_normalized_dir


def write_dataset_catalog(entries: list[dict[str, Any]]) -> None:
    ensure_normalized_dir()
    catalog = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "datasets": entries,
    }
    data = json.dumps(catalog, ensure_ascii=False, indent=2, default=str)
    # Atómico: `--only` vuelve a leer este archivo, así que una escritura
    # interrumpida no puede dejarlo a medias.
    fd, tmp_path = tempfile.mkstemp(
        dir=str(CATALOG_PATH.parent), prefix=f".{CATALOG_PATH.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(data)
        os.replace(tmp_path, CATALOG_PATH)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def read_dataset_catalog() -> list[dict[str, Any]]:
    """Entradas del catálogo ya escrito; vacío si todavía no existe."""
    if not CATALOG_PATH.exists():
        return []
    entries: list[dict[str, Any]] = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))["datasets"]

    return entries


def merge_catalog_entries(
    current: list[dict[str, Any]],
    updated: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Reemplaza en su lugar las entradas de `updated` y agrega al final las nuevas."""
    merged = {entry["dataset"]: entry for entry in current}
    merged.update({entry["dataset"]: entry for entry in updated})

    return list(merged.values())


def build_catalog_entry(
    *,
    spec: DatasetSpec,
    extraction_metadata: dict[str, Any],
    validation_result: ValidationResult,
) -> dict[str, Any]:
    return {
        "dataset": spec.dataset,
        "description": spec.description,
        "source_name": extraction_metadata.get("source_name", spec.source_name),
        "source_url": extraction_metadata.get("source_url"),
        "source_mode": extraction_metadata.get("source_mode"),
        "refreshed_at_utc": extraction_metadata.get("refreshed_at_utc"),
        "update_frequency": spec.update_frequency,
        "update_frequency_source": spec.update_frequency_source,
        "record_count": validation_result.record_count,
        "join_keys": spec.join_keys,
        "reuse_policy": extraction_metadata.get("reuse_policy"),
        "validation_status": validation_result.status,
        "errors": validation_result.errors,
        "warnings": validation_result.warnings,
        "usage_examples": spec.usage_examples,
        "outputs": spec.outputs,
        "documentation": spec.documentation,
    }
