#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
source ./comun.sh
modo=compose
imagen=false
acceso=
for opcion in "$@"; do
  case "$opcion" in
    --imagen) imagen=true ;;
    --portainer) modo=portainer ;;
    --preparar) modo=preparar ;;
    --lectura) acceso=true ;;
    --escritura) acceso=false ;;
    *) fallar 'Uso: bash instalar.sh [--portainer|--preparar] [--escritura|--lectura] [--imagen]' ;;
  esac
done
[[ "$(id -u)" != 0 ]] || fallar 'Ejecuta el instalador con tu usuario habitual con acceso a Docker, sin sudo.'
if [[ ! -e .env ]]; then
  biblioteca="${MUSIC_DIR:-/srv/music}"
  comprobar_musica "$biblioteca"
  biblioteca="$(realpath -e -- "$biblioteca")"
  raiz="$(pwd -P)"
  [[ "$raiz/" != "$biblioteca/"* && "$biblioteca/" != "$raiz/datos/"* ]] || fallar 'Instala el proyecto fuera de la biblioteca.'
  for ruta in "$biblioteca" "$raiz"; do
    [[ "$ruta" != *[$'\r\n$#']* && "$ruta" != *"'"* && "$ruta" != *'"'* ]] || fallar 'La ruta contiene caracteres incompatibles con .env.'
  done
  direccion="${BIND_IP:-}"
  if [[ -z "$direccion" ]]; then
    direccion="$(ip -4 route get 192.0.2.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src"){print $(i+1);exit}}' || true)"
    if ! [[ "$direccion" =~ ^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.) ]]; then direccion=127.0.0.1; fi
  fi
  [[ "$direccion" =~ ^(127\.|10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)[0-9.]+$ ]] || fallar 'Indica la IPv4 privada del servidor o 127.0.0.1.'
  [[ "${WEB_PORT:-8787}" =~ ^[1-9][0-9]{0,4}$ ]] && (( 10#${WEB_PORT:-8787} < 65536 )) || fallar 'Puerto no válido.'
  cat > .env <<EOF
APP_UID=$(id -u)
APP_GID=$(id -g)
BIND_IP=$direccion
WEB_PORT=${WEB_PORT:-8787}
MUSIC_DIR=$biblioteca
MUSIC_MOUNT=${MUSIC_MOUNT:-}
DATA_DIR=$raiz/datos
MUSIC_READ_ONLY=${acceso:-false}
SCAN_HOURS=12
M3U_PREFIXES=
EOF
fi
# Evitar que variables heredadas cambien el montaje configurado sin que se vea en .env.
unset APP_UID APP_GID BIND_IP WEB_PORT MUSIC_DIR DATA_DIR MUSIC_READ_ONLY SCAN_HOURS M3U_PREFIXES
MUSIC_MOUNT="$(variable MUSIC_MOUNT)" comprobar_musica "$(variable MUSIC_DIR)"
if [[ -n "$acceso" ]]; then configurar_acceso "$acceso"; fi
datos="$(variable DATA_DIR)"
[[ "$datos" == "$(pwd -P)/datos" && ! -L "$datos" ]] || fallar 'Revisa DATA_DIR en .env. Debe ser la carpeta datos de este proyecto.'
mkdir -p -- "$datos/home" "$datos/backups" "$datos/entrada" "$datos/sync" "$datos/logs" "$datos/importados"
chmod 700 -- "$datos"
if [[ ! -e "$datos/clave" ]]; then
  od -An -N18 -tx1 /dev/urandom | tr -d ' \n' > "$datos/clave"
  printf '\n' >> "$datos/clave"
fi
chmod 600 "$datos/clave"
if [[ -n "${ESTADO_ANTERIOR:-}" ]]; then
  [[ -d "$ESTADO_ANTERIOR" ]] || fallar 'No se encuentra ESTADO_ANTERIOR.'
  for carpeta in sync logs; do
    if [[ -d "$ESTADO_ANTERIOR/$carpeta" ]]; then
      find "$ESTADO_ANTERIOR/$carpeta" -maxdepth 1 -type f \( -name '*.spotdl' -o -name '*.log' \) -exec cp -n -- {} "$datos/importados/" \;
    fi
  done
fi
if [[ ! -e "$datos/permitidos.txt" ]]; then
  printf '%s\n' '# Solo identificadores de pistas propias o de dominio público que hayas autorizado. Uno por línea.' > "$datos/permitidos.txt"
fi
origen="${CATALOGO:-$HOME/scripts/playlists.txt}"
if [[ ! -e "$datos/playlists.txt" ]]; then
  if [[ -f "$origen" && -r "$origen" ]]; then
    cp -- "$origen" "$datos/playlists.txt"
    printf 'Catálogo importado desde %s. Se conserva el original.\n' "$origen"
  else
    touch "$datos/playlists.txt"
    printf 'Catálogo vacío. Puedes importar playlists.txt en el panel.\n'
  fi
  chmod 600 "$datos/playlists.txt"
fi
printf 'Clave local guardada en %s/clave. Para verla, usa cat datos/clave\n' "$datos"
[[ "$modo" != preparar ]] || exit 0
docker compose version >/dev/null || fallar 'Hace falta Docker con el complemento Compose v2.'
docker compose config -q
obtener_imagen() {
  local nombre=sptmusic:1.3.0
  local remota="ghcr.io/jgcmurcia/$nombre"
  local archivo=sptmusic-1.3.0-linux-amd64.tar.gz
  local base=https://github.com/jgcmurcia/sptmusic/releases/download/v1.3.0
  [[ "$(uname -m)" == x86_64 ]] || fallar 'La imagen precompilada es para amd64. Omite --imagen para construir en este equipo.'
  if docker pull "$remota"; then
    docker image tag "$remota" "$nombre"
  else
    printf 'GHCR no disponible. Descargando la imagen de GitHub Releases.\n'
    command -v curl >/dev/null || fallar 'Se necesita curl para descargar la imagen de Releases.'
    (
      carpeta="$(mktemp -d)"
      trap 'rm -rf -- "$carpeta"' EXIT
      cd -- "$carpeta"
      curl -fLSs --retry 3 --proto '=https' --proto-redir '=https' "$base/$archivo.sha256" -o comprobacion
      read -r suma _ < comprobacion
      [[ "$suma" =~ ^[0-9a-f]{64}$ ]] || fallar 'La suma publicada no es válida.'
      curl -fLSs --retry 3 --proto '=https' --proto-redir '=https' "$base/$archivo" -o "$archivo"
      printf '%s  %s\n' "$suma" "$archivo" | sha256sum --check -
      docker image load --input "$archivo"
    )
  fi
  docker image inspect "$nombre" >/dev/null
}
if [[ "$imagen" == true ]]; then
  obtener_imagen
else
  docker build --build-arg "INCLUDE_SPOTDL=${CON_SPOTDL:-false}" --tag sptmusic:1.3.0 .
fi
if [[ "$modo" == portainer ]]; then
  docker compose config | sed '/^name: /d' > portainer.yml
  printf 'Imagen disponible en este host. Usa portainer.yml en Stacks de Portainer, en este mismo Docker Standalone.\n'
else
  docker compose up -d --force-recreate
  verificar
fi
