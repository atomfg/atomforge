---
icon: lucide/rocket
---

# Atomforge

<div class="grid cards" markdown>

-   :lucide-cog:{ .lg .middle } __Easy installation__

    ---

    Install `atomforge` with uv or pip and get up
    and running in minutes

    [:octicons-arrow-right-24: Installation](installation)

-   :lucide-arrow-down-to-dot:{ .lg .middle } __What is Atomforge?__

    ---

    Read the short introduction to get a better idea of what `atomforge` is. 

    [:octicons-arrow-right-24: Atomforge?](mental_model.md)

-   :octicons-mortar-board-24:{ .lg .middle } __Tutorials__

    ---

    Check out the tutorials to learn more

    [:octicons-arrow-right-24: Tutorials](tutorials/index.md)

-   :material-scale-balance:{ .lg .middle } __Open Source, Apache 2.0__

    ---

    Atomforge is licensed under Apache 2.0 and available on [GitHub](https://github.com/atomfg/atomforge)

    [:octicons-arrow-right-24: License](https://github.com/atomfg/atomforge/blob/main/LICENSE)

</div>

## Five models, one script

Each model runs in its own isolated environment, which atomforge builds the
first time the model is used and reuses afterwards. Models whose dependencies
cannot be installed together run side by side from one script: here three on
PyTorch and two on different TensorFlow versions, across three Python versions.

```python title="example.py"
# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "atomfg[ase]>=0.2,<0.3",
#     "atomforge-mace>=0.1,<0.2",
#     "atomforge-tace>=0.1,<0.2",
#     "atomforge-nequip>=0.1,<0.2",
#     "atomforge-m3gnet>=0.1,<0.2",
#     "atomforge-grace>=0.1,<0.2",
#     "rich",
# ]
# ///
"""Five machine-learned potentials on one structure, each in its own environment."""

# Structure, task and backend
from ase.build import bulk
from atomforge.ase import atoms_to_structure
from atomforge.backend.subprocess.backend import SubprocessBackend
from atomforge_builtins.task.single_point import SinglePoint

# Model specs
from atomforge_grace import GRACE
from atomforge_m3gnet import M3GNet
from atomforge_mace import MACE
from atomforge_nequip import NequIP
from atomforge_tace import TACE

# Printing
from rich.live import Live
from rich.table import Table

atoms = bulk("Cu", "fcc", a=3.6, cubic=True)
atoms.rattle(0.05, seed=1)
task = SinglePoint(structure=atoms_to_structure(atoms), properties=["energy", "forces"])

models = [
    MACE(),
    TACE(),
    NequIP(),
    M3GNet(),
    GRACE(model="GRACE-2L-OMAT-medium-ft-AM"),
]

table = Table("Model", "Python", "Framework", "Energy (eV)", "Fx on atom 0 (eV/Å)")

# Live redraws the table as each model adds its row.
with SubprocessBackend() as backend, Live(table):
    for model in models:
        result = backend.execute(task, model)

        # The environment the model ran in, from the result's provenance.
        env = result.provenance.environment
        table.add_row(
            model.kind,
            env.python,
            ", ".join(r for r in env.requirements if r.startswith(("torch==", "tensorflow=="))),
            f"{result.energy:.4f}",
            f"{result.forces[0][0]:.4f}",
        )
```

`uv run example.py` installs the packages named in the script header, and
prints the table as each model finishes:

```
┏━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━┓
┃ Model  ┃ Python   ┃ Framework          ┃ Energy (eV) ┃ Fx on atom 0 (eV/Å) ┃
┡━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━┩
│ mace   │ ==3.12.* │ torch==2.14.0      │ -16.1852    │ -0.2812             │
│ tace   │ ==3.12.* │ torch==2.15.0      │ -16.2171    │ -0.3280             │
│ nequip │ ==3.14.* │ torch==2.15.0      │ -16.2040    │ -0.3378             │
│ m3gnet │ ==3.10.* │ tensorflow==2.15.1 │ -16.1899    │ -0.3278             │
│ grace  │ ==3.12.* │ tensorflow==2.20.0 │ -16.2230    │ -0.3353             │
└────────┴──────────┴────────────────────┴─────────────┴─────────────────────┘
```

The first run takes a few minutes while the environments are built and the
weights downloaded; later runs reuse both.

!!! note "Licences"
    Each model comes under its own terms, which its plugin's README states.
    GRACE (tensorpotential and its weights) is under the Academic Software
    License, which allows non-commercial use only.
