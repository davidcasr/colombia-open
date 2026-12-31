# rethus

Talento humano en salud (médicos, enfermeros, auxiliares, especialistas…)
inscrito en el Registro Único Nacional del Talento Humano en Salud
(RETHUS), por perfil profesional, tipo de programa académico, municipio de
**residencia** y año, 2011-2025.

- **Fuente**: Ministerio de Salud y Protección Social (MinSalud) —
  ["Registro Único Nacional del Talento Humano en Salud - Rethus"](https://www.datos.gov.co/d/my8c-6xkk),
  vía la API Socrata de datos.gov.co.
- **Licencia**: CC BY-SA 4.0 (explícita en el portal, atribución a
  MinSalud) — ver `docs/licenses/data_licenses.md`.
- **Extractor**: `src/extractors/rethus_extractor.py`.
- **Filas esperadas**: 267812, confirmado en vivo el 2026-12-30. No se
  excluye ninguna.
- **Frecuencia declarada por la fuente**: anual. Última actualización de las
  filas: 2026-12-29.

El dato **ya viene agregado por la fuente** — no es microdato por persona.

## No sumes años: cada año parece un total, no un flujo

**Esta es la advertencia más importante del dataset.** Todo indica que
`numero_registros` es el personal existente **en** cada año (un stock), no
las inscripciones nuevas **de** ese año:

- El total nacional crece de 457 680 (2011) a 1 112 120 (2025). Sumar los 15
  años daría 11,8 millones de registros: contaría varias veces a las mismas
  personas.
- Se acerca al indicador oficial de MinSalud ["Número estimado de talento
  humano en salud"](https://www.datos.gov.co/d/5atd-7cac): 871 795 aquí
  frente a 813 140 en 2020.
- Para Medicina a nivel nacional también se acerca:

  | Año | `rethus` (`P07`) | Indicador oficial |
  |---|---:|---:|
  | 2011 | 68 314 | 79 382 |
  | 2020 | 116 356 | 121 183 |

- La [ficha técnica de ese indicador](https://www.minsalud.gov.co/sites/rid/Lists/BibliotecaDigital/RIDE/VS/TH/ficha-indicadores-talento-humano-pais.pdf)
  (2016) lo define como "efectivos, inventario o stock" de personas con
  formación en salud disponibles en el país, no de personas empleadas. No se
  calcula con el RETHUS: suma graduados y títulos convalidados, y resta
  defunciones, emigrantes y jubilados estimados. Que dos métodos distintos
  den cifras parecidas apoya la lectura de stock, pero esa definición es del
  indicador, no de `numero_registros`.

Tampoco es la suma de todas las inscripciones históricas: hasta 2021, la
serie anterior acumulaba 1 659 009 registros y esta reporta 927 895. La
fuente no explica la diferencia; podría excluir retiros o duplicados.

Es una **inferencia**: la fuente describe la columna solo como "estimación
número de registros" y no publica una nota metodológica. Para comparar
municipios o perfiles, filtra **un solo año**.

## La serie cambió después de v0.20.0

El 2026-12-29 MinSalud republicó este recurso con otra estructura y, al
parecer, otra medida ([issue #65](https://github.com/davidcasr/colombia-open/issues/65)).
El dataset conserva el nombre, pero **es un cambio incompatible: no unas ni
compares las dos series**. La columna del año cambió de nombre a propósito,
para que el código que usa `anio_registro` falle en vez de dar resultados
equivocados. Si filtras por `perfil_profesional`, actualiza el valor o usa
`cod_perfil`: un filtro con el formato anterior devuelve 0 filas.

| | Hasta v0.20.0 | Ahora |
|---|---|---|
| Qué parece medir | Registros nuevos de cada año | Personal existente en cada año |
| Años | 1900-2022 | 2011-2025 |
| Columna del año | `anio_registro` | `anio` |
| `perfil_profesional` | `P07 - MEDICINA` | `MEDICINA`, con `cod_perfil` = `P07` |
| `origen_titulo`, `tipo_institucion` | sí | la fuente ya no los publica |
| Registros sin municipio | excluidos (44 % del total) | la fuente ya no los reporta aparte |

La versión anterior ya no está en datos.gov.co. Sigue disponible en el
bundle de [v0.20.0](https://github.com/davidcasr/colombia-open/releases/tag/v0.20.0)
(ver "Para fijar una versión exacta de los datos" en el README).

## Esquema

| Columna | Tipo | Descripción |
|---|---|---|
| `cod_dpto` | string (2 dígitos) | Código DIVIPOLA del departamento de residencia: los 2 primeros dígitos de `cod_mpio` (la fuente no lo trae aparte). **Nunca convertir a int.** |
| `nombre_dpto` | string | Nombre del departamento tal cual la fuente. |
| `cod_mpio` | string (5 dígitos) | Código DIVIPOLA del municipio de residencia — join key hacia `municipios`. La fuente omite el cero inicial en Antioquia y Atlántico; aquí ya está restaurado. **Nunca convertir a int.** |
| `nombre_mpio` | string | Nombre del municipio tal cual la fuente. |
| `tipo_programa` | string | AUXILIAR, TÉCNICO PROFESIONAL, TECNOLOGÍA, UNIVERSITARIA, ESPECIALIZACIÓN, MAESTRÍA o DOCTORADO. |
| `cod_perfil` | string | Código del perfil profesional en la fuente (ej. "P07", "A02"). 147 valores. |
| `perfil_profesional` | string | Nombre del perfil (ej. "MEDICINA", "AUXILIAR EN ENFERMERÍA"). |
| `anio` | int | Año de la cifra (`ano_inscripcion` en la fuente), 2011-2025. |
| `numero_registros` | int | Registros de talento humano para esa combinación, según la estimación de la fuente. **No sumar entre años.** |

Clave primaria: `(cod_mpio, tipo_programa, cod_perfil, anio)`, validada en
cada build.

## Uso

```python
import polars as pl
from colombia_open import ColombiaOpen

hub = ColombiaOpen()
talento = hub.load_polars("rethus")

# Médicos por municipio en 2025
(
    talento.filter((pl.col("anio") == 2025) & (pl.col("cod_perfil") == "P07"))
    .select("cod_mpio", "nombre_mpio", "numero_registros")
    .sort("numero_registros", descending=True)
)

# Evolución nacional: se suma dentro de cada año, nunca entre años
talento.group_by("anio").agg(pl.col("numero_registros").sum()).sort("anio")

# Médicos por 10 mil habitantes en 2025: join con demografia
poblacion = hub.load_polars("demografia").filter(
    (pl.col("area_geografica") == "Total") & (pl.col("anio") == 2025)
)
(
    talento.filter((pl.col("anio") == 2025) & (pl.col("cod_perfil") == "P07"))
    .join(poblacion.select("cod_mpio", "poblacion"), on="cod_mpio")
    .with_columns((pl.col("numero_registros") / pl.col("poblacion") * 10_000).alias("tasa"))
    .sort("tasa", descending=True)
)
```

## Limitaciones conocidas

- **Cada año parece un total, no un flujo** — ver la sección de arriba.
- **2017 parece defectuoso.** El total baja de 701 743 (2016) a 674 472 y
  vuelve a subir a 751 424 (2018), mientras el indicador oficial crece sin
  interrupción. Se publica tal cual la fuente; evita usar 2017 como año base
  de una comparación.
- **Es residencia del profesional, no el lugar donde ejerce.** No equivale a
  la oferta de servicios de salud del municipio.
- **No se sabe cómo asignó la fuente el municipio.** En la versión anterior
  el 44 % de los registros no tenía municipio; en esta todos lo tienen, sin
  explicación de MinSalud.
- **Hay municipios con cifras inverosímiles.** En 2025, siete municipios de
  menos de 25 mil habitantes (contando solo los que tienen 100 registros o
  más) superan la tasa de Tunja (687 registros por 10 mil habitantes), la
  mayor entre los municipios de más de 100 mil: Puerto Carreño (`99001`),
  Agua de Dios (`25001`), Providencia (`88564`), Fortul (`81300`), Boyacá
  (`15104`), Nariño (`52480`) y El Encanto (`91263`). Suman 18 388 registros, el 1,7 % del total nacional.
  - Puerto Carreño pasa de 267 (2017) a 10 169 (2024) registros, y baja a
    7727 en 2025, con 24 341 habitantes. Ocurre en casi todos los perfiles.
  - Agua de Dios ya tenía 2599 en 2011; en 2025 tiene 4536, con 11 838
    habitantes.
  - Parece un problema de asignación de municipio en la fuente; se publica
    sin corregir. Los totales nacionales no se afectan, pero sí las tasas
    por habitante de esos municipios y de departamentos poco poblados, sobre
    todo Vichada.
- **Una persona puede aparecer en varios perfiles** (por ejemplo, pregrado y
  especialización), así que el total de registros no es necesariamente el
  número de personas.
- **17 filas con `numero_registros` 0**, tal cual la fuente.
- **3 códigos de municipio (72 filas) no están en `municipios`**: `11999`
  (Bogotá), `27086` (Belén de Bajirá) y `94663` (Mapiripana). El validador
  los reporta como warning, igual que en los demás datasets de entidades
  distintas al DANE.
