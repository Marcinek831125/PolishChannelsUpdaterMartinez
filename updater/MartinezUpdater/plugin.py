from Plugins.Plugin import PluginDescriptor
from Screens.MessageBox import MessageBox
from enigma import eDVBDB
from twisted.internet.threads import deferToThread
import urllib.request, tarfile, io, os, re, tempfile, shutil, hashlib
PLUGIN_VERSION='1.10.0'
BASE='https://raw.githubusercontent.com/Marcinek831125/PolishChannelsUpdaterMartinez/main/'
ROOT='/etc/enigma2'
BACK='/etc/enigma2-martinez-backup'
PAT=re.compile(r'^(?:lamedb5?|bouquets\.(?:tv|radio)|(?:userbouquet|alternatives)\.[\w.-]+\.(?:tv|radio))$')
def download(url=None):
    with urllib.request.urlopen(url or BASE+'lista.tar.gz',timeout=30) as r:
        raw=r.read(8000001)
    if len(raw)>8000000: raise ValueError('Za duzy plik')
    files={}
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as t:
        for m in t:
            name=os.path.basename(m.name)
            if m.isfile() and PAT.fullmatch(name) and m.name.lstrip('./') in ('etc/enigma2/'+name,name):
                if m.size>8000000 or name in files: raise ValueError('Nieprawidlowe archiwum')
                files[name]=t.extractfile(m).read()
    if not {'lamedb','bouquets.tv','bouquets.radio'} <= set(files): raise ValueError('Niekompletna lista')
    for name in ('bouquets.tv','bouquets.radio'):
        for ref in re.findall(rb'FROM BOUQUET "([^"]+)"',files[name]):
            if ref.decode() not in files: raise ValueError('Brak bukietu: '+ref.decode())
    return files

def current():
    return {n:open(os.path.join(ROOT,n),'rb').read() for n in os.listdir(ROOT) if PAT.fullmatch(n) and os.path.isfile(os.path.join(ROOT,n))}
def write(files):
    for n,d in files.items():
        fd,p=tempfile.mkstemp(dir=ROOT)
        with os.fdopen(fd,'wb') as f: f.write(d)
        os.chmod(p,0o644); os.replace(p,os.path.join(ROOT,n))
    for n in set(current())-set(files): os.unlink(os.path.join(ROOT,n))
def install(files):
    old=current()
    if not old: raise ValueError('Brak lokalnej listy')
    os.makedirs(BACK,exist_ok=True)
    for n in os.listdir(BACK):
        if PAT.fullmatch(n): os.unlink(os.path.join(BACK,n))
    for n,d in old.items():
        with open(os.path.join(BACK,n),'wb') as f: f.write(d)
    try: write(files)
    except Exception:
        write(old); raise

def reload():
    db=eDVBDB.getInstance(); db.reloadServicelist(); db.reloadBouquets()

import json, subprocess, time
from Components.config import configfile
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from enigma import eTimer
from Components.config import config, ConfigSubsection, ConfigYesNo
config.plugins.martinezupdater = ConfigSubsection()
config.plugins.martinezupdater.auto = ConfigYesNo(default=True)
STATE='/etc/enigma2/martinez-version.json'
API='https://api.github.com/repos/Marcinek831125/PolishChannelsUpdaterMartinez/commits?path=lista.tar.gz&per_page=1'
REPO='https://raw.githubusercontent.com/Marcinek831125/PolishChannelsUpdaterMartinez/'
def metadata():
    req=urllib.request.Request(API,headers={'User-Agent':'MartinezUpdater/'+PLUGIN_VERSION,'Accept':'application/vnd.github+json'})
    with urllib.request.urlopen(req,timeout=20) as r: item=json.loads(r.read(1000000))[0]
    c=item['commit']; date=c['committer']['date'][:10]
    return {'sha':item['sha'],'date':date[8:10]+'.'+date[5:7]+'.'+date[:4],'message':c['message']}
def normalized(name, data):
    return tuple(line.rstrip() for line in data.splitlines() if line.strip())

def parse_lamedb(data):
    lines=data.splitlines()
    if lines[0].strip()!=b'eDVB services /4/' or lines[1]!=b'transponders':
        raise ValueError('Nieobsługiwany format lamedb')
    i=2; trans={}; services={}
    while lines[i]!=b'end':
        key=tuple(int(x,16) for x in lines[i].split(b':'))
        if lines[i+2]!=b'/': raise ValueError('Nieprawidłowy transponder')
        trans[key]=lines[i+1].strip(); i+=3
    i+=1
    if lines[i]!=b'services': raise ValueError('Brak usług')
    i+=1
    while lines[i]!=b'end':
        fields=lines[i].split(b':')
        key=tuple(int(x,16) for x in fields[:4])
        # Preserve duplicate service identities and names, but ignore mutable
        # SDT service type, provider, cached PIDs, CAIDs and flags.
        services.setdefault(key,set()).add(lines[i+1].rstrip())
        i+=3
    return trans,services

def same_lamedb(expected, actual):
    rt,rs=parse_lamedb(expected); lt,ls=parse_lamedb(actual)
    if not rs or not rt: return False
    if any(not names.issubset(ls.get(key,set())) for key,names in rs.items()): return False
    # Enigma2 can add transponders on startup; original tuning parameters
    # must still be present and unchanged.
    return all(lt.get(key)==value for key,value in rt.items())

def same_list(remote, local):
    remote=dict(remote); local=dict(local)
    remote.pop('lamedb5',None); local.pop('lamedb5',None)
    if set(remote)!=set(local) or 'lamedb' not in remote: return False
    return same_lamedb(remote['lamedb'],local['lamedb']) and all(
        normalized(n,remote[n])==normalized(n,local[n]) for n in remote if n!='lamedb')

def list_metadata():
    m=metadata()
    remote=download(REPO+m['sha']+'/lista.tar.gz')
    m['content_matches']=same_list(remote,current())
    m['matches']=m['content_matches'] or installed_sha()==m['sha']
    return m

def readstate(path=STATE):
    try:
        with open(path) as f: return json.load(f)
    except (OSError,ValueError): return {}
def savestate(data,path=STATE):
    with open(path+'.tmp','w') as f: json.dump(data,f)
    os.replace(path+'.tmp',path)
def update(meta):
    files=download(REPO+meta['sha']+'/lista.tar.gz')
    old=readstate(); install(files)
    savestate(old,os.path.join(BACK,'version.json')); savestate(meta)
def restore():
    files={n:open(os.path.join(BACK,n),'rb').read() for n in os.listdir(BACK) if PAT.fullmatch(n)}
    if 'lamedb' not in files: raise ValueError('Brak kopii zapasowej')
    old=current()
    try: write(files)
    except Exception: write(old); raise
    savestate(readstate(os.path.join(BACK,'version.json')))
PACKAGE='enigma2-plugin-extensions-martinezupdater'
def version_tuple(v):
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}',v): raise ValueError('Nieprawidłowa wersja')
    return tuple(int(x) for x in v.split('.'))
def plugin_metadata():
    with urllib.request.urlopen(BASE+'plugin-version.json?nocache='+str(time.time_ns()),timeout=20) as r: m=json.loads(r.read(65536))
    v=m['version']; version_tuple(v)
    if not re.fullmatch(r'[a-f0-9]{64}',m['sha256']): raise ValueError('Brak prawidłowej sumy SHA256')
    return m
def install_plugin(m):
    name=PACKAGE+'_'+m['version']+'_all.ipk'
    with urllib.request.urlopen(BASE+name,timeout=40) as r: data=r.read(8000001)
    if len(data)>8000000 or hashlib.sha256(data).hexdigest()!=m['sha256']: raise ValueError('Nieprawidłowa suma kontrolna pakietu')
    fd,path=tempfile.mkstemp(suffix='.ipk',dir='/tmp')
    try:
        with os.fdopen(fd,'wb') as f: f.write(data)
        result=subprocess.run(['opkg','install',path],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
        if result.returncode: raise RuntimeError(result.stdout.decode('utf-8','replace')[-600:])
    finally: os.unlink(path)
from . import interface, feedinstaller, hub
from .addons import SoftcamScreen, FeedProgress, DvbScreen, MartinezChoice

# Heading, short explanation, OK action and lower help panel.
TOOLS = {
    'skins': ('Martinez', 'Skiny', 'Martinez Aurora • OpenPLi / OpenATV', 'Pasek informacyjny HD i Full HD','Zarządzaj skórką','Martinez Aurora',
              'Turkusowy pasek z piconem, EPG i siłą sygnału. Pozostałe ekrany zachowują swój wygląd. Zmiana wymaga restartu GUI.'),
    'mine': ('Martinez', 'Moje wtyczki', 'Instalacja i aktualizacje wtyczek', 'bezpośrednio z GitHuba.',
             'Wybierz wtyczkę', 'Dostępne wtyczki',
             'Martinez IPTV • kanały na żywo, EPG i archiwum.'),
    'caminstall': ('OE-Alliance', feedinstaller.TITLE, 'Dodaj źródło pakietów SoftCam',
                   'do systemowego menu Wtyczki.', 'Zainstaluj źródło', 'Przed instalacją',
                   'Skrypt z updates.mynonpublic.com działa\n'
                   'jako root. Może zmienić źródła i usunąć\n'
                   'starsze pliki .emu. Martinez najpierw\n'
                   'zapisze kopię tych plików.'),
    'cam': ('SoftCam', 'Menedżer', 'Zarządzaj zainstalowanymi pakietami',
            'i skryptami startowymi SoftCam.', 'Otwórz menedżer', 'Sterowanie',
            'Wybierz skrypt, aby uruchomić lub zatrzymać usługę. Wybierz pakiet, aby go zaktualizować lub odinstalować.'),
    'dvb': ('SoftCam', 'OSCam DVBAPI', 'Zaktualizuj plik oscam.dvbapi',
            'lub przywróć poprzednią kopię.', 'Wybierz operację', 'Przed zapisem',
            'Wtyczka wyszuka pliki na odbiorniku. Wskaż właściwy plik i potwierdź zmianę. Przed aktualizacją powstanie kopia.'),
    'backup': ('System', 'Kopie zapasowe', 'Przywróć poprzednią listę kanałów',
               'lub zapisaną kopię pliku DVBAPI.', 'Wybierz kopię', 'Przywracanie',
               'Kopia listy powstaje przy aktualizacji kanałów. Kopię DVBAPI znajdziesz obok oryginalnego pliku. Zapis wymaga potwierdzenia.'),
    'auto': ('System', 'Ustawienia', 'Automatyczne sprawdzanie listy', '',
             'Zmień ustawienia', 'Powiadomienia',
             'Po uruchomieniu dekodera i raz na dobę Martinez porównuje listę kanałów z wersją na serwerze. Samodzielnie wybierasz, kiedy ją zainstalować.')
}
DAYS = ('Poniedziałek','Wtorek','Środa','Czwartek','Piątek','Sobota','Niedziela')
MONTHS = ('stycznia','lutego','marca','kwietnia','maja','czerwca','lipca',
          'sierpnia','września','października','listopada','grudnia')
LOCAL_CHANGES = 'Nowa zakładka Skiny z paskiem Martinez Aurora. W Moich wtyczkach pozostaje Martinez IPTV. Aktualizacje programu znajdziesz w zakładce Wtyczka.'


class MartinezScreen(Screen):
    def __init__(self, session):
        Screen.__init__(self, session)
        self.closed = self.busy = False
        self.feed_active = self.feed_ready = False
        self.checks = self.position = self.description_page = 0
        self.meta = self.plugin_meta = None
        self.local = {}
        self.operation = ''
        self.list_status = self.version_status = 'Sprawdzanie…'
        self.notes = 'Pobieranie opisu zmian…'
        self.timer = None
        interface.setup(self, main=True)
        for key, text in (('red','Wyjdź'), ('green','Aktualizuj listę'),
                          ('yellow','Aktualizuj wtyczkę'), ('blue','Dodatki')):
            self[key].setText(text)
        self['actions'] = ActionMap(['OkCancelActions','ColorActions','DirectionActions'], {
            'cancel':self.exit, 'red':self.exit, 'green':self.askupdate,
            'yellow':self.askplugin, 'blue':self.settings, 'ok':self.select,
            'up':lambda:self.navigate(-1), 'down':lambda:self.navigate(1),
            'left':lambda:self.page_description(-1), 'right':lambda:self.page_description(1)
        }, -2)
        self.onLayoutFinish.append(self.start)
        self.onClose.append(self.markclosed)

    def start(self):
        self.clock()
        self.timer = eTimer()
        self.timer.callback.append(self.clock)
        self.timer.start(15000, False)
        self.refresh()

    def clock(self):
        if getattr(self, 'closed', True):
            return
        now = time.localtime()
        self['day'].setText('%s, %d %s' % (DAYS[now.tm_wday], now.tm_mday, MONTHS[now.tm_mon-1]))
        self['clock'].setText(time.strftime('%H:%M', now))

    def markclosed(self):
        self.closed = True
        if self.timer is not None:
            self.timer.stop()
            self.timer.callback.remove(self.clock)
            self.timer = None

    def exit(self):
        if not self.feed_active and (not self.busy or self.checks):
            self.close()

    def navigate(self, delta):
        if self.feed_active or (self.busy and not self.checks):
            return
        self.position = (self.position + delta) % len(interface.TABS)
        self.description_page = 0
        self.present()

    def select(self):
        if getattr(self, 'closed', True) or self.feed_active or (self.busy and not self.checks):
            return
        key = interface.TABS[self.position]
        if key == 'list':
            self.askupdate()
        elif key == 'plugin':
            self.askplugin()
        elif key == 'mine':
            self.my_plugins()
        elif key == 'skins': self.skins()
        elif key == 'caminstall':
            # Only an explicit OK on this tab can start the feed installer.
            if self.feed_ready:
                self.exit()
                return
            self.feed_active = True
            try:
                self.session.openWithCallback(self.feed_finished, FeedProgress)
            except Exception as error:
                self.feed_finished((False, str(error)))
        elif key == 'cam':
            self.session.open(SoftcamScreen)
        elif key == 'dvb':
            self.choose('OSCam DVBAPI', [('Aktualizuj OSCam DVBAPI','dvb'), ('Przywróć kopię DVBAPI','dvbrestore')], key)
        elif key == 'backup':
            self.choose('Kopie zapasowe', [('Przywróć kopię listy kanałów','restore'), ('Przywróć kopię DVBAPI','dvbrestore')], key)
        elif key == 'auto':
            on = config.plugins.martinezupdater.auto.value
            self.choose('Ustawienia', [('Włącz automatyczne sprawdzanie','on'), ('Wyłącz automatyczne sprawdzanie','off')],
                        key, 'Automatyczne sprawdzanie listy jest ' + ('włączone.' if on else 'wyłączone.'))

    def feed_finished(self, result=None):
        if getattr(self, 'closed', True) or not self.feed_active:
            return
        self.feed_active = False
        ok, message = result or (False, 'Przerwano instalację źródła SoftCam.')
        self.feed_ready = bool(ok)
        self.description_page = 0
        self.present()
        self.session.open(MessageBox, feedinstaller.TITLE + '\n\n' + message,
                          type=MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR)

    def present(self):
        if getattr(self,'closed',True):
            return
        tab = interface.TABS[self.position]
        interface.show_tab(self, tab)
        local_date = interface.short(self.local.get('date') or 'Brak danych', 12)
        server_date = self.meta['date'] if self.meta else ('…' if self.checks else 'Brak danych')
        release = self.plugin_meta.get('version') if self.plugin_meta else ('…' if self.checks else 'Brak danych')
        fields = dict(installed_key='', latest_key='', installed='', latest='', summary1='', summary2='',
                      plugin_title='Wtyczka', plugin_installed=PLUGIN_VERSION,
                      plugin_latest=release, plugin_status=self.version_status)
        if tab == 'list':
            fields.update(status=self.list_status, title='Lista kanałów', installed_key='Zainstalowana',
                          latest_key='Na serwerze', installed=local_date, latest=server_date,
                          description_title='Opis zmian')
            if self.meta:
                fields['cta'] = 'Wgraj ponownie' if self.meta['matches'] else 'Aktualizuj listę'
            else:
                fields['cta'] = 'Sprawdzanie…' if self.checks else 'Sprawdź listę'
            notes = self.notes
        elif tab == 'plugin':
            newer = self.plugin_meta and version_tuple(release) > version_tuple(PLUGIN_VERSION)
            fields.update(status=self.version_status, title='Wtyczka', installed_key='Zainstalowana',
                          latest_key='Na serwerze', installed=PLUGIN_VERSION, latest=release,
                          cta='Aktualizuj wtyczkę' if newer else 'Sprawdź wersję',
                          plugin_title='Lista kanałów', plugin_installed=local_date,
                          plugin_latest=server_date, plugin_status=self.list_status)
            if newer:
                notes = str(self.plugin_meta.get('message') or 'Brak opisu nowej wersji.')
                fields['description_title'] = 'Nowa wersja ' + release
            else:
                notes = LOCAL_CHANGES
                fields['description_title'] = 'Wydanie ' + PLUGIN_VERSION
        else:
            status,title,line1,line2,cta,info,notes = TOOLS[tab]
            if tab == 'caminstall' and self.feed_ready:
                status, cta = 'Źródło zainstalowane', 'Zamknij Martinez'
                line1, line2 = 'Możesz już wybrać pakiet SoftCam', 'w systemowym menu Wtyczki.'
                info, notes = 'Pobieranie w OpenATV', feedinstaller.NEXT_STEPS
            if tab == 'auto':
                line2 = 'Włączone' if config.plugins.martinezupdater.auto.value else 'Wyłączone'
            fields.update(status=status, title=title, summary1=line1, summary2=line2,
                          cta=cta, description_title=info)
        if self.operation:
            fields.update(status=self.operation, cta='Proszę czekać…')
        for key,value in fields.items():
            self[key].setText(str(value))
        self.description_text = notes
        self.page_description(0)

    def page_description(self, delta):
        lines = interface.wrap(getattr(self,'description_text',''), 43)
        total = (len(lines) + 3) // 4
        self.description_page = (min(self.description_page, total-1) + delta) % total
        start = self.description_page * 4
        self['pages'].setText('‹  %d / %d  ›' % (self.description_page+1, total) if total>1 else '')
        for i in range(4):
            self['note%d' % i].setText(lines[start+i] if start+i < len(lines) else '')

    def refresh(self):
        self.local = readstate()
        if not isinstance(self.local, dict):
            self.local = {}
        self.checks, self.busy, self.operation = 2, True, ''
        self.meta = self.plugin_meta = None
        self.list_status = self.version_status = 'Sprawdzanie…'
        self.notes = 'Pobieranie opisu zmian…'
        self.description_page = 0
        self.present()
        deferToThread(list_metadata).addCallbacks(self.showmeta, self.list_check_fail)
        deferToThread(plugin_metadata).addCallbacks(self.showplugin, self.plugin_check_fail)

    def check_finished(self):
        self.checks = max(0, self.checks - 1)
        self.busy = bool(self.checks)
        self.present()

    def showmeta(self, m):
        if getattr(self,'closed',True): return
        self.meta = m
        if m['matches']:
            self.list_status = 'Lista jest aktualna'
        elif self.local.get('sha') and self.local['sha'] != m['sha']:
            self.list_status = 'Dostępna nowa lista'
        else:
            self.list_status = 'Listy różnią się'
        self.notes = (m.get('message') or '').strip() or 'Brak opisu zmian na serwerze.'
        if m['matches'] and not m['content_matches']:
            self.notes = 'Wersja aktualna. Lokalne pliki różnią się od publikacji.\n' + self.notes
        self.check_finished()

    def list_check_fail(self, e):
        if getattr(self,'closed',True): return
        self.list_status = 'Brak danych o liście'
        self.notes = 'Nie udało się porównać listy z serwerem. Sprawdź połączenie i spróbuj ponownie.'
        self.check_finished()

    def showplugin(self, m):
        if getattr(self,'closed',True): return
        self.plugin_meta = m
        order = version_tuple(m['version'])
        current = version_tuple(PLUGIN_VERSION)
        self.version_status = ('Dostępna nowa wersja' if order > current else
                               'Wtyczka jest aktualna' if order == current else 'Nowsza wersja lokalna')
        self.check_finished()

    def plugin_check_fail(self, e):
        if getattr(self,'closed',True): return
        self.version_status = 'Brak danych o wersji'
        self.check_finished()

    def locked(self):
        if self.feed_active:
            return True
        if self.checks:
            self.session.open(MessageBox, 'Trwa sprawdzanie aktualizacji. Spróbuj ponownie za chwilę.',
                              type=MessageBox.TYPE_INFO,timeout=4)
        return self.busy

    def run(self, msg, fn, done, *args):
        if self.feed_active or self.busy or self.closed: return
        self.busy = True
        self.operation = msg
        self.present()
        deferToThread(fn,*args).addCallbacks(done,self.fail)

    def fail(self, e):
        if getattr(self,'closed',True): return
        self.busy, self.operation = False, ''
        self.present()
        self.session.open(MessageBox, 'Operacja nie powiodła się.\n\n'+str(e.value)[-540:],type=MessageBox.TYPE_ERROR)

    def askupdate(self):
        if self.locked(): return
        if not self.meta:
            self.refresh()
            return
        self.session.openWithCallback(self.startupdate,MessageBox,
            'Zainstalować listę z %s?\nNajpierw powstanie kopia zapasowa obecnej listy.' % self.meta['date'],
            type=MessageBox.TYPE_YESNO,default=False)

    def startupdate(self,yes):
        if yes: self.run('Pobieranie i instalacja listy…',update,self.done,self.meta)

    def askrestore(self):
        if not self.locked():
            self.session.openWithCallback(self.startrestore,MessageBox,'Przywrócić poprzednią listę kanałów?',
                                          type=MessageBox.TYPE_YESNO,default=False)

    def startrestore(self,yes):
        if yes: self.run('Przywracanie listy…',restore,self.done)

    def done(self,_):
        if getattr(self,'closed',True): return
        self.busy, self.operation = False, ''
        try:
            reload()
        except Exception as e:
            self.present()
            self.session.open(MessageBox,'Zapisano listę. Może być potrzebny restart GUI.\n'+str(e)[:250],type=MessageBox.TYPE_INFO)
            return
        self.position = 0
        self.refresh()

    def choose(self,title,rows,tab,helptext='Wybierz pozycję i naciśnij OK.'):
        self.session.openWithCallback(self.setting_choice, MartinezChoice, title=title, list=rows,
                                      tab=tab,helptext=helptext)

    def settings(self):
        if self.feed_active or (self.busy and not self.checks): return
        self.choose('Dodatki Martinez', [
            ('Moje wtyczki','mine'), ('Skiny','skins'),
            ('SoftCam – Menedżer','cam'),
            ('Aktualizacja OSCam DVBAPI','dvb'), ('Przywróć kopię DVBAPI','dvbrestore'),
            ('Sprawdź aktualizację wtyczki','plugin'), ('Przywróć kopię listy','restore'),
            ('Włącz automatyczne sprawdzanie listy','on'),
            ('Wyłącz automatyczne sprawdzanie listy','off')], interface.TABS[self.position])

    def setting_choice(self,c):
        if not c: return
        key = c[1]
        if key == 'cam': self.session.open(SoftcamScreen)
        elif key in ('dvb','dvbrestore'): self.session.open(DvbScreen,key=='dvbrestore')
        elif key == 'restore': self.askrestore()
        elif key == 'plugin': self.askplugin()
        elif key == 'mine': self.my_plugins()
        elif key == 'skins': self.skins()
        elif key in ('aurora_on','aurora_off'):
            enable = key == 'aurora_on'
            question = 'Włączyć pasek Martinez Aurora?' if enable else 'Usunąć pasek Martinez Aurora i wrócić do wyglądu skórki?'
            self.session.openWithCallback(lambda yes: self.apply_skin(enable) if yes else None,
                                          MessageBox, question, type=MessageBox.TYPE_YESNO, default=False)
        elif key == 'iptv' and not self.locked():
            self.run('Sprawdzanie Martinez IPTV…',hub.inspect_release,self.iptv_found)
        elif key in ('on','off'):
            setting = config.plugins.martinezupdater.auto
            setting.value = key == 'on'
            setting.save()
            configfile.save()
            self.present()
            self.session.open(MessageBox, 'Automatyczne sprawdzanie listy ' +
                              ('włączone.' if setting.value else 'wyłączone.'), type=MessageBox.TYPE_INFO, timeout=4)

    def skins(self):
        if self.locked(): return
        from . import aurora
        rows = [('Martinez Aurora • OpenPLi / OpenATV • Włącz lub odśwież','aurora_on')]
        if aurora.active():
            rows.append(('Usuń Aurorę i przywróć poprzedni pasek','aurora_off'))
        self.choose('Skiny',rows,'skins','Zmiana dotyczy paska informacji o kanale. Po zmianie zrestartuj GUI.')

    def apply_skin(self, enable):
        try:
            from . import aurora
            aurora.apply(enable)
        except Exception as error:
            self.session.open(MessageBox, str(error), type=MessageBox.TYPE_ERROR)
            return
        self.session.openWithCallback(self.restart_gui, MessageBox,
            'Zapisano zmianę paska. Zrestartować teraz GUI?', type=MessageBox.TYPE_YESNO, default=False)

    def my_plugins(self):
        if self.locked(): return
        self.choose('Moje wtyczki',[
            ('Martinez IPTV   •   Zainstaluj lub aktualizuj','iptv'),
        ], 'mine', 'Wybierz wtyczkę, aby sprawdzić jej wersję i dostępne aktualizacje.')

    def iptv_found(self,result):
        if getattr(self,'closed',True): return
        self.busy,self.operation=False,''
        self.present()
        version,meta=result
        if version and hub.number(version)>=hub.number(meta['version']):
            self.session.open(MessageBox,'Martinez IPTV '+version+' jest już zainstalowana. Uruchom ją z listy wtyczek Enigma2.',
                              type=MessageBox.TYPE_INFO)
            return
        action=('Zaktualizować Martinez IPTV z '+version+' do '+meta['version']+'?' if version else
                'Zainstalować Martinez IPTV '+meta['version']+'?')
        prompt=action+'\n\n'+str(meta.get('message',''))[:410]
        self.session.openWithCallback(lambda yes:self.iptv_install(yes,meta),MessageBox,prompt,
                                      type=MessageBox.TYPE_YESNO,default=False)

    def iptv_install(self,yes,meta):
        if yes:
            self.run('Instalowanie Martinez IPTV…',hub.install,self.iptv_done,meta)

    def iptv_done(self,_):
        if getattr(self,'closed',True): return
        self.busy,self.operation=False,''
        self.present()
        self.session.openWithCallback(self.restart_gui,MessageBox,
            'Zainstalowano Martinez IPTV. Zrestartować teraz interfejs Enigma2?',
            type=MessageBox.TYPE_YESNO,default=False)

    def askplugin(self):
        if not self.locked():
            self.run('Sprawdzanie wersji wtyczki…',plugin_metadata,self.plugin_found)

    def plugin_found(self,m):
        if getattr(self,'closed',True): return
        self.busy, self.operation = False, ''
        self.showplugin(m)
        if version_tuple(m['version']) <= version_tuple(PLUGIN_VERSION):
            self.session.open(MessageBox,'Brak nowszej wersji wtyczki. Zainstalowano '+PLUGIN_VERSION+'.',type=MessageBox.TYPE_INFO)
            return
        self.session.openWithCallback(lambda yes:self.plugin_install(yes,m),MessageBox,
            'Zainstalować wersję '+m['version']+'?\n'+str(m.get('message',''))[:500],type=MessageBox.TYPE_YESNO,default=False)

    def plugin_install(self,yes,m):
        if yes: self.run('Instalowanie wtyczki…',install_plugin,self.plugin_done,m)

    def plugin_done(self,_):
        if getattr(self,'closed',True): return
        self.busy, self.operation = False, ''
        self.version_status = 'Wymagany restart GUI'
        self.present()
        self.session.openWithCallback(self.restart_gui,MessageBox,'Zainstalowano aktualizację. Zrestartować GUI?',type=MessageBox.TYPE_YESNO,default=True)

    def restart_gui(self,yes):
        if yes:
            from Screens.Standby import TryQuitMainloop
            self.session.open(TryQuitMainloop,3)

_timer=None
_session=None
_notified=None
def installed_sha():
    state=readstate()
    sha=state.get('sha') if isinstance(state,dict) else None
    return sha if isinstance(sha,str) and re.fullmatch('[0-9a-f]{40}',sha) else None

def background_metadata():
    sha=installed_sha()
    if not sha: return None
    m=metadata()
    if m['sha']==sha or not re.fullmatch('[0-9a-f]{40}',m['sha']): return None
    if same_list(download(REPO+m['sha']+'/lista.tar.gz'),current()): return None
    m['previous']=sha
    return m

def background_check():
    if config.plugins.martinezupdater.auto.value: deferToThread(background_metadata).addCallbacks(notify,lambda e: None)
def notify(m):
    global _notified
    if _session and m and config.plugins.martinezupdater.auto.value and installed_sha()==m['previous'] and m['sha']!=_notified:
        _notified=m['sha']
        from Tools.Notifications import AddNotification
        AddNotification(MessageBox,'Martinez: dostępna nowa lista z '+m['date'],type=MessageBox.TYPE_INFO,timeout=12)
def sessionstart(reason,session=None,**kwargs):
    global _timer,_session
    if reason==0 and session is not None:
        _session=session; _timer=eTimer(); _timer.callback.append(background_check); _timer.startLongTimer(60)
        def again():
            if _timer: _timer.startLongTimer(86400)
        _timer.callback.append(again)
    elif reason==1 and _timer: _timer.stop(); _timer=None; _session=None
def main(session,**kwargs): session.open(MartinezScreen)
def Plugins(**kwargs):
    return [PluginDescriptor(name='Polish Channels Updater Martinez',description='Aktualizacja listy kanałów',where=PluginDescriptor.WHERE_PLUGINMENU,icon='plugin.png',fnc=main),PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART,fnc=sessionstart)]




def softcam_main(session, **kwargs):
    session.open(SoftcamScreen)
