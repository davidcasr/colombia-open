"""Fachada de validación: siempre importar `validate_*` desde aquí, nunca
desde el submódulo de dominio directamente (mantiene un solo punto de
registro — ver `scripts/check_validation_registration.py`)."""

from collections.abc import Callable

from ._agro import validate_agro_eva as validate_agro_eva
from ._calidad_aire import validate_calidad_aire as validate_calidad_aire
from ._delincuencia import (
    validate_delincuencia_delitos_sexuales as validate_delincuencia_delitos_sexuales,
)
from ._delincuencia import validate_delincuencia_extorsion as validate_delincuencia_extorsion
from ._delincuencia import (
    validate_delincuencia_homicidios as validate_delincuencia_homicidios,
)
from ._delincuencia import (
    validate_delincuencia_homicidios_transito as validate_delincuencia_homicidios_transito,
)
from ._delincuencia import (
    validate_delincuencia_hurto_modalidades as validate_delincuencia_hurto_modalidades,
)
from ._delincuencia import (
    validate_delincuencia_hurto_personas as validate_delincuencia_hurto_personas,
)
from ._delincuencia import (
    validate_delincuencia_lesiones_personales as validate_delincuencia_lesiones_personales,
)
from ._delincuencia import validate_delincuencia_secuestro as validate_delincuencia_secuestro
from ._delincuencia import (
    validate_delincuencia_violencia_intrafamiliar as validate_delincuencia_violencia_intrafamiliar,
)
from ._demografia import validate_demografia as validate_demografia
from ._educacion import validate_educacion_establecimientos as validate_educacion_establecimientos
from ._educacion import validate_educacion_saber11 as validate_educacion_saber11
from ._infraestructura import validate_infraestructura_poi as validate_infraestructura_poi
from ._macroeconomia import validate_macroeconomia_trm as validate_macroeconomia_trm
from ._salud import validate_rethus as validate_rethus
from ._territorio import validate_departamentos as validate_departamentos
from ._territorio import validate_municipios as validate_municipios
from ._territorio import validate_municipios_geometria as validate_municipios_geometria
from .result import ValidationResult as ValidationResult

VALIDATORS: dict[str, Callable[..., ValidationResult]] = {
    "calidad_aire": validate_calidad_aire,
    "departamentos": validate_departamentos,
    "municipios": validate_municipios,
    "municipios_geometria": validate_municipios_geometria,
    "demografia": validate_demografia,
    "educacion_establecimientos": validate_educacion_establecimientos,
    "delincuencia_hurto_personas": validate_delincuencia_hurto_personas,
    "delincuencia_lesiones_personales": validate_delincuencia_lesiones_personales,
    "delincuencia_hurto_modalidades": validate_delincuencia_hurto_modalidades,
    "delincuencia_homicidios": validate_delincuencia_homicidios,
    "delincuencia_homicidios_transito": validate_delincuencia_homicidios_transito,
    "delincuencia_delitos_sexuales": validate_delincuencia_delitos_sexuales,
    "delincuencia_violencia_intrafamiliar": validate_delincuencia_violencia_intrafamiliar,
    "delincuencia_extorsion": validate_delincuencia_extorsion,
    "delincuencia_secuestro": validate_delincuencia_secuestro,
    "infraestructura_poi": validate_infraestructura_poi,
    "educacion_saber11": validate_educacion_saber11,
    "macroeconomia_trm": validate_macroeconomia_trm,
    "rethus": validate_rethus,
    "agro_eva": validate_agro_eva,
}

__all__ = [
    "VALIDATORS",
    "ValidationResult",
    "validate_agro_eva",
    "validate_calidad_aire",
    "validate_delincuencia_delitos_sexuales",
    "validate_delincuencia_extorsion",
    "validate_delincuencia_homicidios",
    "validate_delincuencia_homicidios_transito",
    "validate_delincuencia_hurto_modalidades",
    "validate_delincuencia_hurto_personas",
    "validate_delincuencia_lesiones_personales",
    "validate_delincuencia_secuestro",
    "validate_delincuencia_violencia_intrafamiliar",
    "validate_demografia",
    "validate_departamentos",
    "validate_educacion_establecimientos",
    "validate_educacion_saber11",
    "validate_infraestructura_poi",
    "validate_macroeconomia_trm",
    "validate_municipios",
    "validate_municipios_geometria",
    "validate_rethus",
]
