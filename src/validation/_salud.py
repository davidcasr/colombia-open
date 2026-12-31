"""Validaciones del dominio salud: talento humano en salud (RETHUS,
MinSalud)."""

from __future__ import annotations

from typing import Any

import polars as pl

from ._constants import (
    EXPECTED_RETHUS_MIN_COUNT,
    RETHUS_FIRST_YEAR,
    RETHUS_LAST_KNOWN_YEAR,
)
from ._helpers import (
    dpto_mpio_mismatch_count,
    duplicate_count_multi,
    invalid_fixed_length_count,
    missing_columns,
    unknown_codes_count,
)
from .result import ValidationResult

_PRIMARY_KEY = ["cod_mpio", "tipo_programa", "cod_perfil", "anio"]
_REQUIRED_COLUMNS = [
    "cod_dpto",
    "nombre_dpto",
    "nombre_mpio",
    "perfil_profesional",
    "numero_registros",
    *_PRIMARY_KEY,
]


def validate_rethus(
    df: pl.DataFrame,
    metadata: dict[str, Any] | None = None,
    *,
    references: dict[str, set[str]] | None = None,
) -> ValidationResult:
    missing = missing_columns(df, _REQUIRED_COLUMNS)
    if missing:
        return ValidationResult(
            dataset="rethus",
            status="error",
            record_count=df.height,
            errors=[f"faltan columnas requeridas: {missing}"],
            warnings=[],
        )

    errors: list[str] = []
    warnings: list[str] = []
    source_mode = metadata.get("source_mode") if metadata else None

    if df.height == 0:
        errors.append("dataset vacío")

    dupes = duplicate_count_multi(df, _PRIMARY_KEY)
    if dupes > 0:
        errors.append(f"clave primaria ({', '.join(_PRIMARY_KEY)}) duplicada en {dupes} filas")

    for column, width in (("cod_dpto", 2), ("cod_mpio", 5)):
        bad = invalid_fixed_length_count(df, column, width)
        if bad > 0:
            errors.append(f"{column} debe tener {width} dígitos, {bad} filas no cumplen")

    inconsistent = dpto_mpio_mismatch_count(df)
    if inconsistent > 0:
        errors.append(f"{inconsistent} filas con cod_mpio que no empieza por su cod_dpto")

    null_num = df["numero_registros"].null_count()
    if null_num > 0:
        errors.append(f"numero_registros es nulo en {null_num} filas")
    # 0 es válido: la fuente lo publica en unas pocas filas.
    negative = df.filter(pl.col("numero_registros") < 0).height
    if negative > 0:
        errors.append(f"numero_registros no puede ser negativo, {negative} filas no cumplen")

    odd_years = df.filter(
        ~pl.col("anio").is_between(RETHUS_FIRST_YEAR, RETHUS_LAST_KNOWN_YEAR)
    ).height
    if odd_years > 0:
        warnings.append(
            f"{odd_years} filas con anio fuera de {RETHUS_FIRST_YEAR}-"
            f"{RETHUS_LAST_KNOWN_YEAR}: si la fuente publicó un año nuevo, "
            "revisa que la serie siga midiendo lo mismo y actualiza _constants.py"
        )

    valid_mpio_codes = references.get("cod_mpio") if references else None
    if valid_mpio_codes:
        orphans = unknown_codes_count(df, "cod_mpio", valid_mpio_codes)
        if orphans > 0:
            warnings.append(
                f"{orphans} filas referencian un cod_mpio que no existe en el municipios vigente"
            )

    if source_mode == "live" and df.height < EXPECTED_RETHUS_MIN_COUNT:
        errors.append(
            f"dataset en vivo luce incompleto: {df.height} filas, se esperaban "
            f"al menos {EXPECTED_RETHUS_MIN_COUNT}"
        )
    if source_mode == "fallback":
        warnings.append("source_mode=fallback: cobertura limitada por diseño, no se publica")

    return ValidationResult(
        dataset="rethus",
        status="error" if errors else "ok",
        record_count=df.height,
        errors=errors,
        warnings=warnings,
    )
