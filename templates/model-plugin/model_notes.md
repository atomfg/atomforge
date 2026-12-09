# atomforge-template: model notes

What the plugin's declarations rest on, with the evidence for each. The
user-facing summary is in the [README](README.md). Replace these notes with
your model's (see "Make it yours" in the README).

**Package.** The model is written in plain PyTorch: torch 2.15.0 and numpy
2.5.4 with Python 3.12 in `tested`, the newest of each in `latest`
(`environment.py`).

**Weights.** None: the spec's `epsilon` and `sigma` are the parameters. Local
weights are a JSON file with the two values.

**Outputs.** Energy (eV) and forces (eV/Å). No stress, because the model
takes non-periodic structures only.

**Physics.** The energy is a sum of Lennard-Jones pair terms, which depend on
interatomic distances only, so it is invariant to rotation and translation.
Forces are the negative autograd gradient of the energy, so they are
conservative.

**Inputs.** Non-periodic structures of any elements; a periodic structure
raises `NotImplementedError`. Charge and spin are not read.

**Resources.** CPU and CUDA at f32 and f64, and MPS at f32 (torch has no
float64 on MPS). The executor converts the positions to the resolved device
and dtype (`resources.py`). Nothing changes process-wide torch state.

**Files outside the environment.** None.
