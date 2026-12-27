# -*- coding: utf-8 -*-
"""Picon lookup and downloading. Only GUI code calls Enigma2."""
import collections
import os
import re
import struct
import tempfile
import threading
import time
from urllib.request import urlopen, Request
from . import core

ROOTS=('/etc/enigma2/picon','/usr/share/enigma2/picon','/picon',
       '/media/usb/picon','/media/hdd/picon','/media/mmc/picon','/media/sdcard/picon')
MAX_FILE=512*1024
BUDGET=12*1024*1024


def names(value):
    name=re.sub(r'^\s*[A-Za-z]{2,3}\s*[:|]\s*','',value).strip().lower()
    for v in (name,re.sub(r'\s*(?:full\s*hd|uhd|fhd|hd|sd|4k)$','',name).strip()):
        for x in (v,v.replace('+','plus').replace('&','and').replace('*','star')):
            key=re.sub(r'[\W_]+','',x)
            if key:
                yield key


def lamedb(path):
    """Read v4/v5 service tuples into conventional satellite picon basenames."""
    try:
        with open(path,encoding='utf8',errors='ignore') as f:
            services=False
            for line in f:
                if line.strip()=='services':
                    services=True
                    continue
                if line.startswith('s:'):
                    ref,_,name=line[2:].partition(',')
                    name=name.partition('",')[0].strip().strip('"')
                elif services and line.strip()=='end':
                    break
                elif services and re.match(r'^[0-9a-fA-F]+:[a-fA-F0-9]+:',line):
                    ref,name=line,next(f,'').strip()
                    next(f,'')
                else:
                    continue
                try:
                    sid,ns,ts,on,typ=ref.split(':')[:5]
                    ident='1_0_%X_%X_%X_%X_%X_0_0_0'%(int(typ),int(sid,16),int(ts,16),int(on,16),int(ns,16))
                    yield name,ident
                except ValueError:
                    pass
    except OSError:
        pass


def index(roots=ROOTS,db='/etc/enigma2/lamedb'):
    byname,byref={},{}
    for root in roots:
        try:
            with os.scandir(root) as files:
                for file in files:
                    name,ext=os.path.splitext(file.name)
                    if ext.lower() not in ('.png','.jpg','.jpeg'):
                        continue
                    if re.match(r'^\d+_\d+_',name):
                        byref.setdefault(name.upper(),file.path)
                    else:
                        for k in names(name):
                            byname.setdefault(k,file.path)
        except OSError:
            pass
    if byref:
        for path in (db,db+'5'):
            for name,ref in lamedb(path):
                if ref in byref:
                    for k in names(name):
                        byname.setdefault(k,byref[ref])
    return byname


def kind(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n') and data[12:16]==b'IHDR' and len(data)>32 and data[-8:-4]==b'IEND':
        w,h=struct.unpack('>II',data[16:24])
        if 0<w<=1500 and 0<h<=1500 and w*h<=1050000:
            return 'png'
    if data[:2]==b'\xff\xd8' and data[-2:]==b'\xff\xd9':
        i=2
        while i+9<len(data) and data[i]==255:
            if data[i+1] in (192,193,194):
                h,w=struct.unpack('>HH',data[i+5:i+9])
                if 0<w<=1500 and 0<h<=1500 and w*h<=1050000:
                    return 'jpg'
                break
            i+=2+int.from_bytes(data[i+2:i+4],'big')
    return None


def key(c,guide):
    extra=''
    if guide:
        extra=guide.icons.get(c.ident.casefold()) or guide.icons.get((guide.key(c) or '').casefold(),'')
    return (c.name,c.alias,c.ident,c.logo,extra)


class Store:
    def __init__(self):
        self.cv=threading.Condition()
        self.pending=[]
        self.busy=set()
        self.items=collections.OrderedDict()
        self.size=0
        self.local=None
        self.started=False
        self.temp=None
        self.generation=0

    def request(self,keys):
        with self.cv:
            if not self.started and keys:
                self.started=True
                threading.Thread(target=self._init,daemon=True).start()
            now=time.monotonic()
            self.pending=[k for k in dict.fromkeys(keys) if k not in self.busy and
                          (k not in self.items or self.items[k][2]<=now)]
            self.cv.notify_all()

    def _init(self):
        try:
            self.temp=tempfile.TemporaryDirectory(prefix='martinez-picons-',dir='/tmp')
            self.local=index()
        except Exception:
            self.local={}
        for i in range(3):
            threading.Thread(target=self._worker,daemon=True).start()

    def get(self,k):
        with self.cv:
            if k in self.items:
                self.items.move_to_end(k)
                return self.items[k][0]

    def _fetch(self,k):
        if not self.temp:
            return None,0
        local=[]
        for value in (k[2],k[0],k[1]):
            for name in names(value):
                if name in self.local:
                    local.append(self.local[name])
        for url in dict.fromkeys(local+list(k[3:])):
            if not url:
                continue
            try:
                if url in local:
                    if not os.path.isfile(url):
                        continue
                    f=open(url,'rb')
                elif core.web(url):
                    f=urlopen(Request(url,headers={'User-Agent':'Martinez IPTV/1.1','Accept':'image/png,image/jpeg'}),timeout=12)
                else:
                    continue
                with f:
                    data=f.read(MAX_FILE+1)
                ext=kind(data) if len(data)<=MAX_FILE else None
                if ext:
                    with tempfile.NamedTemporaryFile(dir=self.temp.name,suffix='.'+ext,delete=False) as out:
                        out.write(data)
                    return out.name,len(data)
            except Exception:
                continue
        return None,0

    def _worker(self):
        while True:
            with self.cv:
                while not self.pending:
                    self.cv.wait()
                k=self.pending.pop(0)
                self.busy.add(k)
            try:
                file,size=self._fetch(k)
            except Exception:
                file,size=None,0
            trash=[]
            with self.cv:
                self.busy.discard(k)
                if k in self.items:
                    path,prev,_=self.items.pop(k)
                    self.size-=prev
                    trash.append(path)
                self.items[k]=(file,size,time.monotonic()+(14400 if file else 180))
                self.size+=size
                while self.size>BUDGET or len(self.items)>500:
                    _,(path,prev,_)=self.items.popitem(last=False)
                    self.size-=prev
                    trash.append(path)
                self.generation+=1
            for path in trash:
                if path:
                    try:
                        os.unlink(path)
                    except OSError:
                        pass


store=Store()
