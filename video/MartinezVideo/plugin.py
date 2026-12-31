import os
import queue
import threading
from enigma import eTimer, ePicLoad, eServiceReference, getDesktop
from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Pixmap import Pixmap
from skin import parseColor
from . import library as lib, release

BASE = os.path.dirname(__file__)
CATS = ['Filmy','Bajki','Prywatne','Ustawienia']
COLORS = ['#45dfce','#ffce68','#ff849e','#92afff']
BG, PANEL, INK, SOFT = '#000000','#101a23','#f6f9ff','#a6b9d1'
ACC = COLORS[0]

def layout(scale):
    widgets = {}
    def xy(x,y):
        return '%d,%d'%(round(x*scale),round(y*scale))
    skin = ['<screen name="MartinezVideoMain" position="center,center" size="%s" flags="wfNoBorder" backgroundColor="%s">'%(xy(1280,720),BG)]
    def add(name,x,y,w,h,size=0,c=INK,align='left',z=3,icon=None):
        attrs = 'name="%s" position="%s" size="%s" zPosition="%d"'%(name,xy(x,y),xy(w,h),z)
        if size:
            widgets[name]=Label
            attrs += ' font="Regular;%d" halign="%s" valign="center" foregroundColor="%s" transparent="1" noWrap="1"'%(round(size*scale),align,c)
        elif icon is not None:
            widgets[name]=Pixmap
            if icon>=0:
                attrs += ' pixmap="%s/i%d_%d.png" alphatest="blend"'%(BASE,icon,round(100*scale))
        else:
            widgets[name]=Label
            attrs += ' backgroundColor="%s" font="Regular;16"'%c
        skin.append('<widget '+attrs+' />')
    def asset(name,x,y,w,h,file,z):
        add(name,x,y,w,h,z=z,icon=-1)
        skin[-1]=skin[-1].replace(' />',' pixmap="%s/%s" alphatest="blend" />'%(BASE,file))
    asset('logo',55,20,64,50,'logo_fhd.png' if scale>1 else 'logo.png',3)
    add('brand',132,22,209,46,31,INK)
    add('product',325,22,130,46,31,ACC)
    add('crumb',465,29,760,43,23,SOFT,'right')
    add('line',55,88,1170,2,c=PANEL,z=0)
    add('heading',55,101,1170,56,35)
    for i in range(4):
        k=str(i)
        y=172+95*i
        add('tile'+k,55,y,365,83,c=PANEL,z=1)
        add('icon'+k,481,216,100,100,z=3,icon=i)
        add('name'+k,97,y,306,83,29)
        add('bar'+k,55,y,7,83,c=COLORS[i],z=2)
    asset('hero',440,172,785,368,'hero%d.png'%round(785*scale),1)
    add('large',486,330,490,72,48)
    add('summary',488,408,510,48,22,ACC)
    for i in range(7):
        k=str(i)
        add('row'+k,55,168+i*58,1170,53,c=PANEL,z=1)
        add('text'+k,75,168+i*58,1130,53,23)
    for i in range(5):
        k=str(i)
        x=55+236*i
        add('frame'+k,x,168,222,316,c=PANEL,z=1)
        add('highlight'+k,x,168,222,316,c=ACC,z=2)
        add('mat'+k,x+5,173,212,306,c='#101115',z=3)
        add('fallback'+k,x+61,276,100,100,z=4,icon=4)
        add('pic'+k,x+9,173,204,306,z=5,icon=-1)
        add('caption'+k,x,488,222,42,19,INK,'center')
    add('desc',55,539,1170,88,21,SOFT)
    skin[-1]=skin[-1].replace('noWrap="1"','noWrap="0"')
    add('status',55,629,1170,34,19,ACC)
    add('keys',55,666,1170,35,20)
    return ''.join(skin)+'</screen>',widgets

class Martinez(Screen):
    def __init__(self,session):
        self.mvScale=1.5 if getDesktop(0).size().width()>=1920 else 1
        self.skin,self.parts=layout(self.mvScale)
        Screen.__init__(self,session)
        for name,cls in self.parts.items():
            self[name]=cls()
        self['actions']=ActionMap(['OkCancelActions','DirectionActions','ColorActions','MenuActions'],{
            'ok':self.select,'cancel':self.back,'menu':self.settings,
            'left':lambda:self.navigate(-1,True),'right':lambda:self.navigate(1,True),
            'up':lambda:self.navigate(-1,False),'down':lambda:self.navigate(1,False),
            'green':self.green,'blue':self.blue,'red':self.red,'yellow':self.yellow},-2)
        cfg=lib.read(lib.CONFIG,{})
        if not isinstance(cfg,dict):
            cfg={}
        try:
            self.paths,self.token=lib.config(cfg)
        except ValueError:
            self.paths,self.token=[[],[],[],''],''
        self.edit=None
        self.sourcePos=0
        self.posters={}
        self.mode='home'
        self.pos=self.cat=self.setting=0
        self.rows=[]
        self.entries=[]
        self.folder=''
        self.notice=''
        self.installing=False
        self.busy=False
        self.jobs=queue.Queue()
        self.stop=threading.Event()
        self.timer=eTimer()
        self.timer.callback.append(self.poll)
        self.decoders={}
        self.generation=0
        self.dead=False
        self.onLayoutFinish.append(self.render)
        self.onClose.append(self.shutdown)

    def shutdown(self):
        self.dead=True
        self.stop.set()
        self.timer.stop()
        self.timer.callback.remove(self.poll)
        self.decoders.clear()
        self.posters.clear()

    def say(self,msg):
        self.session.open(MessageBox,msg,type=MessageBox.TYPE_INFO)

    def run(self,work,done,label):
        if self.busy:
            return
        self.busy=True
        self.stop=threading.Event()
        stop=self.stop
        jobs=self.jobs
        self.done=done
        self['status'].setText(label if self.installing else label+'     •     EXIT  Przerwij')
        def worker():
            try:
                result=work(stop,lambda s:jobs.put(('progress',s)))
                jobs.put(('done',result))
            except Exception as e:
                msg=str(e) if isinstance(e,(ValueError,release.UpdateError)) else (getattr(e,'strerror',None) or type(e).__name__)
                jobs.put(('error',msg))
        threading.Thread(target=worker,daemon=True).start()
        self.timer.start(140,False)

    def poll(self):
        while not self.jobs.empty():
            kind,value=self.jobs.get()
            if kind=='progress':
                self['status'].setText(value)
                continue
            self.timer.stop()
            self.installing=False
            self.busy=False
            if self.stop.is_set():
                self['status'].setText('Przerwano. Zielony przycisk odświeża bibliotekę.')
            elif kind=='error':
                self['status'].setText('Operacja nie powiodła się.')
                self.say(value)
            else:
                self.done(value)
            return

    def render(self):
        self.generation+=1
        for n in self.parts:
            self[n].hide()
        def show(n,t=None):
            if t is not None:
                self[n].setText(t)
            self[n].show()
        show('logo')
        show('brand','MARTINEZ')
        show('product','VIDEO')
        show('line')
        show('crumb','OpenPLi     /     1.0.0')
        show('status',self.notice)
        self.notice=''
        if self.mode=='home':
            show('heading','Twoja biblioteka')
            show('hero')
            show('icon'+str(self.pos))
            show('large',CATS[self.pos])
            show('summary',('Foldery: %d'%len(self.paths[self.pos]) if self.pos<3 else 'Foldery, okładki i aktualizacje'))
            for i,title in enumerate(CATS):
                k=str(i)
                show('tile'+k)
                self['tile'+k].instance.setBackgroundColor(parseColor('#103a3c' if self.pos==i else PANEL))
                show('name'+k,title)
                if self.pos==i:
                    show('bar'+k)
            if self.pos<3:
                show('desc',('   •   '.join(self.paths[self.pos]) or 'Naciśnij OK, aby dodać pierwszy folder.'))
                if self.pos==2:
                    show('status','Tylko lokalne okładki. Wyszukiwanie internetowe wyłączone.')
            else:
                show('desc','Zarządzaj folderami, dostępem do TMDB i kopiami ustawień.')
            show('keys','GÓRA / DÓŁ    Wybierz           OK    Otwórz           NIEBIESKI    Ustawienia           EXIT    Zamknij')
        elif self.mode in ('settings','browse','sources'):
            setup=self.mode=='settings'
            if setup:
                self.entries=[t+'     /     Foldery: '+str(len(self.paths[i])) for i,t in enumerate(CATS[:3])]
                self.entries+=['Okładki i opisy     /     '+(self.paths[3] or 'Wybierz folder'),
                               'Klucz TMDB     /     '+('zapisany' if self.token else 'opcjonalny'),
                               'Eksport ustawień','Import ustawień','Sprawdź aktualizacje   /   1.0.0','O aplikacji i prywatności']
                title='Ustawienia'
            elif self.mode=='sources':
                self.entries=['+    Dodaj folder']+self.paths[self.setting]
                title=CATS[self.setting]+'    /    Foldery'
            else:
                title='Wybierz folder   /   '+['Filmy','Bajki','Prywatne','Okładki','','Eksport','Import'][self.setting]
            show('heading',title)
            show('crumb','%d  /  %d'%(self.pos+1,len(self.entries)))
            start=self.pos//7*7
            for i,v in enumerate(self.entries[start:start+7]):
                k=str(i)
                show('row'+k)
                current=i+start==self.pos
                self['row'+k].instance.setBackgroundColor(parseColor('#184b4d' if current else PANEL))
                show('text'+k,('  >     ' if current else '         ')+(v if self.mode!='browse' or not self.folder else os.path.basename(v) or v))
            if setup:
                show('status',('Plik kopii: '+lib.BACKUP if self.pos in (5,6) else 'Zmiany zapisują się automatycznie.'))
                show('keys','OK    Otwórz            CZERWONY    Wyczyść klucz lub ścieżkę okładek            EXIT    Wróć')
            elif self.mode=='sources':
                show('status','Każdy folder jest skanowany wraz z podfolderami.')
                show('keys','OK    Dodaj / zmień       ZIELONY    Dodaj folder       CZERWONY    Usuń z listy       EXIT    Wróć')
            else:
                show('status',self.folder or 'Dyski i udziały sieciowe')
                if self.setting in (5,6):
                    show('desc','Wskaż folder '+('docelowy' if self.setting==5 else 'z kopią')+' i naciśnij zielony. Plik: '+lib.BACKUP)
                show('keys','OK    Otwórz           ZIELONY    Wybierz bieżący folder           ŻÓŁTY    Wpisz ścieżkę           EXIT    Wstecz')
        else:
            show('heading',CATS[self.cat])
            show('keys','OK    Odtwórz       GÓRA / DÓŁ    Strona       ZIELONY    Skanuj       '+('ŻÓŁTY    Pobierz okładki       ' if self.cat!=2 else '')+'EXIT    Wróć')
            if not self.rows:
                show('desc','Brak nagrań w tym folderze. Sprawdź udział lub wybierz inny folder w ustawieniach.')
                return
            show('crumb','%d   /   %d'%(self.pos+1,len(self.rows)))
            start=self.pos//5*5
            for i,r in enumerate(self.rows[start:start+5]):
                k=str(i)
                show('frame'+k)
                self['highlight'+k].instance.setBackgroundColor(parseColor(COLORS[self.cat]))
                show('mat'+k)
                if not r['pic']:
                    show('fallback'+k)
                show('caption'+k,r['meta'].get('title') or r['title'])
                if r['pic']:
                    self.decode(i,r['pic'])
            show('desc')
            self.details()

    def details(self):
        # Toggle actual widget visibility so Enigma2 repaints the selected border.
        for slot in range(5):
            border=self['highlight'+str(slot)]
            if slot==self.pos%5:
                border.show()
            else:
                border.hide()
        r=self.rows[self.pos]
        m=r['meta']
        info=m.get('title') or r['title']
        year=(m.get('release_date') or r['year'])[:4]
        if year:
            info+='   •   '+year
        if m.get('vote_average'):
            info+='   •   TMDB  %.1f / 10'%m['vote_average']
        self['desc'].setText(info+'\n'+(m.get('overview') or r['path'])[:190])
        self['crumb'].setText('%d   /   %d'%(self.pos+1,len(self.rows)))

    def paint(self,i,ptr):
        w=self['pic'+str(i)]
        w.instance.setPixmap(ptr.__deref__() if hasattr(ptr,'__deref__') else ptr)
        w.show()
        self['fallback'+str(i)].hide()

    def decode(self,i,path):
        if path in self.posters:
            try:
                self.paint(i,self.posters[path])
                return
            except Exception:
                self.posters.pop(path,None)
        if i in self.decoders:
            return
        gen=self.generation
        def ready(*args):
            if self.dead:
                return
            decoder=self.decoders.pop(i,None)
            if not decoder or self.mode!='grid':
                return
            if gen!=self.generation:
                j=self.pos//5*5+i
                if j<len(self.rows) and self.rows[j]['pic']:
                    self.decode(i,self.rows[j]['pic'])
                return
            try:
                ptr=decoder.getData()
                if ptr is not None:
                    if len(self.posters)>=15:
                        del self.posters[next(iter(self.posters))]
                    self.paint(i,ptr)
                    self.posters[path]=ptr
                    return
            except Exception:
                pass
            self['fallback'+str(i)].show()
        try:
            d=ePicLoad()
            self.decoders[i]=d
            d.PictureData.get().append(ready)
            d.setPara((int(204*self.mvScale),int(306*self.mvScale),1,1,False,1,'#00101115'))
            if d.startDecode(path):
                self.decoders.pop(i,None)
                self['fallback'+str(i)].show()
        except Exception:
            self.decoders.pop(i,None)
            self['fallback'+str(i)].show()

    def navigate(self,step,horiz):
        if self.busy:
            return
        if self.mode=='home':
            self.pos=(self.pos+step)%4
        else:
            grid=self.mode=='grid'
            size=len(self.rows if grid else self.entries)
            jump=(5 if grid else 7) if grid!=horiz else 1
            old=self.pos
            self.pos=max(0,min(size-1,self.pos+step*jump))
            if old==self.pos:
                return
            if grid and old//5==self.pos//5:
                self.details()
                return
        self.render()

    def settings(self):
        if not self.busy:
            self.mode='settings'
            self.pos=self.setting
            self.render()

    def blue(self):
        self.settings()

    def update_offer(self,meta):
        self['status'].setText('Dostępna wersja: '+meta['version'])
        if release.number(meta['version'])<=release.number(release.VERSION):
            self.say('Masz aktualną wersję Martinez Video '+release.VERSION+'.')
            return
        def confirm(yes):
            if yes:
                self.installing=True
                self.run(lambda s,p:release.install(meta),self.updated,'Instalacja trwa. Nie wyłączaj odbiornika.')
        self.session.openWithCallback(confirm,MessageBox,'Zainstalować Martinez Video '+meta['version']+'?\n\n'+str(meta.get('message',''))[:410],type=MessageBox.TYPE_YESNO,default=False)

    def updated(self,message):
        self['status'].setText('Zrestartuj interfejs Enigma2.')
        self.say(message)

    def back(self):
        if self.installing:
            return
        if self.busy:
            self.stop.set()
            self.busy=False
            self.timer.stop()
            self.jobs=queue.Queue()
            self['status'].setText('Anulowano.')
        elif self.mode=='home':
            self.close()
        elif self.mode=='browse' and self.folder:
            self.browse(os.path.dirname(self.folder) if self.folder.count('/')>1 else '')
        elif self.mode=='browse' and self.setting<3:
            self.sources(self.sourcePos)
        elif self.mode in ('browse','sources'):
            self.settings()
        else:
            self.pos=self.cat if self.mode=='grid' else 3
            self.mode='home'
            self.render()

    def select(self):
        if self.busy:
            return
        if self.mode=='home':
            if self.pos==3:
                self.settings()
            else:
                self.cat=self.pos
                if self.paths[self.cat]:
                    self.scan()
                else:
                    self.setting=self.cat
                    self.addFolder()
        elif self.mode=='settings':
            self.setting=self.pos
            if self.pos<3:
                self.sources()
            elif self.pos in (3,5,6):
                self.browse('')
            elif self.pos==7:
                self.run(lambda s,p:release.check(),self.update_offer,'Sprawdzanie aktualizacji…')
            elif self.pos==4:
                self.session.openWithCallback(self.key,VirtualKeyBoard,title='Klucz API v3 TMDB lub token odczytu',text='')
            else:
                self.say('Martinez Video 1.0.0 • OpenPLi 10\n\nTMDB otrzymuje tytuły i lata po potwierdzeniu pobierania. Sekcja Prywatne korzysta tylko z lokalnych plików. Nie zapewnia blokady PIN.\n\nThis product uses the TMDB API but is not endorsed or certified by TMDB.\nwww.themoviedb.org')
        elif self.mode=='sources':
            self.sourcePos=self.pos
            self.edit=self.pos-1 if self.pos else None
            self.browse('')
        elif self.mode=='browse':
            if self.entries[self.pos]=='[ Wybierz ten folder ]':
                self.green()
            else:
                self.browse(self.entries[self.pos])
        elif self.rows:
            path=self.rows[self.pos]['path']
            def play(ok):
                if not ok:
                    self.say('Plik jest niedostępny.')
                    return
                try:
                    from Screens.InfoBar import MoviePlayer
                    ref=eServiceReference(1 if path.lower().endswith('.ts') else 4097,0,path)
                    self.session.open(MoviePlayer,ref)
                except Exception as e:
                    self.say('Błąd odtwarzacza: '+str(e))
            self.run(lambda s,p:os.path.isfile(path),play,'Otwieranie filmu…')

    def sources(self,pos=0):
        self.mode='sources'
        self.pos=min(pos,len(self.paths[self.setting]))
        self.render()

    def addFolder(self):
        self.sourcePos=0
        self.edit=None
        self.browse('')

    def key(self,value):
        if value and value.strip():
            self.save(self.paths,value.strip())

    def save(self,paths,token):
        try:
            lib.write(lib.CONFIG,dict(paths=paths,token=token))
        except OSError:
            self.say('Nie udało się zapisać ustawień.')
            return
        self.paths,self.token=paths,token
        if self.setting<3:
            self.sources(self.sourcePos)
        else:
            self.settings()
        self['status'].setText('Zapisano ustawienia.')

    def red(self):
        if self.busy:
            return
        if self.mode=='sources' and self.pos:
            idx=self.pos-1
            def remove(yes):
                if yes:
                    paths=self.paths[:]
                    paths[self.setting]=paths[self.setting][:]
                    paths[self.setting].pop(idx)
                    self.sourcePos=self.pos
                    self.save(paths,self.token)
            self.session.openWithCallback(remove,MessageBox,'Usunąć z listy?\n'+self.paths[self.setting][idx]+'\nPliki pozostaną na dysku.',type=MessageBox.TYPE_YESNO,default=False)
        elif self.mode=='settings' and self.pos in (3,4):
            self.setting=self.pos
            def clear(yes):
                if yes:
                    paths=self.paths[:]
                    if self.setting==3:
                        paths[3]=''
                    self.save(paths,'' if self.setting==4 else self.token)
            self.session.openWithCallback(clear,MessageBox,'Wyczyścić ustawienie? Pliki pozostaną na dysku.',type=MessageBox.TYPE_YESNO,default=False)

    def transfer(self):
        folder=self.folder
        target=os.path.join(folder,lib.BACKUP)
        if self.setting==5:
            def confirm(yes):
                if yes:
                    def done(path):
                        self.settings()
                        self.say('Zapisano kopię ustawień:\n'+path)
                    self.run(lambda s,p:lib.backup(folder,self.paths,self.token),done,'Zapisywanie kopii…')
            warning='Zapisać ustawienia i zastąpić ewentualną poprzednią kopię?\n'+target
            if self.token:
                warning+='\n\nKopia zawiera klucz TMDB w postaci jawnej. Wybierz prywatny folder.'
            self.session.openWithCallback(confirm,MessageBox,warning,type=MessageBox.TYPE_YESNO,default=False)
        else:
            def preview(result):
                paths,token=result
                def confirm(yes):
                    if yes:
                        self.save(paths,token)
                summary='\n'.join('%s: %d'%(t,len(paths[i])) for i,t in enumerate(CATS[:3]))
                self.session.openWithCallback(confirm,MessageBox,'Zastąpić bieżące ustawienia z pliku?\n'+target+'\n'+summary+'\nOkładki: '+(paths[3] or 'brak')+'\nKlucz TMDB: '+('tak' if token else 'brak'),type=MessageBox.TYPE_YESNO,default=False)
            self.run(lambda s,p:lib.restore(folder),preview,'Sprawdzanie kopii…')

    def browse(self,path):
        def loaded(items):
            self.folder=path
            self.mode='browse'
            self.entries=(['[ Wybierz ten folder ]'] if path else [])+items
            self.pos=0
            self.render()
        self.run(lambda s,p:lib.dirs(path),loaded,'Odczyt folderów…')

    def green(self):
        if self.busy:
            return
        if self.mode=='grid':
            self.scan()
        elif self.mode=='sources':
            self.addFolder()
        elif self.mode=='browse' and self.folder:
            if self.setting in (5,6):
                self.transfer()
                return
            paths=self.paths[:]
            idx=self.setting
            if idx<3:
                paths[idx]=paths[idx][:]
                if self.edit is None:
                    paths[idx].append(self.folder)
                    self.sourcePos=len(paths[idx])
                else:
                    paths[idx][self.edit]=self.folder
            else:
                paths[idx]=self.folder
            def check(s,p):
                lib.validate(paths)
                if idx==3:
                    lib.cache(paths[3])
                return paths
            self.run(check,lambda v:self.save(v,self.token),'Sprawdzanie folderu…')

    def scan(self,msg=''):
        paths,cat=self.paths[:],self.cat
        def loaded(result):
            self.posters.clear()
            self.rows,warning=result
            self.pos=min(self.pos,max(0,len(self.rows)-1)) if self.mode=='grid' else 0
            self.mode='grid'
            self.notice=(msg+' '+warning).strip() or '%d nagrań   •   Foldery: %d'%(len(self.rows),len(paths[cat]))
            self.render()
        self.run(lambda s,p:lib.scan(paths,cat,s,p),loaded,'Skanowanie…')

    def yellow(self):
        if self.busy:
            return
        if self.mode=='browse':
            def typed(v):
                if v and os.path.normpath(v).startswith(('/media/','/mnt/','/hdd/')):
                    self.browse(os.path.normpath(v))
            self.session.openWithCallback(typed,VirtualKeyBoard,title='Ścieżka udziału',text=self.folder or '/media/net/')
        elif self.mode=='grid' and self.cat!=2 and self.rows:
            if not self.paths[3] or not self.token:
                self.say('W ustawieniach wskaż miejsce na okładki i wpisz klucz API TMDB.')
                return
            paths,cat,rows,token=self.paths[:],self.cat,self.rows,self.token
            def confirm(yes):
                if yes:
                    self.run(lambda s,p:lib.download(paths,cat,rows,token,s,p),self.scan,'Pobieranie…')
            self.session.openWithCallback(confirm,MessageBox,'Wysłać do TMDB tytuły i lata nagrań bez okładek?\n\n'+' / '.join(paths[cat])+'\n\nUpewnij się, że nie ma tu prywatnych nagrań.',type=MessageBox.TYPE_YESNO,default=False)

def main(session,**kwargs):
    session.open(Martinez)

def Plugins(**kwargs):
    return [PluginDescriptor(name='Martinez Video',description='Filmy, bajki i prywatne nagrania',where=PluginDescriptor.WHERE_PLUGINMENU,icon='logo.png',fnc=main)]
