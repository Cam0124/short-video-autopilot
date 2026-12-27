#!/bin/bash
# Blender as a Python package, and the system libraries it needs on a GitHub machine
set -euo pipefail
sudo rm -f /var/lib/man-db/auto-update
sudo apt-get update -qq
sudo apt-get install -y -qq --no-install-recommends libxrender1 libxi6 libxkbcommon0 libsm6 libegl1 libgl1 libxxf86vm1 libxfixes3 >/dev/null
pip install -q bpy==5.3.1 numpy
