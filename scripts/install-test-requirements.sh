#!/usr/bin/env bash
# Install the test requirements, holding Home Assistant's dependencies to the
# versions that Home Assistant release pins. pip ignores those pins on its own,
# so a new release of an indirect dependency (such as habluetooth 10) can break
# the test harness.
set -euo pipefail
cd "$(dirname "$0")/.."

pip install "$@" -r requirements_test.txt
constraints="$(python -c 'import homeassistant, pathlib; print(pathlib.Path(homeassistant.__file__).parent / "package_constraints.txt")')"
pip install "$@" -r requirements_test.txt -c "$constraints"
