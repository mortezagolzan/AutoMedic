#!/bin/sh
# Run from an unpacked, verified ARM64 release directory.
set -eu
test "$(uname -m)" = aarch64
sha256sum -c SHA256SUMS
release=$(cat RELEASE)
case "$release" in ""|*[!0-9a-f]*) exit 1;; esac
if [ ! -e .env ]; then
  host=${1:?Provide the DNS hostname for HTTPS}
  case "$host" in *[!a-z0-9.-]*|.*|*..*|*.) exit 1;; *.*) ;; *) exit 1;; esac
  umask 077
  diagnosis=$(openssl rand -hex 32)
  knowledge=$(openssl rand -hex 32)
  (
    set -C
    printf 'RELEASE=%s\nPUBLIC_ORIGIN=https://%s\nDIAGNOSIS_KEY=%s\nKNOWLEDGE_KEY=%s\n' \
      "$release" "$host" "$diagnosis" "$knowledge" > .env
  )
fi
export RELEASE="$release"
docker load -i images.tar.gz
docker compose up --no-build --pull never -d --wait --wait-timeout 150
sh check.sh "$(sed -n 's/^PUBLIC_ORIGIN=//p' .env)"
