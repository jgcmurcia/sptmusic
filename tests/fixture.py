"""Generate local, synthetic data only. No audio from third parties."""
from pathlib import Path
import json
import os
import sys
import time
import wave

def example(root, data):
    root.mkdir(exist_ok=True, parents=True)
    (data/'sync').mkdir(exist_ok=True, parents=True)
    (data/'logs').mkdir(exist_ok=True, parents=True)
    (data/'entrada'/'Luz de enero').mkdir(exist_ok=True, parents=True)

    def sample(path, frames):
        with wave.open(str(path),'wb') as out:
            out.setparams((1,2,8000,0,'NONE',''))
            out.writeframes(b'\x00\x00' * frames)

    for i, name in enumerate(('Luz de enero','Frecuencia 98','Café en casa','Para correr','Costa norte',
                               'Sesión de tarde','Amanecer','En ruta','Noche azul','Domingos','En el aire',
                               'Guitarra y voz','Sin prisas','Brisa','Estudio 7','Niebla')):
        folder = root/name
        folder.mkdir(exist_ok=True)
        lines = ['#EXTM3U']
        songs = []
        for j in range(13+i*3):
            title = f'Pista {j+1:02}'
            artist = f'Sesión {i+1:02}'
            f = title+' - '+artist+'.wav'
            if i==3 and j==4:
                title+=' - Radio Edit'
                f=artist+', Sur - '+title+'.wav'
            sample(folder/f, 100+j)
            songs.append(dict(name=title,artist=artist))
            if i==3 and j==4:
                songs[-1]['song_id']='P'*22
            lines.append(f)
        if i in (0,3,6,9,10):
            lines.extend(lines[2:5])
        if i in (2,7,9):
            lines.extend(['Ausente.wav',f'../archivo/Pista 03 - Sesión {i+1:02}.wav'])
        if not i:
            lines.append('Vuelta.wav')
            sample(data/'entrada'/name/'Vuelta.wav', 230)
        if i<6:
            if i%2==0:
                songs += [dict(name='Lluvia',artist='Luces')]
            (data/'sync'/(name+'.spotdl')).write_text(json.dumps({'songs':songs}))
        target = folder/(name+'.m3u8')
        target.write_text('\n'.join(lines)+'\n', encoding='utf-8')
        ts = time.time()-3600*i
        os.utime(target, (ts,ts))
    (data/'logs'/'20270101T103000_Luz de enero_spotdl_example.log').write_text('Downloaded a\nSkipping b\nError simulated\n')

if __name__ == '__main__':
    example(Path(sys.argv[1]), Path('datos'))
