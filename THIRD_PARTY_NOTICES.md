# Third-party notices

Amends itself is published under the [MIT licence](LICENSE). It uses the work of others, which stays under its own terms. This page lists what
the project uses directly, and what comes along with it. The packages are installed from their registries, and their licences are stated there.
Exact versions are in [`uv.lock`](uv.lock), [`web/pnpm-lock.yaml`](web/pnpm-lock.yaml) and [`infra/pnpm-lock.yaml`](infra/pnpm-lock.yaml).

## Data

| Data | Origin | Terms |
|---|---|---|
| Flights of July 2024: route, planned departure, delay, cancellation, cause | [US Department of Transportation, Bureau of Transportation Statistics](https://www.transtats.bts.gov/), Airline On-Time Performance | Work of the US government, [free to use, with the source named](https://transportation.libanswers.com/faq/156950) |
| 200 vulnerabilities with scores and vectors, and their changes in December 2026 | [National Vulnerability Database](https://nvd.nist.gov/), NIST | **This product uses the NVD API but is not endorsed or certified by the NVD** |
| CVE identifiers and descriptions | [CVE Program](https://www.cve.org/), © The MITRE Corporation | [CVE terms of use](https://www.cve.org/Legal/TermsOfUse): free to copy and to publish, if MITRE's copyright notice and the licence go along |

Flight numbers and the remarks on flights were invented for this project. The airline, the people, their claims and the policies are invented
too. They do not describe a real company or person.

## Service (Python)

| Package | Licence |
|---|---|
| FastAPI, Pydantic, MCP Python SDK | MIT |
| Uvicorn, HTTPX | BSD-3-Clause |
| asyncpg | Apache-2.0 |

They bring along: annotated-doc, annotated-types, anyio, attrs, h11, jsonschema, jsonschema-specifications, mcp-types, pydantic-core, PyJWT, referencing,
rpds-py, truststore, typing-inspection (MIT); cffi (MIT-0); click, httpcore, httpcore2, idna, pycparser, sse-starlette, starlette (BSD-3-Clause); colorama
(BSD); httpx2 (BSD-3-Clause and MIT); cryptography (Apache-2.0 or BSD-3-Clause); opentelemetry-api, python-multipart (Apache-2.0); typing_extensions
(PSF-2.0); certifi (MPL-2.0); and, on Windows only, pywin32 (PSF).

Only for development: pytest, pytest-xdist, ruff, pluggy, iniconfig, execnet (MIT); pytest-asyncio, sortedcontainers (Apache-2.0); packaging (Apache-2.0
or BSD-2-Clause); Pygments (BSD-2-Clause); hypothesis (MPL-2.0).

## Website

| Part | Licence |
|---|---|
| React, React DOM, three.js | MIT |
| [Archivo](https://github.com/Omnibus-Type/Archivo), the typeface, packaged by Fontsource | SIL Open Font License 1.1, © 2020 The Archivo Project Authors |
| Vite, its React plugin, the type definitions | MIT (development only) |
| TypeScript | Apache-2.0 (development only) |

**3D models, surfaces, light and the figures** are our own work. They are built by the Python scripts in [`art/`](art) with
[Blender](https://www.blender.org/). Blender is not part of this repository.

## Infrastructure

| Part | Licence |
|---|---|
| aws-cdk, aws-cdk-lib, constructs, TypeScript | Apache-2.0 |
| Node type definitions | MIT |
| PostgreSQL, run as the official container image and on Amazon RDS | PostgreSQL Licence |

## Logos

The files in [`docs/assets/logos`](docs/assets/logos) are trademarks of their owners. They name the products that Amends uses or can use, and do
not mean that an owner endorses it. Origin and terms of each file: [SOURCES.md](docs/assets/logos/SOURCES.md).

## Film

Voice: ElevenLabs.

## Models

The decisions, letters and explanations in the snapshot were written by `gpt-5.4-mini` and `gpt-5.4`, used through Azure AI Foundry. The models are
not part of this repository.
