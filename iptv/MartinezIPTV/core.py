# -*- coding: utf-8 -*-
"""M3U, XMLTV and catch-up. Independent of Enigma2."""
import calendar
import datetime as dt
import gzip
import io
import json
import os
import re
import tempfile
import time
import zlib
from collections import namedtuple
from contextlib import contextmanager
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.parsers import expat

CONFIG = '/etc/enigma2/martinez-iptv.txt'
LOCAL = '/etc/enigma2/martinez.m3u'
WEEK = 'https://epg.team/7.1.xml.gz'
DAY = 86400
Channel = namedtuple('Channel', 'name group ident alias url days mode source logo',defaults=('',))
Event = namedtuple('Event', 'start stop title desc')
Settings = namedtuple('Settings', 'playlist guide player')


class Problem(Exception):
    pass


def web(url):
    try:
        parts = urlsplit(url)
        return parts.scheme in ('http', 'https') and bool(parts.hostname) and not re.search(r'[\r\n\x00]', url)
    except ValueError:
        return False


def settings():
    try:
        with open(CONFIG, encoding='utf-8-sig') as f:
            rows = [f.readline(8192).strip() for _ in range(3)]
    except FileNotFoundError:
        rows = ['', '', '']
    return Settings(rows[0] or (LOCAL if os.path.isfile(LOCAL) else ''), rows[1],
                    rows[2] if rows[2] in ('5001', '5002') else '4097')


def save(cfg):
    if (not web(cfg.playlist) and cfg.playlist != LOCAL) or (cfg.guide and not web(cfg.guide)):
        raise Problem('Podaj pełny adres HTTP lub HTTPS.')
    f = tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=os.path.dirname(CONFIG), delete=False)
    try:
        with f:
            f.write('\n'.join(cfg) + '\n')
        os.replace(f.name, CONFIG)
    finally:
        if os.path.exists(f.name):
            os.unlink(f.name)


def explain(exc):
    if isinstance(exc, Problem):
        return str(exc)
    if isinstance(exc, HTTPError):
        return 'HTTP %d. Sprawdź adres i dostęp do usługi.' % exc.code
    if isinstance(exc, URLError):
        return 'Sprawdź połączenie, adres serwera i datę dekodera.'
    if isinstance(exc, (ValueError, expat.ExpatError, EOFError, zlib.error)):
        return 'Nieprawidłowy lub niekompletny plik.'
    return 'Błąd %s. Spróbuj ponownie.' % type(exc).__name__


class Limited(io.RawIOBase):
    def __init__(self, source, limit, report):
        self.source, self.limit, self.report = source, limit, report
        self.n = 0

    def readable(self):
        return True

    def readinto(self, buf):
        b = self.source.read(len(buf))
        self.n += len(b)
        if self.n > self.limit:
            raise Problem('Pobrany plik jest za duży.')
        self.report(self.n)
        buf[:len(b)] = b
        return len(b)


@contextmanager
def stream(url, report, playlist=False):
    if playlist and url == LOCAL:
        src = open(url, 'rb')
    elif web(url):
        src = urlopen(Request(url, headers={'User-Agent':'Martinez IPTV/1.0', 'Accept-Encoding':'gzip'}), timeout=35)
    else:
        raise Problem('Brak prawidłowego adresu HTTP lub HTTPS.')
    with src:
        with io.BufferedReader(Limited(src, (12 if playlist else 140)*1048576, report), 65536) as buf:
            if buf.peek(2)[:2] == b'\x1f\x8b':
                with gzip.GzipFile(fileobj=buf) as gz:
                    yield gz
            else:
                yield buf


ATTR = re.compile(r'''([\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s,]+))''')
def attrs(line):
    return {k.lower(): (a or b or c) for k,a,b,c in ATTR.findall(line)}


def parse_list(data, base=''):
    header, channels, entry = {}, [], None
    for raw in data.decode('utf-8-sig','replace').splitlines():
        line = raw.strip()
        upper = line.upper()
        if upper.startswith('#EXTM3U'):
            header = attrs(line)
        elif upper.startswith('#EXTINF:'):
            split = re.search(r',', re.sub(r'"[^"]*"', lambda m:' '*len(m[0]), line))
            cut = split.start() if split else len(line)
            entry = dict(header)
            entry.update(attrs(line[:cut]))
            name = line[cut+1:].strip() or entry.get('tvg-name') or 'Kanał'
        elif upper.startswith('#EXTGRP:') and entry is not None:
            entry['group-title'] = line[8:].strip()
        elif entry is not None and line and not line.startswith('#'):
            e, entry = entry, None
            try:
                url = urljoin(base, line)
            except ValueError:
                continue
            if not web(url):
                continue
            source = e.get('catchup-source','')
            mode = (e.get('catchup') or e.get('catchup-type') or '').lower()
            days = next((e[k] for k in ('catchup-days','tvg-rec','timeshift') if e.get(k) != '' and k in e), None)
            try:
                days = min(30, max(0, int(float(days)))) if days is not None else (1 if mode or source else 0)
            except (ValueError, OverflowError):
                days = 0
            if mode in ('none','disabled','off','0'):
                days = 0
            if not mode and not source and days:
                mode = 'flussonic' if urlsplit(url).path.endswith(('/mono.m3u8','/index.m3u8')) and 'tvg-rec' in e else 'shift'
            raw_logo=(e.get('tvg-logo') or e.get('logo') or '').strip()
            try:
                logo=urljoin(base,raw_logo) if raw_logo else ''
            except ValueError:
                logo=''
            channels.append(Channel(name, e.get('group-title') or 'Pozostałe', e.get('tvg-id','').strip(),
                                    e.get('tvg-name',''), url, days, mode, source, logo if web(logo) else ''))
    if not channels:
        raise Problem('Nie znaleziono kanałów. Podaj adres całej listy M3U.')
    guide = next((header[k].split(',')[0].strip() for k in ('url-tvg','x-tvg-url','tvg-url') if header.get(k)), '')
    return channels, urljoin(base,guide) if guide else ''


def playlist(url, report):
    with stream(url, report, True) as f:
        data = f.read(12*1048576+1)
    if len(data)>12*1048576:
        raise Problem('Lista przekracza 12 MB.')
    return parse_list(data,url)


def archive(c, ev, now=None):
    now = int(time.time()) if now is None else int(now)
    start, stop = ev.start, min(now,ev.stop)
    if not c.days:
        raise Problem('Dostawca nie udostępnia archiwum tego kanału.')
    if start < now-c.days*DAY:
        raise Problem('Ta emisja jest już poza zakresem archiwum.')
    if start >= stop:
        raise Problem('Ta audycja jeszcze się nie rozpoczęła.')
    dur = stop-start
    p = urlsplit(c.url)
    if c.source:
        values = {'utc':start,'start':start,'utcend':stop,'end':stop,'duration':dur,
                  'lutc':now,'now':now,'timestamp':now,'offset':now-start}
        def token(m):
            key, div = m.groups()
            if key not in values or div == '0':
                raise Problem('Nieobsługiwany szablon archiwum.')
            return str(values[key]//int(div or 1))
        s = re.sub(r'\$?\{(\w+)(?::(\d+))?\}',token,c.source)
        if '{' in s or '}' in s:
            raise Problem('Nieobsługiwany szablon archiwum.')
        if s.startswith(('?', '&')):
            return urlunsplit(p._replace(query=(p.query+'&' if p.query else '')+s[1:]))
        result = c.url+s if c.mode=='append' else urljoin(c.url,s)
        if web(result):
            return result
    elif c.mode in ('flussonic','fs','flussonic-hls'):
        path, _, name = p.path.rpartition('/')
        kind = 'mono' if name == 'mono.m3u8' else 'index'
        return urlunsplit(p._replace(path='%s/%s-%d-%d.m3u8' % (path,kind,start,dur)))
    elif c.mode == 'shift':
        return urlunsplit(p._replace(query=(p.query+'&' if p.query else '')+'utc=%d&lutc=%d'%(start,now)))
    raise Problem('Nie rozpoznano formatu archiwum tego kanału.')


def epoch(s):
    raw, _, zone = s.strip().partition(' ')
    if len(raw)<12:
        raise ValueError()
    v = calendar.timegm((int(raw[0:4]),int(raw[4:6]),int(raw[6:8]),int(raw[8:10]),int(raw[10:12]),int(raw[12:14] or 0)))
    z = zone.strip().replace(':','')
    if z and z[0] in '+-':
        v -= (1 if z[0]=='+' else -1)*(int(z[1:3])*3600+int(z[3:5])*60)
    return v


def norm(name):
    name = re.sub(r'^[a-zA-Z]{2,3}\s*[:|]\s*','',name.strip())
    return re.sub(r'[\W_]+','',name.casefold())


def day_events(events, day):
    return [e for e in events if dt.date.fromtimestamp(e.start)==day or
            (dt.date.fromtimestamp(e.start)<day<=dt.date.fromtimestamp(e.stop-1))]


class Guide:
    """Compressed per-channel batches. The decoder only expands the visible channel."""
    def __init__(self, channels):
        self.ids = {c.ident.casefold():c.ident for c in channels if c.ident}
        self.wanted = {norm(n) for c in channels for n in (c.alias,c.name) if n}
        self.icons = {}
        self.aliases, self.packed, self.buffers = {}, {}, {}
        self.count = self.size = 0

    def bind(self, ident, display):
        key = norm(display)
        if key and key in self.wanted:
            if key in self.aliases and self.aliases[key] != ident:
                self.aliases[key] = None
            else:
                self.aliases[key] = ident

    def key(self,c):
        if c.ident in self.packed:
            return c.ident
        for n in (c.alias,c.name):
            ident = self.aliases.get(norm(n))
            if ident in self.packed:
                return ident

    def get(self,c):
        return sorted((Event(*r) for b in self.packed.get(self.key(c),())
                       for r in json.loads(zlib.decompress(b).decode('utf8'))),key=lambda e:e.start)

    def push(self, ident, row):
        rows = self.buffers.setdefault(ident,[])
        rows.append(row)
        self.count += 1
        if len(rows)>=48:
            self.flush(ident)

    def flush(self, ident):
        rows = self.buffers.pop(ident)
        blob = zlib.compress(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode('utf8'), 2)
        self.size += len(blob)
        if self.size>48*1048576:
            raise Problem('Za dużo danych EPG. Wybierz krótszy zakres.')
        self.packed.setdefault(ident,[]).append(blob)


def parse_guide(f, channels, now=None):
    now = int(time.time()) if now is None else now
    guide = Guide(channels)
    selected = dict(guide.ids)
    parser = expat.ParserCreate()
    state = {}
    def start(tag,a):
        if tag=='channel':
            state.clear()
            state['ch'] = a.get('id','')
        elif tag=='icon' and state.get('ch') and web(a.get('src','')):
            guide.icons.setdefault(state['ch'].casefold(),a['src'])
        elif tag=='programme':
            state.clear()
            ident = selected.get(a.get('channel','').casefold())
            if ident:
                try:
                    t,u = epoch(a.get('start','')),epoch(a.get('stop',''))
                    if now-31*DAY <= t <= now+8*DAY and t<u:
                        state.update(id=ident, t=t, u=u)
                except (ValueError, OverflowError, IndexError):
                    pass
        elif (tag in ('title','desc') and 'id' in state and tag not in state) or (tag=='display-name' and 'ch' in state):
            state['field'] = tag
            state[tag] = ''
    def text(s):
        k = state.get('field')
        if k and len(state[k])<400:
            state[k] += s[:400]
    def end(tag):
        if tag=='programme':
            if 'id' in state:
                guide.push(state['id'],[state['t'],state['u'],' '.join(state.get('title','').split())[:180] or 'Bez tytułu',
                                        ' '.join(state.get('desc','').split())[:320]])
            state.clear()
        elif tag=='channel':
            state.clear()
        elif tag==state.get('field'):
            state.pop('field')
            if tag=='display-name' and state['ch']:
                k = norm(state[tag])
                if k in guide.wanted:
                    ident = selected.setdefault(state['ch'].casefold(),state['ch'])
                    guide.bind(ident,state[tag])
    def reject(*args):
        raise Problem('EPG zawiera niedozwolone definicje XML.')
    parser.EntityDeclHandler = reject
    parser.StartElementHandler,parser.EndElementHandler,parser.CharacterDataHandler = start,end,text
    parser.buffer_text = True
    total=0
    while True:
        b=f.read(65536)
        total+=len(b)
        if total>850*1048576:
            raise Problem('Za duże EPG. Wybierz krótszy zakres.')
        parser.Parse(b,not b)
        if not b:
            break
    for ident in list(guide.buffers):
        guide.flush(ident)
    if not guide.count:
        raise Problem('Brak pasujących audycji. Sprawdź źródło EPG i datę dekodera.')
    return guide
