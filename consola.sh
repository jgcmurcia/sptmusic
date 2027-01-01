#!/usr/bin/env bash
# El menú adicional se ejecuta en un contenedor efímero. Nunca se inicia desde HTTP.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
source ./comun.sh
[[ -f .env ]] || fallar 'Instala SPT Music primero.'
unset APP_UID APP_GID BIND_IP WEB_PORT MUSIC_DIR DATA_DIR MUSIC_READ_ONLY SCAN_HOURS M3U_PREFIXES
MUSIC_MOUNT="$(variable MUSIC_MOUNT)" comprobar_musica "$(variable MUSIC_DIR)"
repo="${SPOTIFLAC_REPO:-$HOME/scripts/spotiflac/SpotiFLAC-Command-Line-Interface}"
modo="${1:-local}"
if (($#)); then shift; fi
if [[ "$modo" == local ]]; then
  exec docker compose run --rm --no-deps compas spotify-manager "$@"
fi
case "$modo" in spotdl|spotiflac|ambos) ;; *) fallar 'Uso: bash consola.sh local|spotdl|spotiflac|ambos [argumentos de tu script]' ;; esac
destino="$(mktemp -d)"
trap 'rm -rf -- "$destino"' EXIT
cp Dockerfile.consola "$destino/Dockerfile"
touch "$destino/dependencias.txt"
vol=()
if [[ "$modo" != spotdl ]]; then
  [[ -f "$repo/launcher.py" ]] || fallar "No se encuentra el launcher.py de tu instalación en $repo."
  [[ -f "$repo/requirements.txt" ]] || fallar 'Tu versión necesita indicar sus dependencias en requirements.txt.'
  cp "$repo/requirements.txt" "$destino/dependencias.txt"
  vol=(-v "$(realpath -e -- "$repo"):/opt/spotiflac:ro")
fi
con_spotdl=false
if [[ "$modo" != spotiflac ]]; then con_spotdl=true; fi
imagen="compas-consola-$modo:1.4.1"
if ! docker image inspect "$imagen" >/dev/null 2>&1 || [[ "${RECONSTRUIR:-0}" == 1 ]]; then
  docker build --build-arg "CON_SPOTDL=$con_spotdl" -t "$imagen" "$destino"
fi
printf 'services:\n  compas:\n    image: %s\n' "$imagen" > "$destino/extra.yaml"
docker compose -f compose.yaml -f "$destino/extra.yaml" run --rm --no-deps "${vol[@]}" compas spotify-manager "$@"
