#!/usr/bin/env python
"""Gate anti-drift: todo dataset del registro debe tener su notebook de
ejemplo en `examples/notebooks/` (ver `.claude/skills/new-source/SKILL.md`,
paso 7). Por dataset exige:

- exactamente un `NN_{dataset}.ipynb`;
- que el notebook cargue su propio dataset (`load_polars("{dataset}")`);
- que se versione sin outputs (se ejecutan en Colab contra el bundle vivo,
  un output guardado queda desactualizado en el siguiente release);
- una fila en `examples/notebooks/README.md` con su badge de Colab.

Lee el registro como JSON plano, sin importar `src` (mismo criterio que
`check_source_urls.py`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
REGISTRY_PATH = ROOT_DIR / "data" / "registry" / "datasets.json"
NOTEBOOKS_DIR = ROOT_DIR / "examples" / "notebooks"
COLAB_PREFIX = (
    "https://colab.research.google.com/github/davidcasr/colombia-open/blob/main/examples/notebooks/"
)

# Deuda previa a este gate (2026-11-28): datasets publicados sin notebook.
# No agregues nombres aquí — un dataset nuevo trae su notebook en el mismo PR.
# Quita el nombre en cuanto su notebook exista (el gate falla si sobra).
KNOWN_MISSING: frozenset[str] = frozenset(
    {"delincuencia_homicidios", "delincuencia_homicidios_transito"}
)

_NOTEBOOK_NAME = re.compile(r"^\d{2}_(?P<dataset>[a-z0-9_]+)\.ipynb$")


def check_notebooks(
    registry_path: Path = REGISTRY_PATH,
    notebooks_dir: Path = NOTEBOOKS_DIR,
    known_missing: frozenset[str] = KNOWN_MISSING,
) -> list[str]:
    """Devuelve la lista de problemas encontrados (vacía = OK)."""
    registry: dict[str, dict[str, object]] = json.loads(registry_path.read_text(encoding="utf-8"))
    datasets = [name for name, entry in registry.items() if not entry.get("alias_for")]
    readme_path = notebooks_dir / "README.md"
    readme = readme_path.read_text(encoding="utf-8") if readme_path.is_file() else ""

    by_dataset: dict[str, list[Path]] = {}
    for path in sorted(notebooks_dir.glob("*.ipynb")):
        match = _NOTEBOOK_NAME.match(path.name)
        if match:
            by_dataset.setdefault(match["dataset"], []).append(path)

    problems: list[str] = []
    for dataset in datasets:
        paths = by_dataset.get(dataset, [])
        if not paths:
            if dataset not in known_missing:
                problems.append(f"{dataset}: falta examples/notebooks/NN_{dataset}.ipynb")
            continue
        if dataset in known_missing:
            problems.append(f"{dataset}: ya tiene notebook, quítalo de KNOWN_MISSING")
        if len(paths) > 1:
            problems.append(f"{dataset}: más de un notebook ({', '.join(p.name for p in paths)})")
        for path in paths:
            problems.extend(_check_notebook(path, dataset, readme))
    return problems


def _check_notebook(path: Path, dataset: str, readme: str) -> list[str]:
    problems: list[str] = []
    notebook = json.loads(path.read_text(encoding="utf-8"))
    code_cells = [c for c in notebook.get("cells", []) if c.get("cell_type") == "code"]
    source = "\n".join("".join(c.get("source", [])) for c in code_cells)
    if not re.search(rf"load_polars\(\s*[\"']{re.escape(dataset)}[\"']", source):
        problems.append(f'{path.name}: no carga su dataset con load_polars("{dataset}")')
    if any(c.get("outputs") for c in code_cells):
        problems.append(f"{path.name}: tiene outputs guardados — límpialos antes de versionar")
    if f"]({path.name})" not in readme:
        problems.append(f"{path.name}: falta su fila en examples/notebooks/README.md")
    if f"{COLAB_PREFIX}{path.name}" not in readme:
        problems.append(f"{path.name}: falta su badge de Colab en examples/notebooks/README.md")
    return problems


def main() -> int:
    problems = check_notebooks()
    if problems:
        print("Notebooks de ejemplo incompletos (ver .claude/skills/new-source/SKILL.md, paso 7):")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print(
        f"OK: todos los datasets del registro tienen notebook de ejemplo "
        f"({len(KNOWN_MISSING)} pendientes conocidos: {', '.join(sorted(KNOWN_MISSING))})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
