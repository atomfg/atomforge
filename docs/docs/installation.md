---
icon: lucide/cog
---
# Installation

atomforge and its model plugins need Python 3.11 or newer; each model runs
in its own environment, with the Python that model needs. It
installs [uv](https://docs.astral.sh/uv/) as one of its dependencies and uses
it to build the environments that models run in, so there is nothing else to
install.

!!! note "The name `atomfg`"

    On PyPI, atomforge is published as `atomfg` until the name `atomforge`
    becomes available there. Only the name you install changes: the package
    you import is `atomforge`, and so is the command line tool.

## With uv

In a [uv project](https://docs.astral.sh/uv/guides/projects/), add atomforge
and the plugins for the models you want to use:

```bash
uv add atomfg atomforge-mace
```

For the [ASE calculator](tutorials/ase_calculator.md), add the `ase` extra:

```bash
uv add "atomfg[ase]"
```

## With pip

In a virtual environment:

```bash
pip install atomfg atomforge-mace
```

## Models come as plugins

atomforge itself comes with a Lennard-Jones model. Every other family of
models is a plugin, a package named `atomforge-<model>`, such as
`atomforge-mace`. A plugin is light: it installs only the description of its
models in your environment. The model's own dependencies (PyTorch, the model's
library) are installed in a separate environment the first time the model is
used, and its weights are downloaded when it is loaded, so plugins whose models
need conflicting dependencies can be installed together.

## What you import

A script imports from three places:

- `atomforge`: the backend, the structure, the built-in tasks and their
  results, and the Lennard-Jones model, for example
  `from atomforge import SinglePoint, StructureData, SubprocessBackend`.
- `atomforge.ase`: the ASE calculator and `atoms_to_structure`, with the
  `ase` extra.
- the plugins, one per family of models, for example
  `from atomforge_mace import MACE`.

## Next

- [Introduction](mental_model.md): what atomforge does, in a few diagrams.
- [First calculation](tutorials/first_calculation.md): a single-point
  calculation in a few lines.
