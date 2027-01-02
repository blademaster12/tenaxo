<!-- Generado por tools/docs_map.py, no editar a mano. Regenera con: python3 tools/docs_map.py -->

# Mapa de la documentación

Los títulos de cada archivo, generados por `tools/docs_map.py`.

## `README.md`

- Tenaxo: a safe, statically typed programming language that compiles to C and WebAssembly
  - Contents
  - Hello, Tenaxo
  - Why Tenaxo
  - Install Tenaxo
  - Commands
  - Language tour
  - Standard library
  - Performance
  - What Tenaxo is for
  - FAQ
  - Roadmap
  - Tests
  - Contributing
  - License

## `README.es.md`

- Tenaxo: lenguaje de programación seguro, con tipos estáticos, que compila a C y WebAssembly
  - Por qué Tenaxo
  - Empezar
  - Las órdenes
  - Tutorial corto
    - 1. Hola mundo
    - 2. Módulos
    - 3. E/S con capacidades
    - 4. Tests (`tenaxo test`)
    - 5. Formateador (`tenaxo fmt`)

## `SPEC.md`

- Tenaxo v0.11 — especificación y modelo de seguridad
  - 1. Léxico y límites del compilador
  - 2. Tipos
  - 3. Reglas que el compilador comprueba
  - 4. Biblioteca interna
  - 4b. Biblioteca de texto (H5b)
  - 5. Modelo de seguridad
  - 5c. Módulos (H7)
  - 5d. Herramientas (H8): `tenaxo fmt`, `tenaxo test` y mensajes con sugerencias
    - `tenaxo fmt ARCHIVO [--check] [--write] [--json]`
    - `tenaxo test ARCHIVO [--allow CAP]… [--filter=TEXTO] [--jobs=N] [--root DIR] [--sanitize] [--mem-limit=MB] [--json]`
    - `tenaxo fix ARCHIVO [--check] [--write] [--json]`
    - Mensajes con sugerencias
  - 5e. Novedades de v0.5
  - 5f. Novedades de v0.11 (ideas tomadas de OpenClaw)
  - 6. Códigos de salida
  - 6b. Códigos de error nuevos en v0.3
  - 6c. Códigos de error nuevos en H5/H6
  - 6d. Códigos de error nuevos en H7 (módulos)
  - 6e. Códigos nuevos en H8
  - 6f. Códigos nuevos en la corrección de la auditoría global
  - 7. Registro de cambios

## `DISENO.md`

- Tenaxo — diseño del lenguaje (documento original de la v0.1)
  - 1. Estudio: qué tomamos y qué evitamos
  - 2. Principios de Tenaxo
  - 3. Sintaxis v0.1
  - 4. Hoja de ruta

## `CONTRIBUTING.md`

- Contributing to Tenaxo
  - Reporting a bug
  - Making a change
    - Where things live
    - Design rules
  - AI-assisted contributions

## `SECURITY.md`

- Security policy
  - Reporting a vulnerability
  - What counts

## `CHANGELOG.md`

- Changelog
  - Unreleased
  - 0.11.0 — 2026-12-31
  - 0.10.0 — 2026-12-30
  - 0.9.0 — 2026-12-30
  - 0.8.0 — 2026-12-30
  - 0.7.0 — 2026-12-29
  - 0.6.0 — 2026-12-29
  - 0.5.0 — 2026-12-28
  - 0.4.0 — 2026-12-26
  - 0.3.1 — 2026-12-25
  - 0.3 — 2026-12-25

## `AGENTS.md`

- Instructions for coding agents

## `skills/tenaxo/SKILL.md`

- Tenaxo for coding agents
  - 1. Set up (once)
  - 2. The loop
  - 3. Rules that surprise other languages' habits
  - 4. Tests
  - 5. Libraries
  - 6. What Tenaxo is for (tell the user before you start)
  - 7. Don't

## `docs/BENCHMARKS.md`

- Benchmarks

## `docs/PLATFORMS.md`

- Platforms
  - Windows: WSL
  - macOS (and Windows without WSL): Docker
  - VS Code: dev container
  - Android and iOS
  - WebAssembly

## `docs/SPEC.en.md`

- Tenaxo v0.11 — Specification and Security Model
  - 1. Lexical rules and compiler limits
  - 2. Types
  - 3. Rules the compiler checks
  - 4. Built-in library
  - 4b. Text Library (H5b)
  - 5. Security Model
  - 5c. Modules (H7)
  - 5d. Tools (H8): `tenaxo fmt`, `tenaxo test` and messages with suggestions
    - `tenaxo fmt ARCHIVO [--check] [--write] [--json]`
    - `tenaxo test ARCHIVO [--allow CAP]… [--filter=TEXTO] [--jobs=N] [--root DIR] [--sanitize] [--mem-limit=MB] [--json]`
    - `tenaxo fix FILE [--check] [--write] [--json]`
    - Messages with suggestions
  - 5e. What's new in v0.5
  - 5f. What's new in v0.11 (ideas taken from OpenClaw)
  - 6. Exit codes
  - 6b. New error codes in v0.3
  - 6c. New error codes in H5/H6
  - 6d. New error codes in H7 (modules)
  - 6e. New codes in H8
  - 6f. New codes in the global audit fix round
  - 7. Change log

## `docs/TUTORIAL.md`

- Tenaxo in 10 minutes
  - 1. Install
  - 2. Hello world
  - 3. Types
  - 4. `let` and `var`
  - 5. Functions and `pure`
  - 6. Lists and Maps
  - 7. `struct`, `enum` and `match`
  - 8. `Maybe`, `Result` and `?`
  - 9. Generics and lambdas
  - 10. Modules: `import` and `pub`
  - 11. Tests
  - 12. I/O with capabilities
  - 13. Errors in English
  - 14. Where to go next

## `docs/research/2026-12-lenguajes.md`

- Novedades de otros lenguajes (diciembre de 2026)
  - 1. Go 1.26: `go fix` reescrito como hogar de los «modernizers»
  - 2. Gleam v1.20.0: comprobar que el número de versión dice la verdad
  - 3. Zig 0.17: `zig fmt --complexity`
  - 4. Rust 1.101: lo que ya está hecho en Tenaxo (y lo que no)
  - 5. Zig 0.17: `@divCeil`, ya hecho
