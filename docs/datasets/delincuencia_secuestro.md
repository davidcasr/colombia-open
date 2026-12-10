# delincuencia_secuestro

Víctimas de secuestro por municipio, día y tipo de delito (secuestro simple
o extorsivo), de 2003 a la fecha de corte más reciente de la fuente.

La fuente lo describe como "el total del número de casos y la relación de
víctimas de secuestro simple y de secuestro extorsivo". Los dos tipos son
artículos distintos del Código Penal colombiano (Ley 599 de 2000):

- **Art. 168, secuestro simple**: arrebatar, sustraer, retener u ocultar
  a una persona sin los propósitos del secuestro extorsivo.
- **Art. 169, secuestro extorsivo**: hacerlo con el propósito de exigir
  por su libertad un provecho o cualquier utilidad, o para que se haga u
  omita algo, o con fines publicitarios o de carácter político.

- **Fuente**: Ministerio de Defensa Nacional (datos de la Policía Nacional)
  — dataset "SECUESTRO", vía la API Socrata de datos.gov.co:
  <https://www.datos.gov.co/resource/d7zw-hpf4.json>
- **Licencia**: CC BY-SA 4.0 (explícita en el portal, atribución a
  MinDefensa) — ver `docs/licenses/data_licenses.md`.
- **Extractor**: `src/extractors/delincuencia_secuestro_extractor.py`.
- **Frecuencia de actualización declarada por la fuente**: mensual.
- **Filas esperadas**: ~8211 (10493 filas crudas en la fuente el
  2026-12-10, agregadas por fecha, municipio y tipo — ver Granularidad),
  2003-01-01 a 2026-10-30, 10917 víctimas en 837 municipios (de 10923 en
  la fuente: 6 sin municipio real, ver Limitaciones).

La fuente mide **víctimas**, no hechos ni denuncias.

Misma familia que `delincuencia_extorsion` y
`delincuencia_hurto_personas` (`fecha_hecho`/`cod_depto`/`cod_muni`/
`cantidad`, códigos DIVIPOLA de 2 y 5 dígitos), con una dimensión más:
`tipo_delito`. En datos.gov.co no hay un conjunto DIPON de secuestro con
el formato de `delincuencia_lesiones_personales`, así que no hubo que
elegir entre dos familias.

## Granularidad

La fuente es casi microdato: `cantidad` es "1" en 10278 de las 10493
filas crudas, y el resto trae varias víctimas en una misma fila (hasta
28). La misma fecha, municipio y tipo se repite (8215 combinaciones únicas
de 10493 filas, verificado 2026-12-10).

Se publica **una fila por fecha + `cod_mpio` + `tipo_delito`**, con
`cantidad` sumada. No se pierde ninguna víctima, y como la fuente no trae
más dimensiones no se pierde ningún detalle. Los días sin víctimas **no
aparecen como fila con cero**.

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
| `tipo_delito` | string | Artículo del Código Penal tal como lo entrega la fuente, con los espacios recortados. Al 2026-12-10 solo hay dos valores: `"ARTICULO 168. SECUESTRO SIMPLE"` y `"ARTICULO 169. SECUESTRO EXTORSIVO"`. No se mapea a un código propio, para no romper si la fuente agrega otro artículo: filtra con `str.contains("EXTORSIVO")` o `str.contains("SIMPLE")`. Nulo si la fuente lo deja vacío (0 filas al 2026-12-10). El validador avisa con un warning si aparece un nulo o un valor distinto de estos dos. |
| `cantidad` | int | Número de víctimas ese día en ese municipio para ese tipo (siempre > 0). |

Clave primaria: `(fecha, cod_mpio, tipo_delito)` — garantizada única por
la agregación del extractor y validada en cada build.

## Uso

```python
import polars as pl
from colombia_open import ColombiaOpen

hub = ColombiaOpen()
secuestro = hub.load_polars("delincuencia_secuestro")

# Víctimas por año y tipo, nacional
(
    secuestro.group_by("anio")
    .agg(
        pl.col("cantidad").filter(pl.col("tipo_delito").str.contains("SIMPLE")).sum().alias("simple"),
        pl.col("cantidad").filter(pl.col("tipo_delito").str.contains("EXTORSIVO")).sum().alias("extorsivo"),
    )
    .sort("anio")
)

# Tasa departamental por 100 mil habitantes: join con demografia
poblacion = hub.load_polars("demografia").filter(pl.col("area_geografica") == "Total")
(
    secuestro.group_by(["cod_dpto", "anio"])
    .agg(pl.col("cantidad").sum())
    .join(
        poblacion.group_by(["cod_dpto", "anio"]).agg(pl.col("poblacion").sum()),
        on=["cod_dpto", "anio"],
    )
    .with_columns((pl.col("cantidad") / pl.col("poblacion") * 100_000).alias("tasa_100k"))
)
```

`demografia` cubre 2018-2042, así que las tasas solo se pueden calcular
desde 2018. Con ~160-700 víctimas al año en todo el país, una tasa
municipal es muy inestable: un solo evento con varias víctimas la dispara.
Prefiere tasas departamentales y periodos de varios años.

## Limitaciones conocidas

- **Es la cifra de víctimas que la Policía registra, no la incidencia
  real.** El secuestro también tiene subregistro (familias que negocian
  sin denunciar), así que un aumento en la serie puede reflejar más
  denuncias o un mejor registro, no necesariamente más secuestros.
- **Sin sexo, edad ni zona de la víctima, ni autor ni desenlace.** La
  fuente solo trae fecha, municipio y tipo. No distingue, por ejemplo, si
  la víctima fue liberada, rescatada o sigue en cautiverio.
- **La serie no es homogénea en el tiempo.** Al 2026-12-10, el volumen
  anual baja de 2115 víctimas en 2003 a 437 en 2008 y a 213 en 2009, se
  mantiene entre ~160 y ~340 hasta 2024, y sube a 701 en 2025. En 2009
  además cambia la proporción entre tipos: el secuestro simple cae de 239
  víctimas (2008) a 53, mientras el extorsivo baja menos (198 a 160). La
  fuente no documenta si hubo un cambio de criterio de clasificación, así
  que no compares la proporción simple/extorsivo entre periodos sin
  tenerlo en cuenta.
- **Eventos con muchas víctimas.** Unos pocos días concentran decenas de
  víctimas en un solo municipio, la mayoría en 2025: El Tambo (Cauca)
  2025-09-07 con 75 víctimas de secuestro extorsivo, Argelia (Cauca)
  2025-06-21 con 57 y 2025-03-06 con 29, El Retorno (Guaviare) 2025-08-24
  con 33 de secuestro simple, y Santa Marta 2026-03-22 con 25. Solo El
  Tambo y Argelia suman 162 de las 701 víctimas de 2025. La fuente cruda
  trae lo mismo y no describe los eventos; se publican tal cual, sin
  corregir. Ten en cuenta que un solo evento puede explicar el salto de un
  año entero.
- **Poca desagregación municipal.** Solo 837 de los 1122 municipios
  tienen al menos una víctima registrada en toda la serie, y por año van
  de 443 (2003) a 70 (2021). Un municipio sin filas en un año no
  significa cero secuestros. El validador marca los años con cobertura
  municipal anómalamente baja como warning (ninguno al 2026-12-10).
- **Sin días "redondos" inflados**, a diferencia de extorsión (verificado
  2026-12-10): el día 1 suma 391 víctimas contra una mediana de 355 entre
  los días del mes. Igual, con tan pocas víctimas al día, agrega por mes o
  por año.
- **Filas sin municipio**: la fuente trae 6 filas (6 víctimas, todas de
  2003) con un código de relleno departamental y municipio
  "SIN ESTABLECER": `41000` (Huila), `50000` (Meta), `70000` (Sucre, 3
  filas) y `95000` (Guaviare). Ningún código DIVIPOLA de municipio termina
  en `000`. El extractor las excluye, igual que cualquier código ausente o
  no numérico, sin fabricar ni reasignar códigos, y su conteo queda en las
  `notes` de la metadata de staging de cada build. Para el total
  departamental exacto de la Policía hay que sumarlas a mano desde la
  fuente.
- **El año en curso está incompleto**: la fuente se actualiza con corte
  mensual (último corte observado: 2026-10-30). Octubre de 2026 tiene 21
  víctimas, el mes más bajo del año (25-52 en los anteriores, verificado
  2026-12-10). Con cifras tan pequeñas no se distingue un rezago de
  registro de la variación normal, pero en los demás datasets de esta
  familia el último mes sí llega incompleto (ver
  `delincuencia_extorsion`), así que no lo leas como una caída real.
- **Discrepancia de `cod_mpio` con `municipios` (DIVIPOLA)**: igual que en
  los demás datasets de entidades distintas al DANE, el validador reporta
  como warning, no como error, cualquier `cod_mpio` que no exista en el
  `municipios` vigente (0 filas huérfanas al 2026-12-10).
- **Cifras distintas a otras fuentes.** Las cifras de secuestro del GAULA
  (Policía y Ejército), de la Fiscalía o del Centro Nacional de Memoria
  Histórica no coinciden necesariamente con esta (fuentes, periodos y
  criterios de registro distintos). Este dataset es solo la serie de
  MinDefensa/Policía publicada en datos.gov.co.
