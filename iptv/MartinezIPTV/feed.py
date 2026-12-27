# -*- coding: utf-8 -*-
import threading
import time
from . import core

REFRESH = 4*3600


class Feed:
    """Immutable snapshots for the GUI. No Enigma2 calls in the download thread."""
    def __init__(self,cfg):
        self.cfg = cfg
        self.snapshot = ([],None)
        self.status = ''
        self.worker = None
        self.next = 0
        self.cancelled = False
        self.last = None

    def refresh(self):
        if self.worker and self.worker.is_alive():
            return
        self.status = 'Łączenie z serwerem…'
        self.worker = threading.Thread(target=self.load,daemon=True)
        self.worker.start()

    def load(self):
        self.next = time.monotonic()+300
        stage = 'Lista'
        try:
            def progress(n):
                if self.cancelled:
                    raise core.Problem('Przerwano pobieranie.')
                self.status = '%s  •  pobrano %.1f MB' % (stage,n/1048576.)
            channels, url = core.playlist(self.cfg.playlist,progress)
            old = self.snapshot[1]
            self.snapshot = (channels,old)
            if not (self.cfg.guide or url):
                self.status = 'Brak adresu EPG w M3U. Dodaj go w ustawieniach.'
                self.next = time.monotonic()+REFRESH
                return
            stage = 'EPG'
            guide_url = self.cfg.guide or url
            wide = not self.cfg.guide and url=='https://epg.team/3.1.xml.gz' and any(c.days>3 for c in channels)
            if wide:
                guide_url=core.WEEK
            def fetch(addr):
                self.status = stage+'  •  łączenie z serwerem…'
                with core.stream(addr,progress) as f:
                    return core.parse_guide(f,channels)
            try:
                guide = fetch(guide_url)
            except Exception:
                if not wide or self.cancelled:
                    raise
                stage = 'EPG (3 dni)'
                guide = fetch(url)
            self.snapshot=(channels,guide)
            matches = sum(1 for c in channels if guide.key(c))
            self.status = '%s  %d/%d   •   Archiwum %d   •   Aktualizacja %s' % (stage,matches,len(channels),
                        sum(1 for c in channels if c.days),time.strftime('%H:%M'))
            self.next = time.monotonic()+REFRESH
        except Exception as exc:
            self.status = '%s  •  %s' % (stage,core.explain(exc))


cache = None

def obtain(cfg,force=False):
    global cache
    if cache is None or cache.cfg!=cfg:
        if cache:
            cache.cancelled=True
        cache=Feed(cfg)
    if force or cache.next<=time.monotonic():
        cache.refresh()
    return cache
