#!/bin/bash
# seal.sh close <file> <dir>...   packs and encrypts, because anyone signed in to GitHub can download a public run's files
# seal.sh open <file>             unpacks here. The key is in KEY.
set -euo pipefail
what=$1 file=$2; shift 2
if [ "$what" = close ]; then tar cz "$@" | openssl enc -aes-256-cbc -pbkdf2 -pass env:KEY -out "$file"
else openssl enc -d -aes-256-cbc -pbkdf2 -pass env:KEY -in "$file" | tar xz; fi
