"""Extractor de víctimas de secuestro por municipio, día y tipo, fuente MinDefensa.

Fuente primaria: API Socrata de datos.gov.co, dataset "SECUESTRO" (id
`d7zw-hpf4`), publicado por el Ministerio de Defensa Nacional con datos de
la Policía Nacional, licencia CC BY-SA 4.0. Confirmado en vivo el
2026-12-10: 10493 filas, 2003-01-01 a 2026-10-30, 10923 víctimas en 841
códigos de municipio (837 municipios reales: 6 filas traen un código de
relleno departamental "SIN ESTABLECER", ver abajo).

https://www.datos.gov.co/resource/d7zw-hpf4

La fuente lo describe como "el total del número de casos y la relación de
víctimas de secuestro simple y de secuestro extorsivo". `tipo_delito`
distingue los dos artículos del Código Penal (Ley 599 de 2000):
"ARTICULO 168. SECUESTRO SIMPLE" y "ARTICULO 169. SECUESTRO EXTORSIVO". Se
conserva tal cual (recortado), como `caracterizacion` en homicidios: no se
mapea a un código propio para no romper si la fuente agrega otro artículo.
Se mide en víctimas.

Misma familia que `delincuencia_hurto_personas` y `delincuencia_extorsion`
(`fecha_hecho`/`cod_depto`/`cod_muni`/`cantidad`, códigos DIVIPOLA de 2 y
5 dígitos), con una dimensión más: `tipo_delito`. No hay versión DIPON de
secuestro en datos.gov.co, así que no hubo que elegir familia.

Las filas NO son únicas por `(fecha, municipio, tipo_delito)`: son casi
microdato (8215 combinaciones únicas de 10493 filas; `cantidad` es 1 en
10278 filas y llega a 28 en una). Se agregan a una fila por
`(fecha, cod_mpio, tipo_delito)` con `cantidad` sumada — sin perder
víctimas, mismo criterio que el resto de `delincuencia_*`.

Las filas sin municipio (código ausente o no numérico, como el
"SIN ESTABLECER" de hurto a personas, o un código de relleno
departamental terminado en "000": esta fuente trae `41000`, `50000`,
`70000` y `95000`, todos con municipio "SIN ESTABLECER" y de 2003) se
excluyen y se cuentan en las `notes` de la metadata de staging.

Se invoca siempre como módulo, nunca como script suelto:
`python -m src.extractors.delincuencia_secuestro_extractor` desde la raíz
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

DATASET_NAME = "delincuencia_secuestro"
SOURCE_URL = "https://www.datos.gov.co/resource/d7zw-hpf4.json"
SOURCE_NAME = "MinDefensa / Policía Nacional — Secuestro (vía datos.gov.co)"

# 10493 filas conocidas (2026-12-10): cabe en una página, pero se pagina
# igual que el resto de la familia por si crece. `$order=:id` explícito,
# Socrata no garantiza orden estable entre páginas sin esto.
PAGE_SIZE = 50_000
PAGE_TIMEOUT_SECONDS = 120
EXPECTED_MIN_ROWS = 9_500

REUSE_POLICY = ReusePolicy(
    status="open-attribution",
    license="CC BY-SA 4.0",
    license_url="https://www.datos.gov.co/resource/d7zw-hpf4",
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

_SIMPLE = "ARTICULO 168. SECUESTRO SIMPLE"
_EXTORSIVO = "ARTICULO 169. SECUESTRO EXTORSIVO"

# Fallback mínimo para desarrollo offline / CI sin red. NUNCA se publica.
# Las 9 primeras filas son reales, copiadas del snapshot crudo del
# 2026-12-10: dos víctimas de Bogotá el mismo día y tipo (se suman),
# Santander de Quilichao el mismo día con los dos tipos (no se suman: otro
# tipo), dos filas con `cantidad` > 1 (El Tambo 28, Tame 15) y la fila de
# relleno `95000` "SIN ESTABLECER". La última es sintética: un
# "SIN ESTABLECER" no numérico, para ejercitar las dos formas de exclusión
# también offline.
DELINCUENCIA_SECUESTRO_FALLBACK_DATA: list[dict[str, Any]] = [
    {
        "fecha_hecho": "2026-10-30T00:00:00.000",
        "cod_depto": "11",
        "departamento": "BOGOTA D.C.",
        "cod_muni": "11001",
        "municipio": "BOGOTA D.C.",
        "tipo_delito": _EXTORSIVO,
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2026-10-30T00:00:00.000",
        "cod_depto": "11",
        "departamento": "BOGOTA D.C.",
        "cod_muni": "11001",
        "municipio": "BOGOTA D.C.",
        "tipo_delito": _EXTORSIVO,
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2025-09-07T00:00:00.000",
        "cod_depto": "19",
        "departamento": "CAUCA",
        "cod_muni": "19256",
        "municipio": "EL TAMBO",
        "tipo_delito": _EXTORSIVO,
        "cantidad": "28",
    },
    {
        "fecha_hecho": "2024-11-16T00:00:00.000",
        "cod_depto": "76",
        "departamento": "VALLE DEL CAUCA",
        "cod_muni": "76001",
        "municipio": "CALI",
        "tipo_delito": _EXTORSIVO,
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2003-04-27T00:00:00.000",
        "cod_depto": "81",
        "departamento": "ARAUCA",
        "cod_muni": "81794",
        "municipio": "TAME",
        "tipo_delito": _SIMPLE,
        "cantidad": "15",
    },
    {
        "fecha_hecho": "2003-01-02T00:00:00.000",
        "cod_depto": "19",
        "departamento": "CAUCA",
        "cod_muni": "19698",
        "municipio": "SANTANDER DE QUILICHAO",
        "tipo_delito": _SIMPLE,
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2003-01-02T00:00:00.000",
        "cod_depto": "19",
        "departamento": "CAUCA",
        "cod_muni": "19698",
        "municipio": "SANTANDER DE QUILICHAO",
        "tipo_delito": _EXTORSIVO,
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2003-01-01T00:00:00.000",
        "cod_depto": "05",
        "departamento": "ANTIOQUIA",
        "cod_muni": "05001",
        "municipio": "MEDELLIN",
        "tipo_delito": _SIMPLE,
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2003-02-15T00:00:00.000",
        "cod_depto": "95",
        "departamento": "GUAVIARE",
        "cod_muni": "95000",
        "municipio": "SIN ESTABLECER",
        "tipo_delito": _SIMPLE,
        "cantidad": "1",
    },
    {
        "fecha_hecho": "2025-03-14T00:00:00.000",
        "cod_depto": "SIN ESTABLECER",
        "departamento": "SIN ESTABLECER",
        "cod_muni": "SIN ESTABLECER",
        "municipio": "SIN ESTABLECER",
        "tipo_delito": _EXTORSIVO,
        "cantidad": "1",
    },
]

_SOURCE_COLUMNS = [
    "fecha_hecho",
    "cod_depto",
    "departamento",
    "cod_muni",
    "municipio",
    "tipo_delito",
    "cantidad",
]

# Clave de agregación = clave primaria del dataset publicado.
PRIMARY_KEY = ["fecha", "cod_mpio", "tipo_delito"]

_OUTPUT_COLUMNS = [
    "fecha",
    "anio",
    "cod_dpto",
    "nombre_dpto",
    "cod_mpio",
    "nombre_mpio",
    "tipo_delito",
    "cantidad",
]

_SCHEMA = {
    "fecha": pl.Date,
    "anio": pl.Int64,
    "cod_dpto": pl.Utf8,
    "nombre_dpto": pl.Utf8,
    "cod_mpio": pl.Utf8,
    "nombre_mpio": pl.Utf8,
    "tipo_delito": pl.Utf8,
    "cantidad": pl.Int64,
}


def _most_frequent(values: pl.Expr) -> pl.Expr:
    """Valor más frecuente de un grupo; desempata por orden alfabético para
    que el resultado sea determinista entre builds."""
    return values.drop_nulls().mode().sort().first()


def _clean_text(name: str) -> pl.Expr:
    """Recorta espacios y convierte el texto vacío en nulo."""
    stripped = pl.col(name).str.strip_chars()
    return pl.when(stripped == "").then(None).otherwise(stripped)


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
        # Socrata entrega `calendar_date` como '2026-10-30T00:00:00.000' —
        # siempre medianoche, solo la parte de fecha tiene sentido.
        pl.col("fecha_hecho")
        .str.strip_chars()
        .str.slice(0, 10)
        .str.strptime(pl.Date, "%Y-%m-%d", strict=False)
        .alias("_fecha"),
    )

    # Sin municipio: código ausente, no numérico ("SIN ESTABLECER" en otros
    # conjuntos de la misma familia) o de relleno departamental terminado en
    # "000" — esta fuente trae 4 (`41000`, `50000`, `70000`, `95000`, todos
    # "SIN ESTABLECER", 6 filas de 2003, confirmado en vivo 2026-12-10);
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
        _clean_text("tipo_delito").alias("tipo_delito"),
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
        .sort(PRIMARY_KEY, nulls_last=True)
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
            "departamental terminado en 000); ver docs/datasets/delincuencia_secuestro.md."
        )
    if skipped > 0:
        notes.append(
            f"{skipped} filas se descartaron durante la normalización por faltarles "
            "un campo indispensable o no parsear (fecha_hecho/cod_depto/cantidad)."
        )
    return notes


class DelincuenciaSecuestroExtractor(BaseExtractor):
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
            raw_path = RAW_DIR / f"delincuencia_secuestro_{timestamp}.json"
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
                    f"Socrata API, dataset d7zw-hpf4, paginado en bloques de {PAGE_SIZE} "
                    "ordenado por :id; filas repetidas agregadas por "
                    "(fecha, municipio, tipo_delito)"
                ),
                reuse_policy=REUSE_POLICY,
                raw_snapshot_path=str(raw_path.relative_to(ROOT_DIR)),
                snapshot_hash=compute_sha256(raw_bytes),
                notes=notes,
            )
        except EXPECTED_FETCH_FAILURES as exc:
            df, excluded_rows, excluded_victims, skipped = _normalize(
                DELINCUENCIA_SECUESTRO_FALLBACK_DATA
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
        csv_path = STAGING_DIR / "delincuencia_secuestro.csv"
        metadata_path = STAGING_DIR / "delincuencia_secuestro.metadata.json"
        return write_staging_csv_atomic(
            result.dataframe, csv_path, metadata_path, result.to_staging_metadata()
        )


if __name__ == "__main__":
    extractor = DelincuenciaSecuestroExtractor()
    outcome = extractor.run()
    print(f"[{DATASET_NAME}] source_mode={outcome.source_mode} rows={outcome.dataframe.height}")
