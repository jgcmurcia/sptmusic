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
