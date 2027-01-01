"""Cron local de cinco campos. Las ejecuciones se deduplican por minuto civil."""
import re
from datetime import datetime
from functools import lru_cache
from zoneinfo import ZoneInfo
from library import require


def field(text, lo, hi):
    result = set()
    for part in text.split(','):
        match = re.fullmatch(r'(\*|\d{1,2})(?:-(\d{1,2}))?(?:/(\d{1,2}))?', part)
        require(match, 'Expresión cron no válida.')
        first, end, step = match.groups()
        require(first != '*' or not end, 'Intervalo cron no válido.')
        start = lo if first == '*' else int(first)
        stop = int(end) if end else hi if step or first == '*' else start
        step = int(step or 1)
        require(lo <= start <= stop <= hi and step > 0, f'Valor cron fuera del rango {lo}–{hi}.')
        result.update(range(start, stop + 1, step))
    return result


class Schedule:
    def __init__(self, expression, tz):
        require(isinstance(expression, str) and len(expression) <= 100, 'Revisa la expresión cron.')
        self.tz = ZoneInfo(tz)
        parts = expression.split()
        require(len(parts) == 5, 'Usa cinco campos cron. Ejemplo 0 4 * * *')
        bounds = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
        self.mm, self.hh, self.dd, self.month, self.week = [field(s, *b) for s, b in zip(parts, bounds)]
        if 7 in self.week:
            self.week.add(0)
        self.either = not (parts[2].startswith('*') or parts[4].startswith('*'))

    def match(self, dt):
        a, b = dt.day in self.dd, (dt.weekday()+1) % 7 in self.week
        return (dt.month in self.month and dt.hour in self.hh and dt.minute in self.mm
                and ((a or b) if self.either else (a and b)))

    def slot(self, timestamp):
        dt = datetime.fromtimestamp(timestamp, self.tz)
        return dt.strftime('%Y%m%d%H%M') if self.match(dt) else ''

    @lru_cache(maxsize=4)
    def next_time(self, minute):
        # Salta por horas donde sea posible. Se recorren instantes reales, incluido el cambio de hora.
        t = (minute + 1) * 60
        until = t + 366 * 5 * 86400
        while t <= until:
            dt = datetime.fromtimestamp(t, self.tz)
            if self.match(dt):
                return t
            t += (60 - dt.minute) * 60 if dt.hour not in self.hh or dt.month not in self.month else 60
        raise ValueError('Ese cron no tiene ninguna ejecución durante los próximos cinco años.')
