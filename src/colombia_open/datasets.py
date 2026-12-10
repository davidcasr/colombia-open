"""Enum canónico de datasets publicados. Actualizar a mano al agregar una
fuente nueva (ver `.claude/skills/new-source/SKILL.md`, paso final)."""

from __future__ import annotations

import enum
from difflib import get_close_matches


class Dataset(enum.StrEnum):
    DEPARTAMENTOS = "departamentos"
    MUNICIPIOS = "municipios"
    MUNICIPIOS_GEOMETRIA = "municipios_geometria"
    DEMOGRAFIA = "demografia"
    EDUCACION_ESTABLECIMIENTOS = "educacion_establecimientos"
    DELINCUENCIA_HURTO_PERSONAS = "delincuencia_hurto_personas"
    DELINCUENCIA_LESIONES_PERSONALES = "delincuencia_lesiones_personales"
    DELINCUENCIA_HURTO_MODALIDADES = "delincuencia_hurto_modalidades"
    DELINCUENCIA_HOMICIDIOS = "delincuencia_homicidios"
    DELINCUENCIA_HOMICIDIOS_TRANSITO = "delincuencia_homicidios_transito"
    DELINCUENCIA_DELITOS_SEXUALES = "delincuencia_delitos_sexuales"
    DELINCUENCIA_VIOLENCIA_INTRAFAMILIAR = "delincuencia_violencia_intrafamiliar"
    DELINCUENCIA_EXTORSION = "delincuencia_extorsion"
    DELINCUENCIA_SECUESTRO = "delincuencia_secuestro"
    INFRAESTRUCTURA_POI = "infraestructura_poi"
    EDUCACION_SABER11 = "educacion_saber11"
    MACROECONOMIA_TRM = "macroeconomia_trm"
    CALIDAD_AIRE = "calidad_aire"
    RETHUS = "rethus"
    AGRO_EVA = "agro_eva"

    @classmethod
    def from_string(cls, name: str) -> Dataset:
        try:
            return cls(name)
        except ValueError as exc:
            matches = get_close_matches(name, cls.values(), n=1)
            hint = f" ¿Quisiste decir '{matches[0]}'?" if matches else ""
            raise ValueError(
                f"Dataset '{name}' no es válido.{hint} Valores posibles: {', '.join(cls.values())}"
            ) from exc

    @classmethod
    def values(cls) -> list[str]:
        return [member.value for member in cls]
