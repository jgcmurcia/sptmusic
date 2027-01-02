"""SPT Music. Los enlaces de una M3U se tratan como datos y nunca se ejecutan."""
import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
import time
from threading import Event
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web

import quality
from discovery import Discovery
from follows import Follows
from changes import Changes
from acoustic import Acoustic
from integrations import Integrations, changed, NAMES
from access import configured_write, mount_allows_write, probe
from downloads import Downloads, last_logs
from direct import DirectLink
from sources import metadata_timeout, canonical
from library import CAT, DEFAULT_MUSIC, Index, MAX_SIZE, read_regular, require, stamp

ASSETS = Path(__file__).parent / 'static'
SERVICE = web.AppKey('service', object)


class Service:
    def __init__(self, music, data, password, aliases, writable=False, hours=0):
        self.music, self.data = Path(music).absolute(), Path(data).absolute()
        require(self.music.is_dir() and not self.music.is_symlink(), 'No se encuentra el volumen de música.')
        require(not self.data.is_relative_to(self.music) and not self.music.is_relative_to(self.data),
                'El estado debe guardarse fuera de la música.')
        self.data.mkdir(parents=True, exist_ok=True, mode=0o700)
        require(len(password) >= 12, 'La clave de acceso debe tener al menos 12 caracteres.')
        self.password = hashlib.sha256(password.encode()).digest()
        writable = writable and mount_allows_write(self.music)
        self.aliases, self.writable, self.hours = aliases, writable, hours
        self.sessions, self.failed = {}, []
        self.idx, self.task, self.timer = None, None, None
        self.downloads = Downloads(self.data, writable)
        self.discovery = Discovery(self.data)
        self.follow = Follows(self.discovery)
        self.follow_task = None
        self.acoustic = Acoustic(self.data)
        self.stop_audio = Event()
        self.listening = False
        self.integrations = Integrations(self.data)
        self.cron_task = None
        self.inventory_task = None
        self.inventory_cancel = Event()
        self.inventory_started = 0
        self.inventory_folder = None
        self.direct = None
        self.active_direct = None
        self.progress = {}
        self.error = ''
        self.version = 0

    def start_inventory(self,folder,url,direct=None):
        require(self.idx and not self.status()['busy'],'Espera a que termine el análisis local.')
        require(not self.inventory_folder,'Ya hay una consulta en curso. Puedes detenerla en el panel.')
        require(folder and len(folder)<=255 and '/' not in folder and url and canonical(url)==url,
                'Revisa la carpeta y el enlace del inventario.')
        self.inventory_started=time.monotonic()
        self.inventory_folder=folder
        self.inventory_cancel.clear()
        if direct:
            self.direct=direct
        self.active_direct=direct
        self.inventory_task=asyncio.create_task(self.run_inventory(self.idx,folder,url,direct))

    async def run_inventory(self,idx,folder,url,direct=None):
        try:
            if direct:
                await asyncio.to_thread(direct.prepare,idx,self.downloads,self.inventory_cancel)
                return
            await asyncio.to_thread(self.downloads.refresh,idx,folder,url,self.inventory_cancel)
        except ValueError as exc:
            if direct:
                direct.error=str(exc) or 'No se pudo preparar el enlace.'
        except Exception:
            logging.exception('No se pudo completar la consulta de metadatos')
            if direct:
                direct.error='Consulta interrumpida. Revisa la carpeta y los datos del contenedor.'
            else:
                self.error='Consulta interrumpida. Revisa los datos del contenedor.'
        finally:
            self.inventory_folder=None
            self.active_direct=None
            self.version+=1

    def status(self):
        inv=None
        if self.inventory_folder:
            inv=dict(folder=self.inventory_folder,elapsed=int(time.monotonic()-self.inventory_started),
                     limit=metadata_timeout(),stopping=self.inventory_cancel.is_set())
        return dict(inventory=inv,busy=bool(self.task and not self.task.done()), progress=self.progress,
                    version=self.version, error=self.error, current=self.downloads.current, acoustic=self.listening)

    def report(self, label, count=0, total=0):
        self.progress = dict(label=label, count=count, total=total)

    def start(self, deep=False, change=None, job=None, acoustic=False, cleanup=None, tags=False):
        require(not self.status()['busy'], 'Ya hay una operación en curso.')
        self.error = ''
        self.report('Preparando análisis')
        if job:
            require(not self.inventory_folder,'Espera a que termine la consulta de spotDL o detenla.')
            require(self.idx and self.writable, 'Activa la escritura para recuperar archivos.')
            self.downloads.cancel.clear()
        self.stop_audio.clear()
        self.listening = acoustic or tags
        self.task = asyncio.create_task(self.run(deep, change, job, acoustic, cleanup, tags))

    async def run(self, deep, change, job=None, acoustic=False, cleanup=None, tags=False):
        stats = None
        try:
            if tags:
                await asyncio.to_thread(self.discovery.scan,self.idx,self.report,self.stop_audio)
                self.version += 1
                return
            if job:
                self.report('Revisando descargas')
                opts={'direct':job[2]} if len(job)==3 else {}
                stats = await asyncio.to_thread(self.downloads.batch, self.idx, *job[:2], self.report, **opts)
            if cleanup is not None:
                self.report('Aplicando la revisión de duplicados')
                await asyncio.to_thread(quality.apply,self.idx,cleanup)
            if change:
                self.report('Guardando cambios')
                await asyncio.to_thread(self.editor().apply, change)
                if change['path'] == CAT:
                    await asyncio.to_thread(self.follow.reconcile,self.editor().detail(CAT))
                    self.version += 1
                    return
            idx = Index(self.music, self.data, self.aliases)
            await asyncio.to_thread(idx.run, deep, self.report)
            modified = bool(cleanup or change or (stats and stats['ok']) or changed(self.idx,idx))
            self.discovery.index = None
            self.idx = idx
            if modified or stats:
                self.report('Actualizando integraciones')
                await self.integrations.notify(modified,stats)
            if acoustic:
                await asyncio.to_thread(self.acoustic.scan,idx,self.report,self.stop_audio)
                # Reconciliar los cambios externos durante un análisis prolongado.
                fresh = Index(self.music,self.data,self.aliases)
                await asyncio.to_thread(fresh.run,False,self.report)
                if changed(idx,fresh):
                    await self.integrations.notify(True)
                self.idx = fresh
            self.version += 1
        except Exception as e:
            self.error = str(e) or 'Error en la operación.'
            if cleanup is not None:
                self.version += 1
            if job:
                await self.integrations.request('gotify',message='No se ha podido completar el lote. Revisa SPT Music.',priority=6)
            if not isinstance(e, ValueError):
                logging.exception('Operación interrumpida')
        finally:
            self.listening = False
            self.progress = {}

    def editor(self):
        require(self.idx is not None, 'Espera a que termine el análisis.')
        return Changes(self.idx, self.writable)

    def snapshot(self):
        ed = self.editor()
        catalog=ed.detail(CAT)
        return dict(**ed.idx.summary, follows=self.follow.snapshot(catalog), batches=quality.history(self.data), acoustic=self.acoustic.snapshot(ed.idx), integrations=self.integrations.snapshot(),
                    downloads=self.downloads.snapshot(ed.idx), catalog=catalog, history=ed.history(),
                    settings=dict(writable=self.writable, uid=os.geteuid(), gid=os.getegid(), root=self.aliases[0] if self.aliases else str(self.music),
                                  hours=self.hours, aliases=self.aliases), version=self.version)

    async def schedule(self):
        while True:
            await asyncio.sleep(self.hours * 3600)
            if not self.status()['busy']:
                self.start()

    async def cron(self):
        while True:
            await asyncio.sleep(10)
            try:
                if self.idx and not self.status()['busy'] and not self.inventory_folder and self.downloads.claim(stamp()):
                    self.start(job=('cron', None))
            except Exception:
                logging.exception('No se pudo iniciar el lote cron')

    async def follow_schedule(self):
        # Un solo artista por turno. El presupuesto diario se comparte con Descubrir.
        while True:
            await asyncio.sleep(90)
            try:
                if self.idx and not self.status()['busy'] and self.follow.due():
                    catalog=await asyncio.to_thread(self.editor().detail,CAT)
                    if await self.follow.tick(catalog):
                        self.version+=1
            except Exception:
                logging.exception('No se pudo completar el seguimiento de artistas')

    async def startup(self, _):
        self.start()
        self.cron_task = asyncio.create_task(self.cron())
        self.follow_task = asyncio.create_task(self.follow_schedule())
        if self.hours:
            self.timer = asyncio.create_task(self.schedule())

    async def stop(self, _):
        self.downloads.cancel.set()
        self.inventory_cancel.set()
        self.stop_audio.set()
        if self.follow_task:
            self.follow_task.cancel()
            await asyncio.gather(self.follow_task,return_exceptions=True)
        if self.cron_task:
            self.cron_task.cancel()
            await asyncio.gather(self.cron_task,return_exceptions=True)
        if self.timer:
            self.timer.cancel()
        if self.inventory_task:
            await self.inventory_task
        if self.task:
            await self.task

    def login(self, value):
        now = time.monotonic()
        self.failed = [n for n in self.failed if n > now - 60]
        require(len(self.failed) < 15, 'Demasiados intentos. Espera un minuto.')
        if not isinstance(value, str) or not hmac.compare_digest(self.password, hashlib.sha256(value.encode()).digest()):
            self.failed.append(now)
            return None
        self.sessions = {k: v for k, v in self.sessions.items() if v > now}
        token = secrets.token_urlsafe(32)
        if len(self.sessions)>=32:
            self.sessions.pop(next(iter(self.sessions)))
        self.sessions[token] = now + 86400
        return token


def respond(data, status=200):
    return web.json_response(data, status=status, dumps=lambda x: json.dumps(x, separators=(',', ':')))


@web.middleware
async def headers(request, handler):
    try:
        result = await handler(request)
    except web.HTTPException as e:
        result = respond({'error': e.reason}, e.status)
    except (OSError, RecursionError, sqlite3.Error):
        result = respond({'error': 'No se pudo completar la operación. Revisa permisos y datos.'},400)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        result = respond({'error': str(exc) or 'Petición no válida.'}, 400)
    result.headers.update({'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
                           'X-Frame-Options': 'DENY', 'Cross-Origin-Resource-Policy': 'same-origin',
                           'Cross-Origin-Opener-Policy':'same-origin',
                           'Permissions-Policy':'camera=(), microphone=(), geolocation=(), payment=()', 'Cache-Control': 'no-store',
                           'Content-Security-Policy': "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                      "img-src 'self' data:; object-src 'none'; "
                                                      "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
    return result


async def static(request):
    name = request.match_info.get('name', 'index.html')
    if name not in {'index.html', 'app.css', 'app.js', 'quality.js', 'discover.js', 'direct.js', 'mark.svg', 'ios.css', 'manifest.webmanifest'}:
        raise web.HTTPNotFound()
    return web.FileResponse(ASSETS / name)


async def health(_):
    return web.Response(text='ok')


async def api(request):
    s = request.app[SERVICE]
    action = request.match_info['name']
    post = request.method == 'POST'
    body = {}
    require(request.headers.get('Sec-Fetch-Site')!='cross-site','Petición de otro sitio bloqueada.')
    if post:
        if action in ('login','discover','readTags','follow','inventory','download','linkPreview','linkApply','linkDiscard'):
            request = request.clone(client_max_size=8192)
        require(request.content_type == 'application/json' and request.headers.get('X-Compas') == '1',
                'Petición no admitida.')
        origin = request.headers.get('Origin')
        if origin:
            require(urlsplit(origin).scheme in ('http','https') and urlsplit(origin).netloc.lower() == request.host.lower(), 'Origen no admitido. Revisa Host en el proxy.')
        body = await request.json()
        require(isinstance(body, dict), 'Formato no válido.')
    if post and action == 'login':
        sid = s.login(body.get('password'))
        if not sid:
            return respond({'error': 'Clave incorrecta.'}, 401)
        res = respond({'ok': True})
        res.set_cookie('compas', sid, httponly=True, samesite='Strict', secure=request.secure or
                       request.headers.get('Origin', '').startswith('https://'), max_age=86400)
        return res
    token = request.cookies.get('compas', '')
    if s.sessions.get(token, 0) <= time.monotonic():
        return respond({'error': 'Inicia sesión.'}, 401)
    if post and action == 'logout':
        s.sessions.pop(token, None)
        if s.direct and s.direct.owner==token:
            if s.active_direct is s.direct:
                s.inventory_cancel.set()
            s.direct=None
        res = respond({'ok': True})
        res.del_cookie('compas')
        return res
    if not post:
        if action=='linkPreview':
            require(s.direct,'Revisa el enlace antes de continuar.')
            s.direct.check(token,request.query.get('ref'))
            if not s.direct.view or s.active_direct is s.direct:
                return respond({'pending':True,'inventory':s.status()['inventory']},202)
            return respond(s.direct.view)
        if action == 'status':
            return respond(s.status())
        if action == 'logs':
            return respond({'logs': await asyncio.to_thread(last_logs,s.data)})
        if action == 'state':
            return respond(await asyncio.to_thread(s.snapshot))
        if action == 'clean.zip':
            content = await asyncio.to_thread(s.editor().cleaned_zip)
            return web.Response(body=content, content_type='application/zip',
                                headers={'Content-Disposition': 'attachment; filename="listas-limpias.zip"'})
        if action == 'detail':
            return respond(await asyncio.to_thread(s.editor().detail, request.query['path']))
        if action == 'defaults':
            return respond({'text': (ASSETS.parent / 'defaults.txt').read_text(encoding='utf-8')})
    elif action == 'follow':
        require(s.idx and not s.status()['busy'],'Espera a que termine el análisis.')
        catalog=await asyncio.to_thread(s.editor().detail,CAT)
        await s.follow.request(catalog,body)
        s.version+=1
        return respond({'ok':True})
    elif action == 'discover':
        require(s.idx and not s.status()['busy'],'Espera a que termine el análisis.')
        return respond(await s.discovery.request(s.idx,body))
    elif action == 'readTags':
        require(not s.discovery.remote.locked(),'Espera a que termine la consulta externa.')
        require(s.idx and body.get('confirm') is True,'Confirma la lectura de etiquetas.')
        s.start(tags=True)
        return respond({'ok':True},202)
    elif action in ('compare','qualityPreview','qualityApply'):
        require(s.idx and not s.status()['busy'],'Espera a que termine el análisis.')
        if action=='compare':
            return respond(await asyncio.to_thread(quality.describe,s.idx,body['scope'],body.get('offset',0)))
        if action=='qualityPreview':
            summary,_ = await asyncio.to_thread(quality.build,s.idx,body)
            return respond(summary)
        require(s.writable and mount_allows_write(s.music),'La biblioteca está en solo lectura.')
        s.start(cleanup=body)
        await asyncio.shield(s.task)
        return respond({'error':s.error},409) if s.error else respond({'ok':True})
    elif action == 'integration':
        name = body.get('name')
        mode = body.get('mode')
        require(name in NAMES and (mode=='test' or (name=='navidrome' and mode=='scan')), 'Acción desconocida.')
        require(not s.status()['busy'] and not s.integrations.locks[name].locked(),'Espera al final de la operación.')
        result = await s.integrations.request(name,scan=mode=='scan')
        require(result is not None, 'Primero configura el servicio en el servidor.')
        s.version += 1
        return respond(result)
    elif action == 'acoustic':
        s.start(acoustic=True)
        return respond({'ok':True},202)
    elif action == 'stopAudio':
        require(s.listening, 'No hay un análisis acústico en curso.')
        s.stop_audio.set()
        return respond({'ok':True})
    elif action == 'probe':
        folder = body.get('folder', '.')
        require(s.idx and isinstance(folder, str) and folder in s.idx.folders, 'Carpeta no indexada.')
        return respond(await asyncio.to_thread(probe, s.music, folder, s.writable))
    elif action == 'configure':
        require(not s.status()['busy'], 'Espera al final de la operación.')
        result = s.downloads.configure(body)
        s.version += 1
        return respond(result)
    elif action=='linkPreview':
        require(s.idx,'Espera al análisis inicial.')
        direct=DirectLink(token,body,s.idx)
        s.start_inventory(direct.folder,direct.url,direct)
        return respond({'ref':direct.ref},202)
    elif action=='linkApply':
        require(s.direct,'Revisa el enlace antes de continuar.')
        s.direct.check(token,body.get('ref'))
        selected=s.direct.selection(body)
        s.start(job=('manual',selected,s.direct))
        s.direct=None
        return respond({'ok':True},202)
    elif action=='linkDiscard':
        if s.direct and s.direct.owner==token and s.direct.ref==body.get('ref'):
            if s.active_direct is s.direct:
                s.inventory_cancel.set()
            s.direct=None
        return respond({'ok':True})
    elif action=='inventory':
        require(body.get('confirm') is True and isinstance(body.get('folder'),str) and
                isinstance(body.get('url'),str),'Confirma la consulta del inventario.')
        s.start_inventory(body['folder'],body['url'])
        return respond({'ok':True},202)
    elif action=='stopInventory':
        require(s.inventory_folder,'Ya ha terminado la consulta.')
        if s.active_direct or 'ref' in body:
            require(s.active_direct and s.active_direct.owner==token and
                    body.get('ref',s.active_direct.ref)==s.active_direct.ref,'La consulta ha cambiado.')
        s.inventory_cancel.set()
        return respond({'ok':True})
    elif action=='download':
        require(body.get('confirm') is True and (body.get('own') is True or 'ids' in body),
                'Selecciona y confirma las pistas.')
        s.start(job=('manual',body))
        return respond({'ok':True},202)
    elif action == 'retry':
        tid = body.get('id')
        require(tid is None or (isinstance(tid, str) and len(tid)==64), 'Identificador incorrecto.')
        s.start(job=('manual',tid))
        return respond({'ok': True}, 202)
    elif action == 'cancel':
        require(bool(s.downloads.current), 'No hay una recuperación en curso.')
        s.downloads.cancel.set()
        return respond({'ok': True})
    elif action == 'scan':
        s.start(body.get('deep') is True)
        return respond({'ok': True}, 202)
    elif action == 'preview':
        view, _, _ = await asyncio.to_thread(s.editor().plan, body)
        return respond(view)
    elif action == 'apply':
        s.start(change=body)
        await asyncio.shield(s.task)
        if s.error:
            return respond({'error': s.error}, 409)
        return respond({'ok': True})
    raise web.HTTPNotFound()


def make_app(service):
    app = web.Application(client_max_size=MAX_SIZE * 3, middlewares=[headers])
    app[SERVICE] = service
    app.router.add_get('/healthz', health)
    app.router.add_get('/', static)
    app.router.add_get('/{name}', static)
    app.router.add_get('/api/{name}', api)
    app.router.add_post('/api/{name}', api)
    app.on_startup.append(service.startup)
    app.on_cleanup.append(service.stop)
    return app


if __name__ == '__main__':
    os.umask(0o077)
    data = Path(os.getenv('STATE_ROOT', '/data'))
    pwfile = data / 'clave'
    password = read_regular(pwfile).decode().strip() if pwfile.exists() else ''
    aliases = [os.getenv('HOST_MUSIC', DEFAULT_MUSIC)]
    aliases.extend(a for a in os.getenv('M3U_PREFIXES', '').split('|') if a)
    svc = Service(os.getenv('MUSIC_ROOT', '/music'), data, password, aliases,
                  configured_write(), max(0, int(os.getenv('SCAN_HOURS', '12'))))
    web.run_app(make_app(svc), host=os.getenv('LISTEN', '0.0.0.0'), port=int(os.getenv('PORT', '8787')),
                access_log=None, print=lambda msg: print(msg, flush=True))
