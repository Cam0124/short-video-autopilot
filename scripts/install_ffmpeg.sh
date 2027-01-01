#!/usr/bin/env bash
# Installs ffmpeg and the fonts on a GitHub machine.
# man-db re-indexing after apt installs can hang for a long time on hosted runners
sudo rm -f /var/lib/man-db/auto-update
for i in 1 2; do  # a package server sometimes hangs, so give up on it and ask again
  sudo timeout -k 10 170 sh -c 'apt-get -o Acquire::Retries=3 update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends ffmpeg fonts-inter >/dev/null' && break
  echo "apt install attempt $i failed or hung"
  sudo dpkg --configure -a || true
done
# when the Ubuntu mirrors keep hanging, fetch the same tools from GitHub instead, so the run doesn't fail
if ! command -v ffmpeg >/dev/null; then
  echo "falling back to a static ffmpeg build"
  curl -fsSL --retry 3 -o /tmp/ffmpeg.tar.xz https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz
  tar -xf /tmp/ffmpeg.tar.xz -C /tmp
  sudo install -m 755 /tmp/ffmpeg-master-latest-linux64-gpl/bin/ffmpeg /tmp/ffmpeg-master-latest-linux64-gpl/bin/ffprobe /usr/local/bin/
fi
if [ ! -f /usr/share/fonts/opentype/inter/Inter-Black.otf ]; then
  echo "falling back to the Inter font from GitHub"
  curl -fsSL --retry 3 -o /tmp/inter.zip https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip
  mkdir -p /tmp/inter && unzip -q -o /tmp/inter.zip -d /tmp/inter
  sudo mkdir -p /usr/share/fonts/opentype/inter
  sudo find /tmp/inter -name 'Inter-*.otf' -exec cp {} /usr/share/fonts/opentype/inter/ \;
  sudo fc-cache -f >/dev/null 2>&1 || true
fi
command -v ffmpeg && ls /usr/share/fonts/opentype/inter/Inter-Black.otf
