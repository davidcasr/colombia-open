"""Extractor del talento humano en salud por municipio y año, a partir del
Registro Único Nacional del Talento Humano en Salud (RETHUS), fuente
Ministerio de Salud y Protección Social (MinSalud).

Fuente primaria: API Socrata de datos.gov.co, dataset "Registro Único
Nacional del Talento Humano en Salud - Rethus"
(https://www.datos.gov.co/resource/my8c-6xkk.json). Licencia CC BY-SA 4.0,
atribución MinSalud. Confirmado en vivo el 2026-12-30: 267812 filas ya
agregadas por (año, perfil profesional, municipio de residencia), 2011-2025,
con `numeroregistros` como conteo.

**La serie cambió después de v0.20.0.** El 2026-12-29 MinSalud republicó
este mismo recurso con otra estructura: desaparecieron `origentitulo` y
`tipoinstitucion`, y `numeroregistros` pasó de parecer los registros nuevos
de cada año a parecer el personal existente en cada año. Por eso la columna
del año se llama `anio` y ya no `anio_registro`: el código escrito para la
serie anterior falla en vez de dar resultados equivocados (issue #65). Ver
`docs/datasets/rethus.md`.

Particularidades de la fuente:

- `codigo_divipola_municipio` llega sin el cero inicial en Antioquia y
  Atlántico ("5001" para Medellín): se restaura a 5 dígitos. La fuente no
  trae código de departamento; son los 2 primeros dígitos del municipal.
- 17 filas tienen `numeroregistros` 0. Se conservan tal cual: la fuente
  describe la cifra como una estimación.

Se invoca siempre como módulo, nunca como script suelto:
`python -m src.extractors.rethus_extractor` desde la raíz del
repo. Ver `.claude/rules/extractors.md` §6.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl
from requests import RequestException

from src.extractors.base import (
    RAW_DIR,
    ROOT_DIR,
    STAGING_DIR,
    BaseExtractor,
    ExtractionResult,
    ReusePolicy,
    compute_sha256,
    ensure_staging_directories,
    write_raw_snapshot_atomic,
    write_staging_csv_atomic,
)
from src.extractors.http_utils import get_json

DATASET_NAME = "rethus"
SOURCE_URL = "https://www.datos.gov.co/resource/my8c-6xkk.json"
SOURCE_NAME = (
    "Ministerio de Salud y Protección Social (MinSalud) — Registro Único "
    "Nacional del Talento Humano en Salud (RETHUS), agregado (vía datos.gov.co)"
)

# `$order=:id` explícito: Socrata no garantiza un orden estable entre
# páginas sin él, y una página podría repetir u omitir filas.
PAGE_SIZE = 50_000
PAGE_TIMEOUT_SECONDS = 60

SOURCE_COLUMNS = [
    "ano_inscripcion",
    "tipo_programa",
    "perfil_profesional",
    "codigo_perfil",
    "codigo_divipola_municipio",
    "departamentoresidencia",
    "municipioresidencia",
    "numeroregistros",
]

# Hoy no se descarta ninguna fila. Por encima de esta fracción ya no son
# filas sueltas defectuosas: cambió el formato de alguna columna.
MAX_SKIPPED_FRACTION = 0.01

REUSE_POLICY = ReusePolicy(
    status="open-attribution",
    license="CC BY-SA 4.0",
    license_url="https://www.datos.gov.co/resource/my8c-6xkk",
    attribution_required=True,
    redistribution_ok=True,
    summary=(
        "Datos oficiales del Ministerio de Salud y Protección Social "
        "(MinSalud) publicados en datos.gov.co bajo CC BY-SA 4.0 "
        "(share-alike): redistribuir con atribución a MinSalud y bajo la "
        "misma licencia. Ver docs/licenses/data_licenses.md."
    ),
)

# Qué cae a fallback: problemas de la FUENTE (red caída, HTTP 4xx/5xx tras
# reintentos, JSON con forma inesperada, o un valor que es una lista u objeto:
# ComputeError de Polars). Un bug de programación real debe
# reventar. Ver `.claude/rules/extractors.md` §1.
EXPECTED_FETCH_FAILURES: tuple[type[Exception], ...] = (
    RequestException,
    KeyError,
    ValueError,
    TypeError,
    pl.exceptions.ComputeError,
)


def _sample_row(
    *,
    cod_mpio: str,
    dpto: str,
    mpio: str,
    registros: str,
    anio: str = "2025",
    programa: str = "UNIVERSITARIA",
    cod_perfil: str = "P07",
    perfil: str = "MEDICINA",
) -> dict[str, Any]:
    return {
        "ano_inscripcion": anio,
        "tipo_programa": programa,
        "perfil_profesional": perfil,
        "codigo_perfil": cod_perfil,
        "codigo_divipola_municipio": cod_mpio,
        "departamentoresidencia": dpto,
        "municipioresidencia": mpio,
        "numeroregistros": registros,
    }


# Fallback mínimo para desarrollo offline / CI sin red. NUNCA se publica.
# Filas reales observadas en la fuente (2026-12-30), con códigos de municipio
# sin cero inicial y una fila con 0 registros. Sin más datos, la fila es de
# Medicina en 2025.
RETHUS_FALLBACK_DATA: list[dict[str, Any]] = [
    _sample_row(cod_mpio="5001", dpto="Antioquia", mpio="Medellín", registros="16475"),
    _sample_row(cod_mpio="8001", dpto="Atlántico", mpio="Barranquilla", registros="8508"),
    _sample_row(cod_mpio="11001", dpto="Bogotá, D.C.", mpio="Bogotá, D.C.", registros="36755"),
    _sample_row(cod_mpio="76001", dpto="Valle del Cauca", mpio="Cali", registros="11658"),
    _sample_row(
        cod_mpio="11001",
        dpto="Bogotá, D.C.",
        mpio="Bogotá, D.C.",
        registros="31",
        programa="DOCTORADO",
        cod_perfil="DA99",
        perfil="DOCTORADO",
    ),
    _sample_row(
        cod_mpio="5120",
        dpto="Antioquia",
        mpio="Cáceres",
        registros="53",
        anio="2020",
        programa="AUXILIAR",
        cod_perfil="A02",
        perfil="AUXILIAR EN ENFERMERÍA",
    ),
    _sample_row(
        cod_mpio="76001",
        dpto="Valle del Cauca",
        mpio="Cali",
        registros="131",
        anio="2011",
        programa="MAESTRÍA",
        cod_perfil="MA99",
        perfil="MAESTRÍA",
    ),
    _sample_row(
        cod_mpio="19001",
        dpto="Cauca",
        mpio="Popayán",
        registros="0",
        anio="2015",
        programa="TECNOLOGÍA",
        cod_perfil="T11",
        perfil="TECNOLOGÍA EN PROMOCIÓN DE LA SALUD",
    ),
]

_SCHEMA = {
    "cod_dpto": pl.Utf8,
    "nombre_dpto": pl.Utf8,
    "cod_mpio": pl.Utf8,
    "nombre_mpio": pl.Utf8,
    "tipo_programa": pl.Utf8,
    "cod_perfil": pl.Utf8,
    "perfil_profesional": pl.Utf8,
    "anio": pl.Int32,
    "numero_registros": pl.Int64,
}


def _check_columns(rows: list[dict[str, Any]]) -> None:
    """Lanza ValueError si la fuente ya no trae las columnas esperadas.

    Mira la unión de claves de todas las filas, no cada fila: Socrata omite
    las claves nulas, así que una ausencia aislada no es cambio de esquema.
    Sin esto, Polars rellena la columna con nulos y el dataset queda en 0
    filas con `source_mode="live"` (issue #65)."""
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("la fuente no devolvió una lista de registros")
    if not rows:
        raise ValueError("la fuente devolvió 0 filas")
    observed = set().union(*rows)
    missing = [column for column in SOURCE_COLUMNS if column not in observed]
    if missing:
        raise ValueError(f"la fuente cambió de esquema, faltan columnas: {', '.join(missing)}")


def _normalize(rows: list[dict[str, Any]]) -> tuple[pl.DataFrame, int]:
    """Devuelve (df, filas_descartadas_por_parseo)."""
    if not rows:
        return pl.DataFrame(schema=_SCHEMA), 0

    raw = pl.DataFrame(rows, schema=dict.fromkeys(SOURCE_COLUMNS, pl.Utf8))
    text = {
        "nombre_dpto": "departamentoresidencia",
        "nombre_mpio": "municipioresidencia",
        "tipo_programa": "tipo_programa",
        "cod_perfil": "codigo_perfil",
        "perfil_profesional": "perfil_profesional",
    }
    parsed = raw.select(
        # Solo 4 o 5 dígitos: cualquier otra cosa queda nula y se descarta,
        # en vez de rellenarse con ceros hasta parecer un código válido.
        pl.col("codigo_divipola_municipio")
        .str.extract(r"^\s*(\d{4,5})\s*$", 1)
        .str.zfill(5)
        .alias("cod_mpio"),
        *(pl.col(source).str.strip_chars().alias(target) for target, source in text.items()),
        # Sin strip_chars, " 53 " no se puede convertir y la fila se descarta.
        pl.col("ano_inscripcion").str.strip_chars().cast(pl.Int32, strict=False).alias("anio"),
        pl.col("numeroregistros")
        .str.strip_chars()
        .cast(pl.Int64, strict=False)
        .alias("numero_registros"),
    ).with_columns(pl.col("cod_mpio").str.slice(0, 2).alias("cod_dpto"))

    records = parsed.drop_nulls().select(list(_SCHEMA))
    return records, raw.height - records.height


def _fetch_all_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = get_json(
            SOURCE_URL,
            params={"$limit": PAGE_SIZE, "$offset": offset, "$order": ":id"},
            timeout=PAGE_TIMEOUT_SECONDS,
        )
        if not isinstance(page, list):
            raise ValueError("la fuente no devolvió una lista de registros")
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return rows


class RethusExtractor(BaseExtractor):
    @property
    def dataset_name(self) -> str:
        return DATASET_NAME

    def fetch(self, **kwargs: Any) -> ExtractionResult:
        notes: list[str] = []
        raw_path: Path | None = None
        try:
            rows = _fetch_all_rows()

            # Antes de validar: si la fuente cambió, el crudo es la evidencia.
            ensure_staging_directories()
            timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            snapshot_path = RAW_DIR / f"{DATASET_NAME}_{timestamp}.json"
            raw_bytes = json.dumps(rows, ensure_ascii=False).encode("utf-8")
            write_raw_snapshot_atomic(snapshot_path, raw_bytes)
            raw_path = snapshot_path

            _check_columns(rows)
            df, skipped = _normalize(rows)
            if skipped > len(rows) * MAX_SKIPPED_FRACTION:
                raise ValueError(
                    f"la fuente cambió de formato: {skipped} de {len(rows)} filas no parsean"
                )
            if skipped > 0:
                notes.append(
                    f"{skipped} filas se descartaron durante la normalización "
                    "por faltarles un campo indispensable o no parsear."
                )

            return ExtractionResult(
                dataset=DATASET_NAME,
                dataframe=df,
                source_name=SOURCE_NAME,
                source_url=SOURCE_URL,
                source_mode="live",
                source_detail=(
                    f"Socrata API, dataset my8c-6xkk, paginado en bloques de {PAGE_SIZE} "
                    "ordenado por :id"
                ),
                reuse_policy=REUSE_POLICY,
                raw_snapshot_path=str(raw_path.relative_to(ROOT_DIR)),
                snapshot_hash=compute_sha256(raw_bytes),
                notes=notes,
            )
        except EXPECTED_FETCH_FAILURES as exc:
            df, _skipped = _normalize(RETHUS_FALLBACK_DATA)
            fallback_notes = [
                "source_mode=fallback: dataset de muestra para desarrollo offline, NO se publica."
            ]
            if raw_path is not None:
                fallback_notes.append(
                    "La respuesta rechazada de la fuente quedó en "
                    f"{raw_path.relative_to(ROOT_DIR)} (no es el origen de esta muestra)."
                )
            return ExtractionResult(
                dataset=DATASET_NAME,
                dataframe=df,
                source_name=SOURCE_NAME,
                source_url=SOURCE_URL,
                source_mode="fallback",
                source_detail=f"fallback embebido tras fallo de fetch en vivo: {exc!r}",
                reuse_policy=REUSE_POLICY,
                notes=fallback_notes,
            )

    def write_staging(self, result: ExtractionResult) -> Path:
        ensure_staging_directories()
        csv_path = STAGING_DIR / f"{DATASET_NAME}.csv"
        metadata_path = STAGING_DIR / f"{DATASET_NAME}.metadata.json"
        return write_staging_csv_atomic(
            result.dataframe, csv_path, metadata_path, result.to_staging_metadata()
        )


if __name__ == "__main__":
    extractor = RethusExtractor()
    outcome = extractor.run()
    print(f"[{DATASET_NAME}] source_mode={outcome.source_mode} rows={outcome.dataframe.height}")
