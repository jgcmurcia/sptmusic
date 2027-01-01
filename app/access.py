"""Comprobación de escritura con los permisos efectivos del proceso del contenedor."""
import os
import errno
import secrets
from pathlib import Path
from library import require, safe_path


def configured_write():
    return os.getenv('MUSIC_READ_ONLY', 'false').strip().lower() == 'false'


def mount_allows_write(root):
    return not (os.statvfs(root).f_flag & os.ST_RDONLY)


def probe(root, folder, enabled):
    path = root if folder == '.' else safe_path(root, folder)
    require(path.is_dir() and not path.is_symlink(), 'Selecciona una carpeta válida.')
    result = dict(folder=folder, uid=os.geteuid(), gid=os.getegid(), ok=False)
    if not enabled or not mount_allows_write(path):
        return dict(result, message='Solo lectura. Revisa MUSIC_READ_ONLY y el montaje de Docker.')
    # Abrir el directorio una vez. Todas las operaciones quedan relativas a este descriptor.
    try:
        fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        created = set()
        try:
            prefix = '.spt-probe-' + secrets.token_hex(16)
            a, b = prefix + '.a', prefix + '.b'
            for name in (a, b):
                tmp = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd)
                created.add(name)
                with os.fdopen(tmp, 'wb') as f:
                    f.write(b'SPT Music\n')
                    f.flush()
                    os.fsync(f.fileno())
            os.replace(a, b, src_dir_fd=fd, dst_dir_fd=fd)
            created.remove(a)
            # La creación sin sobrescritura de audio o listas nuevas requiere enlaces físicos.
            os.link(b, a, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            created.add(a)
        finally:
            try:
                for name in created:
                    os.unlink(name, dir_fd=fd)
            finally:
                os.close(fd)
    except OSError as exc:
        reason = {errno.EACCES: 'Revisa los permisos de escritura y acceso de la carpeta para este UID y GID.',
                  errno.EPERM: 'Comprueba los permisos y la compatibilidad con enlaces físicos.',
                  errno.EROFS: 'El disco está montado en solo lectura.',
                  errno.ENOSPC: 'No queda espacio en el disco.',
                  errno.EOPNOTSUPP: 'El sistema de archivos no admite la operación requerida.'}
        return dict(result, message=reason.get(exc.errno, exc.strerror or 'No se pudo completar la comprobación.'))
    return dict(result, ok=True, message='Escritura verificada. Se crearon, sustituyeron y retiraron los archivos de prueba.')


if __name__ == '__main__':
    root = Path(os.environ.get('MUSIC_ROOT','/music'))
    if configured_write():
        r = probe(root, '.', True)
        print(f"/music · UID {r['uid']} · GID {r['gid']} · {r['message']}")
        if not r['ok']:
            print('Aviso: comprueba las subcarpetas en Configuración → Probar escritura.')
    else:
        print('/music · Solo lectura')
