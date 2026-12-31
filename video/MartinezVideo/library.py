import os
import re
import json
import tempfile
import hashlib
from os.path import join, realpath, dirname, basename, splitext

CONFIG = '/etc/enigma2/martinezvideo.json'
EXT = set('mkv avi mp4 mov mpg mpeg m4v ts mts m2ts vob webm flv wmv 3gp divx m2v'.split())
SKIP = {'@eadir', '#recycle', 'lost+found', '$recycle.bin', 'martinezvideo-cache'}

def read(path, default):
    try:
        with open(path, encoding='utf8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default

def write(path, value):
    data = value if isinstance(value, bytes) else json.dumps(value).encode()
    with tempfile.NamedTemporaryFile(dir=dirname(path), delete=False) as f:
        try:
            f.write(data)
            f.close()
            os.replace(f.name, path)
        finally:
            if os.path.exists(f.name):
                os.unlink(f.name)

def mounts():
    with open('/proc/self/mountinfo') as f:
        for line in f:
            a = line.split()
            p = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1],8)), a[4])
            if p != '/' and a[a.index('-')+1] not in ('autofs','tmpfs','overlay','proc','sysfs','devtmpfs'):
                yield p

def mounted(p):
    p = realpath(p)
    return any(p == m or p.startswith(m+'/') for m in mounts())

def dirs(p):
    if not p:
        roots = {'/media','/media/net','/media/autofs','/mnt'}
        roots.update(m for m in mounts() if m.startswith(('/media/','/mnt/','/hdd/')))
        for name in ('/etc/auto.network','/etc/auto.net','/etc/auto.master.d/auto.network'):
            try:
                with open(name) as f:
                    for line in f:
                        k = line.split()
                        if k and re.fullmatch(r'[\w.-]+',k[0]) and k[0] not in ('.','..'):
                            roots.add(join('/media/autofs', k[0]))
            except OSError:
                pass
        return sorted(roots)
    with os.scandir(p) as it:
        return sorted([e.path for e in it if not e.name.startswith('.') and e.name.lower() not in SKIP and e.is_dir()],key=str.casefold)

def cache(p):
    if not p or not os.path.isdir(p) or not mounted(p) or not realpath(p).startswith(('/media/','/mnt/','/hdd/')):
        raise ValueError('Wybierz dostępny dysk lub zamontowany udział do zapisu okładek.')
    folder = join(realpath(p),'MartinezVideo-cache')
    if os.path.islink(folder):
        raise ValueError('Niedozwolony skrót do katalogu okładek.')
    os.makedirs(folder, exist_ok=True)
    with tempfile.TemporaryFile(dir=folder) as f:
        f.write(b'1')
    return folder


BACKUP='MartinezVideo-ustawienia.json'

def path_value(v):
    if (not isinstance(v,str) or not v.startswith('/') or v.startswith('//')
            or any(ord(c)<32 for c in v) or '..' in v.split('/') or len(v)>4096):
        raise ValueError('Nieprawidłowa ścieżka w ustawieniach.')
    v=os.path.normpath(v)
    if v=='/':
        raise ValueError('Wybierz folder z nagraniami.')
    return v

def config(obj,external=False):
    if not isinstance(obj,dict) or (external and obj.get('format')!='MartinezVideo/2'):
        raise ValueError('Nieznany format kopii Martinez Video.')
    paths=obj.get('paths')
    key=obj.get('token','')
    if not isinstance(paths,list) or len(paths)!=4 or not isinstance(key,str) or len(key)>4096 or any(ord(c)<32 for c in key):
        raise ValueError('Nieprawidłowe ustawienia.')
    result=[]
    for group in paths[:3]:
        if isinstance(group,str):
            group=[group] if group else []
        if not isinstance(group,list):
            raise ValueError('Nieprawidłowa lista folderów.')
        result.append([path_value(p) for p in group])
    result.append('' if paths[3]=='' else path_value(paths[3]))
    if external:
        if any(not p.startswith(('/media/','/mnt/','/hdd/')) for group in result[:3]+[[result[3]]] for p in group if p):
            raise ValueError('Kopia zawiera ścieżki spoza katalogów multimediów.')
        validate(result)
    return result,key

def validate(paths):
    seen=[]
    for group in paths[:3]:
        for p in group:
            canonical=realpath(p)
            for q in seen:
                if os.path.commonpath([canonical,q]) in (canonical,q):
                    raise ValueError('Folder jest już na liście lub zawiera inny wybrany folder. Wybierz rozłączne ścieżki.')
            seen.append(canonical)

def backup(folder,paths,token):
    obj=dict(format='MartinezVideo/2',paths=paths,token=token)
    config(obj,True)
    if not os.path.isdir(folder) or not mounted(folder):
        raise ValueError('Wybierz zamontowany dysk USB lub udział NAS.')
    target=join(folder,BACKUP)
    write(target,obj)
    return target

def restore(folder):
    target=join(folder,BACKUP)
    if not os.path.isfile(target) or os.path.islink(target) or os.path.getsize(target)>1048576:
        raise ValueError('Nie znaleziono prawidłowego pliku '+BACKUP)
    return config(read(target,None),True)

def scan(paths,kind,stop,progress):
    validate(paths)
    rows=[]
    notes=[]
    for i,root in enumerate(paths[kind]):
        if stop.is_set():
            break
        progress('Skanowanie %d / %d    %s'%(i+1,len(paths[kind]),root))
        if not os.path.isdir(root):
            notes.append('Niedostępny: '+root)
            continue
        found,note=scan_root(paths,kind,stop,progress,root)
        rows.extend(found)
        if note and note not in notes:
            notes.append(note)
    return sorted(rows,key=lambda r:r['title'].casefold()),'   •   '.join(notes)

def clean(s):
    s = re.sub(r'[._]+',' ',s)
    match = re.search(r'\b(?:19|20)\d\d\b',s[1:]) if len(s)>4 else None
    year = match[0] if match else ''
    if match:
        s = s[:match.start()+1]
    s = re.split(r'(?i)\b(?:2160p|1080[pi]|720p|4k|bluray|bdrip|web[- ]?dl|x26[45]|hevc|dvdrip|lektor|dubbing)\b',s)[0]
    return s.strip(' -[(').strip(),year

def digest(s):
    return hashlib.sha256(os.fsencode(s)).hexdigest()

def scan_root(paths,kind,stop,progress,root):
    folder = ''
    warning = ''
    if kind != 2 and paths[3]:
        try:
            folder = cache(paths[3])
        except (ValueError,OSError):
            warning = 'Magazyn okładek niedostępny.'
    rows,errors = [],[]
    for base,sub,files in os.walk(root,onerror=errors.append):
        if stop.is_set():
            break
        sub[:] = [d for d in sub if not d.startswith('.') and d.lower() not in SKIP and not os.path.islink(join(base,d))]
        names = {n.lower():join(base,n) for n in files}
        videos = [n for n in files if not n.startswith('.') and splitext(n)[1][1:].lower() in EXT]
        for n in videos:
            path = join(base,n)
            if os.path.islink(path):
                continue
            stem = splitext(n)[0]
            title,year = clean(stem) if kind != 2 else (stem,'')
            keys = [stem.lower(),stem.lower()+'-poster']
            if len(videos)==1:
                keys += ['poster','folder','cover']
            pic = next((names[k+'.'+e] for k in keys for e in ('jpg','jpeg','png') if k+'.'+e in names),'')
            if pic and os.path.islink(pic):
                pic = ''
            meta = {}
            key = digest(path)
            if folder:
                meta = read(join(folder,key+'.json'),{})
                if not isinstance(meta,dict):
                    meta = {}
                jpg = join(folder,key+'.jpg')
                if not pic and os.path.isfile(jpg):
                    pic = jpg
            rows.append(dict(path=path, title=title or stem, year=year, pic=pic, meta=meta, key=key))
            if len(rows)%50==0:
                progress('Znaleziono %d nagrań…'%len(rows))
    if errors:
        warning += ' Pominięte katalogi: %d'%len(errors)
    return sorted(rows,key=lambda r:r['title'].casefold()),warning

def fetch(url,limit,token=''):
    from urllib.request import Request,urlopen
    headers = {'User-Agent':'MartinezVideo/0.1'}
    if token:
        headers['Authorization']='Bearer '+token
    with urlopen(Request(url,headers=headers),timeout=9) as f:
        data = f.read(limit+1)
        if len(data)>limit:
            raise ValueError('Zbyt duża odpowiedź serwera.')
        return data

def download(paths,kind,rows,token,stop,progress):
    if kind not in (0,1) or not token:
        raise ValueError('Brak dostępu do TMDB.')
    validate(paths)
    from urllib.parse import urlencode
    from urllib.error import HTTPError
    folder = cache(paths[3])
    pending = [r for r in rows if not r['pic']]
    count = 0
    for i,r in enumerate(pending):
        if stop.wait(.32):
            break
        location=realpath(r['path'])
        if not any(location.startswith(realpath(root)+'/') for root in paths[kind]) or any(location.startswith(realpath(root)+'/') for root in paths[2]):
            continue
        progress('TMDB   %d / %d     %s'%(i+1,len(pending),r['title']))
        query = dict(language='pl-PL',query=r['title'])
        if r['year']:
            query['year'] = r['year']
        bearer = token
        if re.fullmatch('[a-fA-F0-9]{32}',token):
            query['api_key'] = token
            bearer = ''
        try:
            hits = json.loads(fetch('https://api.themoviedb.org/3/search/movie?'+urlencode(query),1500000,bearer))['results']
            if not hits or stop.is_set():
                continue
            hit = hits[0]
            poster = hit.get('poster_path') or ''
            if not re.fullmatch(r'/[\w-]+\.jpg',poster):
                continue
            data = fetch('https://image.tmdb.org/t/p/w342'+poster,3000000)
            if not data.startswith(b'\xff\xd8') or stop.is_set():
                continue
        except HTTPError as e:
            raise ValueError('TMDB • HTTP %d. Sprawdź klucz lub spróbuj później.'%e.code)
        except (OSError,ValueError,KeyError):
            raise ValueError('Brak odpowiedzi TMDB. Sprawdź internet i datę dekodera.')
        if not mounted(folder):
            raise ValueError('Odłączono magazyn okładek.')
        out = join(folder,digest(r['path']))
        write(out+'.jpg',data)
        write(out+'.json',{k:hit.get(k) for k in ('title','overview','release_date','vote_average')})
        count += 1
    return 'Pobrano %d z %d brakujących okładek.'%(count,len(pending))
