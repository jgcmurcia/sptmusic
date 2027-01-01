#!/usr/bin/env bash
# Funciones compartidas. Los valores de .env se tratan como datos, no se ejecutan.
fallar() { printf 'Error: %s\n' "$*" >&2; exit 1; }
variable() { sed -n "s/^$1=//p" .env | tail -n 1; }
comprobar_musica() {
  local biblioteca="$1"
  [[ "$biblioteca" == /* && "$biblioteca" != / && -d "$biblioteca" && ! -L "$biblioteca" ]] ||
    fallar "No se encuentra una carpeta de música válida en $biblioteca. Usa MUSIC_DIR=/ruta/real bash instalar.sh en la primera instalación."
  if [[ -n "${MUSIC_MOUNT:-}" ]]; then
    mountpoint -q -- "$MUSIC_MOUNT" || fallar 'El volumen de música no está montado.'
    [[ "$(realpath -e -- "$biblioteca")/" == "$(realpath -e -- "$MUSIC_MOUNT")/"* ]] || fallar 'La biblioteca no está dentro del volumen indicado.'
  fi
  [[ -r "$biblioteca" && -x "$biblioteca" ]] || fallar "No se puede leer $biblioteca con el usuario actual."
}
configurar_acceso() {
  local valor="$1"
  if grep -q '^MUSIC_READ_ONLY=' .env; then
    sed -i "s/^MUSIC_READ_ONLY=.*/MUSIC_READ_ONLY=$valor/" .env
  else
    printf '\nMUSIC_READ_ONLY=%s\n' "$valor" >> .env
  fi
}
verificar() {
  local intento
  for intento in {1..30}; do
    if docker compose exec -T compas python -c "from urllib.request import urlopen; assert urlopen('http://127.0.0.1:8787/healthz',timeout=2).read()==b'ok'" >/dev/null 2>&1; then
      printf 'SPT Music responde en http://%s:%s\n' "$(variable BIND_IP)" "$(variable WEB_PORT)"
      docker compose exec -T compas python /app/access.py
      docker compose exec -T compas python /app/resumen.py --espera 10
      return
    fi
    sleep 2
  done
  docker compose logs --tail 25 compas >&2
  fallar 'No se ha podido confirmar el arranque en 60 segundos.'
}
