#!/bin/bash
# Blender as a Python package, and the system libraries it needs on a GitHub machine
set -euo pipefail
sudo rm -f /var/lib/man-db/auto-update
for i in 1 2 3; do   # a package server sometimes hangs, so give up on it and ask again
  sudo timeout -k 10 150 sh -c 'apt-get -o Acquire::Retries=3 update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends libxrender1 libxi6 libxkbcommon0 libsm6 libegl1 libgl1 libxxf86vm1 libxfixes3 >/dev/null' && break
  sudo dpkg --configure -a || true
done
timeout 400 pip install -q bpy==5.3.1 numpy || timeout 400 pip install -q bpy==5.3.1 numpy
