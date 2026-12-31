import json
from typing import Any

import polars as pl
import pytest
import requests

import src.extractors.base as base_module
import src.extractors.rethus_extractor as module
from src.extractors.rethus_extractor import (
    RETHUS_FALLBACK_DATA,
    RethusExtractor,
    _normalize,
)
from src.validation import validate_rethus


def _row(**overrides: str) -> dict[str, str]:
    row = {
        "ano_inscripcion": "2020",
        "tipo_programa": "AUXILIAR",
        "perfil_profesional": "AUXILIAR EN ENFERMERÍA",
        "codigo_perfil": "A02",
        "codigo_divipola_municipio": "5120",
        "departamentoresidencia": "Antioquia",
        "municipioresidencia": "Cáceres",
        "numeroregistros": "53",
    }
    row.update(overrides)
    return row


@pytest.fixture
def data_dirs(tmp_path, monkeypatch):
    for target in (base_module, module):
        monkeypatch.setattr(target, "RAW_DIR", tmp_path / "raw")
        monkeypatch.setattr(target, "STAGING_DIR", tmp_path / "staging")
    monkeypatch.setattr(module, "ROOT_DIR", tmp_path)
    return tmp_path


def _serve(monkeypatch, payload: Any) -> None:
    monkeypatch.setattr(module, "get_json", lambda *args, **kwargs: payload)


def test_normalize_restores_leading_zero_and_derives_department():
    df, skipped = _normalize([_row()])
    assert skipped == 0
    assert df.row(0, named=True) == {
        "cod_dpto": "05",
        "nombre_dpto": "Antioquia",
        "cod_mpio": "05120",
        "nombre_mpio": "Cáceres",
        "tipo_programa": "AUXILIAR",
        "cod_perfil": "A02",
        "perfil_profesional": "AUXILIAR EN ENFERMERÍA",
        "anio": 2020,
        "numero_registros": 53,
    }


def test_normalize_ignores_surrounding_spaces_in_every_field():
    clean, _ = _normalize([_row()])
    padded, skipped = _normalize([{key: f" {value} " for key, value in _row().items()}])
    assert skipped == 0
    assert padded.equals(clean)


def test_normalize_keeps_rows_with_zero_records():
    df, skipped = _normalize([_row(numeroregistros="0")])
    assert skipped == 0
    assert df["numero_registros"].to_list() == [0]


@pytest.mark.parametrize(
    "bad",
    [
        {"codigo_divipola_municipio": "SIN INFORMACION"},
        # No se rellena con ceros hasta parecer un municipio válido.
        {"codigo_divipola_municipio": "5"},
        {"codigo_divipola_municipio": "051200"},
        {"ano_inscripcion": "s/f"},
        {"numeroregistros": "muchos"},
    ],
)
def test_normalize_skips_rows_that_do_not_parse(bad):
    df, skipped = _normalize([_row(), _row(**bad)])
    assert df.height == 1
    assert skipped == 1


def test_normalize_skips_rows_missing_a_field():
    incomplete = _row()
    del incomplete["codigo_perfil"]
    df, skipped = _normalize([_row(), incomplete])
    assert df.height == 1
    assert skipped == 1


def test_normalize_empty_input_returns_empty_frame_with_schema():
    df, skipped = _normalize([])
    assert df.height == 0
    assert skipped == 0
    assert df.schema["cod_mpio"] == pl.Utf8
    assert df.schema["numero_registros"] == pl.Int64


def test_fallback_sample_is_valid():
    df, skipped = _normalize(RETHUS_FALLBACK_DATA)
    assert skipped == 0
    assert validate_rethus(df).errors == []


# Con 4 filas el total es múltiplo exacto de la página: termina con una vacía.
@pytest.mark.parametrize("total", [4, 5])
def test_fetch_requests_every_page_in_stable_order(data_dirs, monkeypatch, total):
    years = list(range(2011, 2011 + total))
    source = [_row(ano_inscripcion=str(year)) for year in years]
    calls: list[dict[str, Any]] = []

    def fake_get_json(url: str, *, params: dict[str, Any], timeout: int) -> list[dict[str, str]]:
        calls.append(params)
        return source[params["$offset"] : params["$offset"] + params["$limit"]]

    monkeypatch.setattr(module, "PAGE_SIZE", 2)
    monkeypatch.setattr(module, "get_json", fake_get_json)

    result = RethusExtractor().fetch()

    assert result.source_mode == "live"
    assert result.dataframe["anio"].to_list() == years
    assert [call["$offset"] for call in calls] == [0, 2, 4]
    assert all(call["$order"] == ":id" for call in calls)


def test_fetch_live_writes_raw_snapshot_with_its_hash(data_dirs, monkeypatch):
    _serve(monkeypatch, [_row()])
    result = RethusExtractor().fetch()
    assert result.source_mode == "live"
    assert result.raw_snapshot_path is not None
    raw = (data_dirs / result.raw_snapshot_path).read_bytes()
    assert json.loads(raw) == [_row()]
    assert result.snapshot_hash == base_module.compute_sha256(raw)


def test_fetch_rejects_schema_change_and_keeps_the_evidence(data_dirs, monkeypatch):
    # La estructura que tenía esta misma fuente hasta 2026-12-29.
    old_row = {
        "origentitulo": "1 - LOCAL",
        "tipoinstitucion": "1 - EDUCACIÓN SUPERIOR",
        "tipoprograma": "UNIVERSITARIA",
        "perfilprofesional": "P07 - MEDICINA",
        "a_oactoadministrativo": "2016",
        "departamentoresidencia": "05 - ANTIOQUIA",
        "municipioresidencia": "05001 - MEDELLÍN",
        "numeroregistros": "1",
    }
    _serve(monkeypatch, [old_row])

    result = RethusExtractor().fetch()

    assert result.source_mode == "fallback"
    assert "faltan columnas: ano_inscripcion, tipo_programa" in result.source_detail
    assert result.raw_snapshot_path is None
    [snapshot] = (data_dirs / "raw").glob("*.json")
    assert json.loads(snapshot.read_text(encoding="utf-8")) == [old_row]
    assert any(snapshot.name in note for note in result.notes)


def test_fetch_rejects_format_change_with_same_columns(data_dirs, monkeypatch):
    _serve(monkeypatch, [_row(codigo_divipola_municipio="05120 - CÁCERES")] * 3)
    result = RethusExtractor().fetch()
    assert result.source_mode == "fallback"
    assert "3 de 3 filas no parsean" in result.source_detail


def test_fetch_tolerates_and_reports_a_few_bad_rows(data_dirs, monkeypatch):
    # Socrata omite las claves nulas: una ausencia aislada no es otro esquema.
    incomplete = _row()
    del incomplete["codigo_perfil"]
    _serve(monkeypatch, [_row()] * 198 + [_row(numeroregistros="x"), incomplete])
    result = RethusExtractor().fetch()
    assert result.source_mode == "live"
    assert result.dataframe.height == 198
    assert any("2 filas se descartaron" in note for note in result.notes)


def test_fetch_falls_back_above_the_skipped_rows_limit(data_dirs, monkeypatch):
    _serve(monkeypatch, [_row()] * 98 + [_row(numeroregistros="x")] * 2)
    result = RethusExtractor().fetch()
    assert result.source_mode == "fallback"
    assert "2 de 100 filas no parsean" in result.source_detail


@pytest.mark.parametrize(
    ("payload", "reason", "snapshots"),
    [
        ([], "0 filas", 1),
        ([None], "no devolvió una lista de registros", 1),
        # No es una lista: se rechaza antes de guardar un crudo sin sentido.
        ({"message": "error"}, "no devolvió una lista de registros", 0),
    ],
)
def test_fetch_falls_back_on_malformed_payload(data_dirs, monkeypatch, payload, reason, snapshots):
    _serve(monkeypatch, payload)
    result = RethusExtractor().fetch()
    assert result.source_mode == "fallback"
    assert reason in result.source_detail
    assert result.dataframe.height == len(RETHUS_FALLBACK_DATA)
    assert len(list((data_dirs / "raw").glob("*.json"))) == snapshots


@pytest.mark.parametrize("nested", [["53"], {"total": "53"}])
def test_fetch_falls_back_when_a_value_is_nested(data_dirs, monkeypatch, nested):
    _serve(monkeypatch, [{**_row(), "numeroregistros": nested}])
    result = RethusExtractor().fetch()
    assert result.source_mode == "fallback"
    assert "ComputeError" in result.source_detail
    assert len(list((data_dirs / "raw").glob("*.json"))) == 1


def test_fetch_falls_back_when_the_network_fails(data_dirs, monkeypatch):
    def no_network(*args: Any, **kwargs: Any) -> None:
        raise requests.ConnectionError("sin red")

    monkeypatch.setattr(module, "get_json", no_network)
    result = RethusExtractor().fetch()
    assert result.source_mode == "fallback"
    assert "sin red" in result.source_detail
    assert not list((data_dirs / "raw").glob("*.json"))


def test_fetch_propagates_unexpected_bugs_instead_of_hiding_as_fallback(monkeypatch):
    def broken() -> None:
        raise AttributeError("bug de programación simulado, no una falla de red")

    monkeypatch.setattr(module, "_fetch_all_rows", broken)
    with pytest.raises(AttributeError):
        RethusExtractor().fetch()


def test_extractor_dry_run_never_writes_staging(data_dirs, monkeypatch):
    _serve(monkeypatch, RETHUS_FALLBACK_DATA)
    result = RethusExtractor().run(dry_run=True)
    assert result.dataset == "rethus"
    assert result.source_mode == "live"
    assert not (data_dirs / "staging" / "rethus.csv").exists()
    assert not (data_dirs / "staging" / "rethus.metadata.json").exists()


def test_extractor_run_writes_staging_csv_and_metadata(data_dirs, monkeypatch):
    _serve(monkeypatch, [_row()])
    RethusExtractor().run()
    csv = pl.read_csv(data_dirs / "staging" / "rethus.csv", infer_schema=False)
    assert csv["cod_mpio"].to_list() == ["05120"]
    metadata = json.loads((data_dirs / "staging" / "rethus.metadata.json").read_text("utf-8"))
    assert metadata["source_mode"] == "live"
    assert metadata["record_count"] == 1
