# atomforge model plugin template

A complete, working [atomforge](https://github.com/atomfg/atomforge) model plugin:
a Lennard-Jones potential written in PyTorch, with forces from autograd and support
for CPU and CUDA in single and double precision. Copy it and replace the model with
yours.

The comments in the code explain what each piece is for. For the concepts behind
them, see the docs:

- [Models](https://atomfg.github.io/atomforge/concepts/models/):
  specs, executors and manifests
- [Registries](https://atomfg.github.io/atomforge/concepts/registries/):
  how plugins are discovered
- [Testing a model plugin](https://atomfg.github.io/atomforge/development/plugin-testing/)
  and [how the plugin tests work](https://atomfg.github.io/atomforge/development/plugin-tests/)

## Layout

```
src/atomforge_template/
├── spec.py          # user-facing settings (host)
├── definitions.py   # model kind, supported properties, resources, metadata (host)
├── environment.py   # the worker environment: the model's real dependencies (host)
├── resources.py     # atomforge resource names -> torch device and dtype
├── executor.py      # runs the model; the only module that imports torch (worker)
└── manifest.py      # ties the above together; target of the entry point
```

The host never installs torch. If a host-side module imports it, the tests fail.

A plugin can provide several models. Then give each model its own subpackage with
these modules, a manifest and an entry point per model, and put code they share at
the package root.

## Run the tests

```bash
uv run pytest                            # wiring
uv run pytest --atomforge-environment    # + the model environment resolves
uv run pytest --atomforge-runtime        # + runs the model
```

The options combine. Add `--atomforge-cuda` on a machine with an NVIDIA GPU,
`--atomforge-rocm` on one with an AMD GPU if your model declares `rocm`, and
`--atomforge-mps` on a Mac with Apple silicon if your model declares `mps`. Use `-m`
to select, e.g. `uv run pytest --atomforge-runtime -m atomforge_runtime` runs only
the tests that execute the model.

With `--atomforge-runtime`, the model's results are also compared with reference
values stored in `tests/test_contracts/` (one `.npz` file per structure). A missing
reference is recorded by the first run, which fails so that you commit the file;
after an intended change, `--force-regen` rewrites the references that differ.

## Make it yours

1. Rename the distribution (`pyproject.toml`), the package `atomforge_template` and
   the model kind `torch-lj`. Update the entry point and the strings in
   `manifest.py` to match.
2. atomforge comes from PyPI, within the ranges in `pyproject.toml`. To develop
   against an atomforge checkout, add `[tool.uv.sources]` with path sources to its
   packages; CI ignores them (`uv sync --no-sources`) and tests against PyPI.
   Keep `requires-python` at atomforge's (or lower, if your worker environment's
   Python is older): the plugin is installed beside atomforge and in the worker.
3. Replace the spec fields, the requirements in `environment.py` and the model in
   `executor.py`. Export the spec from the package's `__init__.py`, so users can
   write `from atomforge_<name> import <Spec>`. Update the supported properties, resource capabilities and
   metadata in `definitions.py`.
4. Rewrite `resources.py` for your framework, and replace the reference values in
   `tests/test_torch_lj.py` with ones for your model.
5. Delete `tests/test_contracts/torch-lj-*.npz`, run
   `uv run pytest --atomforge-runtime` once to record your model's references,
   and commit them.
6. Choose a licence for the plugin; any licence is fine. The template comes with
   MIT; atomforge's own plugins use Apache-2.0. For another licence (Apache-2.0,
   or the one your model package uses), replace `LICENSE` and `license` in
   `pyproject.toml`, and keep the template's copyright notice with the code that
   came from it, which is MIT's one condition (for example at the end of the new
   `LICENSE`). Then fill in "Licences" below: the plugin's licence, the licence of the
   model's code and the terms of its weights, which are often different
   (academic use only, gated behind an account, or a Creative Commons licence).
7. Rewrite `model_notes.md` for your model. Link it from the README by its full
   URL on GitHub (`https://github.com/<owner>/<repo>/blob/main/model_notes.md`):
   a relative link does not work on the PyPI project page.

## Model notes

[`model_notes.md`](model_notes.md) gives the evidence behind each declaration:
the package and its pins, the weights, outputs and units, physics, supported
inputs, resources and global state. The README stays a short landing page (it
is the project page on PyPI too) and links to the notes.

## Publish on PyPI

`.github/workflows/publish.yml` publishes the plugin when you push a tag `v` +
the version in `pyproject.toml` (`v0.1.0`), with PyPI's
[trusted publishing](https://docs.pypi.org/trusted-publishers/). Before the first
release, add a pending publisher on PyPI (your repository, workflow `publish.yml`,
environment `pypi`) and create the `pypi` environment in the repository's
settings.

## Licences

This plugin is licensed under the MIT License (see `LICENSE`). It does not
include the model's code or weights: the worker environment installs the model's
packages, and the model downloads its weights, each under its own terms.

- Code: PyTorch, a BSD-style licence
  ([LICENSE](https://github.com/pytorch/pytorch/blob/main/LICENSE)).
- Weights: none; the Lennard-Jones parameters are part of the spec.
