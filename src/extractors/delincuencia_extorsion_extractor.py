"""Extractor de víctimas de extorsión por municipio y día, fuente MinDefensa.

Fuente primaria: API Socrata de datos.gov.co, dataset "EXTORSIÓN" (id
`q2ib-t9am`), publicado por el Ministerio de Defensa Nacional con datos de
la Policía Nacional, licencia CC BY-SA 4.0. Confirmado en vivo el
2026-12-08: 133833 filas, 2003-01-01 a 2026-10-31, 133833 víctimas
(`cantidad` siempre "1": una fila = una víctima) en 1091 códigos de
municipio (1086 municipios reales: 5 filas traen un código de relleno
departamental "SIN ESTABLECER", ver abajo).

https://www.datos.gov.co/resource/q2ib-t9am

La fuente la define con el art. 244 del Código Penal (Ley 599 de 2000):
"el que constriña a otro a hacer, tolerar u omitir alguna cosa, con el
propósito de obtener provecho ilícito [...] para sí o para un tercero".
Se mide en víctimas.

Misma familia que `delincuencia_hurto_personas` y
`delincuencia_homicidios_transito` (`fecha_hecho`/`cod_depto`/`cod_muni`/
`cantidad`, códigos DIVIPOLA de 2 y 5 dígitos), y con el mismo esquema
exacto que `delincuencia_homicidios_transito`: ninguna dimensión además de
fecha y municipio. No hay versión DIPON de extorsión en datos.gov.co, así
que no hubo que elegir familia.

Las filas NO son únicas por `(fecha, municipio)`: son microdato (una fila
por víctima), 99812 combinaciones únicas de 133833 filas. Se agregan a una
fila por `(fecha, cod_mpio)` con `cantidad` sumada — sin perder víctimas,
mismo criterio que `delincuencia_homicidios_transito`.

Las filas sin municipio (código ausente o no numérico, como el
"SIN ESTABLECER" de hurto a personas, o un código de relleno
departamental terminado en "000": esta fuente trae `08000`, `47000`,
`54000`, `70000` y `95000`, todos con municipio "SIN ESTABLECER") se
excluyen y se cuentan en las `notes` de la metadata de staging.

Se invoca siempre como módulo, nunca como script suelto:
`python -m src.extractors.delincuencia_extorsion_extractor` desde la raíz
del repo. Ver `.claude/rules/extractors.md` §6.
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

DATASET_NAME = "delincuencia_extorsion"
SOURCE_URL = "https://www.datos.gov.co/resource/q2ib-t9am.json"
SOURCE_NAME = "MinDefensa / Policía Nacional — Extorsión (vía datos.gov.co)"

# 133833 filas conocidas (2026-12-08). Mismo patrón de paginado que hurto a
# personas: `$order=:id` explícito, Socrata no garantiza orden estable
# entre páginas sin esto.
PAGE_SIZE = 50_000
PAGE_TIMEOUT_SECONDS = 120
EXPECTED_MIN_ROWS = 120_000

REUSE_POLICY = ReusePolicy(
    status="open-attribution",
    license="CC BY-SA 4.0",
    license_url="https://www.datos.gov.co/resource/q2ib-t9am",
    attribution_required=True,
    redistribution_ok=True,
    summary=(
        "Datos oficiales del Ministerio de Defensa Nacional (fuente: Policía "
        "Nacional) publicados en datos.gov.co bajo CC BY-SA 4.0 (share-alike): "
        "redistribuir con atribución a MinDefensa y bajo la misma licencia. Ver "
        "docs/licenses/data_licenses.md."
    ),
)

# Qué cae a fallback: problemas de la FUENTE (red, HTTP 4xx/5xx tras
# reintentos, JSON con forma inesperada). Un bug de programación real debe
# reventar. Ver `.claude/rules/extractors.md` §1.
EXPECTED_FETCH_FAILURES: tuple[type[Exception], ...] = (
    RequestException,
    KeyError,
    ValueError,
    TypeError,
)

# Fallback mínimo para desarrollo offline / CI sin red. NUNCA se publica.
# Filas reales observadas en la fuente (2026-12-08): dos víctimas de Bogotá
# el mismo día (se suman), una fila con `cantidad` > 1 sintética para
# ejercitar la suma, la fila de relleno `08000` "SIN ESTABLECER" real y una
# "SIN ESTABLECER" no numérica sintética, para ejercitar las dos formas de
# exclusión también offline.
DELINCUENCIA_EXTORSION_FALLBACK_DATA: list[dict[str, Any]] = [
    {
        "fecha_hecho": "2026-10-31T00:00:00.000",
        "cod_depto": "19",
        "departamento": "CAUCA",
        "cod_muni": "19050",
        "municipio": "ARGELIA",
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2026-10-31T00:00:00.000",
        "cod_depto": "13",
        "departamento": "BOLIVAR",
        "cod_muni": "13001",
        "municipio": "CARTAGENA DE INDIAS",
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2026-10-19T00:00:00.000",
        "cod_depto": "11",
        "departamento": "BOGOTA D.C.",
        "cod_muni": "11001",
        "municipio": "BOGOTA D.C.",
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2026-10-19T00:00:00.000",
        "cod_depto": "11",
        "departamento": "BOGOTA D.C.",
        "cod_muni": "11001",
        "municipio": "BOGOTA D.C.",
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2024-05-10T00:00:00.000",
        "cod_depto": "76",
        "departamento": "VALLE",
        "cod_muni": "76001",
        "municipio": "CALI",
        "cantidad": "2",
    },
    {
        "fecha_hecho": "2003-01-01T00:00:00.000",
        "cod_depto": "05",
        "departamento": "ANTIOQUIA",
        "cod_muni": "05001",
        "municipio": "MEDELLIN",
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2003-01-01T00:00:00.000",
        "cod_depto": "50",
        "departamento": "META",
        "cod_muni": "50001",
        "municipio": "VILLAVICENCIO",
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2003-01-01T00:00:00.000",
        "cod_depto": "18",
        "departamento": "CAQUETA",
        "cod_muni": "18001",
        "municipio": "FLORENCIA",
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2004-01-16T00:00:00.000",
        "cod_depto": "08",
        "departamento": "ATLANTICO",
        "cod_muni": "08000",
        "municipio": "SIN ESTABLECER",
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2025-03-14T00:00:00.000",
        "cod_depto": "SIN ESTABLECER",
        "departamento": "SIN ESTABLECER",
        "cod_muni": "SIN ESTABLECER",
        "municipio": "SIN ESTABLECER",
        "cantidad": "1",
    },
]

_SOURCE_COLUMNS = [
    "fecha_hecho",
    "cod_depto",
    "departamento",
    "cod_muni",
    "municipio",
    "cantidad",
]

# Clave de agregación = clave primaria del dataset publicado.
PRIMARY_KEY = ["fecha", "cod_mpio"]

_OUTPUT_COLUMNS = [
    "fecha",
    "anio",
    "cod_dpto",
    "nombre_dpto",
    "cod_mpio",
    "nombre_mpio",
    "cantidad",
]

_SCHEMA = {
    "fecha": pl.Date,
    "anio": pl.Int64,
    "cod_dpto": pl.Utf8,
    "nombre_dpto": pl.Utf8,
    "cod_mpio": pl.Utf8,
    "nombre_mpio": pl.Utf8,
    "cantidad": pl.Int64,
}


def _most_frequent(values: pl.Expr) -> pl.Expr:
    """Valor más frecuente de un grupo; desempata por orden alfabético para
    que el resultado sea determinista entre builds."""
    return values.drop_nulls().mode().sort().first()


def _normalize(rows: list[dict[str, Any]]) -> tuple[pl.DataFrame, int, int, int]:
    """Devuelve (df, filas_sin_municipio, victimas_sin_municipio,
    filas_descartadas_por_parseo). Vectorizado con Polars, igual que el
    resto de `delincuencia_*`."""
    if not rows:
        return pl.DataFrame(schema=_SCHEMA), 0, 0, 0

    raw = pl.DataFrame(rows, schema=dict.fromkeys(_SOURCE_COLUMNS, pl.Utf8)).with_columns(
        pl.col("cod_muni").str.strip_chars().alias("_cod_muni"),
        pl.col("cod_depto").str.strip_chars().alias("_cod_depto"),
        pl.col("cantidad")
        .str.strip_chars()
        .cast(pl.Float64, strict=False)
        .cast(pl.Int64, strict=False)
        .alias("_cantidad"),
        # Socrata entrega `calendar_date` como '2026-10-31T00:00:00.000' —
        # siempre medianoche, solo la parte de fecha tiene sentido.
        pl.col("fecha_hecho")
        .str.strip_chars()
        .str.slice(0, 10)
        .str.strptime(pl.Date, "%Y-%m-%d", strict=False)
        .alias("_fecha"),
    )

    # Sin municipio: código ausente, no numérico ("SIN ESTABLECER" en otros
    # conjuntos de la misma familia) o de relleno departamental terminado en
    # "000" — esta fuente trae 5 (`08000`, `47000`, `54000`, `70000`,
    # `95000`, todos "SIN ESTABLECER", confirmado en vivo 2026-12-08);
    # ningún código DIVIPOLA de municipio termina en 000. Se detecta por
    # forma, no por literal.
    sin_municipio = (
        pl.col("_cod_muni").is_null()
        | ~pl.col("_cod_muni").str.contains(r"^\d{1,5}$")
        | pl.col("_cod_muni").str.zfill(5).str.ends_with("000")
    )
    excluded = raw.filter(sin_municipio)
    excluded_rows = excluded.height
    excluded_victims = int(excluded["_cantidad"].fill_null(0).sum())

    valid = raw.filter(~sin_municipio)
    parseable = (
        pl.col("_fecha").is_not_null()
        & pl.col("_cantidad").is_not_null()
        & pl.col("_cod_depto").str.contains(r"^\d{1,2}$").fill_null(False)
    )
    skipped = valid.filter(~parseable).height

    records = valid.filter(parseable).select(
        pl.col("_fecha").alias("fecha"),
        pl.col("_cod_depto").str.zfill(2).alias("cod_dpto"),
        pl.col("departamento").str.strip_chars().alias("nombre_dpto"),
        pl.col("_cod_muni").str.zfill(5).alias("cod_mpio"),
        pl.col("municipio").str.strip_chars().str.replace(r"\s*\(CT\)$", "").alias("nombre_mpio"),
        pl.col("_cantidad").alias("cantidad"),
    )

    # Un nombre por código (el más frecuente), no el de cada fila: mismo
    # criterio que el resto de `delincuencia_*`, para que un código tenga
    # siempre un único nombre en el dataset publicado.
    nombres_mpio = records.group_by("cod_mpio").agg(_most_frequent(pl.col("nombre_mpio")))
    nombres_dpto = records.group_by("cod_dpto").agg(_most_frequent(pl.col("nombre_dpto")))

    df = (
        records.group_by(["cod_dpto", *PRIMARY_KEY])
        .agg(pl.col("cantidad").sum())
        .join(nombres_mpio, on="cod_mpio", how="left")
        .join(nombres_dpto, on="cod_dpto", how="left")
        .with_columns(pl.col("fecha").dt.year().cast(pl.Int64).alias("anio"))
        .select(_OUTPUT_COLUMNS)
        .cast(_SCHEMA)  # type: ignore[arg-type]
        .sort(PRIMARY_KEY)
    )
    return df, excluded_rows, excluded_victims, skipped


def _fetch_all_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = get_json(
            SOURCE_URL,
            params={"$limit": PAGE_SIZE, "$offset": offset, "$order": ":id"},
            timeout=PAGE_TIMEOUT_SECONDS,
        )
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return rows


def _normalization_notes(excluded_rows: int, excluded_victims: int, skipped: int) -> list[str]:
    notes: list[str] = []
    if excluded_rows > 0:
        notes.append(
            f"{excluded_rows} filas ({excluded_victims} víctimas) excluidas por no "
            "tener municipio en la fuente (cod_muni ausente, no numérico o de relleno "
            "departamental terminado en 000); ver docs/datasets/delincuencia_extorsion.md."
        )
    if skipped > 0:
        notes.append(
            f"{skipped} filas se descartaron durante la normalización por faltarles "
            "un campo indispensable o no parsear (fecha_hecho/cod_depto/cantidad)."
        )
    return notes


class DelincuenciaExtorsionExtractor(BaseExtractor):
    @property
    def dataset_name(self) -> str:
        return DATASET_NAME

    def fetch(self, **kwargs: Any) -> ExtractionResult:
        notes: list[str] = []
        try:
            rows = _fetch_all_rows()
            if len(rows) < EXPECTED_MIN_ROWS:
                notes.append(
                    f"La fuente devolvió solo {len(rows)} filas, menos de las "
                    f"{EXPECTED_MIN_ROWS} esperadas como mínimo."
                )
            df, excluded_rows, excluded_victims, skipped = _normalize(rows)
            notes.extend(_normalization_notes(excluded_rows, excluded_victims, skipped))

            ensure_staging_directories()
            timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            raw_path = RAW_DIR / f"delincuencia_extorsion_{timestamp}.json"
            # Compacto (sin indent), mismo motivo que hurto a personas.
            raw_bytes = json.dumps(rows, ensure_ascii=False).encode("utf-8")
            write_raw_snapshot_atomic(raw_path, raw_bytes)

            return ExtractionResult(
                dataset=DATASET_NAME,
                dataframe=df,
                source_name=SOURCE_NAME,
                source_url=SOURCE_URL,
                source_mode="live",
                source_detail=(
                    f"Socrata API, dataset q2ib-t9am, paginado en bloques de {PAGE_SIZE} "
                    "ordenado por :id; filas repetidas agregadas por (fecha, municipio)"
                ),
                reuse_policy=REUSE_POLICY,
                raw_snapshot_path=str(raw_path.relative_to(ROOT_DIR)),
                snapshot_hash=compute_sha256(raw_bytes),
                notes=notes,
            )
        except EXPECTED_FETCH_FAILURES as exc:
            df, excluded_rows, excluded_victims, skipped = _normalize(
                DELINCUENCIA_EXTORSION_FALLBACK_DATA
            )
            return ExtractionResult(
                dataset=DATASET_NAME,
                dataframe=df,
                source_name=SOURCE_NAME,
                source_url=SOURCE_URL,
                source_mode="fallback",
                source_detail=f"fallback embebido tras fallo de fetch en vivo: {exc!r}",
                reuse_policy=REUSE_POLICY,
                notes=[
                    "source_mode=fallback: dataset de muestra para desarrollo offline, "
                    "NO se publica.",
                    *_normalization_notes(excluded_rows, excluded_victims, skipped),
                ],
            )

    def write_staging(self, result: ExtractionResult) -> Path:
        ensure_staging_directories()
        csv_path = STAGING_DIR / "delincuencia_extorsion.csv"
        metadata_path = STAGING_DIR / "delincuencia_extorsion.metadata.json"
        return write_staging_csv_atomic(
            result.dataframe, csv_path, metadata_path, result.to_staging_metadata()
        )


if __name__ == "__main__":
    extractor = DelincuenciaExtorsionExtractor()
    outcome = extractor.run()
    print(f"[{DATASET_NAME}] source_mode={outcome.source_mode} rows={outcome.dataframe.height}")
