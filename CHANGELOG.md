# Changelog

All notable changes to atomforge are recorded here. The five packages
(`atomfg`, `atomforge-core`, `atomforge-runtime`, `atomforge-builtins` and
`atomforge-testing`) are released together at one version and pin each other
exactly, so one entry covers all of them.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Before 1.0, a minor release (0.x.0) may change the public API; a patch
release (0.x.y) does not remove anything.

## [Unreleased]

## [0.2.1] - 2026-12-16

### Added

- A user script imports everything it needs from `atomforge` itself: the
  backend, settings, inputs and outputs, the built-in tasks with their results
  and options, and the Lennard-Jones model
  (`from atomforge import SinglePoint, SubprocessBackend`).
  `atomforge.backend` exports `SubprocessBackend`. The old import paths from
  `atomforge_core` and `atomforge_builtins` still work. Importing `atomforge`
  does not import ase, torch, tensorflow or the CLI.
- All five packages ship `py.typed`. `SubprocessBackend.execute` is generic in
  the task's result type, so a type checker sees
  `backend.execute(SinglePoint(...), model)` as a `SinglePointResult`. The
  built-in tasks name their result types as `TaskSpec[ResultT]`.

### Changed

- A task's manifest `result_model` must be the result type its spec declares
  (`TaskSpec[ResultT]`) or a subclass of it. A task that names a different
  class fails to load with a `TypeError`. `SubprocessBackend.execute` reports
  it as an input validation error before any environment is built.
- `ModelSpec.kind` and `TaskSpec.kind` are read-only to type checkers. At
  runtime `kind` is still a required field and the field order is unchanged.
- The packages name "the atomforge developers" as their authors.

### Fixed

- The host no longer caches an unexpected worker reply as a model session.
  A reply that is not a task result, error or incompatibility gives an
  `UnexpectedResponse` error record instead of an `AttributeError`.
- The BFGS calculator adapter passes the requested properties to
  `ModelExecutor.compute` as a `frozenset`, as the executor contract requires.
- `batch_single_point` raises a clear error when a model leaves out a
  requested energy or forces, instead of a pydantic validation error.
- A plugin entry point without a distribution, an environment without a
  Python executable and an editable dependency without a URL raise clear
  errors.

## [0.2.0] - 2026-12-09

The first release of all five packages. The host distribution is `atomfg`
until the name `atomforge` is available on PyPI; the import package and the
command line tool are `atomforge`.

### Added

- Model variants, settings and local weights in the model spec. Supported
  properties, resource capabilities and supported structures (elements,
  periodicity, charge and spin) are declared per variant. A structure outside
  a variant's support is reported as an incompatibility.
- `AtomforgeCalculator`, an ASE calculator for any atomforge model.
- Accelerators named by backend, with precision declared per accelerator.
- Model results as float64 arrays.
- Git and other direct installs are forwarded to the worker environments.
- Preloaded environments and a Dockerfile for containers.
- `atomforge-testing`: a pytest plugin with contract tests for a model
  plugin's declared properties, resources and profiles, model-independent
  physics checks (invariances, forces as the energy gradient, symmetric
  stress) and reference values.
- A model plugin template, tested in CI and mirrored to its own repository,
  with a skill for implementing a plugin from it.
- A reusable GitHub workflow that tests a plugin.
- Apache-2.0 licence and project URLs in all five packages.

### Changed

- The five packages are released together at one version and pin each other
  exactly. Release tags are `v<version>`.
- atomforge runs the `uv` installed with it, not the `uv` on `PATH`.

### Fixed

- `optimize` and `bfgs` work with models that return forces as lists.
- The `batch_single_point` task entry point is registered again.
- `bfgs` and `optimize` keep a structure's charge and spin; charged
  relaxations ran neutral before.

## [0.1.0a1] - 2026-05-08

Alpha releases of `atomforge-core` and `atomforge-runtime` only.

[Unreleased]: https://github.com/atomfg/atomforge/compare/v0.2.1...HEAD
[0.2.1]: https://github.com/atomfg/atomforge/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/atomfg/atomforge/releases/tag/v0.2.0
[0.1.0a1]: https://github.com/atomfg/atomforge/releases/tag/v08.05.26.core
