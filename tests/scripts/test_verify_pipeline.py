import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "verify_pipeline", ROOT / "scripts" / "verify_pipeline.py"
)
assert _spec is not None and _spec.loader is not None
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)


def _write_catalog(tmp_path: Path, entries: list[dict[str, object]]) -> Path:
    catalog = tmp_path / "dataset_catalog.json"
    catalog.write_text(json.dumps({"datasets": entries}), "utf-8")
    return catalog


def _entry(name: str, source_mode: str) -> dict[str, object]:
    return {"dataset": name, "validation_status": "ok", "source_mode": source_mode}


def _run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entries: list[dict[str, object]]) -> int:
    monkeypatch.setattr(verify, "CATALOG_PATH", _write_catalog(tmp_path, entries))
    monkeypatch.setattr(verify, "STAGING_DIR", tmp_path)
    monkeypatch.setattr("sys.argv", ["verify_pipeline.py", "--require-live"])
    return int(verify.main())


def test_require_live_prints_source_detail_of_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "poi.metadata.json").write_text(
        json.dumps({"source_detail": "fallback tras ReadTimeout('timed out')"}), "utf-8"
    )
    code = _run(monkeypatch, tmp_path, [_entry("poi", "fallback"), _entry("ok", "live")])
    out = capsys.readouterr().out
    assert code == 1
    assert "source_detail: fallback tras ReadTimeout('timed out')" in out
    assert "[OK] ok: status=ok source_mode=live" in out


def test_require_live_still_fails_without_staging_metadata(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _run(monkeypatch, tmp_path, [_entry("poi", "fallback")])
    out = capsys.readouterr().out
    assert code == 1
    assert "se requiere 'live'" in out
    assert "source_detail" not in out


def test_staging_source_detail_tolerates_bad_metadata(tmp_path: Path) -> None:
    (tmp_path / "roto.metadata.json").write_text("{no es json", "utf-8")
    (tmp_path / "lista.metadata.json").write_text("[]", "utf-8")
    (tmp_path / "vacio.metadata.json").write_text(json.dumps({"source_detail": ""}), "utf-8")
    assert verify.staging_source_detail("roto", tmp_path) is None
    assert verify.staging_source_detail("lista", tmp_path) is None
    assert verify.staging_source_detail("vacio", tmp_path) is None
    assert verify.staging_source_detail("no_existe", tmp_path) is None
