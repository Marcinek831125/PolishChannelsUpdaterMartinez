import time, os, json, hashlib, urllib.request, subprocess, tempfile, shutil, glob
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Components.ActionMap import ActionMap
from . import interface
from twisted.internet.threads import deferToThread
from . import camfeed, feedinstaller
from Components.Label import Label
from enigma import getDesktop
BASE='https://raw.githubusercontent.com/Marcinek831125/PolishChannelsUpdaterMartinez/main/'

def command(args):
    r=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
    t=r.stdout.decode('utf-8','replace')
    if r.returncode: raise RuntimeError(t[-800:])
    return t

def scripts():
    return sorted(p for p in glob.glob('/etc/init.d/softcam.*') if os.path.isfile(p) and os.access(p,os.X_OK) and not p.endswith('.None'))

class FeedProgress(Screen):
    """Modal while the package manager runs. The receiver GUI stays responsive."""
    def __init__(self, session):
        Screen.__init__(self, session)
        size = getDesktop(0).size()
        scale = min(size.width()/1280., size.height()/720.)
        def n(k):
            return int(round(k * scale))
        self.skin = ('<screen name="MartinezSoftcamProgress" flags="wfNoBorder" position="center,center" size="%d,%d" backgroundColor="#080D12">'
                     '<widget name="heading" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" foregroundColor="#51E5D3" transparent="1" />'
                     '<widget name="message" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" foregroundColor="#F6F9FC" transparent="1" />'
                     '</screen>') % tuple(n(v) for v in (820,166,20,20,780,48,29,20,78,780,62,20))
        self['heading'] = Label(feedinstaller.TITLE)
        self['message'] = Label('Instaluję źródło pakietów SoftCam…\nNie wyłączaj odbiornika.')
        self['actions'] = ActionMap(['OkCancelActions','ColorActions'],
                                    dict.fromkeys(('ok','cancel','green','red','yellow','blue'), self.wait), -2)
        self.started = False
        self.finished = False
        self.onClose.append(self.stop_callbacks)
        self.onLayoutFinish.append(self.start)

    def wait(self):
        return 1

    def stop_callbacks(self):
        self.finished = True

    def start(self):
        if not getattr(self, 'finished', True) and not self.started:
            self.started = True
            deferToThread(feedinstaller.run).addCallbacks(
                lambda value: self.finish(True, value),
                lambda failure: self.finish(False, str(failure.value)[-650:]))

    def finish(self, ok, message):
        if not getattr(self, 'finished', True):
            self.finished = True
            self.close((ok, message))


class BaseScreen(Screen):
    def __init__(self, session, title, tab, simple=False):
        Screen.__init__(self, session)
        self.busy = False
        self.closed = False
        self.onClose.append(self.mark_closed)
        interface.setup(self, tab=tab, simple=simple)
        for key, value in (('brand', title), ('red', 'Powrót'), ('green', 'Wybierz'),
                           ('yellow', '' if simple else 'Restart'), ('blue', '' if simple else 'Odśwież')):
            self[key].setText(value)
        self['actions'] = ActionMap(['OkCancelActions', 'ColorActions', 'DirectionActions'], {
            'cancel':self.exit, 'red':self.exit, 'ok':self.select, 'green':self.select,
            'yellow':self.yellow, 'blue':self.blue,
            'up':lambda:self['menu'].step(-1), 'down':lambda:self['menu'].step(1),
            'left':lambda:self['menu'].step(-interface.ROWS),
            'right':lambda:self['menu'].step(interface.ROWS)}, -2)

    def mark_closed(self): self.closed=True
    def exit(self):
        if not self.busy: self.close()
    def run(self,fn,done,*args,message='Proszę czekać…'):
        if getattr(self,'closed',True) or self.busy:return
        self.busy=True; self['status'].setText(message); deferToThread(fn,*args).addCallbacks(lambda v:self.finish(done,v),self.error)
    def finish(self,done,v):
        if getattr(self,'closed',True):return
        self.busy=False
        try: done(v)
        except Exception as e: self.report_error(e)
    def error(self,e):
        if getattr(self,'closed',True):return
        self.busy=False
        self.report_error(e.value)
    def report_error(self,e):
        self['status'].setText('Błąd operacji'); self.session.open(MessageBox,str(e)[-800:],type=MessageBox.TYPE_ERROR)
    def confirm(self,text,fn,done,*args,message='Proszę czekać…'):
        self.session.openWithCallback(lambda yes:self.run(fn,done,*args,message=message) if yes else None,MessageBox,text,type=MessageBox.TYPE_YESNO,default=False)
    def yellow(self): pass
    def blue(self): pass

class MartinezChoice(BaseScreen):
    def __init__(self,session,title='',list=None,tab='auto',helptext='Wybierz pozycję i naciśnij OK.'):
        BaseScreen.__init__(self, session, interface.short(title, 34), tab, True)
        self['status'].setText(helptext)
        self['hint'].setText('Strzałki zmieniają wybór. EXIT wraca do poprzedniego ekranu.')
        self['yellow'].setText(''); self['blue'].setText('')
        if title == 'Dodatki Martinez':
            self['menu'].onSelectionChanged.append(self.highlight)
        self['menu'].setList(list or [])
    def highlight(self):
        row = self['menu'].getCurrent()
        if row:
            tab = {'dvbrestore':'dvb', 'restore':'backup', 'on':'auto', 'off':'auto'}.get(row[1], row[1])
            interface.show_tab(self, tab)
    def select(self):
        self.close(self['menu'].getCurrent())
    def exit(self): self.close(None)

class SoftcamScreen(BaseScreen):
    def __init__(self,session):
        BaseScreen.__init__(self, session, 'Menedżer SoftCam', 'cam')
        self['hint'].setText('OK otwiera opcje. Niebieski przycisk odświeża listę.')
        self.onLayoutFinish.append(self.refresh)
    def refresh(self): self.run(lambda:(camfeed.installed_packages(),scripts()),self.render_data)
    def render_data(self,data):
        pk, sc = data
        self['menu'].setList([(os.path.basename(p), ('script',p)) for p in sc] +
                             [(p, ('package',p)) for p in pk])
        self['status'].setText(('Zainstalowane pakiety %d    •    Skrypty %d' % (len(pk), len(sc)))
                               if pk or sc else 'Brak zainstalowanych pakietów. Pobierzesz je w menu Wtyczki.')
    def select(self):
        if self.busy:return
        item=self['menu'].getCurrent()
        if not item:return
        kind,p=item[1]
        opts=[('Uruchom','start'),('Zatrzymaj','stop'),('Restart','restart')] if kind=='script' else [('Aktualizuj','upgrade'),('Odinstaluj','remove')]
        self.session.openWithCallback(lambda c:self.confirm(c[0]+' '+os.path.basename(p)+'?',command,lambda _:self.refresh(),[p,c[1]] if kind=='script' else ['opkg',c[1],p]) if c else None,MartinezChoice,title=item[0],list=opts,tab='cam',helptext=item[0])
    def yellow(self):
        if self.busy:return
        item=self['menu'].getCurrent()
        if item and item[1][0]=='script': self.confirm('Restart wybranego Softcam?',command,lambda _:self.refresh(),[item[1][1],'restart'])
    def blue(self):
        self.refresh()


def fetch():
    with urllib.request.urlopen(BASE+'dvbapi-version.json?nocache='+str(time.time_ns()),timeout=20) as r:m=json.loads(r.read(65536))
    with urllib.request.urlopen(BASE+'oscam.dvbapi',timeout=20) as r:d=r.read(65537)
    if len(d)>65536 or hashlib.sha256(d).hexdigest()!=m['sha256']:raise ValueError('Nieprawidłowa suma SHA256 DVBAPI')
    return m,d

def targets():
    return sorted(set(os.path.realpath(p) for p in glob.glob('/etc/tuxbox/config/oscam.dvbapi')+glob.glob('/etc/tuxbox/config/*/oscam.dvbapi')+glob.glob('/etc/oscam/oscam.dvbapi')+glob.glob('/usr/keys/oscam.dvbapi') if os.path.isfile(p)))

def replace_file(p,d):
    st=os.stat(p); fd,tmp=tempfile.mkstemp(dir=os.path.dirname(p))
    try:
        with os.fdopen(fd,'wb') as f:f.write(d)
        os.chmod(tmp,st.st_mode & 0o777); os.chown(tmp,st.st_uid,st.st_gid); os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def install_dvb(p,d):
    shutil.copy2(p,p+'.martinez-backup'); replace_file(p,d)

def restore_dvb(p):
    with open(p+'.martinez-backup','rb') as f:d=f.read()
    replace_file(p,d)

class DvbScreen(BaseScreen):
    def __init__(self,session,restore=False):
        BaseScreen.__init__(self, session, 'Kopia OSCam DVBAPI' if restore else 'Aktualizacja OSCam DVBAPI', 'dvb', True)
        self.restore = restore
        self.data = None
        self['hint'].setText('Zapis wymaga potwierdzenia. EXIT wraca do poprzedniego ekranu.')
        self.onLayoutFinish.append(self.refresh)
    def refresh(self):
        if self.restore:self.render_data(None)
        else:self.run(fetch,self.render_data)
    def render_data(self,data):
        self.data=data; paths=targets(); self['menu'].setList([(p,p) for p in paths]); self['status'].setText(('Wybierz plik do przywrócenia' if self.restore else 'DVBAPI: '+str(data[0]['version'])+' – wybierz plik') if paths else 'Nie znaleziono istniejącego pliku OSCam DVBAPI')
    def select(self):
        if self.busy:return
        item=self['menu'].getCurrent()
        if not item:return
        p=item[1]
        if self.restore:self.confirm('Przywrócić kopię '+p+'?',restore_dvb,self.done,p)
        elif self.data:self.confirm('Zastąpić '+p+'? Powstanie kopia.',install_dvb,self.done,p,self.data[1])
    def done(self,_):self['status'].setText('Zapisano. Uruchom SoftCam ponownie w menedżerze.')
