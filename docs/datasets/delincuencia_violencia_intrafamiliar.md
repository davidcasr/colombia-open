# delincuencia_violencia_intrafamiliar

Víctimas de violencia intrafamiliar por municipio y día, con la zona del
hecho. De 2003 a la fecha de corte más reciente de la fuente.

La fuente lo define como "toda acción en la que se maltrate física o
psicológicamente a cualquier miembro del núcleo familiar o, cuando la
persona que realice el maltrato esté encargada del cuidado de uno o varios
miembros de una familia en su domicilio o residencia" — el delito del
art. 229 del Código Penal colombiano (Ley 599 de 2000).

- **Fuente**: Ministerio de Defensa Nacional (datos de la Policía Nacional)
  — dataset "VIOLENCIA INTRAFAMILIAR", vía la API Socrata de datos.gov.co:
  <https://www.datos.gov.co/resource/gepp-dxcs.json>
- **Licencia**: CC BY-SA 4.0 (explícita en el portal, atribución a
  MinDefensa) — ver `docs/licenses/data_licenses.md`.
- **Extractor**: `src/extractors/delincuencia_violencia_intrafamiliar_extractor.py`.
- **Frecuencia de actualización declarada por la fuente**: mensual.
- **Filas esperadas**: ~570604 (679674 filas crudas en la fuente el
  2026-12-06, agregadas por combinación única — ver Granularidad),
  2003-01-01 a 2026-10-31, 1659789 víctimas en 1111 municipios (de 1659791
  en la fuente: 2 sin municipio real, ver Limitaciones).

La fuente mide **víctimas**, no hechos ni denuncias: un hecho con varias
víctimas suma varias en `cantidad`.

## Por qué esta fuente y no la de la DIPON

datos.gov.co tiene dos conjuntos de violencia intrafamiliar de la Policía:

- `gepp-dxcs` (**el que se usa**), de MinDefensa: misma familia que
  `delincuencia_hurto_personas`, `delincuencia_homicidios` y
  `delincuencia_delitos_sexuales` (`fecha_hecho`/`cod_depto`/`cod_muni`/
  `cantidad`, códigos DIVIPOLA de 2 y 5 dígitos), desde 2003. Su única
  dimensión, además de fecha y municipio, es `zona`.
- `vuyt-mqpw` ("Reporte Delito Violencia Intrafamiliar Policía Nacional"),
  de la DIPON: formato de `delincuencia_lesiones_personales`
  (`codigo_dane` de 8 dígitos con centro poblado, nombres con sufijo
  "(CT)", fecha en texto `dd/mm/aaaa`), **desde 2010** (verificado en vivo
  2026-12-06: 0 filas en 2003-2009, 720060 filas en total). Trae `genero`,
  `grupo_etario` y `armas_medios` de la víctima, que `gepp-dxcs` no tiene.

Se eligió la de MinDefensa (decisión del mantenedor, 2026-12-06) por la
serie más larga (siete años más), por consistencia con los demás delitos
de la familia ya publicados y porque no requiere colapsar códigos de
centro poblado a municipio. El costo es no tener sexo ni edad de la
víctima — ver Limitaciones. No se publican las dos: serían la misma
cifra con dos formas distintas.

## Granularidad

La fuente no trae una fila por víctima: `cantidad` va de 1 a 222 en la
fuente (hasta 282 tras agregar; los valores altos son de Bogotá), y **las filas se repiten** — la misma fecha,
municipio y zona aparece varias veces (679674 filas crudas, 570606
combinaciones únicas).

Se publica **con todas las dimensiones de la fuente** (`zona`): una fila
por fecha + `cod_mpio` + `zona`, con `cantidad` sumada. No se pierde
ninguna víctima. Los días sin víctimas **no aparecen como fila con cero**.

Para series por municipio, agrupa y suma `cantidad` — nunca cuentes filas:
un mismo día y municipio puede tener una fila por zona.

## Esquema

| Columna | Tipo | Descripción |
|---|---|---|
| `fecha` | date | Fecha del hecho (`fecha_hecho` en la fuente). |
| `anio` | int | Año de `fecha` — derivado, para joins con datasets anuales como `demografia`. |
| `cod_dpto` | string (2 dígitos) | Código DIVIPOLA de departamento (`cod_depto` en la fuente). **Nunca convertir a int.** |
| `nombre_dpto` | string | Nombre del departamento como lo entrega la fuente ("ANTIOQUIA", "BOGOTA D.C."…) — el más frecuente para ese `cod_dpto`. |
| `cod_mpio` | string (5 dígitos) | Código DIVIPOLA de municipio (`cod_muni` en la fuente) — join key hacia `municipios`. **Nunca convertir a int.** |
| `nombre_mpio` | string | Nombre del municipio como lo entrega la fuente, sin un sufijo " (CT)" si lo trae — el más frecuente para ese `cod_mpio`. Para joins usa `cod_mpio`. |
| `zona` | string | "URBANA", "RURAL" u "OTRAS" (únicos 3 valores observados; "OTRAS" aparece en 79 filas, 93 víctimas). Nulo solo si la fuente no trae valor (0 filas al 2026-12-06). |
| `cantidad` | int | Número de víctimas para esa combinación (siempre > 0). |

Clave primaria: `(fecha, cod_mpio, zona)` — garantizada única por la
agregación del extractor y validada en cada build.

## Uso

```python
import polars as pl
from colombia_open import ColombiaOpen

hub = ColombiaOpen()
vif = hub.load_polars("delincuencia_violencia_intrafamiliar")

# Víctimas por año y zona, nacional
(
    vif.group_by(["anio", "zona"])
    .agg(pl.col("cantidad").sum())
    .sort(["anio", "zona"])
)

# Tasa por 100 mil habitantes: join con demografia
poblacion = hub.load_polars("demografia").filter(pl.col("area_geografica") == "Total")
(
    vif.group_by(["cod_mpio", "anio"])
    .agg(pl.col("cantidad").sum())
    .join(poblacion.select(["cod_mpio", "anio", "poblacion"]), on=["cod_mpio", "anio"])
    .with_columns((pl.col("cantidad") / pl.col("poblacion") * 100_000).alias("tasa_100k"))
)
```

`demografia` cubre 2018-2042, así que las tasas solo se pueden calcular
desde 2018.

## Limitaciones conocidas

- **Es la cifra de víctimas registradas por la Policía, no la incidencia
  real.** La violencia intrafamiliar tiene un subregistro alto: un aumento
  en la serie puede reflejar más denuncia o mejor registro, no
  necesariamente más violencia.
- **Sin sexo, edad ni parentesco de la víctima.** La fuente solo trae la
  zona. Para análisis por género o grupo etario, el conjunto DIPON
  `vuyt-mqpw` (desde 2010) sí los trae, pero no se publica aquí — ver
  "Por qué esta fuente".
- **La serie no es homogénea en el tiempo.** El volumen anual pasa de
  ~11–33 mil víctimas por año entre 2003 y 2013 a ~48 mil en 2014, ~76 mil
  en 2015 y ~97–139 mil desde 2016 (al 2026-12-06). La fuente no
  documenta la causa; no compares niveles entre esos periodos sin tenerlo
  en cuenta.
- **La proporción rural no es comparable en el tiempo** (verificado
  2026-12-06): las víctimas en zona "RURAL" pasan de 8161 (6.4% del total)
  en 2021 a 4267 (3.6%) en 2023 y 2945 (2.1%) en 2025, mientras el total
  sube. Una caída así, en sentido contrario al total, apunta a un cambio
  en cómo se registra la zona, no a menos violencia rural; la fuente no
  lo documenta. No uses `zona` para tendencias urbano/rural que crucen
  ese periodo.
- **El día 1 de cada mes está inflado** (verificado 2026-12-06): acumula
  70287 víctimas en toda la serie, contra una mediana de 54443 entre los
  días 2 y 28 (~1.3 veces). Está igual en la fuente cruda (misma suma vía
  la API). Es menos marcado que en `delincuencia_delitos_sexuales` (~2
  veces), pero apunta a lo mismo: fechas aproximadas que caen al día 1. La
  fuente no documenta la causa — evita el análisis diario y agrega por mes
  o por año.
- **Agregación respecto a la fuente cruda**: 679674 filas crudas colapsan
  a ~570604 filas publicadas. Para el total de víctimas, suma `cantidad` —
  no cuentes filas.
- **Filas sin municipio**: la fuente trae 2 filas (2 víctimas, Nariño) con
  `cod_muni="52000"` y municipio "SIN ESTABLECER" — un código de relleno
  departamental, no un municipio (ningún código DIVIPOLA de municipio
  termina en `000`). El extractor las excluye, igual que cualquier código
  ausente o no numérico — no fabrica ni reasigna un código — y su conteo
  queda en las `notes` de la metadata de staging de cada build. Para el
  total departamental exacto de la Policía hay que sumarlas a mano desde
  la fuente.
- **Menos desagregación municipal en los primeros años.** 2003 tiene 494
  municipios con víctimas registradas y 2004 tiene 602, contra más de 1000
  cada año desde 2015. Puede ser subregistro o menor cobertura de la
  Policía en esos años; no significa que los municipios faltantes tuvieran
  cero víctimas. (No llega al umbral del warning de cobertura del
  validador, que sí salta en otros datasets de la familia.)
- **El año en curso está incompleto**: la fuente se actualiza con corte
  mensual (último corte observado: 2026-10-31).
- **Discrepancia de `cod_mpio` con `municipios` (DIVIPOLA)** — igual que en
  los demás datasets de entidades distintas al DANE: el validador reporta
  cualquier `cod_mpio` que no exista en el `municipios` vigente como
  warning, no como error (0 filas huérfanas al 2026-12-06).
- **Cifras distintas a Medicina Legal.** Las cifras de la Policía y los
  exámenes médico-legales por violencia intrafamiliar del Instituto
  Nacional de Medicina Legal no coinciden (fuentes y criterios de registro
  distintos). Este dataset es solo la cifra de la Policía.
