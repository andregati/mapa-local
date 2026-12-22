#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Execute com sudo: sudo $0 <usuario>" >&2; exit 1; }
USER_NAME="${1:?informe o usuário que vai rodar o app}"
HERE="$(cd "$(dirname "$0")" && pwd)"
install -o root -g root -m 755 "$HERE/mapa-ss" /usr/local/bin/mapa-ss
TMP="$(mktemp)"
echo "$USER_NAME ALL=(root) NOPASSWD: /usr/local/bin/mapa-ss" > "$TMP"
visudo -cf "$TMP"
install -o root -g root -m 440 "$TMP" /etc/sudoers.d/mapa-local
rm -f "$TMP"
echo "Helper instalado. O usuário $USER_NAME pode rodar apenas /usr/local/bin/mapa-ss via sudo."
