"""Entrada de la consola Bash, que ya mantiene el bloqueo de escritura compartido."""
from pathlib import Path
import os
import sys
from changes import Changes
from library import Index, require


def regenerate(folder):
    require(os.getenv('MUSIC_READ_ONLY', 'true').lower() == 'false', 'Música en solo lectura.')
    idx = Index(Path(os.environ['MUSIC_ROOT']), Path(os.environ['STATE_ROOT']), [])
    changes = Changes(idx, True)
    body = dict(mode='inventory', path=f'{folder}/{folder}.local.m3u')
    plan, _, _ = changes.plan(body)
    if plan['changed']:
        changes.apply(dict(body, sign=plan['sign']), already_locked=True)
        print('Inventario guardado:', body['path'])
    else:
        print('Inventario sin cambios:', body['path'])


if __name__ == '__main__':
    try:
        regenerate(sys.argv[1])
    except (OSError, ValueError) as e:
        sys.exit(str(e))
