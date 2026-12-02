# delincuencia_delitos_sexuales

Víctimas de delitos sexuales por municipio y día, con la zona y el sexo de
la víctima. De 2003 a la fecha de corte más reciente de la fuente.

Comprende los delitos del Título IV del Código Penal colombiano ("Delitos
contra la libertad, integridad y formación sexuales", Ley 599 de 2000,
arts. 205 a 219): violación, actos sexuales abusivos y explotación sexual.

- **Fuente**: Ministerio de Defensa Nacional (datos de la Policía Nacional)
  — dataset "DELITOS SEXUALES", vía la API Socrata de datos.gov.co:
  <https://www.datos.gov.co/resource/bz43-8ahq.json>
- **Licencia**: CC BY-SA 4.0 (explícita en el portal, atribución a
  MinDefensa) — ver `docs/licenses/data_licenses.md`.
- **Extractor**: `src/extractors/delincuencia_delitos_sexuales_extractor.py`.
- **Frecuencia de actualización declarada por la fuente**: mensual.
- **Filas esperadas**: ~299506 (454111 filas crudas en la fuente el
  2026-11-30, agregadas por combinación única — ver Granularidad),
  2003-01-01 a 2026-10-31, 456218 víctimas en 1113 municipios (de 456220
  en la fuente: 2 sin municipio real, ver Limitaciones).

La fuente mide **víctimas**, no hechos ni denuncias: un hecho con varias
víctimas suma varias en `cantidad`.

## Por qué esta fuente y no la de la DIPON

datos.gov.co tiene dos conjuntos de delitos sexuales de la Policía:

- `bz43-8ahq` (**el que se usa**), de MinDefensa: misma familia que
  `delincuencia_hurto_personas`, `delincuencia_homicidios` y
  `delincuencia_homicidios_transito` (`fecha_hecho`/`cod_depto`/
  `cod_muni`/`cantidad`, códigos DIVIPOLA de 2 y 5 dígitos), desde 2003.
- `fpe5-yrmw`, de la DIPON: formato de `delincuencia_lesiones_personales`
  (`codigo_dane` de 8 dígitos con centro poblado, nombres con sufijo
  "(CT)").

Se eligió la de MinDefensa por consistencia con los demás delitos de la
familia ya publicados, porque arranca en 2003 y porque no requiere
colapsar códigos de centro poblado a municipio. No se publican las dos:
serían la misma cifra con dos formas distintas.

## Granularidad

La fuente es casi microdato: una fila por víctima en la gran mayoría de
los casos (`cantidad` entre 1 y 12), y **las filas se repiten** — la misma
fecha, municipio, zona y sexo aparece varias veces.

Se publica **con todas las dimensiones de la fuente** (`zona` y `sexo`),
igual que `delincuencia_homicidios`: una fila por fecha + `cod_mpio` +
`zona` + `sexo`, con `cantidad` sumada. No se pierde ninguna víctima ni
ninguna dimensión. Los días sin víctimas **no aparecen como fila con
cero**.

Para series por municipio, agrupa y suma `cantidad` — nunca cuentes filas:
un mismo día y municipio puede tener una fila por cada combinación de zona
y sexo.

## Esquema

| Columna | Tipo | Descripción |
|---|---|---|
| `fecha` | date | Fecha del hecho (`fecha_hecho` en la fuente). |
| `anio` | int | Año de `fecha` — derivado, para joins con datasets anuales como `demografia`. |
| `cod_dpto` | string (2 dígitos) | Código DIVIPOLA de departamento (`cod_depto` en la fuente). **Nunca convertir a int.** |
| `nombre_dpto` | string | Nombre del departamento como lo entrega la fuente ("ANTIOQUIA", "BOGOTA D.C."…) — el más frecuente para ese `cod_dpto`. |
| `cod_mpio` | string (5 dígitos) | Código DIVIPOLA de municipio (`cod_muni` en la fuente) — join key hacia `municipios`. **Nunca convertir a int.** |
| `nombre_mpio` | string | Nombre del municipio como lo entrega la fuente, sin un sufijo " (CT)" si lo trae — el más frecuente para ese `cod_mpio`. Para joins usa `cod_mpio`. |
| `zona` | string | "URBANA", "RURAL" u "OTRAS" (únicos 3 valores observados; "OTRAS" aparece en 9 filas). |
| `sexo` | string | Sexo de la víctima, tal cual la fuente: "FEMENINO", "MASCULINO", "NO REPORTA", "SIN ESTABLECER". Nulo cuando la fuente no trae valor (895 filas agregadas, 969 víctimas) — no se rellena. |
| `cantidad` | int | Número de víctimas para esa combinación (siempre > 0). |

Clave primaria: `(fecha, cod_mpio, zona, sexo)` — garantizada única por la
agregación del extractor y validada en cada build. `sexo` puede ser nulo
dentro de la clave.

## Uso

```python
import polars as pl
from colombia_open import ColombiaOpen

hub = ColombiaOpen()
sexuales = hub.load_polars("delincuencia_delitos_sexuales")

# Víctimas por año y sexo, nacional
(
    sexuales.group_by(["anio", "sexo"])
    .agg(pl.col("cantidad").sum())
    .sort(["anio", "sexo"])
)

# Tasa por 100 mil habitantes: join con demografia
poblacion = hub.load_polars("demografia").filter(pl.col("area_geografica") == "Total")
(
    sexuales.group_by(["cod_mpio", "anio"])
    .agg(pl.col("cantidad").sum())
    .join(poblacion.select(["cod_mpio", "anio", "poblacion"]), on=["cod_mpio", "anio"])
    .with_columns((pl.col("cantidad") / pl.col("poblacion") * 100_000).alias("tasa_100k"))
)
```

`demografia` cubre 2018-2042, así que las tasas solo se pueden calcular
desde 2018.

## Limitaciones conocidas

- **Es la cifra de víctimas registradas por la Policía, no la incidencia
  real.** Los delitos sexuales tienen un subregistro alto: un aumento en
  la serie puede reflejar más denuncia o mejor registro, no
  necesariamente más delitos.
- **La serie no es homogénea en el tiempo.** El volumen anual pasa de
  ~4–13 mil víctimas por año entre 2003 y 2014 a ~22 mil en 2015 y
  ~28–38 mil desde 2017 (al 2026-11-30). La fuente no documenta la causa;
  no compares niveles entre esos periodos sin tenerlo en cuenta.
- **Sin desagregación por tipo de delito.** La fuente agrupa todo el
  Título IV del Código Penal en una sola cifra: no separa violación,
  actos sexuales abusivos ni explotación sexual, ni trae la edad de la
  víctima.
- **Valores de `sexo` sin homologar.** "NO REPORTA", "SIN ESTABLECER" y
  nulo se publican tal cual la fuente, sin fusionarlos — eso sería una
  decisión de interpretación que no le corresponde al dataset.
- **La codificación del sexo desconocido cambia en el tiempo** (verificado
  2026-12-01): desde 2024 la fuente usa "SIN ESTABLECER"; entre 2015 y 2023
  solo nulo; antes de 2015, una mezcla de los tres. Para una serie de esa
  categoría, agrupa los tres valores.
- **El día 1 de cada mes está inflado** (verificado 2026-12-01): acumula
  30246 víctimas en toda la serie, contra una mediana de 14472 entre los
  días 2 y 28; el 1 de enero es el más alto (4948). Está igual en la fuente
  cruda. Es un patrón típico de fechas aproximadas, pero la fuente no
  documenta la causa — evita el análisis diario y agrega por mes o por año
  (enero también puede estar afectado).
- **Agregación respecto a la fuente cruda**: 454111 filas crudas colapsan
  a ~299506 filas publicadas. Para el total de víctimas, suma `cantidad` —
  no cuentes filas.
- **Filas sin municipio**: la fuente trae 2 filas (2 víctimas, Nariño,
  2023) con `cod_muni="52000"` y municipio "SIN ESTABLECER" — un código de
  relleno departamental, no un municipio (ningún código DIVIPOLA de
  municipio termina en `000`). El extractor las excluye, igual que
  cualquier código ausente o no numérico (el "SIN ESTABLECER" de
  `delincuencia_hurto_personas`) — no fabrica ni reasigna un código — y su
  conteo queda en las `notes` de la metadata de staging de cada build.
  Para el total departamental exacto de la Policía hay que sumarlas a mano
  desde la fuente.
- **Poca desagregación municipal en los primeros años.** 2003 tiene 427
  municipios con víctimas registradas, 2004-2005 alrededor de 500, contra
  ~940 de mediana en toda la serie. El validador lo reporta como warning en
  cada build. Puede ser subregistro o menor cobertura de la Policía en esos
  años; no significa que los municipios faltantes tuvieran cero víctimas.
- **El año en curso está incompleto**: la fuente se actualiza con corte
  mensual (último corte observado: 2026-10-31).
- **Discrepancia de `cod_mpio` con `municipios` (DIVIPOLA)** — igual que en
  los demás datasets de entidades distintas al DANE: el validador reporta
  cualquier `cod_mpio` que no exista en el `municipios` vigente como
  warning, no como error.
- **Cifras distintas a Medicina Legal.** Las cifras de la Policía y los
  exámenes médico-legales por presunto delito sexual del Instituto
  Nacional de Medicina Legal no coinciden (fuentes y criterios de registro
  distintos). Este dataset es solo la cifra de la Policía.
