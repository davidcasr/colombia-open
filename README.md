<img src="https://colombia-open.github.io/brand/mark-indigo.svg" alt="colombia-open" width="96">

# <img src="https://flagcdn.com/co.svg" alt="Colombia" width="28" valign="middle"> Colombia Open

[![Pipeline Check](https://github.com/davidcasr/colombia-open/actions/workflows/pipeline-check.yml/badge.svg)](https://github.com/davidcasr/colombia-open/actions/workflows/pipeline-check.yml)
[![PyPI](https://img.shields.io/pypi/v/colombia-open)](https://pypi.org/project/colombia-open/)
[![Python](https://img.shields.io/pypi/pyversions/colombia-open)](https://pypi.org/project/colombia-open/)
[![License](https://img.shields.io/github/license/davidcasr/colombia-open)](LICENSE)
[![Datasets](https://img.shields.io/badge/datasets-15-success)](#datasets-disponibles)

Datasets públicos de Colombia, **curados, normalizados y validados**, para
que cualquiera los use desde Python sin lidiar con los portales, APIs y
Excels inconsistentes de cada institución oficial.

```python
from colombia_open import ColombiaOpen

hub = ColombiaOpen()
municipios = hub.load_polars("municipios")
departamentos = hub.load_polars("departamentos")
```

> **Proyecto en MVP activo.** Veinte fuentes están implementadas de punta a
> punta, veintiún datasets publicados (DIVIPOLA: departamentos + municipios,
> DANE; geometría municipal, IGAC vía SNR; demografía: proyecciones de
> población, DANE; educación: establecimientos y Saber 11, MEN/ICFES;
> seguridad: hurto a personas, lesiones personales, hurto a
> residencias/comercio, homicidios, homicidios en accidente de tránsito,
> delitos sexuales, violencia intrafamiliar, extorsión y secuestro, MinDefensa/Policía; infraestructura: puntos de interés urbanos,
> OpenStreetMap; macroeconomía: TRM, Superfinanciera, y UVR, Banco de la República; calidad del aire,
> IDEAM; talento humano en salud, RETHUS/MinSalud; y Evaluaciones
> Agropecuarias Municipales, MinAgricultura/UPRA). Publicado en
> [PyPI](https://pypi.org/project/colombia-open/)
> (`pip install colombia-open`), con
> [GitHub Releases](https://github.com/davidcasr/colombia-open/releases)
> para el bundle de datos y landing page en vivo en
> [davidcasr.com/colombia-open](https://davidcasr.com/colombia-open/) —
> ver [Estado del proyecto](#estado-del-proyecto).

## Por qué existe

Los datos públicos de Colombia existen, son abiertos, y están dispersos en
decenas de portales con formatos, convenciones de código y calidad de API
distintas (DANE, IDEAM, ICFES, DNP, Banco de la República, XM...). El trabajo
real casi nunca es "¿existe el dato?" sino "¿cuánto tiempo me toma
normalizarlo, validarlo, y confiar en que no tiene errores silenciosos
(ej. un código de municipio que perdió el cero inicial en Excel)?"

`colombia-open` hace ese trabajo una vez, por fuente, y lo distribuye como
tablas [Polars](https://pola.rs)/Parquet listas para usar — con su fuente
oficial, licencia y fecha de actualización siempre visibles.

## Instalación

```bash
pip install colombia-open
```

Para correr el pipeline localmente (extraer datos en vivo, no solo leerlos):

```bash
git clone https://github.com/davidcasr/colombia-open.git
cd colombia-open
make bootstrap   # crea .venv e instala con extras pipeline+dev
make build       # extract -> normalize -> validate -> data/normalized/
make test
```

### Datos: descarga, caché y entornos sin acceso a GitHub

El paquete de PyPI no trae los datos: en el primer uso, `ColombiaOpen()`
descarga el bundle del último release desde la URL de descarga directa de
GitHub (`releases/latest/download/colombia-open-bundle.zip`, sin usar
`api.github.com`, que tiene límite de 60 req/h y suele estar bloqueada en
CI/proxies), verifica su SHA256 y lo cachea. En cada uso siguiente solo se
pide el `.sha256` (unos bytes): si el release cambió, se baja el nuevo; sin
red, se usa el último bundle cacheado con un aviso.

Para mirrors, CI o entornos sin salida a GitHub:

```bash
# Un bundle ya descomprimido (no descarga nada):
export COLOMBIA_OPEN_DATA_DIR=/ruta/al/bundle
# o un mirror / .zip local (busca el checksum en <url>.sha256):
export COLOMBIA_OPEN_BUNDLE_URL=https://mirror.interno/colombia-open-bundle.zip
```

O directamente en código: `ColombiaOpen(data_dir="/ruta/al/bundle")`, tras
descargar y descomprimir `colombia-open-bundle.zip` desde
[Releases](https://github.com/davidcasr/colombia-open/releases/latest).
`colombia-open cache status|update|clear` gestiona el caché.

### Compatibilidad entre paquete y bundle

El paquete y el bundle se versionan juntos (`X.Y.Z` en PyPI = `vX.Y.Z` en
Releases), pero el paquete siempre descarga el bundle **más reciente**:

- **Paquete viejo + bundle nuevo con datasets nuevos**: funciona. Los
  datasets que el enum `Dataset` de tu versión no conoce se cargan igual
  por nombre (`hub.load_polars("dataset_nuevo")`) si están en el catálogo.
- **Esquemas**: un cambio que rompa un esquema publicado (renombrar/quitar
  una columna o cambiar su tipo) solo ocurre en un salto MAJOR (ver
  `.claude/rules/releases.md`); agregar columnas no rompe a nadie.
- **Métodos nuevos de la API** (p. ej. opciones nuevas de
  `resolve_municipios`) requieren actualizar el paquete:
  `pip install -U colombia-open`.
- Para fijar una versión exacta de los datos, descarga el bundle de ese
  tag y usa `data_dir=` (o `COLOMBIA_OPEN_BUNDLE_URL` apuntando a
  `releases/download/vX.Y.Z/colombia-open-bundle.zip`).

## Uso

```python
from colombia_open import ColombiaOpen

hub = ColombiaOpen()

hub.list_datasets()
# ["departamentos", "municipios", "municipios_geometria", "demografia",
#  "educacion_establecimientos", "educacion_saber11",
#  "delincuencia_hurto_personas", "delincuencia_lesiones_personales",
#  "delincuencia_hurto_modalidades", "delincuencia_homicidios",
#  "delincuencia_homicidios_transito", "delincuencia_delitos_sexuales",
#  "delincuencia_violencia_intrafamiliar", "delincuencia_extorsion",
#  "delincuencia_secuestro",
#  "infraestructura_poi", "macroeconomia_trm", "macroeconomia_uvr",
#  "calidad_aire", "rethus", "agro_eva"]

municipios = hub.load_polars("municipios")
municipios.filter(municipios["cod_dpto"] == "05")  # municipios de Antioquia

hub.resolve_municipios(["Medellín", "cali", "BOGOTA"])
# resuelve nombres a código DIVIPOLA: coincidencia exacta normalizada (sin
# tildes, minúsculas) + alias curados ("Cali", "Bogotá", "Cartagena"…).
# Un nombre repetido entre departamentos (Rionegro, La Unión…) NUNCA se
# resuelve en silencio: vuelve matched=False con sus candidatos.
hub.resolve_municipios(["Rionegro"], departamento="Antioquia")
hub.resolve_municipios([("Rionegro", "Santander"), ("La Unión", "Nariño")])

hub.cross_view(["municipios", "departamentos"], on="cod_dpto")
# join listo entre dos datasets que comparten una clave territorial

hub.provenance("municipios")
# {"source_name": "DANE — DIVIPOLA...", "source_url": "...", "source_mode": "live",
#  "refreshed_at_utc": "...", "update_frequency": "Semestral", ...}
# update_frequency = frecuencia declarada por la fuente (None si no la declara);
# refreshed_at_utc = cuándo el pipeline la extrajo por última vez.
```

CLI equivalente:

```bash
colombia-open list
colombia-open show municipios
colombia-open path municipios --output parquet
colombia-open example municipios --kind python
colombia-open validate municipios
```

## Datasets disponibles

| Dataset         | Descripción                                                                      | Fuente                 | Filas | Licencia     |
| --------------- | -------------------------------------------------------------------------------- | ---------------------- | ----- | ------------ |
| `departamentos` | Departamentos: código DIVIPOLA (2 dígitos) + nombre                              | DANE, vía datos.gov.co | 33    | CC BY-SA 4.0 |
| `municipios`    | Municipios: código DIVIPOLA (5 dígitos), nombre, departamento, centroide lon/lat | DANE, vía datos.gov.co | ~1122 | CC BY-SA 4.0 |
| `municipios_geometria` | Geometría de polígonos municipales, simplificada, con área geodésica | IGAC, vía SNR (ArcGIS REST) | ~1122 | CC BY 4.0 |
| `demografia`    | Proyecciones de población municipal por área geográfica, 2018-2042              | DANE (descarga directa) | ~84225 | Términos DANE (público) |
| `educacion_establecimientos` | Directorio único de establecimientos educativos, 2015-2025            | MEN, vía datos.gov.co  | ~606206 | CC BY-SA 4.0 |
| `educacion_saber11` | Resultados Saber 11 agregados por establecimiento y periodo, 2010-2022 | ICFES, vía datos.gov.co | ~105110 | CC BY-SA 4.0 |
| `delincuencia_hurto_personas` | Víctimas de hurto a personas por municipio y día, 2003 a la fecha      | MinDefensa / Policía, vía datos.gov.co | ~656989 | CC BY-SA 4.0 |
| `delincuencia_lesiones_personales` | Víctimas de lesiones personales (incl. tránsito) por municipio, día, conducta, arma, género y edad, 2010 a la fecha | Policía Nacional, vía datos.gov.co | ~1377323 | CC BY-SA 4.0 |
| `delincuencia_hurto_modalidades` | Víctimas de hurto a residencias y entidades comerciales por municipio, día, arma, género y edad, 2010 a la fecha | Policía Nacional, vía datos.gov.co | ~397361 | CC BY-SA 4.0 |
| `delincuencia_homicidios` | Víctimas de homicidio (incl. feminicidio) por municipio, día, zona, sexo, arma y modalidad, 2003 a la fecha | MinDefensa / Policía, vía datos.gov.co | ~287429 | CC BY-SA 4.0 |
| `delincuencia_homicidios_transito` | Víctimas de homicidio en accidente de tránsito por municipio y día, 2003 a la fecha | MinDefensa / Policía, vía datos.gov.co | ~102809 | CC BY-SA 4.0 |
| `delincuencia_delitos_sexuales` | Víctimas de delitos sexuales por municipio, día, zona y sexo, 2003 a la fecha | MinDefensa / Policía, vía datos.gov.co | ~299506 | CC BY-SA 4.0 |
| `delincuencia_violencia_intrafamiliar` | Víctimas de violencia intrafamiliar por municipio, día y zona, 2003 a la fecha | MinDefensa / Policía, vía datos.gov.co | ~570604 | CC BY-SA 4.0 |
| `delincuencia_extorsion` | Víctimas de extorsión por municipio y día, 2003 a la fecha | MinDefensa / Policía, vía datos.gov.co | ~99807 | CC BY-SA 4.0 |
| `delincuencia_secuestro` | Víctimas de secuestro simple y extorsivo por municipio, día y tipo, 2003 a la fecha | MinDefensa / Policía, vía datos.gov.co | ~8211 | CC BY-SA 4.0 |
| `infraestructura_poi` | Puntos de interés urbanos (salud, educación, seguridad, finanzas, religión, gobierno, transporte, comercio) por municipio | OpenStreetMap, vía Geofabrik | ~58028 | ODbL 1.0 |
| `macroeconomia_trm` | Tasa de Cambio Representativa del Mercado (COP/USD) diaria, 1991 a la fecha | Superintendencia Financiera, vía datos.gov.co | ~8388 | CC BY-SA 4.0 |
| `macroeconomia_uvr` | Unidad de Valor Real (COP por UVR) diaria, 2000 a la fecha, incluidos los días certificados por adelantado | Banco de la República, API SDMX | ~9877 | Sin CC explícita — reproducción libre citando fuente y fecha de consulta (aviso legal BanRep); uso comercial: confirmar con el Banco |
| `calidad_aire` | Contaminantes del Índice de Calidad del Aire (PM10, PM2.5, SO2, O3, NO2, CO) por estación, 2011 a la fecha | IDEAM, vía datos.gov.co | ~8985 | CC BY-SA 4.0 |
| `rethus` | Talento humano en salud por perfil, programa, año de registro y municipio de residencia — snapshot congelado a 2022-05, no serie viva | MinSalud, vía datos.gov.co | ~90297 | CC BY-SA 4.0 |
| `agro_eva` | Evaluaciones Agropecuarias Municipales: área sembrada/cosechada, producción y rendimiento por municipio, cultivo y periodo, 2006-2025 | MinAgricultura (2006-2018) + UPRA (2019-2025), vía datos.gov.co | ~372800 | CC BY-SA 4.0 |

Ver `docs/roadmap/roadmap.md` para el resto de fuentes mapeadas (implementadas y
pendientes) y `docs/licenses/data_licenses.md` para el detalle legal de cada una.

## Instalación con extras

| Extra        | Para qué                                                  | Incluye                                       |
| ------------ | --------------------------------------------------------- | --------------------------------------------- |
| (base)       | Solo **leer** datos ya publicados                         | polars, pyarrow, requests, platformdirs       |
| `pipeline`   | Correr extract→build→validate localmente                  | duckdb, pandas, openpyxl, tenacity, structlog |
| `scraping`   | Fuentes sin API/descarga directa (entorno aparte)         | curl_cffi, beautifulsoup4, defusedxml         |
| `geo`        | Correr los extractores de `municipios_geometria`/`infraestructura_poi` localmente (leer los datasets publicados no lo necesita) | geopandas, shapely, osmium |
| `validation` | Validación estricta de esquema (Frictionless)             | frictionless                                  |
| `mcp`        | Servidor MCP para que agentes de IA consulten el catálogo | mcp                                           |

```bash
pip install "colombia-open[pipeline]"
```

## Servidor MCP

```bash
pip install "colombia-open[mcp]"
colombia-open mcp   # stdio — agregalo como comando en tu cliente MCP
```

Config típica de cliente MCP (Claude Desktop, Claude Code, etc.):

```json
{
  "mcpServers": {
    "colombia-open": { "command": "colombia-open", "args": ["mcp"] }
  }
}
```

Expone 3 tools: `list_datasets()`, `describe_dataset(dataset)` (metadata +
esquema de columnas) y `query(sql, limit=None)` — SQL de solo lectura
contra todos los datasets como tablas nombradas, con JOIN entre datasets en
una sola query. Las filas siempre se limitan automáticamente (hasta 1000)
para no volcarle a un agente un dataset de 600k filas crudo. Detalle
completo, incluida la validación de seguridad del SQL, en `docs/mcp.md`.

## Filosofía: una fuente por fin de semana

Este proyecto **no** se construye de golpe. Cada fuente nueva se implementa
de punta a punta (extractor + builder + validación + registro + tests +
docs) antes de empezar la siguiente. El resto de las fuentes candidatas
quedan mapeadas en `docs/roadmap/roadmap.md` con su dificultad de acceso, sin
implementar, hasta que les toque su turno.

La razón de ingeniería: la prioridad #1 no es "cuántas fuentes tenemos" sino
"qué tan fácil es agregar la fuente número N+1 sin releer todo el código
cada vez" — por eso existe la skill `.claude/skills/new-source/` y el
comando `/next-source`. Ver `CLAUDE.md` para el detalle completo.

## Arquitectura

```
src/
├── colombia_open/     # librería pública (pip install), deps livianas
├── extractors/        # uno por fuente institucional — fetch + fallback + raw snapshot
├── builders/          # staging -> normalizado (parquet/json) + catálogo
├── validation/        # reglas por dominio, funciones puras
└── registry/          # qué datasets existen, su esquema y su licencia

data/
├── raw/           # snapshots crudos, write-once (no se edita después)
├── staging/       # CSV normalizado + metadata.json por extractor
├── normalized/    # parquet/json finales + dataset_catalog.json (lo que lee la librería)
└── registry/      # datasets.json — fuente de verdad estática del registro
```

La librería pública (`colombia_open/`) nunca importa código de pipeline
(`extractors/`, `builders/`, `validation/`) — así `pip install colombia-open`
se mantiene liviano. El primer uso descarga y cachea el bundle de datos
publicado en GitHub Releases (con verificación SHA256); en desarrollo, lee
directamente `data/normalized/` si ya corriste `make build`.

## Estado del proyecto

- ✅ Patrón extractor/builder/validación/registro probado con veinte
  fuentes (DIVIPOLA, geometría municipal IGAC vía SNR, demografía, dos de educación,
  nueve de delincuencia, POI de OpenStreetMap, TRM, UVR, calidad del aire, RETHUS
  y EVA) de dominios distintos (API Socrata pequeña, descarga directa de
  Excel, API Socrata grande y paginada —incluida una de 7.1M filas con
  paginación por keyset—, API Socrata ya agregada por la fuente,
  shapefile geoespacial, extracto `.osm.pbf` con geoprocesamiento, API SDMX).
- ✅ [GitHub Releases](https://github.com/davidcasr/colombia-open/releases)
  publicados (último: `v0.20.0`, bundle de datos con SHA256, incluye
  veinte datasets) — `ColombiaOpen()` descarga y cachea el bundle
  automáticamente sin tener que correr el pipeline localmente (ver
  `data_manager.py`). Convención de versionado: `.claude/rules/releases.md`.
- ✅ **Publicado en [PyPI](https://pypi.org/project/colombia-open/)**
  (`pip install colombia-open`, trusted publishing vía
  `.github/workflows/publish.yml`, sin token almacenado) — verificado
  end-to-end el 2026-10-18 instalando desde PyPI real en un venv limpio: los
  4 datasets cargan correctamente.
- ✅ Servidor MCP (desde `v0.4.0`, extra `mcp`): agentes de IA pueden
  listar, describir y consultar con SQL de solo lectura todo el catálogo
  vía `colombia-open mcp` — ver [Servidor MCP](#servidor-mcp) y
  `docs/mcp.md`.
- ✅ Landing page — repo separado
  [colombia-open/colombia-open.github.io](https://github.com/colombia-open/colombia-open.github.io)
  (Next.js, lee el catálogo publicado de este repo en build-time), deployada en
  [colombia-open.github.io](https://colombia-open.github.io/). Design system y
  marca también viven allá (`docs/brand/design-system.md` de ese repo).
- Ver `docs/roadmap/roadmap.md` para qué sigue.

## Apoya este proyecto

`colombia-open` lo mantiene una sola persona, fin de semana a fin de
semana. Si te sirve la librería y quieres ayudar a sostener el tiempo de
mantenimiento (revisar que las fuentes sigan vivas, corregir cuando una
institución cambia su API sin aviso, sumar datasets nuevos), puedes
patrocinar el proyecto:

[![Sponsor](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-C9A227?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/davidcasr)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-davidcasr-5B6578?logo=buymeacoffee&logoColor=white)](https://buymeacoffee.com/davidcasr)

El patrocinio no cambia el acceso a los datos ni al código — todo sigue
MIT y público para cualquiera, patrocine o no.

## Legal

El código es MIT (`LICENSE`). Cada dataset conserva la licencia de su fuente
original — ver `docs/licenses/data_licenses.md` antes de redistribuir cualquier dataset
fuera de este paquete.

## Contribuir

¡Las contribuciones son bienvenidas! Lee la
[guía de contribución](.github/CONTRIBUTING.md) antes de abrir una PR: todo
cambio empieza en un issue, los títulos de PR siguen
[Conventional Commits](https://www.conventionalcommits.org/es/v1.0.0/) y
`make check` debe pasar en verde (la guía explica cómo correrlo para una sola
fuente). Al participar aceptas el
[Código de Conducta](.github/CODE_OF_CONDUCT.md). Para temas de seguridad,
ver [SECURITY.md](.github/SECURITY.md).

Hecho por [David Castro](https://github.com/davidcasr). El flujo de trabajo
está pensado para sesiones de Claude Code recurrentes — ver `CLAUDE.md` si
vas a contribuir con un agente de IA.
