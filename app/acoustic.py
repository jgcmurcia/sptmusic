"""Coincidencias orientativas con Chromaprint. Sin servicios externos ni cambios de audio."""
from collections import defaultdict
from contextlib import closing
import math
import os
import sqlite3
import stat
import subprocess

from library import require, safe_path, signature, stamp

MIN_SECONDS = 20
SAMPLE_SECONDS = 120
MIN_SIMILARITY = 90
FORMATS = 'mp3,flac,wav,mov,m4a,3gp,3g2,mj2,ogg,aac,aiff,asf,ape,wv,mpc,mpc8,dsf'


def extract(root, name, sig):
    path = safe_path(root, name)
    require(path.lstat().st_size >= 1024, 'Audio demasiado pequeño.')
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb'):
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and signature(info) == sig, 'El archivo ha cambiado.')
        # Descriptor de solo lectura y formatos de audio locales. Nunca abrir URL ni playlists.
        source = ['-v', 'error', '-protocol_whitelist', 'file', '-format_whitelist', FORMATS,
                  '-threads', '1', '-i', f'/proc/self/fd/{fd}']
        def run(args):
            return subprocess.run(['nice', '-n', '12', *args], pass_fds=(fd,), stdin=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, capture_output=False, stdout=subprocess.PIPE,
                                  check=True, timeout=45).stdout

        seconds = float(run(['ffprobe', *source, '-show_entries', 'format=duration',
                             '-of', 'default=nw=1:nk=1']))
        require(math.isfinite(seconds) and MIN_SECONDS <= seconds < 86400, 'Duración no válida.')
        raw = run(['ffmpeg', '-nostdin', *source, '-map', '0:a:0', '-t', str(SAMPLE_SECONDS),
                   '-ar', '11025', '-ac', '1', '-threads', '1', '-f', 'chromaprint', '-fp_format', 'raw', '-'])
        require(signature(os.fstat(fd)) == sig, 'El archivo ha cambiado.')
        # Descartar silencio, tonos constantes y huellas truncadas.
        require(4*110 <= len(raw) <= 4096 and len(raw)%4 == 0 and
                len(set(raw[i:i+4] for i in range(0,len(raw),4))) >= 24, 'Señal insuficiente.')
        return seconds, raw


def similarity(left, right):
    """Proporción de bits coincidentes, ajustando hasta seis tramas de desfase."""
    best = 0
    for shift in (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6):
        i, j = max(shift, 0) * 4, max(-shift, 0) * 4
        length = min(len(left)-i, len(right)-j)
        if length < 400:
            continue
        a, b = left[i:i+length], right[j:j+length]
        different = (int.from_bytes(a,'little') ^ int.from_bytes(b,'little')).bit_count()
        best = max(best, 100*(1-different/(length*8)))
        if best == 100:
            break
    return best


class Acoustic:
    def __init__(self, data):
        self.path = data / 'huellas.sqlite3'
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS prints(sig TEXT PRIMARY KEY, duration REAL, raw BLOB);
                CREATE TABLE IF NOT EXISTS matches(a TEXT, b TEXT, score REAL, duration REAL);
                CREATE TABLE IF NOT EXISTS report(id INTEGER PRIMARY KEY, at INTEGER, skipped INTEGER, paused INTEGER);
            ''')

    @staticmethod
    def tracks(idx):
        return {info[1]: key for key, info in sorted(idx.audio.items(), reverse=True) if info[0]}

    def snapshot(self, idx):
        tracks = self.tracks(idx)
        with closing(sqlite3.connect(self.path)) as db:
            done = sum(sig in tracks for sig, in db.execute('SELECT sig FROM prints'))
            report = db.execute('SELECT at, skipped, paused FROM report WHERE id=1').fetchone()
            rows = [dict(a=tracks[a], b=tracks[b], score=score, seconds=duration)
                    for a,b,score,duration in db.execute('SELECT * FROM matches ORDER BY score DESC')
                    if a in tracks and b in tracks]
        at, skipped, paused = report or (0,0,0)
        return dict(total=len(tracks), done=done, skipped=skipped, at=at, paused=bool(paused), rows=rows)

    def scan(self, idx, report, stop):
        tracks = self.tracks(idx)
        with closing(sqlite3.connect(self.path,timeout=10)) as db:
            if not idx.incomplete:
                stale = [row for row in db.execute('SELECT sig FROM prints') if row[0] not in tracks]
                with db:
                    db.executemany('DELETE FROM prints WHERE sig=?',stale)
            groups, matches, skipped = defaultdict(list), [], 0
            for i,(sig,name) in enumerate(tracks.items(),1):
                if stop.is_set():
                    break
                report('Comparando huellas de audio',i,len(tracks))
                cached = db.execute('SELECT duration, raw FROM prints WHERE sig=?',(sig,)).fetchone()
                if cached:
                    seconds, raw = cached
                else:
                    try:
                        seconds, raw = extract(idx.root, name, sig)
                    except (ValueError, OSError, subprocess.SubprocessError):
                        skipped += 1
                        continue
                    db.execute('INSERT OR REPLACE INTO prints VALUES(?,?,?)',(sig,seconds,raw))
                    if i%16 == 0:
                        db.commit()
                best, reference = 0, None
                for bucket in range(int(seconds)-3, int(seconds)+4):
                    for other, duration, fingerprint in groups.get(bucket, ()):
                        if stop.is_set() or best == 100:
                            break
                        if abs(seconds-duration) > 3:
                            continue
                        value = similarity(raw,fingerprint)
                        if value >= MIN_SIMILARITY and value > best:
                            best, reference = value, other
                if reference:
                    matches.append((reference,sig,round(best,1),round(seconds)))
                else:
                    groups[int(seconds)].append((sig,seconds,raw))
            # Al detenerse se conserva el informe completo anterior y se aprovechan las huellas ya leídas.
            with db:
                if stop.is_set():
                    db.execute('INSERT OR IGNORE INTO report VALUES(1,0,0,1)')
                    db.execute('UPDATE report SET paused=1 WHERE id=1')
                else:
                    db.execute('DELETE FROM matches')
                    db.executemany('INSERT INTO matches VALUES(?,?,?,?)',matches)
                    db.execute('INSERT OR REPLACE INTO report VALUES(1,?,?,0)',(stamp(), skipped))
