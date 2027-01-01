#!/usr/bin/env bash
# Spotify Manager v2 para SPT Music
# Sin eliminaciones automáticas de audio ni actualizaciones de software.
set -Eeuo pipefail

APP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
if [[ -f /app/inventory_cli.py ]]; then APP_DIR=/app; fi
MUSIC_ROOT="${MUSIC_ROOT:-/music}"
PLAYLIST_FILE="${PLAYLIST_FILE:-/data/playlists.txt}"
STATE_ROOT="${STATE_ROOT:-/data}"
SPOTIFLAC_REPO="${SPOTIFLAC_REPO:-/opt/spotiflac}"
SPOTIFLAC_LAUNCHER="${SPOTIFLAC_LAUNCHER:-$SPOTIFLAC_REPO/launcher.py}"
# Por seguridad, verificar que el volumen RAID/DAS está montado antes de escribir.
# Para otro esquema de montaje: REQUIRE_MOUNTPOINT=/ruta/al/montaje
# Para desactivar expresamente: REQUIRE_MOUNTPOINT=''
REQUIRE_MOUNTPOINT="${REQUIRE_MOUNTPOINT-/music}"
SPOTDL_FORMAT="${SPOTDL_FORMAT:-mp3}"
FILENAME_FORMAT="{title} - {artist}"
SPOTIFLAC_SERVICES=(tidal deezer qobuz amazon)
SPOTDL_CMD=()
DRY_RUN=false
ACTION=menu
TARGET=""
ENGINE=spotiflac
PLAYLIST_NAMES=()
PLAYLIST_URLS=()
PLAYLIST_FOLDERS=()

info() { printf 'ℹ️  %s\n' "$*"; }
warn() { printf '⚠️  %s\n' "$*" >&2; }
error() { printf '❌ %s\n' "$*" >&2; }
separator() { printf '%s\n' '------------------------------------------------------------'; }

usage() {
  cat <<'EOF'
Spotify Manager v2
  Sin argumentos                      Menú interactivo
  --list                              Listar playlists configuradas
  --download NOMBRE --engine MOTOR    Descargar/actualizar una playlist
  --download-all --engine MOTOR       Descargar/actualizar todas
  --m3u NOMBRE                       Generar M3U de archivos locales
  --m3u-all                          Generar M3U locales de todas
  --updates                          Consultar versiones, sin instalar
  --dry-run                          Mostrar orden de descarga sin ejecutarla
  --help                             Mostrar ayuda
MOTOR = spotiflac | spotdl

playlists.txt admite:
  nombre|https://open.spotify.com/playlist/ID
  nombre|https://open.spotify.com/playlist/ID|carpeta_personalizada
  También se reconocen artist, album y track como referencias del catálogo.

NOTA: para spotDL, el M3U oficial lo crea la sincronización en orden de
Spotify. La opción --m3u genera además un inventario LOCAL separado.
Ninguna opción borra canciones automáticamente.
EOF
}

parse_args() {
  while (($#)); do
    case "$1" in
      --list) ACTION=list ;;
      --download-all) ACTION=download-all ;;
      --download|--m3u|--engine)
        local arg="$1"
        if (($# < 2)); then error "Falta un valor para $arg"; exit 2; fi
        case "$arg" in
          --download) ACTION=download; TARGET="$2" ;;
          --m3u) ACTION=m3u; TARGET="$2" ;;
          --engine) ENGINE="$2" ;;
        esac
        shift ;;
      --m3u-all) ACTION=m3u-all ;;
      --updates) ACTION=updates ;;
      --dry-run) DRY_RUN=true ;;
      --help|-h) usage; exit 0 ;;
      *) error "Argumento desconocido: $1"; usage; exit 2 ;;
    esac
    shift
  done
  case "$ENGINE" in spotiflac|spotdl) ;; *) error "Motor no válido: $ENGINE"; exit 2;; esac
  case "$SPOTDL_FORMAT" in mp3|m4a|opus|ogg|flac|wav) ;; *) error "Formato spotDL no válido: $SPOTDL_FORMAT"; exit 2;; esac
}

# Proteger rutas y evitar ./../, rutas absolutas, separadores y caracteres de control.
safe_folder() {
  local s="$1"
  [[ -n "$s" && "$s" != '.' && "$s" != '..' && "$s" != -* ]] || return 1
  [[ "$s" != *'/'* && "$s" != *$'\\'* && "$s" != *'|'* ]] || return 1
  [[ "$s" != *$'\n'* && "$s" != *$'\r'* && "$s" != *$'\t'* ]] || return 1
  [[ "$s" != *':'* && "$s" != *'*'* && "$s" != *'?'* && "$s" != *'"'* && "$s" != *'<'* && "$s" != *'>'* ]] || return 1
  [[ "$s" != ' ' && "$s" != *'  '* ]] || return 1
}

canonical_url() {
  local pattern='^https://open\.spotify\.com/(intl-[a-zA-Z]{2}/)?(playlist|artist|album|track)/([a-zA-Z0-9]+)/?([?#][^[:space:]|]*)?$'
  [[ "$1" =~ $pattern ]] || return 1
  printf 'https://open.spotify.com/%s/%s' "${BASH_REMATCH[2]}" "${BASH_REMATCH[3]}"
}

init_playlists() {
  mkdir -p -- "$(dirname -- "$PLAYLIST_FILE")"
  [[ -e "$PLAYLIST_FILE" ]] && return 0
  touch "$PLAYLIST_FILE"
  info "Catálogo creado en $PLAYLIST_FILE"
}

load_playlists() {
  local line name url folder n=0
  PLAYLIST_NAMES=(); PLAYLIST_URLS=(); PLAYLIST_FOLDERS=()
  while IFS= read -r line || [[ -n "$line" ]]; do
    ((n+=1))
    line="${line%$'\r'}"  # Soporta CRLF
    [[ "$line" =~ ^[[:space:]]*(#|$) ]] && continue
    IFS='|' read -r name url folder <<< "$line"
    [[ -n "${folder:-}" ]] || folder="$name"
    if ! safe_folder "$name" || ! safe_folder "$folder" || ! url="$(canonical_url "$url")"; then
      error "Entrada inválida en $PLAYLIST_FILE, línea $n"
      return 1
    fi
    local old j
    for old in "${PLAYLIST_NAMES[@]}"; do
      if [[ "$old" == "$name" ]]; then
        error "Nombre de playlist repetido en línea $n: $name"
        return 1
      fi
    done
    for j in "${!PLAYLIST_FOLDERS[@]}"; do
      if [[ "${PLAYLIST_FOLDERS[$j]}" == "$folder" ]]; then
        error "Dos playlists comparten carpeta: $folder (línea $n)"
        return 1
      fi
    done
    PLAYLIST_NAMES+=("$name")
    PLAYLIST_URLS+=("$url")
    PLAYLIST_FOLDERS+=("$folder")
  done < "$PLAYLIST_FILE"
}

list_playlists() {
  local i
  for i in "${!PLAYLIST_NAMES[@]}"; do
    printf '%2d) %-22s -> %s\n' "$((i+1))" "${PLAYLIST_NAMES[$i]}" "${PLAYLIST_FOLDERS[$i]}"
  done
}

find_playlist_index() {
  local name="$1" i
  for i in "${!PLAYLIST_NAMES[@]}"; do
    if [[ "${PLAYLIST_NAMES[$i]}" == "$name" ]]; then printf '%s' "$i"; return 0; fi
  done
  return 1
}

add_playlist() {
  local name url folder
  read -rp 'Nombre de la referencia: ' name || return 1
  read -rp 'URL de Spotify: ' url || return 1
  read -rp 'Carpeta (Enter = nombre): ' folder || return 1
  folder="${folder:-$name}"
  if ! safe_folder "$name" || ! safe_folder "$folder" || ! url="$(canonical_url "$url")"; then
    error 'Nombre, URL o carpeta no válidos.'; return 1
  fi
  if find_playlist_index "$name" >/dev/null; then
    error 'Ese nombre ya existe.'; return 1
  fi
  local old
  for old in "${PLAYLIST_FOLDERS[@]}"; do
    if [[ "$old" == "$folder" ]]; then error 'Esa carpeta ya está en uso.'; return 1; fi
  done
  if [[ -s "$PLAYLIST_FILE" && -n "$(tail -c 1 "$PLAYLIST_FILE")" ]]; then printf '\n' >> "$PLAYLIST_FILE"; fi
  printf '%s|%s|%s\n' "$name" "$url" "$folder" >> "$PLAYLIST_FILE"
  load_playlists
  info "Añadida: $name"
}

check_mount() {
  [[ -z "$REQUIRE_MOUNTPOINT" ]] && return 0
  if ! command -v mountpoint >/dev/null 2>&1 || ! mountpoint -q -- "$REQUIRE_MOUNTPOINT"; then
    error "El volumen $REQUIRE_MOUNTPOINT no está montado (o falta mountpoint)."
    error 'No se escribirá en el disco raíz por error.'
    return 1
  fi
}

prepare_state() {
  mkdir -p -- "$STATE_ROOT/logs" "$STATE_ROOT/sync"
  chmod 700 -- "$STATE_ROOT"
  if ! command -v flock >/dev/null 2>&1; then error 'Falta flock (util-linux).'; return 1; fi
  exec {LOCK_FD}> "$STATE_ROOT/spotify-manager.lock"
  if ! flock -n "$LOCK_FD"; then error 'Ya hay otra ejecución del gestor activa.'; return 1; fi
}

prepare_music() {
  check_mount || return 1
  mkdir -p -- "$MUSIC_ROOT"
  [[ -d "$MUSIC_ROOT" && ! -L "$MUSIC_ROOT" ]] || { error 'La raíz musical no debe ser un enlace simbólico.'; return 1; }
}

prepare_playlist_dir() {
  local folder="$1" dir
  dir="$MUSIC_ROOT/$folder"
  safe_folder "$folder" || { error 'Carpeta no segura.'; return 1; }
  [[ ! -L "$dir" ]] || { error "Carpeta enlazada no permitida: $dir"; return 1; }
  mkdir -p -- "$dir"
}

detect_spotdl() {
  if command -v spotdl >/dev/null 2>&1; then SPOTDL_CMD=(spotdl); return 0; fi
  if command -v python3 >/dev/null 2>&1 && python3 -c 'import spotdl' 2>/dev/null; then
    SPOTDL_CMD=(python3 -m spotdl); return 0
  fi
  return 1
}

check_engine() {
  case "$ENGINE" in
    spotiflac)
      command -v python3 >/dev/null 2>&1 && [[ -f "$SPOTIFLAC_LAUNCHER" ]] || {
        error "SpotiFLAC no disponible: $SPOTIFLAC_LAUNCHER"; return 1; }
      ;;
    spotdl)
      detect_spotdl || { error 'spotDL no está instalado o no está en PATH.'; return 1; }
      ;;
  esac
}

audio_count() {
  find "$1" -type f \( -iname '*.flac' -o -iname '*.mp3' -o -iname '*.m4a' \
    -o -iname '*.ogg' -o -iname '*.opus' -o -iname '*.wav' \) -printf '1' | wc -c
}

# Mantiene el estado de salida real aunque se use tee para registrar los mensajes.
run_logged() {
  local logfile="$1"
  shift
  if [[ "$DRY_RUN" == true ]]; then
    printf '[SIMULACIÓN] '; printf '%q ' "$@"; printf '\n'
    return 0
  fi
  if "$@" 2>&1 | tee -a -- "$logfile"; then
    return 0
  else
    local rc=$?
    error "Orden fallida (código $rc). Log: $logfile"
    return "$rc"
  fi
}

# En versiones del fork legacy SpotiFLAC puede crearse 'Unknown Playlist'.
# Nunca se sobreescriben destinos existentes.
flatten_unknown_playlist() {
  local dir="$1" nested="$1/Unknown Playlist" src target
  [[ -d "$nested" && ! -L "$nested" ]] || return 0
  while IFS= read -r -d '' src; do
    target="$dir/${src##*/}"
    if [[ -e "$target" ]]; then
      warn "No muevo $(basename -- "$src"): ya existe en el destino."
      continue
    fi
    mv -n -- "$src" "$target" || warn "No se pudo mover $(basename -- "$src")"
  done < <(find "$nested" -maxdepth 1 -type f -print0)
  rmdir -- "$nested" 2>/dev/null || true
}

# Este M3U es un inventario de archivos presentes, NO refleja el orden de Spotify.
# Salida atómica, UTF-8 y rutas relativas. No sigue enlaces simbólicos.
local_m3u() {
  local folder="$1" mode="${2:-local}" dir file temp rel
  dir="$MUSIC_ROOT/$folder"
  [[ -d "$dir" && ! -L "$dir" ]] || { error "No existe la carpeta válida: $dir"; return 1; }
  # En Docker, los inventarios locales pasan por las mismas copias que el panel.
  if [[ "$mode" == local && -f "$APP_DIR/inventory_cli.py" ]]; then
    MUSIC_ROOT="$MUSIC_ROOT" STATE_ROOT="$STATE_ROOT" python3 "$APP_DIR/inventory_cli.py" "$folder"
    return $?
  fi
  if [[ "$mode" == spotify ]]; then file="$dir/$folder.m3u"; else file="$dir/$folder.local.m3u"; fi
  temp="$(mktemp -- "$dir/.m3u.XXXXXXXX")" || return 1
  {
    printf '#EXTM3U\n'
    while IFS= read -r -d '' rel; do
      if [[ "$rel" == *$'\n'* || "$rel" == *$'\r'* ]]; then
        warn "Nombre de fichero con salto de línea omitido: $rel"
        continue
      fi
      printf '%s\n' "$rel"
    done < <(find "$dir" -type f \( -iname '*.flac' -o -iname '*.mp3' -o -iname '*.m4a' -o -iname '*.ogg' -o -iname '*.opus' -o -iname '*.wav' \) -printf '%P\0' | LC_ALL=C sort -zf)
  } > "$temp" || { rm -f -- "$temp"; return 1; }
  mv -f -- "$temp" "$file"
  info "M3U local generado: $file"
}

process_playlist() {
  local index="$1" name="${PLAYLIST_NAMES[$1]}" url="${PLAYLIST_URLS[$1]}"
  local folder="${PLAYLIST_FOLDERS[$1]}" dir log_file sync_file before after
  if [[ "$url" != https://open.spotify.com/playlist/* ]]; then
    info "$name · Referencia de catálogo. Se omite en la sincronización de playlists."
    return 0
  fi
  dir="$MUSIC_ROOT/$folder"
  if [[ "${MUSIC_READ_ONLY:-false}" == true && "$DRY_RUN" == false ]]; then
    error 'Música en solo lectura.'
    return 1
  fi
  if [[ "$DRY_RUN" == true ]]; then
    log_file=/dev/null
  else
    prepare_playlist_dir "$folder" || return 1
    before="$(audio_count "$dir")"
    log_file="$(mktemp -- "$STATE_ROOT/logs/$(date +%Y%m%dT%H%M%S)_${folder}_${ENGINE}_XXXXXXXX.log")"
  fi
  info "[$ENGINE] $name -> $dir"
  if [[ "$ENGINE" == spotiflac ]]; then
    run_logged "$log_file" python3 "$SPOTIFLAC_LAUNCHER" "$url" "$dir" \
      --service "${SPOTIFLAC_SERVICES[@]}" --filename-format "$FILENAME_FORMAT" || return $?
    [[ "$DRY_RUN" == true ]] && return 0
    flatten_unknown_playlist "$dir"
    local_m3u "$folder" spotify || return $?
  else
    sync_file="$STATE_ROOT/sync/$folder.spotdl"
    local -a common=(--output "$dir/$FILENAME_FORMAT.{output-ext}" \
      --format "$SPOTDL_FORMAT" --overwrite skip --print-errors \
      --sync-without-deleting --m3u "$dir/$folder.m3u")
    if [[ -f "$sync_file" ]]; then
      run_logged "$log_file" "${SPOTDL_CMD[@]}" sync "$sync_file" "${common[@]}" || return $?
    else
      run_logged "$log_file" "${SPOTDL_CMD[@]}" sync "$url" \
        --save-file "$sync_file" "${common[@]}" || return $?
    fi
    [[ "$DRY_RUN" == true ]] && return 0
    # Mantener inventario independiente para no alterar el M3U ordenado de spotDL.
    local_m3u "$folder" local || return $?
  fi
  after="$(audio_count "$dir")"
  info "Archivos de audio en carpeta: $before -> $after (variación: $((after-before)))."
}

process_all() {
  local i failed=0
  for i in "${!PLAYLIST_NAMES[@]}"; do
    separator
    if ! process_playlist "$i"; then ((failed+=1)); fi
  done
  if ((failed)); then error "$failed playlist(s) fallaron."; return 1; fi
  info "Completadas ${#PLAYLIST_NAMES[@]} playlists."
}

process_m3u_all() {
  local i failed=0
  for i in "${!PLAYLIST_NAMES[@]}"; do
    if ! local_m3u "${PLAYLIST_FOLDERS[$i]}" local; then ((failed+=1)); fi
  done
  ((failed == 0))
}

check_updates() {
  separator
  info 'Comprobación informativa; no instala ni ejecuta cambios.'
  if command -v git >/dev/null 2>&1 && [[ -d "$SPOTIFLAC_REPO/.git" ]]; then
    if git -C "$SPOTIFLAC_REPO" fetch --quiet origin; then
      local upstream behind
      upstream="$(git -C "$SPOTIFLAC_REPO" rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"
      if [[ -n "$upstream" ]]; then
        behind="$(git -C "$SPOTIFLAC_REPO" rev-list --count "HEAD..$upstream")"
        info "SpotiFLAC: $behind commit(s) remotos pendientes en $upstream"
        [[ -z "$(git -C "$SPOTIFLAC_REPO" status --porcelain)" ]] || warn 'SpotiFLAC tiene cambios locales.'
      else
        warn 'SpotiFLAC sin rama remota de seguimiento.'
      fi
    else
      warn 'No se pudo consultar SpotiFLAC.'
    fi
  else
    warn 'Git o repositorio SpotiFLAC no disponible.'
  fi
  if detect_spotdl && command -v python3 >/dev/null 2>&1; then
    local installed published
    installed="$("${SPOTDL_CMD[@]}" --version 2>/dev/null || true)"
    published="$(python3 - <<'PY' 2>/dev/null || true
import json, urllib.request
with urllib.request.urlopen('https://pypi.org/pypi/spotdl/json', timeout=6) as req:
    print(json.load(req)['info']['version'])
PY
)"
    info "spotDL instalado: ${installed:-desconocido} | PyPI: ${published:-sin conexión}"
  else
    warn 'spotDL no está instalado.'
  fi
}

select_engine() {
  local x
  printf 'Motor [1=SpotiFLAC, 2=spotDL, b=volver]: '
  read -r x || return 1
  case "$x" in 1) ENGINE=spotiflac;; 2) ENGINE=spotdl;; *) return 1;; esac
  check_engine
}

select_and_run() {
  local mode="$1" choice token idx failed
  list_playlists
  read -rp 'Selección (números separados por espacios o "all", b=volver): ' choice || return 1
  case "$choice" in b|B|'') return 0;; esac
  if [[ "$choice" == all ]]; then
    if [[ "$mode" == download ]]; then process_all; else process_m3u_all; fi
    return
  fi
  choice="${choice//,/ }"
  local -A seen=()
  failed=0
  for token in $choice; do
    if [[ ! "$token" =~ ^[0-9]+$ ]]; then warn "Selección inválida: $token"; ((failed+=1)); continue; fi
    # 10# evita interpretar 08 como octal.
    idx=$((10#$token - 1))
    if ((idx < 0 || idx >= ${#PLAYLIST_NAMES[@]})); then
      warn "Índice fuera de rango: $token"; ((failed+=1)); continue
    fi
    [[ -v "seen[$idx]" ]] && continue
    seen[$idx]=1
    if [[ "$mode" == download ]]; then
      process_playlist "$idx" || ((failed+=1))
    else
      local_m3u "${PLAYLIST_FOLDERS[$idx]}" local || ((failed+=1))
    fi
  done
  ((failed == 0))
}

menu() {
  local opt
  while true; do
    separator
    printf '  SPT MUSIC · Spotify Manager v2 - Docker\n'
    printf '  1) Descargar/actualizar playlists\n'
    printf '  2) Regenerar inventarios M3U locales\n'
    printf '  3) Añadir referencia de Spotify\n'
    printf '  4) Listar playlists\n'
    printf '  5) Comprobar actualizaciones\n'
    printf '  q) Salir\n'
    separator
    read -rp 'Opción: ' opt || return 0
    case "$opt" in
      1) if select_engine; then select_and_run download || warn 'Hubo errores.'; fi ;;
      2) select_and_run m3u || warn 'Hubo errores.' ;;
      3) add_playlist || true ;;
      4) list_playlists ;;
      5) check_updates ;;
      q|Q) return 0 ;;
      *) warn 'Opción inválida.' ;;
    esac
  done
}

main() {
  parse_args "$@"
  init_playlists
  load_playlists
  case "$ACTION" in
    list) list_playlists ;;
    updates) check_updates ;;
    download|download-all|m3u|m3u-all|menu)
      prepare_music
      prepare_state
      case "$ACTION" in
        download|download-all)
          check_engine
          if [[ "$ACTION" == download-all ]]; then process_all
          else
            local index
            if ! index="$(find_playlist_index "$TARGET")"; then error "Playlist no encontrada: $TARGET"; return 2; fi
            process_playlist "$index"
          fi ;;
        m3u|m3u-all)
          if [[ "$ACTION" == m3u-all ]]; then process_m3u_all
          else
            local index
            if ! index="$(find_playlist_index "$TARGET")"; then error "Playlist no encontrada: $TARGET"; return 2; fi
            local_m3u "${PLAYLIST_FOLDERS[$index]}" local
          fi ;;
        menu) menu ;;
      esac ;;
  esac
}

main "$@"
