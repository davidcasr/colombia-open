import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "check_example_notebooks", ROOT / "scripts" / "check_example_notebooks.py"
)
assert _spec is not None and _spec.loader is not None
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)


def _write_repo(tmp_path: Path, datasets: list[str]) -> tuple[Path, Path]:
    registry = tmp_path / "datasets.json"
    registry.write_text(json.dumps({name: {"description": "x"} for name in datasets}), "utf-8")
    notebooks = tmp_path / "notebooks"
    notebooks.mkdir()
    (notebooks / "README.md").write_text("", "utf-8")
    return registry, notebooks


def _add_notebook(
    notebooks: Path, filename: str, dataset: str, *, outputs: list[object] | None = None
) -> None:
    cell = {
        "cell_type": "code",
        "metadata": {},
        "execution_count": None,
        "outputs": outputs or [],
        "source": [f'df = hub.load_polars("{dataset}")'],
    }
    (notebooks / filename).write_text(json.dumps({"cells": [cell]}), "utf-8")
    readme = notebooks / "README.md"
    readme.write_text(
        readme.read_text("utf-8")
        + f"| [{filename}]({filename}) | x | [b]({gate.COLAB_PREFIX}{filename}) |\n",
        "utf-8",
    )


def test_real_repo_has_a_notebook_for_every_dataset():
    assert gate.check_notebooks() == []


def test_complete_notebook_passes(tmp_path):
    registry, notebooks = _write_repo(tmp_path, ["agro_eva"])
    _add_notebook(notebooks, "14_agro_eva.ipynb", "agro_eva")
    assert gate.check_notebooks(registry, notebooks, frozenset()) == []


def test_new_dataset_without_notebook_fails(tmp_path):
    registry, notebooks = _write_repo(tmp_path, ["agro_eva"])
    problems = gate.check_notebooks(registry, notebooks, frozenset())
    assert problems == ["agro_eva: falta examples/notebooks/NN_agro_eva.ipynb"]


def test_known_missing_is_tolerated_but_flagged_once_it_has_a_notebook(tmp_path):
    registry, notebooks = _write_repo(tmp_path, ["agro_eva"])
    assert gate.check_notebooks(registry, notebooks, frozenset({"agro_eva"})) == []
    _add_notebook(notebooks, "14_agro_eva.ipynb", "agro_eva")
    problems = gate.check_notebooks(registry, notebooks, frozenset({"agro_eva"}))
    assert any("quítalo de KNOWN_MISSING" in p for p in problems)


def test_notebook_must_load_its_own_dataset(tmp_path):
    registry, notebooks = _write_repo(tmp_path, ["agro_eva"])
    _add_notebook(notebooks, "14_agro_eva.ipynb", "municipios")
    problems = gate.check_notebooks(registry, notebooks, frozenset())
    assert any('load_polars("agro_eva")' in p for p in problems)


def test_saved_outputs_are_rejected(tmp_path):
    registry, notebooks = _write_repo(tmp_path, ["agro_eva"])
    _add_notebook(notebooks, "14_agro_eva.ipynb", "agro_eva", outputs=[{"output_type": "stream"}])
    problems = gate.check_notebooks(registry, notebooks, frozenset())
    assert any("outputs guardados" in p for p in problems)


def test_notebook_without_readme_row_fails(tmp_path):
    registry, notebooks = _write_repo(tmp_path, ["agro_eva"])
    _add_notebook(notebooks, "14_agro_eva.ipynb", "agro_eva")
    (notebooks / "README.md").write_text("", "utf-8")
    problems = gate.check_notebooks(registry, notebooks, frozenset())
    assert any("falta su fila" in p for p in problems)
    assert any("badge de Colab" in p for p in problems)
