"""`clean_name` está duplicada a propósito: la librería pública no puede
importar de `builders/` (regla 6 de `CLAUDE.md`). Estos tests fijan su
comportamiento y verifican que ambas copias no diverjan — si lo hicieran, la
búsqueda por nombre dejaría de coincidir con las columnas `*_clean`
publicadas."""

import pytest

from colombia_open.text import clean_name
from src.builders.datasets import clean_name as builder_clean_name

CASES = [
    pytest.param("Nariño", "narino", id="enie"),
    pytest.param("Güicán", "guican", id="dieresis"),
    pytest.param("Narin\u0303o", "narino", id="tilde-unicode-descompuesta"),
    pytest.param("BOGOTÁ, D.C.", "bogota_d_c", id="puntuacion"),
    pytest.param("  El   Carmen  ", "el_carmen", id="espacios-repetidos"),
    pytest.param("San-Andrés - Islas", "san_andres_islas", id="guiones"),
    pytest.param("Comuna 13", "comuna_13", id="digitos"),
    pytest.param("", "", id="vacio"),
    pytest.param("¡.,-_ !", "", id="solo-simbolos"),
]

REAL_NAMES = [
    "San José de Cúcuta",
    "Archipiélago de San Andrés, Providencia y Santa Catalina",
    "El Carmen de Viboral",
    "Güepsa",
    "Bogotá, D.C.",
]


@pytest.mark.parametrize(("value", "expected"), CASES)
def test_clean_name_normalizes(value: str, expected: str):
    assert clean_name(value) == expected


@pytest.mark.parametrize("value", [*REAL_NAMES, *(case.values[0] for case in CASES)])
def test_clean_name_matches_builder_implementation(value: str):
    assert clean_name(value) == builder_clean_name(value)
