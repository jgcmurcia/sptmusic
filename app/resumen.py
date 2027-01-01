"""Informe de consola del último análisis, obtenido desde el propio contenedor."""
import argparse
import http.cookiejar
import json
import os
import time
from pathlib import Path
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler, Request


def resumen(wait=0):
    base = 'http://127.0.0.1:' + os.getenv('PORT','8787') + '/api/'
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def api(action, values=None):
        data = json.dumps(values).encode() if values is not None else None
        req = Request(base + action, data=data,
                      headers={'Content-Type':'application/json','X-Compas':'1'})
        with opener.open(req, timeout=30) as resp:
            return json.load(resp)

    clave = (Path(os.getenv('STATE_ROOT','/data')) / 'clave').read_text().strip()
    api('login', dict(password=clave))
    try:
        until = time.monotonic() + wait
        status = api('status')
        while status['busy'] and time.monotonic() < until:
            time.sleep(1)
            status = api('status')
        if status['busy']:
            print('El análisis sigue en marcha. Puedes consultar el progreso en el panel.')
            return
        if status['error']:
            raise SystemExit('Aviso del gestor: ' + status['error'])
        s = api('state')
        print(f"Audio: {len(s['tracks'])} archivos · Listas: {len(s['docs'])} · Repeticiones: "
              f"{len(s['repeats'])} · Rutas rotas: {len(s['missing'])}")
        print(f"Grupos de listas iguales: {len(s['same'])} · Avisos: {len(s['warnings'])}")
        if s['pending']:
            print(f"{s['pending']} archivos pendientes de comparar. Usa «Verificar audio» en el panel.")
        if not s['tracks'] and not s['docs']:
            print('No hay música ni M3U visibles. Comprueba MUSIC_DIR y los permisos del volumen.')
    finally:
        api('logout', {})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--espera', type=int, default=0)
    resumen(parser.parse_args().espera)
