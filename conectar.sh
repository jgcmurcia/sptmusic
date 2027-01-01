#!/usr/bin/env bash
# Las claves se leen por terminal y se guardan en la carpeta privada del proyecto.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
source ./comun.sh
servicio="${1:-}"
case "$servicio" in
  navidrome|gotify) ;;
  *) fallar 'Uso: bash conectar.sh navidrome|gotify [--desconectar]' ;;
esac
[[ -f .env && -d datos && ! -L datos && "$(variable DATA_DIR)" == "$(pwd -P)/datos" ]] || fallar 'Ejecuta primero el instalador.'
[[ "$(id -u)" == "$(variable APP_UID)" ]] || fallar 'Usa el mismo usuario que en la instalación.'
destino="datos/$servicio.conf"
if [[ "${2:-}" == --desconectar ]]; then
  rm -f -- "$destino"
  printf 'Conexión desactivada. Recarga el panel.\n'
  exit 0
fi
read -r -p "URL base de $servicio accesible desde Docker (http o https): " url
[[ "$url" =~ ^https?://[^[:space:]?#@]+$ ]] || fallar 'Introduce solo la URL base, sin credenciales ni parámetros.'
usuario=''
mensaje='Token de aplicación de Gotify'
if [[ "$servicio" == navidrome ]]; then
  read -r -p 'Pulsa Intro para usar una clave API o escribe tu usuario para autenticación clásica: ' usuario
  mensaje='Clave API de Navidrome'
  if [[ -n "$usuario" ]]; then mensaje='Contraseña de Navidrome'; fi
fi
IFS= read -r -s -p "$mensaje: " clave
printf '\n'
[[ -n "$clave" ]] || fallar 'La clave está vacía.'
tmp="$(mktemp "datos/.$servicio.XXXXXXXX")"
trap 'rm -f -- "$tmp"' EXIT
printf '%s\n%s\n' "$url" "$clave" > "$tmp"
if [[ -n "$usuario" ]]; then printf '%s\n' "$usuario" >> "$tmp"; fi
mv -fT -- "$tmp" "$destino"
printf 'Configuración guardada. Recarga el panel y prueba la conexión en Configuración.\n'
