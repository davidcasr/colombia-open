#!/usr/bin/env python
"""Verifica el catálogo generado (`data/normalized/dataset_catalog.json`):
todos los datasets deben estar en status "ok". Con `--require-live`, además
rechaza cualquier dataset en `source_mode="fallback"` — ese es el gate que
usa CI antes de publicar (ver `.github/workflows/pipeline-check.yml`).

Cuando un dataset no está en `live`, imprime también el `source_detail` de su
`data/staging/{dataset}.metadata.json` — ahí el extractor deja la excepción
que lo hizo caer a fallback. Sin eso, el log de CI solo dice "fallback" y no
hay cómo saber si fue un timeout, un 4xx o un archivo corrupto.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT_DIR / "data" / "normalized" / "dataset_catalog.json"
STAGING_DIR = ROOT_DIR / "data" / "staging"


def staging_source_detail(dataset: str, staging_dir: Path | None = None) -> str | None:
    """`source_detail` del metadata.json de staging de `dataset`, o None si
    no existe o no se puede leer. Solo diagnóstico: nunca cambia el veredicto."""
    path = (staging_dir or STAGING_DIR) / f"{dataset}.metadata.json"
    try:
        detail = json.loads(path.read_text(encoding="utf-8")).get("source_detail")
    except (OSError, ValueError, AttributeError):
        return None
    return detail if isinstance(detail, str) and detail else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--require-live",
        action="store_true",
        help="Rechaza cualquier dataset con source_mode=fallback (gate de publicación)",
    )
    args = parser.parse_args()

    if not CATALOG_PATH.exists():
        print(f"No existe {CATALOG_PATH}. Corre `make build` primero.", file=sys.stderr)
        return 1

    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    datasets = catalog.get("datasets", [])
    if not datasets:
        print("El catálogo no tiene datasets.", file=sys.stderr)
        return 1

    had_errors = False
    for entry in datasets:
        name = entry["dataset"]
        status = entry.get("validation_status")
        source_mode = entry.get("source_mode")
        if status != "ok":
            print(f"[ERROR] {name}: validation_status={status}")
            for error in entry.get("errors", []):
                print(f"    error: {error}")
            had_errors = True
        elif args.require_live and source_mode != "live":
            print(f"[ERROR] {name}: source_mode={source_mode}, se requiere 'live' para publicar")
            detail = staging_source_detail(name)
            if detail is not None:
                print(f"    source_detail: {detail}")
            had_errors = True
        else:
            print(f"[OK] {name}: status=ok source_mode={source_mode}")

    return 1 if had_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
