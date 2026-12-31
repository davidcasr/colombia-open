"""Orquestador: tabla de fuentes, `--only` y conservación del catálogo.

Sin red: los extractores son dobles que devuelven un DataFrame fijo.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from colombia_open.exceptions import ColombiaOpenCacheError
from src import build_pipeline
from src.build_pipeline import SOURCES, BuildError, Output, Source, build, main
from src.builders import catalog
from src.builders.catalog import merge_catalog_entries
from src.extractors.base import BaseExtractor, ExtractionResult, ReusePolicy
from src.registry import load_registry
from src.validation import ValidationResult

_POLICY = ReusePolicy("open-attribution", "CC BY 4.0", "https://example.org", True, True, "")


def _extractor(
    name: str,
    df: pl.DataFrame,
    calls: list[tuple[str, dict[str, Any]]],
    clock: Iterator[int],
) -> type[BaseExtractor]:
    class Fake(BaseExtractor):
        @property
        def dataset_name(self) -> str:
            return name

        def fetch(self, **kwargs: Any) -> ExtractionResult:
            raise NotImplementedError

        def write_staging(self, result: ExtractionResult) -> Path:
            raise NotImplementedError

        def run(self, dry_run: bool = False, **kwargs: Any) -> ExtractionResult:
            calls.append((name, kwargs))
            # Reloj propio: dos builds seguidos caen en el mismo tick de Windows.
            tick = next(clock)

            return ExtractionResult(
                name,
                df.with_columns(corrida=pl.lit(tick)),  # cada extracción trae datos distintos
                name,
                "https://example.org",
                "live",
                _POLICY,
                retrieved_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=tick),
            )

    return Fake


def _validate(
    df: pl.DataFrame,
    metadata: Any = None,
    *,
    references: dict[str, set[str]] | None = None,
) -> ValidationResult:
    orphans = [
        code
        for column, valid in (references or {}).items()
        for code in df[column]
        if code not in valid
    ]

    return ValidationResult(
        "x", "error" if orphans else "ok", df.height, [f"huérfano {c}" for c in orphans]
    )


@pytest.fixture
def normalized(tmp_path: Path) -> Path:
    """`data/normalized/` de un clon nuevo: la carpeta todavía no existe."""

    return tmp_path / "data" / "normalized"


@pytest.fixture
def pipeline(monkeypatch: pytest.MonkeyPatch, normalized: Path) -> list[tuple[str, dict[str, Any]]]:
    """Tres fuentes: municipios, geometría (valida contra municipios) y POI
    (además recibe la geometría). Devuelve el registro de extracciones."""
    calls: list[tuple[str, dict[str, Any]]] = []
    df = pl.DataFrame({"cod_mpio": ["05001"]})
    clock = count()

    names = ("municipios", "municipios_geometria", "infraestructura_poi")
    monkeypatch.setattr(
        build_pipeline,
        "SOURCES",
        (
            Source(_extractor(names[0], df, calls, clock), (Output(names[0]),)),
            Source(_extractor(names[1], df, calls, clock), (Output(names[1]),)),
            Source(_extractor(names[2], df, calls, clock), (Output(names[2]),), inputs=(names[1],)),
        ),
    )
    refs = {"cod_mpio": "municipios"}
    registry = {
        name: replace(load_registry()[name], references={} if name == "municipios" else refs)
        for name in names
    }
    monkeypatch.setattr(build_pipeline, "load_registry", lambda: registry)
    monkeypatch.setattr(build_pipeline, "VALIDATORS", dict.fromkeys(names, _validate))
    monkeypatch.setattr(build_pipeline, "NORMALIZED_DIR", normalized)
    monkeypatch.setattr(build_pipeline, "CATALOG_PATH", normalized / "dataset_catalog.json")
    monkeypatch.setattr(catalog, "CATALOG_PATH", normalized / "dataset_catalog.json")

    def no_download() -> Path:
        raise AssertionError("no debería descargar el bundle")

    monkeypatch.setattr(build_pipeline, "download_and_cache_bundle", no_download)

    return calls


@pytest.fixture
def bundle(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Bundle de un release que trae `municipios`, pero no `municipios_geometria`."""
    path = tmp_path_factory.mktemp("bundle")
    pl.DataFrame({"cod_mpio": ["05001"]}).write_parquet(path / "municipios.parquet")
    (path / "municipios.json").write_text("[]", "utf-8")
    (path / "_sha256.json").write_text("{}", "utf-8")
    entry = {
        "dataset": "municipios",
        "validation_status": "ok",
        "source_mode": "live",
        "record_count": 1,
        "origin": "release",
    }
    (path / "dataset_catalog.json").write_text(json.dumps({"datasets": [entry]}), "utf-8")
    monkeypatch.setattr(build_pipeline, "download_and_cache_bundle", lambda: path)

    return path


def _catalog(normalized: Path) -> dict[str, dict[str, Any]]:
    data = json.loads((normalized / "dataset_catalog.json").read_text("utf-8"))

    return {entry["dataset"]: entry for entry in data["datasets"]}


def _files(normalized: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in normalized.iterdir()}


def _changed(before: dict[str, bytes], after: dict[str, bytes]) -> set[str]:
    return {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}


def test_sources_cover_the_registry_exactly_once() -> None:
    datasets = [output.dataset for source in SOURCES for output in source.outputs]
    assert len(datasets) == len(set(datasets))
    assert set(datasets) == set(load_registry())


def test_sources_run_after_their_dependencies() -> None:
    registry = load_registry()
    built: set[str] = set()
    for source in SOURCES:
        assert source.dependencies(registry) <= built, source.extractor.__name__
        built |= {output.dataset for output in source.outputs}


def test_full_build_runs_every_source(pipeline: list[Any], normalized: Path) -> None:
    entries = build()  # `pipeline` hace fallar cualquier descarga del bundle
    order = ["municipios", "municipios_geometria", "infraestructura_poi"]
    assert [name for name, _ in pipeline] == order
    assert [entry["dataset"] for entry in entries] == order
    assert list(_catalog(normalized)) == order
    assert list(pipeline[2][1]) == ["municipios_geometria"]


def test_only_updates_its_entry_and_keeps_the_rest(pipeline: list[Any], normalized: Path) -> None:
    build()
    before = _catalog(normalized)
    files = _files(normalized)
    pipeline.clear()

    entries = build(only="municipios_geometria")

    after = _catalog(normalized)
    assert [name for name, _ in pipeline] == ["municipios_geometria"]
    assert [entry["dataset"] for entry in entries] == ["municipios_geometria"]
    assert list(after) == list(before)
    assert after["municipios"] == before["municipios"]
    assert after["infraestructura_poi"] == before["infraestructura_poi"]
    refreshed = "refreshed_at_utc"
    assert after["municipios_geometria"][refreshed] != before["municipios_geometria"][refreshed]
    assert _changed(files, _files(normalized)) == {
        "municipios_geometria.parquet",
        "municipios_geometria.json",
        "dataset_catalog.json",
    }


def test_only_rebuilds_every_output_of_a_shared_extractor(
    pipeline: list[Any],
    normalized: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Como DIVIPOLA: `departamentos` y `municipios` salen de una sola extracción,
    y `municipios` se valida contra los `departamentos` recién derivados."""
    df = pl.DataFrame({"cod_dpto": ["05", "08"], "cod_mpio": ["05001", "08001"]})
    outputs = (
        Output("departamentos", derive=lambda df: df.head(1)),
        Output("municipios", derive=lambda df: df.select("cod_dpto", "cod_mpio", "corrida")),
    )
    source = Source(_extractor("divipola", df, pipeline, count()), outputs)
    registry = {
        "departamentos": replace(load_registry()["departamentos"], references={}),
        "municipios": replace(
            load_registry()["municipios"], references={"cod_dpto": "departamentos"}
        ),
    }
    monkeypatch.setattr(build_pipeline, "SOURCES", (source,))
    monkeypatch.setattr(build_pipeline, "load_registry", lambda: registry)
    monkeypatch.setattr(build_pipeline, "VALIDATORS", dict.fromkeys(registry, _validate))
    build()
    files = _files(normalized)
    pipeline.clear()
    # Contra este archivo viejo, `municipios` no tendría huérfanos.
    df.select("cod_dpto").write_parquet(normalized / "departamentos.parquet")

    entries = build(only="departamentos")

    assert [name for name, _ in pipeline] == ["divipola"]
    assert [(e["dataset"], e["record_count"], e["errors"]) for e in entries] == [
        ("departamentos", 1, []),
        ("municipios", 2, ["huérfano 08"]),
    ]
    assert _changed(files, _files(normalized)) == set(files)


def test_only_passes_inputs_from_normalized(pipeline: list[Any]) -> None:
    build()
    pipeline.clear()
    build(only="infraestructura_poi")
    [(name, kwargs)] = pipeline
    assert name == "infraestructura_poi"
    assert kwargs["municipios_geometria"]["cod_mpio"].to_list() == ["05001"]


def test_only_validates_against_normalized_references(
    pipeline: list[Any],
    normalized: Path,
) -> None:
    build()
    pl.DataFrame({"cod_mpio": ["11001"]}).write_parquet(normalized / "municipios.parquet")
    [entry] = build(only="municipios_geometria")
    assert entry["errors"] == ["huérfano 05001"]


def test_only_starts_from_the_release_bundle_in_a_fresh_clone(
    pipeline: list[Any],
    bundle: Path,
    normalized: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    before = (bundle / "dataset_catalog.json").read_bytes()
    assert not normalized.exists()

    [entry] = build(only="municipios_geometria")

    captured = capsys.readouterr()
    assert "se parte del bundle del último release" in captured.err
    assert captured.out == ""  # stdout queda solo para el resultado del build
    assert entry["validation_status"] == "ok"
    assert [name for name, _ in pipeline] == ["municipios_geometria"]
    result = _catalog(normalized)
    assert list(result) == ["municipios", "municipios_geometria"]
    assert result["municipios"]["origin"] == "release"
    assert (normalized / "municipios.json").exists()
    assert not (normalized / "_sha256.json").exists()
    # El caché de la librería no se toca: se copia, no se escribe encima.
    assert (bundle / "dataset_catalog.json").read_bytes() == before


def test_interrupted_bundle_copy_leaves_no_catalog(
    pipeline: list[Any],
    bundle: Path,
    normalized: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    copyfile = shutil.copyfile

    def interrupted(src: Path, dst: Path) -> None:
        if src.name == "municipios.json":
            raise OSError("disco lleno")
        copyfile(src, dst)

    monkeypatch.setattr(build_pipeline.shutil, "copyfile", interrupted)
    with pytest.raises(OSError, match="disco lleno"):
        build(only="municipios_geometria")
    # Sin catálogo, la copia a medias no se toma por un build completo.
    assert not (normalized / "dataset_catalog.json").exists()
    assert pipeline == []


def test_only_reports_a_bundle_that_cannot_be_downloaded(
    pipeline: list[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def offline() -> Path:
        raise ColombiaOpenCacheError("sin red")

    monkeypatch.setattr(build_pipeline, "download_and_cache_bundle", offline)
    assert main(["--only", "municipios"]) == 2
    assert "sin red" in capsys.readouterr().err
    assert pipeline == []


def test_only_fails_before_extracting_if_a_dependency_is_missing(
    pipeline: list[Any],
    bundle: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--only", "infraestructura_poi"]) == 2
    err = capsys.readouterr().err
    assert "--only municipios\n" not in err
    assert "--only municipios_geometria\n" in err
    assert pipeline == []


def _edit_catalog(normalized: Path, dataset: str, **changes: Any) -> None:
    path = normalized / "dataset_catalog.json"
    data = json.loads(path.read_text("utf-8"))
    for entry in data["datasets"]:
        if entry["dataset"] == dataset:
            entry.update(changes)
    path.write_text(json.dumps(data), "utf-8")


def test_only_rejects_a_dependency_that_did_not_validate(
    pipeline: list[Any],
    normalized: Path,
) -> None:
    build()
    pipeline.clear()
    _edit_catalog(normalized, "municipios", validation_status="error")
    with pytest.raises(BuildError, match="no validó: municipios"):
        build(only="municipios_geometria")
    assert pipeline == []


def test_only_rejects_a_dependency_whose_file_was_deleted(
    pipeline: list[Any],
    normalized: Path,
) -> None:
    build()
    pipeline.clear()
    (normalized / "municipios.parquet").unlink()
    with pytest.raises(BuildError, match="Falta construir antes, o no validó: municipios"):
        build(only="municipios_geometria")
    assert pipeline == []


def test_only_rejects_a_dependency_rewritten_by_an_interrupted_build(
    pipeline: list[Any],
    normalized: Path,
) -> None:
    build()
    pipeline.clear()
    # El build completo escribe los parquet uno a uno y el catálogo al final.
    pl.DataFrame({"cod_mpio": ["05001", "11001"]}).write_parquet(normalized / "municipios.parquet")
    with pytest.raises(BuildError, match="municipios no coincide con el catálogo"):
        build(only="municipios_geometria")
    assert pipeline == []


def test_only_warns_about_dependents_that_were_not_revalidated(
    pipeline: list[Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    build()
    build(only="municipios")
    err = capsys.readouterr().err
    assert "dependen de municipios: municipios_geometria, infraestructura_poi." in err
    build(only="infraestructura_poi")  # nadie depende de esta
    assert capsys.readouterr().err == ""


def test_only_warns_about_a_dependency_in_fallback(
    pipeline: list[Any],
    normalized: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    build()
    _edit_catalog(normalized, "municipios", source_mode="fallback")
    build(only="municipios_geometria")
    assert "municipios no está en live" in capsys.readouterr().err


def test_only_does_not_overwrite_data_without_catalog(
    pipeline: list[Any],
    bundle: Path,
    normalized: Path,
) -> None:
    normalized.mkdir(parents=True)
    local = normalized / "municipios.parquet"
    pl.DataFrame({"cod_mpio": ["99999"]}).write_parquet(local)
    with pytest.raises(BuildError, match="build interrumpido"):
        build(only="municipios_geometria")
    assert pl.read_parquet(local)["cod_mpio"].to_list() == ["99999"]
    assert pipeline == []


@pytest.mark.parametrize("content", ['{"datasets": [', "{}"], ids=["truncado", "sin-datasets"])
def test_only_fails_before_extracting_if_the_catalog_is_corrupt(
    pipeline: list[Any],
    normalized: Path,
    content: str,
) -> None:
    normalized.mkdir(parents=True)
    (normalized / "dataset_catalog.json").write_text(content, "utf-8")
    with pytest.raises(BuildError, match="No se pudo leer"):
        build(only="municipios")
    assert pipeline == []


def test_interrupted_catalog_write_keeps_the_previous_one(
    pipeline: list[Any],
    normalized: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build()
    before = _catalog(normalized)

    def interrupted(*args: Any) -> None:
        raise OSError("interrumpido")

    monkeypatch.setattr(catalog.os, "replace", interrupted)
    with pytest.raises(OSError, match="interrumpido"):
        catalog.write_dataset_catalog([])
    assert _catalog(normalized) == before
    assert not list(normalized.glob(".*.tmp"))


def test_only_rejects_an_unknown_dataset(pipeline: list[Any]) -> None:
    with pytest.raises(BuildError, match=r"No existe el dataset 'nope'.*municipios"):
        build(only="nope")
    assert pipeline == []


def test_main_prints_the_line_that_goes_in_the_pr(
    pipeline: list[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    build()
    result = ValidationResult("x", "ok", 1, warnings=["revisar"])
    monkeypatch.setitem(build_pipeline.VALIDATORS, "municipios", lambda *_, **__: result)
    assert main(["--only", "municipios"]) == 0
    out = capsys.readouterr().out
    assert out == "[OK ] municipios: 1 filas (live)\n    warning: revisar\n"


def test_only_fails_if_the_dataset_does_not_validate(
    pipeline: list[Any],
    normalized: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    build()
    pl.DataFrame({"cod_mpio": ["11001"]}).write_parquet(normalized / "municipios.parquet")
    assert main(["--only", "municipios_geometria"]) == 1
    out = capsys.readouterr().out
    assert out == "[ERROR] municipios_geometria: 1 filas (live)\n    error: huérfano 05001\n"


def test_merge_replaces_in_place_and_appends_new() -> None:
    current = [{"dataset": "a", "v": 1}, {"dataset": "b", "v": 1}]
    updated = [{"dataset": "a", "v": 2}, {"dataset": "c", "v": 2}]
    assert [(e["dataset"], e["v"]) for e in merge_catalog_entries(current, updated)] == [
        ("a", 2),
        ("b", 1),
        ("c", 2),
    ]
