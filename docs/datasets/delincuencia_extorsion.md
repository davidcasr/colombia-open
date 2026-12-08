# delincuencia_extorsion

Víctimas de extorsión por municipio y día, de 2003 a la fecha de corte
más reciente de la fuente.

La fuente la define con el art. 244 del Código Penal colombiano (Ley 599
de 2000): "el que constriña a otro a hacer, tolerar u omitir alguna cosa,
con el propósito de obtener provecho ilícito o cualquier utilidad ilícita
o beneficio ilícito, para sí o para un tercero".

- **Fuente**: Ministerio de Defensa Nacional (datos de la Policía Nacional)
  — dataset "EXTORSIÓN", vía la API Socrata de datos.gov.co:
  <https://www.datos.gov.co/resource/q2ib-t9am.json>
- **Licencia**: CC BY-SA 4.0 (explícita en el portal, atribución a
  MinDefensa) — ver `docs/licenses/data_licenses.md`.
- **Extractor**: `src/extractors/delincuencia_extorsion_extractor.py`.
- **Frecuencia de actualización declarada por la fuente**: mensual.
- **Filas esperadas**: ~99807 (133833 filas crudas en la fuente el
  2026-12-08, agregadas por fecha y municipio — ver Granularidad),
  2003-01-01 a 2026-10-31, 133828 víctimas en 1086 municipios (de 133833
  en la fuente: 5 sin municipio real, ver Limitaciones).

La fuente mide **víctimas**, no hechos ni denuncias.

Misma familia y mismo esquema exacto que
`delincuencia_homicidios_transito` (`fecha_hecho`/`cod_depto`/`cod_muni`/
`cantidad`, códigos DIVIPOLA de 2 y 5 dígitos): ninguna dimensión además
de fecha y municipio. A diferencia de violencia intrafamiliar o delitos
sexuales, en datos.gov.co no hay un conjunto DIPON de extorsión con el
formato de `delincuencia_lesiones_personales`, así que no hubo que elegir
entre dos familias.

## Granularidad

La fuente es microdato: **una fila por víctima** (`cantidad` siempre "1"
en la fuente, verificado 2026-12-08), así que la misma fecha y municipio
se repite tantas veces como víctimas haya (133833 filas crudas, 99812
combinaciones únicas de fecha y municipio).

Se publica **una fila por fecha + `cod_mpio`**, con `cantidad` sumada. No
se pierde ninguna víctima, y como la fuente no trae más dimensiones no se
pierde ningún detalle. Los días sin víctimas **no aparecen como fila con
cero**.

Para el total de víctimas suma `cantidad`; nunca cuentes filas.

## Esquema

| Columna | Tipo | Descripción |
|---|---|---|
| `fecha` | date | Fecha del hecho (`fecha_hecho` en la fuente). |
| `anio` | int | Año de `fecha` — derivado, para joins con datasets anuales como `demografia`. |
| `cod_dpto` | string (2 dígitos) | Código DIVIPOLA de departamento (`cod_depto` en la fuente). **Nunca convertir a int.** |
| `nombre_dpto` | string | Nombre del departamento como lo entrega la fuente ("ANTIOQUIA", "BOGOTA D.C."…) — el más frecuente para ese `cod_dpto`. |
| `cod_mpio` | string (5 dígitos) | Código DIVIPOLA de municipio (`cod_muni` en la fuente) — join key hacia `municipios`. **Nunca convertir a int.** |
| `nombre_mpio` | string | Nombre del municipio como lo entrega la fuente, sin un sufijo " (CT)" si lo trae — el más frecuente para ese `cod_mpio`. Para joins usa `cod_mpio`. |
| `cantidad` | int | Número de víctimas ese día en ese municipio (siempre > 0). |

Clave primaria: `(fecha, cod_mpio)` — garantizada única por la agregación
del extractor y validada en cada build.

## Uso

```python
import polars as pl
from colombia_open import ColombiaOpen

hub = ColombiaOpen()
extorsion = hub.load_polars("delincuencia_extorsion")

# Víctimas por año, nacional
extorsion.group_by("anio").agg(pl.col("cantidad").sum()).sort("anio")

# Tasa por 100 mil habitantes: join con demografia
poblacion = hub.load_polars("demografia").filter(pl.col("area_geografica") == "Total")
(
    extorsion.group_by(["cod_mpio", "anio"])
    .agg(pl.col("cantidad").sum())
    .join(poblacion.select(["cod_mpio", "anio", "poblacion"]), on=["cod_mpio", "anio"])
    .with_columns((pl.col("cantidad") / pl.col("poblacion") * 100_000).alias("tasa_100k"))
)
```

`demografia` cubre 2018-2042, así que las tasas solo se pueden calcular
desde 2018.

## Limitaciones conocidas

- **Es la cifra de víctimas que la Policía registra, no la incidencia
  real.** La extorsión tiene un subregistro alto (muchas víctimas no
  denuncian por miedo), así que un aumento en la serie puede reflejar más
  denuncias o un mejor registro, no necesariamente más extorsión.
- **Sin sexo, edad, modalidad ni zona de la víctima.** La fuente solo
  trae fecha y municipio. No distingue, por ejemplo, la extorsión
  carcelaria o telefónica de la presencial.
- **La serie no es homogénea en el tiempo.** Al 2026-12-08, el volumen
  anual baja de ~2300 víctimas en 2003-2004 a 830 en 2008, se duplica de
  2012 (2316) a 2013 (4805) y sigue subiendo hasta ~13800 en 2024. El
  salto de 2013 coincide con un aumento de 347 a 529 municipios con
  víctimas registradas. La fuente no documenta la causa, así que no
  compares niveles entre periodos sin tenerlo en cuenta.
- **Poca desagregación municipal, sobre todo en los primeros años.** Solo
  196 municipios tienen víctimas registradas en 2008 y 305 en 2003,
  contra ~810 en 2024-2025. Un municipio sin filas en un año no significa
  cero extorsiones (puede ser subregistro). El validador marca los años
  con cobertura municipal anómalamente baja como warning.
- **Los días "redondos" están inflados** (verificado 2026-12-08): en toda
  la serie, el día 1 suma 6619 víctimas, el 15 suma 5578, el 10 suma 4943
  y el 20 suma 4729, contra una mediana de 4258 entre los días 2 y 28 (el
  día 1 queda ~1,6 veces por encima). Lo más probable es que sean fechas
  aproximadas, cuando la víctima no recuerda el día exacto. La fuente no
  documenta la causa, así que evita el análisis diario y agrega por mes o
  por año.
- **Picos de un solo día.** Bogotá registra 89 víctimas el 2020-11-15 y
  35 el 2020-11-17, contra 5-12 los días vecinos. La fuente cruda trae lo
  mismo (89 filas ese día). Puede ser un caso con muchas víctimas
  registrado en una sola fecha; se publica tal cual, sin corregir.
- **Filas sin municipio**: la fuente trae 5 filas (5 víctimas) con un
  código de relleno departamental y municipio "SIN ESTABLECER": `08000`
  (Atlántico), `47000` (Magdalena), `54000` (Norte de Santander), `70000`
  (Sucre) y `95000` (Guaviare). Ningún código DIVIPOLA de municipio
  termina en `000`. El extractor las excluye, igual que cualquier código
  ausente o no numérico, sin fabricar ni reasignar códigos, y su conteo
  queda en las `notes` de la metadata de staging de cada build. Para el
  total departamental exacto de la Policía hay que sumarlas a mano desde
  la fuente.
- **El año en curso está incompleto**: la fuente se actualiza con corte
  mensual (último corte observado: 2026-10-31). El último mes además
  llega con rezago de registro: octubre de 2026 tiene 687 víctimas contra
  ~1060-1290 en los meses anteriores de ese año (verificado 2026-12-08).
  Puede que se complete en cortes posteriores, así que no lo leas como una
  caída real.
- **Discrepancia de `cod_mpio` con `municipios` (DIVIPOLA)**: igual que en
  los demás datasets de entidades distintas al DANE, el validador reporta
  como warning, no como error, cualquier `cod_mpio` que no exista en el
  `municipios` vigente (0 filas huérfanas al 2026-12-08).
- **Cifras distintas a otras fuentes.** Las cifras de extorsión del GAULA
  (Policía y Ejército) o de la Fiscalía no coinciden necesariamente con
  esta (fuentes y criterios de registro distintos). Este dataset es solo
  la serie de MinDefensa/Policía publicada en datos.gov.co.
