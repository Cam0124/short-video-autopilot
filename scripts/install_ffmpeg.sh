#!/usr/bin/env bash
# Installs ffmpeg and the fonts on a GitHub machine.
# man-db re-indexing after apt installs can hang for a long time on hosted runners
sudo rm -f /var/lib/man-db/auto-update
for i in 1 2 3; do  # a package server sometimes hangs, so give up on it and ask again
  sudo timeout -k 10 170 sh -c 'apt-get -o Acquire::Retries=3 update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends ffmpeg fonts-inter >/dev/null' && break
  sudo dpkg --configure -a || true
done
command -v ffmpeg
