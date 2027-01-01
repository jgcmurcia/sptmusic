"""Conexiones opcionales a destinos definidos por el administrador en /data."""
import asyncio
import hashlib
import json
import secrets
from urllib.parse import urlsplit

from aiohttp import ClientSession, ClientError, ClientTimeout
from library import read_regular, require, stamp

NAMES = ('navidrome', 'gotify')


def read_config(data, name):
    require(name in NAMES, 'Servicio desconocido.')
    path = data/(name+'.conf')
    if not path.exists():
        return None
    try:
        lines = read_regular(path).decode('utf-8').splitlines()
        url, token = lines[:2]
        parsed = urlsplit(url)
        if (len(lines) not in ((2,3) if name=='navidrome' else (2,)) or not token
            or not parsed.hostname or parsed.scheme not in ('http','https') or parsed.username is not None
            or parsed.query or parsed.fragment or '\\' in url or any(c.isspace() for c in url)
            or (len(lines)==3 and not lines[2]) or parsed.port == 0):
            raise ValueError
        return (url.rstrip('/'),token,lines[2] if len(lines)==3 else '')
    except (OSError,ValueError):
        raise ValueError('Revisa el archivo de conexión del servicio.') from None


def changed(before, after):
    if not before or before.incomplete or after.incomplete:
        return False
    if before.audio != after.audio:
        return True
    def revisions(index):
        return {r['path']:r['rev'] for r in index.summary['docs']}
    return revisions(before) != revisions(after)


class Integrations:
    def __init__(self,data):
        self.data = data
        self.last = {}
        self.locks = {name:asyncio.Lock() for name in NAMES}

    def snapshot(self):
        result = {}
        for name in NAMES:
            try:
                config = read_config(self.data,name)
                row = dict(configured=bool(config),message='Lista para probar' if config else 'Sin configurar')
                if config:
                    row.update(self.last.get(name,{}))
            except ValueError as exc:
                row = dict(configured=False,ok=False,message=str(exc))
            result[name] = row
        return result

    async def request(self,name,scan=False,message='',priority=3):
        try:
            config = read_config(self.data,name)
            if not config:
                return None
            async with self.locks[name]:
                url, token, user = config
                async with ClientSession(timeout=ClientTimeout(total=7)) as session:
                    if name=='navidrome':
                        endpoint = 'startScan' if scan else 'getScanStatus'
                        form = dict(v='1.16.1', c='SPTMusic', f='json')
                        if user:
                            # Protocolo Subsonic para versiones sin claves de reproductor.
                            salt = secrets.token_hex(12)
                            form.update(u=user,s=salt,t=hashlib.md5((token+salt).encode(),usedforsecurity=False).hexdigest())
                        else:
                            form['apiKey'] = token
                        req = session.post(url+'/rest/'+endpoint+'.view',data=form,allow_redirects=False)
                    else:
                        req = session.post(url+'/message',headers={'X-Gotify-Key':token},
                            json=dict(title='SPT Music',message=message or 'Conexión de prueba correcta.',priority=priority),
                            allow_redirects=False)
                    async with req as response:
                        if not 200 <= response.status < 300:
                            return self.record(name,False,f'HTTP {response.status}. Revisa la dirección, los permisos y la clave.')
                        raw = bytearray()
                        async for chunk in response.content.iter_chunked(8192):
                            raw.extend(chunk)
                            if len(raw) > 65536:
                                return self.record(name,False,'Respuesta demasiado grande.')
            try:
                payload = json.loads(raw)
                if name=='navidrome':
                    entry = payload['subsonic-response']
                    if entry.get('status')!='ok':
                        reason = 'Se necesita una cuenta administradora.' if entry.get('error',{}).get('code')==50 else 'Revisa la clave y los permisos.'
                        return self.record(name,False,'Navidrome rechazó la petición. '+reason)
                    state = entry['scanStatus']
                    if type(state['scanning'])!=bool:
                        raise ValueError
                    label = 'Análisis solicitado' if scan else 'Conexión correcta'
                    label += ' · Analizando' if state['scanning'] else ' · En reposo'
                else:
                    if not isinstance(payload.get('id'),int):
                        raise ValueError
                    label = 'Aviso entregado'
                return self.record(name,True,label)
            except (ValueError,TypeError,KeyError,AttributeError):
                return self.record(name,False,'Respuesta inesperada. Comprueba la URL y el proxy.')
        except (ClientError,TimeoutError,OSError,ValueError,UnicodeError):
            return self.record(name,False,'Error de conexión. Revisa la URL, la clave y los permisos.')
        except Exception:
            # Una integración nunca debe convertir una escritura ya confirmada en un error del editor.
            return self.record(name,False,'No se pudo completar la conexión.')

    def record(self,name,ok,message):
        row = dict(ok=ok,message=message,at=stamp())
        self.last[name]=row
        return row

    async def notify(self,modified,stats=None):
        nav = await self.request('navidrome',scan=True) if modified else None
        failed = bool(nav and not nav['ok'])
        if stats and sum(stats.values()):
            text = (f"Recuperadas {stats['ok']} · Fallidas {stats['error']} · Canceladas {stats['cancel']}.")
            if failed:
                text += ' Navidrome no ha podido iniciar el análisis.'
            await self.request('gotify',message=text,priority=6 if failed or stats['error'] else 3)
        elif failed:
            await self.request('gotify',message='Navidrome no ha podido iniciar el análisis.',priority=6)
