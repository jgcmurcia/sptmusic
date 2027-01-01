#!/usr/bin/env bash
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
source ./comun.sh
unset APP_UID APP_GID BIND_IP WEB_PORT MUSIC_DIR DATA_DIR MUSIC_READ_ONLY SCAN_HOURS M3U_PREFIXES
[[ -f .env ]] || fallar 'Primero ejecuta bash instalar.sh.'
case "${1:-}" in
  escritura) valor=false ;;
  lectura) valor=true ;;
  *) fallar 'Uso: bash permisos.sh lectura|escritura [--portainer]' ;;
esac
MUSIC_MOUNT="$(variable MUSIC_MOUNT)" comprobar_musica "$(variable MUSIC_DIR)"
if [[ "$valor" == false && ! -w "$(variable MUSIC_DIR)" ]]; then
  printf 'Aviso: comprueba los permisos del usuario en la carpeta de cada lista.\n' >&2
fi
sed -i "s/^MUSIC_READ_ONLY=.*/MUSIC_READ_ONLY=$valor/" .env
docker compose config -q
if [[ "${2:-}" == --portainer ]]; then
  docker compose config | sed '/^name: /d' > portainer.yml
  printf 'Actualiza tu stack con el nuevo portainer.yml para aplicar el cambio.\n'
else
  docker compose up -d --force-recreate
  verificar
fi
