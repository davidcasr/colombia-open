import datetime

import polars as pl

from src.validation import (
    validate_delincuencia_delitos_sexuales,
    validate_delincuencia_extorsion,
    validate_delincuencia_homicidios,
    validate_delincuencia_homicidios_transito,
    validate_delincuencia_hurto_modalidades,
    validate_delincuencia_hurto_personas,
    validate_delincuencia_lesiones_personales,
    validate_delincuencia_secuestro,
    validate_delincuencia_violencia_intrafamiliar,
)


def _hurto_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "fecha": [
                datetime.date(2025, 3, 14),
                datetime.date(2025, 3, 14),
                datetime.date(2025, 3, 15),
            ],
            "anio": [2025, 2025, 2025],
            "cod_dpto": ["05", "11", "05"],
            "nombre_dpto": ["ANTIOQUIA", "BOGOTA D.C.", "ANTIOQUIA"],
            "cod_mpio": ["05001", "11001", "05001"],
            "nombre_mpio": ["MEDELLIN", "BOGOTA D.C.", "MEDELLIN"],
            "cantidad": [74, 482, 60],
        }
    )


def _coverage_df(mpios_per_year: dict[int, int]) -> pl.DataFrame:
    rows = []
    for anio, n in mpios_per_year.items():
        for i in range(n):
            rows.append(
                {
                    "fecha": datetime.date(anio, 1, 1),
                    "anio": anio,
                    "cod_dpto": "05",
                    "cod_mpio": f"05{i:03d}",
                    "cantidad": 1,
                }
            )
    return pl.DataFrame(rows)


def test_validate_hurto_ok():
    result = validate_delincuencia_hurto_personas(
        _hurto_df(), references={"cod_mpio": {"05001", "11001"}}
    )
    assert result.status == "ok"
    assert result.record_count == 3
    assert result.errors == []
    assert result.warnings == []


def test_validate_hurto_detects_duplicate_primary_key():
    df = _hurto_df().with_columns(
        pl.Series("fecha", [datetime.date(2025, 3, 14)] * 3),
    )
    result = validate_delincuencia_hurto_personas(df)
    assert result.status == "error"
    assert any("duplicada" in e for e in result.errors)


def test_validate_hurto_detects_bad_code_width():
    df = _hurto_df().with_columns(pl.Series("cod_mpio", ["5001", "11001", "05001"]))
    result = validate_delincuencia_hurto_personas(df)
    assert result.status == "error"
    assert any("5 dígitos" in e for e in result.errors)


def test_validate_hurto_detects_mpio_not_matching_dpto():
    df = _hurto_df().with_columns(pl.Series("cod_mpio", ["05001", "05001", "05001"]))
    df = df.with_columns(pl.Series("fecha", [datetime.date(2025, 3, d) for d in (13, 14, 15)]))
    result = validate_delincuencia_hurto_personas(df)
    assert result.status == "error"
    assert any("no empieza por su cod_dpto" in e for e in result.errors)


def test_validate_hurto_detects_non_positive_cantidad():
    df = _hurto_df().with_columns(pl.Series("cantidad", [74, 0, -1]))
    result = validate_delincuencia_hurto_personas(df)
    assert result.status == "error"
    assert any("> 0" in e for e in result.errors)


def test_validate_hurto_orphan_mpio_is_warning_not_error():
    result = validate_delincuencia_hurto_personas(_hurto_df(), references={"cod_mpio": {"05001"}})
    assert result.status == "ok"
    assert any("no existe en el municipios vigente" in w for w in result.warnings)


def test_validate_hurto_low_mpio_coverage_year_is_warning():
    # Reproduce el patrón real de 2008 (76 municipios vs. ~850 de mediana).
    df = _coverage_df({2007: 40, 2008: 3, 2009: 40})
    result = validate_delincuencia_hurto_personas(df)
    assert result.status == "ok"
    assert any("año 2008" in w for w in result.warnings)
    assert not any("año 2007" in w for w in result.warnings)


def test_validate_hurto_empty_dataframe_is_error_not_traceback():
    result = validate_delincuencia_hurto_personas(_hurto_df().clear())
    assert result.status == "error"
    assert any("vacío" in e for e in result.errors)


def test_validate_hurto_missing_columns_is_error_not_traceback():
    result = validate_delincuencia_hurto_personas(pl.DataFrame({"fecha": []}))
    assert result.status == "error"
    assert any("faltan columnas" in e for e in result.errors)


def test_validate_hurto_live_with_too_few_rows_is_error():
    result = validate_delincuencia_hurto_personas(_hurto_df(), {"source_mode": "live"})
    assert result.status == "error"
    assert any("incompleto" in e for e in result.errors)


def test_validate_hurto_fallback_adds_warning():
    result = validate_delincuencia_hurto_personas(_hurto_df(), {"source_mode": "fallback"})
    assert result.status == "ok"
    assert any("fallback" in w for w in result.warnings)


# --- delincuencia_lesiones_personales ---


def _lesiones_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "fecha": [datetime.date(2025, 3, 14)] * 3,
            "anio": [2025, 2025, 2025],
            "cod_dpto": ["05", "05", "11"],
            "nombre_dpto": ["ANTIOQUIA", "ANTIOQUIA", "BOGOTA"],
            "cod_mpio": ["05001", "05001", "11001"],
            "nombre_mpio": ["Medellín", "Medellín", "Bogotá D.C."],
            "conducta": [
                "ARTÍCULO 111. LESIONES PERSONALES",
                "ARTÍCULO 120. LESIONES CULPOSAS ( EN ACCIDENTE DE TRANSITO )",
                "ARTÍCULO 111. LESIONES PERSONALES",
            ],
            "tipo_lesion": ["dolosa", "culposa_transito", "dolosa"],
            "arma_medio": ["CONTUNDENTES", "VEHICULO", "CONTUNDENTES"],
            "genero": ["MASCULINO", "FEMENINO", None],
            "grupo_etario": ["ADULTOS", "ADULTOS", "ADULTOS"],
            "cantidad": [2, 1, 5],
        }
    )


def test_validate_lesiones_ok():
    result = validate_delincuencia_lesiones_personales(
        _lesiones_df(), references={"cod_mpio": {"05001", "11001"}}
    )
    assert result.status == "ok"
    assert result.record_count == 3
    assert result.errors == []
    assert result.warnings == []


def test_validate_lesiones_detects_duplicate_primary_key():
    df = pl.concat([_lesiones_df(), _lesiones_df().head(1)])
    result = validate_delincuencia_lesiones_personales(df)
    assert result.status == "error"
    assert any("duplicada" in e for e in result.errors)


def test_validate_lesiones_same_day_mpio_different_dimension_is_not_duplicate():
    # Mismo día y municipio, distinta conducta: filas distintas, no duplicado.
    result = validate_delincuencia_lesiones_personales(_lesiones_df().head(2))
    assert result.status == "ok"


def test_validate_lesiones_detects_bad_code_width():
    df = _lesiones_df().with_columns(pl.Series("cod_mpio", ["5001", "05001", "11001"]))
    result = validate_delincuencia_lesiones_personales(df)
    assert result.status == "error"
    assert any("5 dígitos" in e for e in result.errors)


def test_validate_lesiones_detects_mpio_not_matching_dpto():
    df = _lesiones_df().with_columns(pl.Series("cod_dpto", ["05", "05", "05"]))
    result = validate_delincuencia_lesiones_personales(df)
    assert result.status == "error"
    assert any("no empieza por su cod_dpto" in e for e in result.errors)


def test_validate_lesiones_detects_non_positive_cantidad():
    df = _lesiones_df().with_columns(pl.Series("cantidad", [2, 0, -1]))
    result = validate_delincuencia_lesiones_personales(df)
    assert result.status == "error"
    assert any("> 0" in e for e in result.errors)


def test_validate_lesiones_unclassified_tipo_lesion_is_warning():
    df = _lesiones_df().with_columns(pl.Series("tipo_lesion", ["dolosa", None, "dolosa"]))
    result = validate_delincuencia_lesiones_personales(df)
    assert result.status == "ok"
    assert any("tipo_lesion sin clasificar" in w for w in result.warnings)


def test_validate_lesiones_orphan_mpio_is_warning_not_error():
    result = validate_delincuencia_lesiones_personales(
        _lesiones_df(), references={"cod_mpio": {"05001"}}
    )
    assert result.status == "ok"
    assert any("no existe en el municipios vigente" in w for w in result.warnings)


def test_validate_lesiones_empty_dataframe_is_error_not_traceback():
    result = validate_delincuencia_lesiones_personales(_lesiones_df().clear())
    assert result.status == "error"
    assert any("vacío" in e for e in result.errors)


def test_validate_lesiones_missing_columns_is_error_not_traceback():
    result = validate_delincuencia_lesiones_personales(pl.DataFrame({"fecha": []}))
    assert result.status == "error"
    assert any("faltan columnas" in e for e in result.errors)


def test_validate_lesiones_live_with_too_few_rows_is_error():
    result = validate_delincuencia_lesiones_personales(_lesiones_df(), {"source_mode": "live"})
    assert result.status == "error"
    assert any("incompleto" in e for e in result.errors)


def test_validate_lesiones_fallback_adds_warning():
    result = validate_delincuencia_lesiones_personales(_lesiones_df(), {"source_mode": "fallback"})
    assert result.status == "ok"
    assert any("fallback" in w for w in result.warnings)


# --- delincuencia_hurto_modalidades ---


def _modalidades_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "fecha": [datetime.date(2025, 3, 14)] * 3,
            "anio": [2025, 2025, 2025],
            "cod_dpto": ["05", "05", "11"],
            "nombre_dpto": ["ANTIOQUIA", "ANTIOQUIA", "BOGOTA"],
            "cod_mpio": ["05001", "05001", "11001"],
            "nombre_mpio": ["Medellín", "Medellín", "Bogotá D.C."],
            "tipo_hurto": [
                "ARTÍCULO 239. HURTO RESIDENCIAS",
                "ARTÍCULO 239. HURTO ENTIDADES COMERCIALES",
                "ARTÍCULO 239. HURTO RESIDENCIAS",
            ],
            "modalidad": ["residencias", "comercio", "residencias"],
            "arma_medio": ["CONTUNDENTES", "NO REPORTADO", "CONTUNDENTES"],
            "genero": ["MASCULINO", None, None],
            "grupo_etario": ["ADULTOS", "ADULTOS", None],
            "cantidad": [2, 1, 5],
        }
    )


def test_validate_modalidades_ok():
    result = validate_delincuencia_hurto_modalidades(
        _modalidades_df(), references={"cod_mpio": {"05001", "11001"}}
    )
    assert result.status == "ok"
    assert result.record_count == 3
    assert result.errors == []
    assert result.warnings == []


def test_validate_modalidades_detects_duplicate_primary_key():
    df = pl.concat([_modalidades_df(), _modalidades_df().head(1)])
    result = validate_delincuencia_hurto_modalidades(df)
    assert result.status == "error"
    assert any("duplicada" in e for e in result.errors)


def test_validate_modalidades_same_day_mpio_different_dimension_is_not_duplicate():
    # Mismo día y municipio, distinto tipo_hurto: filas distintas, no duplicado.
    result = validate_delincuencia_hurto_modalidades(_modalidades_df().head(2))
    assert result.status == "ok"


def test_validate_modalidades_detects_bad_code_width():
    df = _modalidades_df().with_columns(pl.Series("cod_mpio", ["5001", "05001", "11001"]))
    result = validate_delincuencia_hurto_modalidades(df)
    assert result.status == "error"
    assert any("5 dígitos" in e for e in result.errors)


def test_validate_modalidades_detects_mpio_not_matching_dpto():
    df = _modalidades_df().with_columns(pl.Series("cod_dpto", ["05", "05", "05"]))
    result = validate_delincuencia_hurto_modalidades(df)
    assert result.status == "error"
    assert any("no empieza por su cod_dpto" in e for e in result.errors)


def test_validate_modalidades_detects_non_positive_cantidad():
    df = _modalidades_df().with_columns(pl.Series("cantidad", [2, 0, -1]))
    result = validate_delincuencia_hurto_modalidades(df)
    assert result.status == "error"
    assert any("> 0" in e for e in result.errors)


def test_validate_modalidades_unclassified_modalidad_is_warning():
    df = _modalidades_df().with_columns(
        pl.Series("modalidad", ["residencias", None, "residencias"])
    )
    result = validate_delincuencia_hurto_modalidades(df)
    assert result.status == "ok"
    assert any("modalidad sin clasificar" in w for w in result.warnings)


def test_validate_modalidades_orphan_mpio_is_warning_not_error():
    result = validate_delincuencia_hurto_modalidades(
        _modalidades_df(), references={"cod_mpio": {"05001"}}
    )
    assert result.status == "ok"
    assert any("no existe en el municipios vigente" in w for w in result.warnings)


def test_validate_modalidades_empty_dataframe_is_error_not_traceback():
    result = validate_delincuencia_hurto_modalidades(_modalidades_df().clear())
    assert result.status == "error"
    assert any("vacío" in e for e in result.errors)


def test_validate_modalidades_missing_columns_is_error_not_traceback():
    result = validate_delincuencia_hurto_modalidades(pl.DataFrame({"fecha": []}))
    assert result.status == "error"
    assert any("faltan columnas" in e for e in result.errors)


def test_validate_modalidades_live_with_too_few_rows_is_error():
    result = validate_delincuencia_hurto_modalidades(_modalidades_df(), {"source_mode": "live"})
    assert result.status == "error"
    assert any("incompleto" in e for e in result.errors)


def test_validate_modalidades_fallback_adds_warning():
    result = validate_delincuencia_hurto_modalidades(_modalidades_df(), {"source_mode": "fallback"})
    assert result.status == "ok"
    assert any("fallback" in w for w in result.warnings)


# --- delincuencia_homicidios ---


def _homicidios_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "fecha": [datetime.date(2025, 3, 14)] * 3,
            "anio": [2025, 2025, 2025],
            "cod_dpto": ["05", "05", "11"],
            "nombre_dpto": ["ANTIOQUIA", "ANTIOQUIA", "BOGOTA D.C."],
            "cod_mpio": ["05001", "05001", "11001"],
            "nombre_mpio": ["MEDELLIN", "MEDELLIN", "BOGOTA D.C."],
            "zona": ["URBANA", "URBANA", "URBANA"],
            "sexo": ["MASCULINO", "FEMENINO", "MASCULINO"],
            "arma_medio": ["ARMA DE FUEGO", "ARMA BLANCA / CORTOPUNZANTE", None],
            "modalidad_presunta": ["SICARIATO", "VIOLENCIA INTRAFAMILIAR", None],
            "caracterizacion": [
                "HOMICIDIO INTENCIONAL O CON DOLO",
                "FEMINICIDIO",
                "HOMICIDIO INTENCIONAL O CON DOLO",
            ],
            "cantidad": [2, 1, 3],
        }
    )


def test_validate_homicidios_ok():
    result = validate_delincuencia_homicidios(
        _homicidios_df(), references={"cod_mpio": {"05001", "11001"}}
    )
    assert result.status == "ok"
    assert result.record_count == 3
    assert result.errors == []
    assert result.warnings == []


def test_validate_homicidios_detects_duplicate_primary_key():
    df = pl.concat([_homicidios_df(), _homicidios_df().tail(1)])
    result = validate_delincuencia_homicidios(df)
    assert result.status == "error"
    assert any("duplicada" in e for e in result.errors)


def test_validate_homicidios_same_day_mpio_different_dimension_is_not_duplicate():
    # Mismo día y municipio, distinto sexo/arma: filas distintas, no duplicado.
    result = validate_delincuencia_homicidios(_homicidios_df().head(2))
    assert result.status == "ok"


def test_validate_homicidios_detects_bad_code_width():
    df = _homicidios_df().with_columns(pl.Series("cod_dpto", ["5", "05", "11"]))
    result = validate_delincuencia_homicidios(df)
    assert result.status == "error"
    assert any("2 dígitos" in e for e in result.errors)


def test_validate_homicidios_detects_mpio_not_matching_dpto():
    df = _homicidios_df().with_columns(pl.Series("cod_dpto", ["05", "05", "05"]))
    result = validate_delincuencia_homicidios(df)
    assert result.status == "error"
    assert any("no empieza por su cod_dpto" in e for e in result.errors)


def test_validate_homicidios_detects_non_positive_cantidad():
    df = _homicidios_df().with_columns(pl.Series("cantidad", [2, 0, -1]))
    result = validate_delincuencia_homicidios(df)
    assert result.status == "error"
    assert any("> 0" in e for e in result.errors)


def test_validate_homicidios_orphan_mpio_is_warning_not_error():
    result = validate_delincuencia_homicidios(_homicidios_df(), references={"cod_mpio": {"05001"}})
    assert result.status == "ok"
    assert any("no existe en el municipios vigente" in w for w in result.warnings)


def test_validate_homicidios_empty_dataframe_is_error_not_traceback():
    result = validate_delincuencia_homicidios(_homicidios_df().clear())
    assert result.status == "error"
    assert any("vacío" in e for e in result.errors)


def test_validate_homicidios_missing_columns_is_error_not_traceback():
    result = validate_delincuencia_homicidios(pl.DataFrame({"fecha": []}))
    assert result.status == "error"
    assert any("faltan columnas" in e for e in result.errors)


def test_validate_homicidios_live_with_too_few_rows_is_error():
    result = validate_delincuencia_homicidios(_homicidios_df(), {"source_mode": "live"})
    assert result.status == "error"
    assert any("incompleto" in e for e in result.errors)


def test_validate_homicidios_fallback_adds_warning():
    result = validate_delincuencia_homicidios(_homicidios_df(), {"source_mode": "fallback"})
    assert result.status == "ok"
    assert any("fallback" in w for w in result.warnings)


# --- delincuencia_homicidios_transito ---


def _transito_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "fecha": [
                datetime.date(2025, 3, 14),
                datetime.date(2025, 3, 14),
                datetime.date(2025, 3, 15),
            ],
            "anio": [2025, 2025, 2025],
            "cod_dpto": ["05", "11", "05"],
            "nombre_dpto": ["ANTIOQUIA", "BOGOTA D.C.", "ANTIOQUIA"],
            "cod_mpio": ["05001", "11001", "05001"],
            "nombre_mpio": ["MEDELLIN", "BOGOTA D.C.", "MEDELLIN"],
            "cantidad": [2, 1, 1],
        }
    )


def test_validate_transito_ok():
    result = validate_delincuencia_homicidios_transito(
        _transito_df(), references={"cod_mpio": {"05001", "11001"}}
    )
    assert result.status == "ok"
    assert result.record_count == 3
    assert result.errors == []
    assert result.warnings == []


def test_validate_transito_detects_duplicate_primary_key():
    df = pl.concat([_transito_df(), _transito_df().tail(1)])
    result = validate_delincuencia_homicidios_transito(df)
    assert result.status == "error"
    assert any("duplicada" in e for e in result.errors)


def test_validate_transito_detects_bad_code_width():
    df = _transito_df().with_columns(pl.Series("cod_mpio", ["5001", "11001", "05001"]))
    result = validate_delincuencia_homicidios_transito(df)
    assert result.status == "error"
    assert any("5 dígitos" in e for e in result.errors)


def test_validate_transito_detects_mpio_not_matching_dpto():
    df = _transito_df().with_columns(pl.Series("cod_dpto", ["05", "05", "05"]))
    result = validate_delincuencia_homicidios_transito(df)
    assert result.status == "error"
    assert any("no empieza por su cod_dpto" in e for e in result.errors)


def test_validate_transito_detects_non_positive_cantidad():
    df = _transito_df().with_columns(pl.Series("cantidad", [2, 0, -1]))
    result = validate_delincuencia_homicidios_transito(df)
    assert result.status == "error"
    assert any("> 0" in e for e in result.errors)


def test_validate_transito_orphan_mpio_is_warning_not_error():
    result = validate_delincuencia_homicidios_transito(
        _transito_df(), references={"cod_mpio": {"05001"}}
    )
    assert result.status == "ok"
    assert any("no existe en el municipios vigente" in w for w in result.warnings)


def test_validate_transito_empty_dataframe_is_error_not_traceback():
    result = validate_delincuencia_homicidios_transito(_transito_df().clear())
    assert result.status == "error"
    assert any("vacío" in e for e in result.errors)


def test_validate_transito_missing_columns_is_error_not_traceback():
    result = validate_delincuencia_homicidios_transito(pl.DataFrame({"fecha": []}))
    assert result.status == "error"
    assert any("faltan columnas" in e for e in result.errors)


def test_validate_transito_live_with_too_few_rows_is_error():
    result = validate_delincuencia_homicidios_transito(_transito_df(), {"source_mode": "live"})
    assert result.status == "error"
    assert any("incompleto" in e for e in result.errors)


def test_validate_transito_fallback_adds_warning():
    result = validate_delincuencia_homicidios_transito(_transito_df(), {"source_mode": "fallback"})
    assert result.status == "ok"
    assert any("fallback" in w for w in result.warnings)


# --- delincuencia_delitos_sexuales ---


def _delitos_sexuales_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "fecha": [datetime.date(2025, 3, 14)] * 3,
            "anio": [2025, 2025, 2025],
            "cod_dpto": ["05", "05", "11"],
            "nombre_dpto": ["ANTIOQUIA", "ANTIOQUIA", "BOGOTA D.C."],
            "cod_mpio": ["05001", "05001", "11001"],
            "nombre_mpio": ["MEDELLIN", "MEDELLIN", "BOGOTA D.C."],
            "zona": ["URBANA", "URBANA", "RURAL"],
            "sexo": ["FEMENINO", "MASCULINO", None],
            "cantidad": [4, 1, 2],
        }
    )


def test_validate_delitos_sexuales_ok():
    result = validate_delincuencia_delitos_sexuales(
        _delitos_sexuales_df(), references={"cod_mpio": {"05001", "11001"}}
    )
    assert result.status == "ok"
    assert result.record_count == 3
    assert result.errors == []
    assert result.warnings == []


def test_validate_delitos_sexuales_detects_duplicate_primary_key():
    df = pl.concat([_delitos_sexuales_df(), _delitos_sexuales_df().head(1)])
    result = validate_delincuencia_delitos_sexuales(df)
    assert result.status == "error"
    assert any("duplicada" in e for e in result.errors)


def test_validate_delitos_sexuales_null_sexo_counts_in_primary_key():
    # Dos filas con sexo nulo en el mismo día/municipio/zona son duplicado.
    df = pl.concat([_delitos_sexuales_df(), _delitos_sexuales_df().tail(1)])
    result = validate_delincuencia_delitos_sexuales(df)
    assert result.status == "error"
    assert any("duplicada" in e for e in result.errors)


def test_validate_delitos_sexuales_same_day_mpio_different_sexo_is_not_duplicate():
    result = validate_delincuencia_delitos_sexuales(_delitos_sexuales_df().head(2))
    assert result.status == "ok"


def test_validate_delitos_sexuales_detects_bad_code_width():
    df = _delitos_sexuales_df().with_columns(pl.Series("cod_mpio", ["5001", "05001", "11001"]))
    result = validate_delincuencia_delitos_sexuales(df)
    assert result.status == "error"
    assert any("5 dígitos" in e for e in result.errors)


def test_validate_delitos_sexuales_detects_mpio_not_matching_dpto():
    df = _delitos_sexuales_df().with_columns(pl.Series("cod_dpto", ["05", "05", "05"]))
    result = validate_delincuencia_delitos_sexuales(df)
    assert result.status == "error"
    assert any("no empieza por su cod_dpto" in e for e in result.errors)


def test_validate_delitos_sexuales_detects_non_positive_cantidad():
    df = _delitos_sexuales_df().with_columns(pl.Series("cantidad", [4, 0, -1]))
    result = validate_delincuencia_delitos_sexuales(df)
    assert result.status == "error"
    assert any("> 0" in e for e in result.errors)


def test_validate_delitos_sexuales_orphan_mpio_is_warning_not_error():
    result = validate_delincuencia_delitos_sexuales(
        _delitos_sexuales_df(), references={"cod_mpio": {"05001"}}
    )
    assert result.status == "ok"
    assert any("no existe en el municipios vigente" in w for w in result.warnings)


def test_validate_delitos_sexuales_empty_dataframe_is_error_not_traceback():
    result = validate_delincuencia_delitos_sexuales(_delitos_sexuales_df().clear())
    assert result.status == "error"
    assert any("vacío" in e for e in result.errors)


def test_validate_delitos_sexuales_missing_columns_is_error_not_traceback():
    result = validate_delincuencia_delitos_sexuales(pl.DataFrame({"fecha": []}))
    assert result.status == "error"
    assert any("faltan columnas" in e for e in result.errors)


def test_validate_delitos_sexuales_live_with_too_few_rows_is_error():
    result = validate_delincuencia_delitos_sexuales(_delitos_sexuales_df(), {"source_mode": "live"})
    assert result.status == "error"
    assert any("incompleto" in e for e in result.errors)


def test_validate_delitos_sexuales_fallback_adds_warning():
    result = validate_delincuencia_delitos_sexuales(
        _delitos_sexuales_df(), {"source_mode": "fallback"}
    )
    assert result.status == "ok"
    assert any("fallback" in w for w in result.warnings)


# --- delincuencia_violencia_intrafamiliar ---


def _vif_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "fecha": [datetime.date(2025, 3, 14)] * 3,
            "anio": [2025, 2025, 2025],
            "cod_dpto": ["05", "05", "11"],
            "nombre_dpto": ["ANTIOQUIA", "ANTIOQUIA", "BOGOTA D.C."],
            "cod_mpio": ["05001", "05001", "11001"],
            "nombre_mpio": ["MEDELLIN", "MEDELLIN", "BOGOTA D.C."],
            "zona": ["URBANA", "RURAL", "URBANA"],
            "cantidad": [12, 1, 101],
        }
    )


def test_validate_vif_ok():
    result = validate_delincuencia_violencia_intrafamiliar(
        _vif_df(), references={"cod_mpio": {"05001", "11001"}}
    )
    assert result.status == "ok"
    assert result.record_count == 3
    assert result.errors == []
    assert result.warnings == []


def test_validate_vif_detects_duplicate_primary_key():
    df = pl.concat([_vif_df(), _vif_df().head(1)])
    result = validate_delincuencia_violencia_intrafamiliar(df)
    assert result.status == "error"
    assert any("duplicada" in e for e in result.errors)


def test_validate_vif_same_day_mpio_different_zona_is_not_duplicate():
    result = validate_delincuencia_violencia_intrafamiliar(_vif_df().head(2))
    assert result.status == "ok"


def test_validate_vif_detects_bad_code_width():
    df = _vif_df().with_columns(pl.Series("cod_mpio", ["5001", "05001", "11001"]))
    result = validate_delincuencia_violencia_intrafamiliar(df)
    assert result.status == "error"
    assert any("5 dígitos" in e for e in result.errors)


def test_validate_vif_detects_mpio_not_matching_dpto():
    df = _vif_df().with_columns(pl.Series("cod_dpto", ["05", "05", "05"]))
    result = validate_delincuencia_violencia_intrafamiliar(df)
    assert result.status == "error"
    assert any("no empieza por su cod_dpto" in e for e in result.errors)


def test_validate_vif_detects_non_positive_cantidad():
    df = _vif_df().with_columns(pl.Series("cantidad", [4, 0, -1]))
    result = validate_delincuencia_violencia_intrafamiliar(df)
    assert result.status == "error"
    assert any("> 0" in e for e in result.errors)


def test_validate_vif_orphan_mpio_is_warning_not_error():
    result = validate_delincuencia_violencia_intrafamiliar(
        _vif_df(), references={"cod_mpio": {"05001"}}
    )
    assert result.status == "ok"
    assert any("no existe en el municipios vigente" in w for w in result.warnings)


def test_validate_vif_empty_dataframe_is_error_not_traceback():
    result = validate_delincuencia_violencia_intrafamiliar(_vif_df().clear())
    assert result.status == "error"
    assert any("vacío" in e for e in result.errors)


def test_validate_vif_missing_columns_is_error_not_traceback():
    result = validate_delincuencia_violencia_intrafamiliar(pl.DataFrame({"fecha": []}))
    assert result.status == "error"
    assert any("faltan columnas" in e for e in result.errors)


def test_validate_vif_live_with_too_few_rows_is_error():
    result = validate_delincuencia_violencia_intrafamiliar(_vif_df(), {"source_mode": "live"})
    assert result.status == "error"
    assert any("incompleto" in e for e in result.errors)


def test_validate_vif_fallback_adds_warning():
    result = validate_delincuencia_violencia_intrafamiliar(_vif_df(), {"source_mode": "fallback"})
    assert result.status == "ok"
    assert any("fallback" in w for w in result.warnings)


# --- delincuencia_extorsion ---


def _extorsion_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "fecha": [
                datetime.date(2025, 3, 14),
                datetime.date(2025, 3, 14),
                datetime.date(2025, 3, 15),
            ],
            "anio": [2025, 2025, 2025],
            "cod_dpto": ["05", "11", "05"],
            "nombre_dpto": ["ANTIOQUIA", "BOGOTA D.C.", "ANTIOQUIA"],
            "cod_mpio": ["05001", "11001", "05001"],
            "nombre_mpio": ["MEDELLIN", "BOGOTA D.C.", "MEDELLIN"],
            "cantidad": [2, 1, 1],
        }
    )


def test_validate_extorsion_ok():
    result = validate_delincuencia_extorsion(
        _extorsion_df(), references={"cod_mpio": {"05001", "11001"}}
    )
    assert result.status == "ok"
    assert result.record_count == 3
    assert result.errors == []
    assert result.warnings == []


def test_validate_extorsion_detects_duplicate_primary_key():
    df = pl.concat([_extorsion_df(), _extorsion_df().tail(1)])
    result = validate_delincuencia_extorsion(df)
    assert result.status == "error"
    assert any("duplicada" in e for e in result.errors)


def test_validate_extorsion_detects_bad_code_width():
    df = _extorsion_df().with_columns(pl.Series("cod_mpio", ["5001", "11001", "05001"]))
    result = validate_delincuencia_extorsion(df)
    assert result.status == "error"
    assert any("5 dígitos" in e for e in result.errors)


def test_validate_extorsion_detects_mpio_not_matching_dpto():
    df = _extorsion_df().with_columns(pl.Series("cod_dpto", ["05", "05", "05"]))
    result = validate_delincuencia_extorsion(df)
    assert result.status == "error"
    assert any("no empieza por su cod_dpto" in e for e in result.errors)


def test_validate_extorsion_detects_non_positive_cantidad():
    df = _extorsion_df().with_columns(pl.Series("cantidad", [2, 0, -1]))
    result = validate_delincuencia_extorsion(df)
    assert result.status == "error"
    assert any("> 0" in e for e in result.errors)


def test_validate_extorsion_orphan_mpio_is_warning_not_error():
    result = validate_delincuencia_extorsion(_extorsion_df(), references={"cod_mpio": {"05001"}})
    assert result.status == "ok"
    assert any("no existe en el municipios vigente" in w for w in result.warnings)


def test_validate_extorsion_empty_dataframe_is_error_not_traceback():
    result = validate_delincuencia_extorsion(_extorsion_df().clear())
    assert result.status == "error"
    assert any("vacío" in e for e in result.errors)


def test_validate_extorsion_missing_columns_is_error_not_traceback():
    result = validate_delincuencia_extorsion(pl.DataFrame({"fecha": []}))
    assert result.status == "error"
    assert any("faltan columnas" in e for e in result.errors)


def test_validate_extorsion_live_with_too_few_rows_is_error():
    result = validate_delincuencia_extorsion(_extorsion_df(), {"source_mode": "live"})
    assert result.status == "error"
    assert any("incompleto" in e for e in result.errors)


def test_validate_extorsion_fallback_adds_warning():
    result = validate_delincuencia_extorsion(_extorsion_df(), {"source_mode": "fallback"})
    assert result.status == "ok"
    assert any("fallback" in w for w in result.warnings)


# --- delincuencia_secuestro ---

_SIMPLE = "ARTICULO 168. SECUESTRO SIMPLE"
_EXTORSIVO = "ARTICULO 169. SECUESTRO EXTORSIVO"


def _secuestro_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "fecha": [
                datetime.date(2025, 3, 14),
                datetime.date(2025, 3, 14),
                datetime.date(2025, 3, 14),
            ],
            "anio": [2025, 2025, 2025],
            "cod_dpto": ["05", "05", "11"],
            "nombre_dpto": ["ANTIOQUIA", "ANTIOQUIA", "BOGOTA D.C."],
            "cod_mpio": ["05001", "05001", "11001"],
            "nombre_mpio": ["MEDELLIN", "MEDELLIN", "BOGOTA D.C."],
            # Mismo día y municipio, dos tipos: no es duplicado.
            "tipo_delito": [_EXTORSIVO, _SIMPLE, _EXTORSIVO],
            "cantidad": [2, 1, 1],
        }
    )


def test_validate_secuestro_ok():
    result = validate_delincuencia_secuestro(
        _secuestro_df(), references={"cod_mpio": {"05001", "11001"}}
    )
    assert result.status == "ok"
    assert result.record_count == 3
    assert result.errors == []
    assert result.warnings == []


def test_validate_secuestro_detects_duplicate_primary_key():
    df = pl.concat([_secuestro_df(), _secuestro_df().tail(1)])
    result = validate_delincuencia_secuestro(df)
    assert result.status == "error"
    assert any("duplicada" in e for e in result.errors)


def test_validate_secuestro_detects_bad_code_width():
    df = _secuestro_df().with_columns(pl.Series("cod_mpio", ["5001", "05001", "11001"]))
    result = validate_delincuencia_secuestro(df)
    assert result.status == "error"
    assert any("5 dígitos" in e for e in result.errors)


def test_validate_secuestro_detects_bad_dpto_width():
    df = _secuestro_df().with_columns(pl.Series("cod_dpto", ["5", "05", "11"]))
    result = validate_delincuencia_secuestro(df)
    assert result.status == "error"
    assert any("2 dígitos" in e for e in result.errors)


def test_validate_secuestro_detects_mpio_not_matching_dpto():
    df = _secuestro_df().with_columns(pl.Series("cod_dpto", ["05", "05", "05"]))
    result = validate_delincuencia_secuestro(df)
    assert result.status == "error"
    assert any("no empieza por su cod_dpto" in e for e in result.errors)


def test_validate_secuestro_detects_non_positive_cantidad():
    df = _secuestro_df().with_columns(pl.Series("cantidad", [2, 0, -1]))
    result = validate_delincuencia_secuestro(df)
    assert result.status == "error"
    assert any("> 0" in e for e in result.errors)


def test_validate_secuestro_orphan_mpio_is_warning_not_error():
    result = validate_delincuencia_secuestro(_secuestro_df(), references={"cod_mpio": {"05001"}})
    assert result.status == "ok"
    assert any("no existe en el municipios vigente" in w for w in result.warnings)


def test_validate_secuestro_empty_dataframe_is_error_not_traceback():
    result = validate_delincuencia_secuestro(_secuestro_df().clear())
    assert result.status == "error"
    assert any("vacío" in e for e in result.errors)


def test_validate_secuestro_missing_tipo_delito_is_error_not_traceback():
    result = validate_delincuencia_secuestro(_secuestro_df().drop("tipo_delito"))
    assert result.status == "error"
    assert any("faltan columnas" in e for e in result.errors)


def test_validate_secuestro_live_with_too_few_rows_is_error():
    result = validate_delincuencia_secuestro(_secuestro_df(), {"source_mode": "live"})
    assert result.status == "error"
    assert any("incompleto" in e for e in result.errors)


def test_validate_secuestro_fallback_adds_warning():
    result = validate_delincuencia_secuestro(_secuestro_df(), {"source_mode": "fallback"})
    assert result.status == "ok"
    assert any("fallback" in w for w in result.warnings)


def test_validate_secuestro_null_tipo_delito_is_warning_not_error():
    df = _secuestro_df().with_columns(pl.Series("tipo_delito", [_EXTORSIVO, _SIMPLE, None]))
    result = validate_delincuencia_secuestro(df)
    assert result.status == "ok"
    assert any("tipo_delito nulo en 1 filas" in w for w in result.warnings)


def test_validate_secuestro_unknown_tipo_delito_is_warning_not_error():
    nuevo = "ARTICULO 170. CIRCUNSTANCIAS DE AGRAVACION PUNITIVA"
    df = _secuestro_df().with_columns(pl.Series("tipo_delito", [_EXTORSIVO, _SIMPLE, nuevo]))
    result = validate_delincuencia_secuestro(df)
    assert result.status == "ok"
    assert any("no documentados" in w and nuevo in w for w in result.warnings)
