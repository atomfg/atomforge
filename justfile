test:
    just test-host

test-host:
    uv run pytest

test-cov-host:
    uv run pytest --cov-report term --cov-report xml:.coverage-host.xml --cov src/atomforge

test-cov:
    just test-cov-host

test-cov-sandbox:
    uv run pytest --cov-report term --cov-report html:.coverage-html --cov src/atomforge

test-core:
    cd packages/atomforge-core && uv run pytest

test-cov-core:
    cd packages/atomforge-core && uv run pytest --cov-report term --cov-report xml:.coverage-core.xml --cov src/atomforge_core

test-runtime:
    cd packages/atomforge-runtime && uv run pytest

test-cov-runtime:
    cd packages/atomforge-runtime && uv run pytest --cov-report term --cov-report xml:.coverage-runtime.xml --cov src/atomforge_runtime

test-builtins:
    cd packages/atomforge-builtins && uv run pytest

test-cov-builtins:
    cd packages/atomforge-builtins && uv run pytest --cov-report term --cov-report xml:.coverage-builtins.xml --cov src/atomforge_builtins

test-testing:
    cd packages/atomforge-testing && uv run pytest

test-cov-testing:
    cd packages/atomforge-testing && uv run pytest --cov-report term --cov-report xml:.coverage-testing.xml --cov src/atomforge_testing

# The model plugin template, including the runtime tests that build its torch worker
# environment. In CI, UV_INDEX points the worker build at the CPU-only torch wheels;
# `--no-sync` keeps that setting away from the template's own locked environment.
test-template:
    cd templates/model-plugin && uv sync --locked
    cd templates/model-plugin && uv run --no-sync pytest --atomforge-environment --atomforge-runtime
    just test-template-export

# The standalone export of the template (what is mirrored), tested as a fresh copy.
# Exports HEAD, so it tests committed code only.
test-template-export:
    uv run pytest scripts/template/tests --run-exported-tests

# Builds the container image from the working tree (committed or not) and the
# model plugin template, into atomforge:dev. The host project is written to
# .image-dev/host, which is kept so that rebuilds reuse its uv.lock. Extra
# arguments go to containers/dev_host_project.py, e.g. --no-template:
#   just build-image-dev linux/amd64 ase-lj --no-template
build-image-dev platform="linux/amd64" preload="ase-lj torch-lj" *host_args:
    uv run python containers/dev_host_project.py .image-dev/host {{host_args}}
    docker buildx build --platform {{platform}} \
        --file containers/Dockerfile \
        --build-arg "PRELOAD={{preload}}" \
        --tag atomforge:dev --load .image-dev/host

# Converts a Docker image to a SIF with Apptainer running in a container, so no
# cluster or local Apptainer is needed. Saves the image to a tar first unless
# one is there; everything lands in .image-dev/.
#   just build-sif                 # atomforge:dev -> .image-dev/atomforge-dev.sif
build-sif image="atomforge:dev" name="atomforge-dev":
    test -f .image-dev/{{name}}.tar || docker save {{image}} --output .image-dev/{{name}}.tar
    docker buildx build --file containers/apptainer.Dockerfile \
        --tag atomforge-apptainer --load containers
    docker run --rm --volume "$PWD/.image-dev:/work" --workdir /work \
        atomforge-apptainer \
        sh -c 'apptainer --version && apptainer build --arch amd64 --force {{name}}.sif docker-archive://{{name}}.tar'

# Builds the container image (containers/Dockerfile) from the working tree and
# runs single points in it. Slow, needs docker; not part of test-all.
test-image:
    uv run pytest tests/image --image -rfE

# Type checks: ty in each package (from its own directory, venv and Python
# floor) and ruff's annotation rules (configured in pyproject.toml).
typecheck-host:
    uv run ty check

typecheck-core:
    cd packages/atomforge-core && uv run ty check

typecheck-runtime:
    cd packages/atomforge-runtime && uv run ty check

typecheck-builtins:
    cd packages/atomforge-builtins && uv run ty check

typecheck-testing:
    cd packages/atomforge-testing && uv run ty check

typecheck-annotations:
    uv run ruff check --select ANN --ignore ANN401 .

typecheck:
    just typecheck-core
    just typecheck-runtime
    just typecheck-builtins
    just typecheck-testing
    just typecheck-host
    just typecheck-annotations

test-all:
    just test-core
    just test-runtime
    just test-builtins
    just test-testing
    just test-host
    just test-release
    just test-template

test-cov-all:
    just test-cov-core
    just test-cov-runtime
    just test-cov-builtins
    just test-cov-testing
    just test-cov-host


build-host:
    uv build

build-core:
    cd packages/atomforge-core && uv build

build-runtime:
    cd packages/atomforge-runtime && uv build

build-builtins:
    cd packages/atomforge-builtins && uv build

build-testing:
    cd packages/atomforge-testing && uv build

build-all:
    just build-host
    just build-core
    just build-runtime
    just build-builtins
    just build-testing

sync:
    uv sync

clean-release:
    rm -rf packages/atomforge-core/dist
    rm -rf packages/atomforge-runtime/dist
    rm -rf packages/atomforge-builtins/dist
    rm -rf packages/atomforge-testing/dist
    rm -rf dist

build-release:
    just clean-release
    just build-core
    just build-runtime
    just build-builtins
    just build-testing
    just build-host

# The release tag (TAG, or GITHUB_REF_NAME in CI) must be v<version>, with the
# five packages in lockstep (scripts/release/release_check.py).
validate-release-tag TAG="":
    #!/usr/bin/env bash
    set -euo pipefail
    tag='{{TAG}}'
    tag="${tag#TAG=}"
    tag="${tag:-${GITHUB_REF_NAME:-}}"
    if [[ -z "$tag" ]]; then
        echo "No release tag provided. Set GITHUB_REF_NAME or pass TAG=..." >&2
        exit 1
    fi
    uv run python scripts/release/release_check.py "$tag"

test-release:
    uv run pytest scripts/release/tests

smoke-release:
    uv run python scripts/release/smoke_release.py

smoke-wheels:
    just build-release
    just smoke-release

select-release-files:
    uv run python scripts/release/select_release_files.py

ruff-check:
    uv run ruff check .

ruff-fmt:
    uv run ruff format .
