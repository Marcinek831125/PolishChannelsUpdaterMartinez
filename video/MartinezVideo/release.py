# -*- coding: utf-8 -*-
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from urllib.request import Request,urlopen
from urllib.error import HTTPError

VERSION='1.0.0'
BASE='https://raw.githubusercontent.com/Marcinek831125/PolishChannelsUpdaterMartinez/main/video/'
PACKAGE='enigma2-plugin-extensions-martinezvideo'


class UpdateError(Exception):
    pass


def number(v):
    if not isinstance(v,str) or not re.fullmatch(r'[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}',v):
        raise UpdateError('Nieprawidłowy numer wersji.')
    return tuple(map(int,v.split('.')))


def fetch(path,limit):
    req=Request(BASE+path,headers={'User-Agent':'Martinez-Video/'+VERSION})
    with urlopen(req,timeout=25) as f:
        if not f.geturl().startswith(BASE):
            raise UpdateError('Nieprawidłowe źródło aktualizacji.')
        b=f.read(limit+1)
        if not b or len(b)>limit:
            raise UpdateError('Nieprawidłowy rozmiar pliku aktualizacji.')
        return b


def check():
    try:
        meta=json.loads(fetch('version.json?t='+str(int(time.time())),32768).decode('utf8'))
    except HTTPError as exc:
        if exc.code==404:
            raise UpdateError('Nie znaleziono pliku wersji na GitHubie. Wydanie Video może jeszcze nie być opublikowane.')
        raise
    if not isinstance(meta,dict) or not isinstance(meta.get('sha256'),str) or not re.fullmatch('[a-f0-9]{64}',meta['sha256']):
        raise UpdateError('Nieprawidłowe dane wydania Video.')
    number(meta.get('version'))
    return meta


def installed():
    result=subprocess.run(['opkg','status',PACKAGE],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=12)
    status=result.stdout.decode('utf8','replace')
    if 'Package: '+PACKAGE not in status.splitlines():
        if result.returncode and 'Unknown package' not in status:
            raise UpdateError('Nie można odczytać statusu pakietu Video.')
        return None
    if not re.search(r'^Status: .*\sinstalled\s*$',status,re.M):
        return None
    match=re.search(r'^Version:\s*([0-9]+\.[0-9]+\.[0-9]+)(?:-r\d+)?\s*$',status,re.M)
    if not match:
        raise UpdateError('Nie rozpoznano numeru zainstalowanej wersji Video.')
    return match.group(1)


def inspect_release():
    return installed(),check()


def install(meta):
    current=installed()
    target=number(meta['version'])
    if current and target<=number(current):
        raise UpdateError('Brak nowszego wydania.')
    name=PACKAGE+'_'+meta['version']+'_all.ipk'
    data=fetch(name,8*1024*1024)
    if not data.startswith(b'!<arch>\n') or hashlib.sha256(data).hexdigest()!=meta['sha256']:
        raise UpdateError('Błędna suma SHA-256 lub format pakietu. Instalacja przerwana.')
    with tempfile.TemporaryDirectory(prefix='martinez-update-',dir='/tmp') as tmp:
        path=os.path.join(tmp,name)
        with open(path,'wb') as f:
            f.write(data)
        status=subprocess.run(['opkg','install',path],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
        if status.returncode:
            raise UpdateError('Instalacja nie powiodła się. Sprawdź wolne miejsce i dostępność opkg.')
        versions=subprocess.run(['opkg','status',PACKAGE],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=15)
        if versions.returncode or ('Version: '+meta['version']) not in versions.stdout.decode('utf8','replace').splitlines():
            raise UpdateError('Nie udało się potwierdzić wersji po instalacji. Sprawdź status pakietu w opkg.')
    return 'Zainstalowano Martinez Video '+meta['version']+'. Uruchom ponownie interfejs Enigma2.'
