"""Configuración interactiva fuera del panel web y del archivo Compose."""
from getpass import getpass
import json
import os
from pathlib import Path
import re
import sys

from changes import atomic
from discovery import MODEL
from library import digest, read_regular


def main():
    os.umask(0o077)
    target = Path(os.environ.get('STATE_ROOT','/data'))/'openrouter.json'
    if sys.argv[1:]==['--quitar']:
        target.unlink(missing_ok=True)
        print('Conexión desactivada. Actualiza la pantalla Descubrir.')
        return
    if not sys.stdin.isatty() or len(sys.argv)!=1:
        sys.exit('Ejecuta docker exec -it sptmusic python /app/openrouter_config.py')
    model = input(f'Modelo [{MODEL}]: ').strip() or MODEL
    if not re.fullmatch(r'[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.:-]{1,90}',model):
        sys.exit('Modelo no válido.')
    key = getpass('Clave de OpenRouter (oculta): ').strip()
    if not re.fullmatch(r'[A-Za-z0-9._-]{16,512}',key):
        sys.exit('Formato de clave no válido.')
    atomic(target,json.dumps(dict(key=key,model=model)).encode(),
           digest(read_regular(target)) if target.exists() else None,0o600)
    print('Configuración guardada. Actualiza Descubrir. Cada consulta exige confirmación.')


if __name__=='__main__':
    main()
