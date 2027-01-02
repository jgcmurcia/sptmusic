"""Datos temporales para Chromium. Solo señales de ruido sintético."""
from pathlib import Path
import subprocess

root=Path('/music')/'Sesiones'
root.mkdir()
lines=['#EXTM3U']
for seed,title in enumerate(['Horizonte - Sur','Horizonte - Maqueta - Sur','Litoral - Atlas'],110):
    for fmt in ('mp3','flac'):
        name=title+'.'+fmt
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'anoisesrc=seed={seed}:color=pink',
                        '-t',str(seed-80),'-ar','44100','-threads','1',str(root/name)],check=True)
        lines.append(name)
(root/'Sesiones.local.m3u').write_text('\n'.join(lines)+'\n')

# Una referencia sin FLAC listado y dos ediciones de duración distinta en la misma carpeta.
versions=Path('/music')/'Ediciones'
versions.mkdir()
for name,seconds in [('Cielo - Norte.mp3',25),('Cielo - Norte.flac',25),
                     ('Viaje - Mar.mp3',24),('Viaje - MAR.mp3',33)]:
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anoisesrc=seed=221:color=pink',
                    '-t',str(seconds),'-ar','44100','-threads','1',str(versions/name)],check=True)
(versions/'Ediciones.m3u8').write_text('#EXTM3U\nCielo - Norte.mp3\nViaje - Mar.mp3\nViaje - MAR.mp3\n')

# Dos órdenes de los metadatos de un mismo archivo de prueba.
import shutil
local=Path('/music')/'Archivo'
local.mkdir()
names=['Sur - Horizonte.mp3','Horizonte - Sur.mp3','Horizonte - Sur.flac']
for dest in names:
    shutil.copyfile(root/('Horizonte - Sur.'+dest.split('.')[-1]),local/dest)
(local/'Archivo.m3u').write_text('#EXTM3U\n'+'\n'.join(names)+'\n')
(local/'url.txt').write_text('https://open.spotify.com/intl-es/playlist/'+'X'*22+'?si=test')
(Path('/music')/'Amanecer'/'url.txt').write_text('https://open.spotify.com/artist/'+'A'*22)

entrada=Path('/data/entrada/Grabaciones')
entrada.mkdir(parents=True,exist_ok=True)
shutil.copyfile(root/'Horizonte - Sur.mp3',entrada/'Pista 05 - Radio Edit - Sesión 04.mp3')
