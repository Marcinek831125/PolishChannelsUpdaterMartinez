# -*- coding: utf-8 -*-
import datetime as dt
import os
import re
import threading
import time
from enigma import eTimer
from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Components.ActionMap import ActionMap
from . import core, feed, view, updates
from .player import MartinezPlayer

DAYS=('Poniedziałek','Wtorek','Środa','Czwartek','Piątek','Sobota','Niedziela')


def short(s,n):
    s=' '.join(s.split())
    return s if len(s)<=n else s[:n-1]+'…'


def hm(t):
    return time.strftime('%H:%M',time.localtime(t))


def span(c):
    return '%d dni'%c.days if c.days>1 else '1 dzień' if c.days else 'brak'


class MartinezIPTV(Screen):
    def __init__(self,session,watching=None):
        Screen.__init__(self,session)
        self.watching=watching
        view.skin(self,preview=watching is not None)
        self.cfg=core.Settings('','','4097')
        self.source=self.snap=None
        self.channels=[]
        self.list=[]
        self.events=[]
        self.day=dt.date.today()
        self.ci=self.ei=0
        self.focus=False
        self.group=None
        self.query=''
        self.updating=False
        self.result=None
        self.minute=None
        self.timer=eTimer()
        self.timer.callback.append(self.tick)
        self['actions']=ActionMap(['OkCancelActions','DirectionActions','ColorActions','MenuActions','ChannelSelectBaseActions'],{
            'ok':self.select,'cancel':self.back,'up':lambda:self.step(-1),'down':lambda:self.step(1),
            'upRepeated':lambda:self.step(-1),'downRepeated':lambda:self.step(1),
            'chplus':lambda:self.step(-view.ROWS),'chminus':lambda:self.step(view.ROWS),
            'nextBouquet':lambda:self.step(-view.ROWS),'prevBouquet':lambda:self.step(view.ROWS),
            'left':lambda:self.side(-1),'right':lambda:self.side(1),
            'red':self.groups,'green':self.live,'yellow':self.find,'blue':self.setup,'menu':self.setup},-2)
        self.onLayoutFinish.append(self.start)
        self.onClose.append(self.timer.stop)

    def start(self):
        if self.watching is not None:
            player=self.watching
            self.cfg=player.cfg
            self.source=player.source
            self.group=player.group
            self.snap=self.source.snapshot if self.source else (player.channels,None)
            self.channels=self.snap[0] or player.channels
            self.filter(player.channels[player.index])
            self.tick()
            self.timer.start(600,False)
            return
        try:
            self.cfg=core.settings()
        except (OSError,UnicodeError):
            self['status'].setText('Sprawdź kodowanie pliku ustawień (UTF-8).')
        self.connect()
        self.timer.start(600,False)

    def connect(self,force=False):
        if self.cfg.playlist:
            self.source=feed.obtain(self.cfg,force)
            if self.source.last and self.group is None:
                self.group=self.source.last.group
        self.tick()
        self.draw()

    def tick(self):
        if self.watching is not None and not self.updating:
            self.preview_status()
        view.show_icons(self)
        if self.updating and self.result is not None and self.execing:
            self.update_result()
            return
        now=int(time.time())
        if self.source:
            src=self.source
            if time.monotonic()>=src.next:
                src.refresh()
            if self.watching is None:
                self['status'].setText(src.status)
            if self.snap is not src.snapshot:
                self.snap=src.snapshot
                old=self.current()
                self.channels=self.snap[0]
                if self.channels and self.group is None:
                    self.group=self.channels[0].group
                self.filter(old or src.last,True)
        if self.updating:
            self['status'].setText(self.checkLabel)
        elif not self.source and self.watching is None:
            self['status'].setText('Pierwsze uruchomienie')
        if self.minute!=now//60:
            self.minute=now//60
            self['clock'].setText(hm(now))
            if not self.focus:
                self.day=dt.date.today()
                self.load_day()
            self.draw()

    def preview_status(self):
        p=self.watching
        name=p.channels[p.index].name
        mode=('Koniec nagrania' if p.ended else 'Brak sygnału' if p.failed else
              'Pauza' if p.paused else 'Archiwum' if p.event else 'Na żywo')
        self['status'].setText('%s    •    %s    /    EXIT   Powrót do obrazu'%(mode,short(name,27)))

    def watching_selected(self):
        if self.watching is None or not self.current() or self.cfg!=self.watching.cfg:
            return False
        c=self.current()
        other=self.watching.channels[self.watching.index]
        return (c.name,c.ident)==(other.name,other.ident)

    def message(self,s):
        self.session.open(MessageBox,s,type=MessageBox.TYPE_INFO)

    def current(self):
        return self.list[self.ci] if self.list else None

    def filter(self,old=None,keep=False):
        if self.group and not any(c.group==self.group for c in self.channels):
            self.group=None
        q=core.norm(self.query)
        self.list=[c for c in self.channels if (not self.group or self.group==c.group) and q in core.norm(c.name)]
        self.ci=next((i for i,c in enumerate(self.list) if old and (c.name,c.ident)==(old.name,old.ident)),0)
        if not keep or not self.list:
            self.focus=False
            self.day=dt.date.today()
        self.load_day(keep)
        self.draw()

    def guide(self):
        c=self.current()
        return self.snap[1].get(c) if c and self.snap and self.snap[1] else []

    def load_day(self,keep=False):
        ref=self.events[self.ei].start if keep and self.events and self.focus else None
        self.events=core.day_events(self.guide(),self.day)
        now=int(time.time())
        self.ei=next((i for i,e in enumerate(self.events) if e.stop>now),max(0,len(self.events)-1))
        if ref is not None:
            self.ei=next((i for i,e in enumerate(self.events) if e.start==ref),self.ei)

    @staticmethod
    def move(idx,delta,count):
        return (idx+delta)%count if abs(delta)==1 else max(0,min(count-1,idx+delta))

    def step(self,delta):
        if self.focus:
            if self.events:
                self.ei=self.move(self.ei,delta,len(self.events))
        elif self.list:
            self.ci=self.move(self.ci,delta,len(self.list))
            self.load_day()
        self.draw()

    def side(self,delta):
        if not self.list:
            return
        if not self.focus:
            self.focus=True
            if delta>0:
                self.draw()
                return
        target=self.day+dt.timedelta(days=delta)
        if abs((target-dt.date.today()).days)>31:
            return
        events=self.guide()
        if events:
            first=dt.date.fromtimestamp(events[0].start)
            last=dt.date.fromtimestamp(events[-1].stop-1)
            if target<min(first,dt.date.today()) or target>max(last,dt.date.today()):
                self.message('Brak dalszych dni w pobranym EPG.')
                return
        elif abs((target-dt.date.today()).days)>max(1,self.current().days):
            return
        self.day=target
        self.load_day()
        if target<dt.date.today():
            self.ei=next((i for i,e in enumerate(self.events) if dt.datetime.fromtimestamp(e.start).hour>=18),0)
        self.draw()

    def back(self):
        if self.updating:
            return
        if self.focus:
            self.focus=False
            self.day=dt.date.today()
            self.load_day()
            self.draw()
        elif self.query:
            self.query=''
            self.filter(self.current())
        elif self.watching is not None:
            self.close(None)
        else:
            if self.source:
                self.source.last=self.current()
            self.close()

    def select(self):
        if not self.cfg.playlist:
            self.setup()
        elif not self.focus:
            if self.watching_selected() and not (self.watching.failed or self.watching.ended):
                self.close(None)
            else:
                self.live()
        elif self.events:
            ev=self.events[self.ei]
            if ev.start>time.time():
                self.message('Emisja rozpocznie się o %s.'%hm(ev.start))
            elif not self.current().days and ev.stop>time.time():
                self.live()
            else:
                self.play(ev)
        elif self.list:
            self.manual()

    def live(self):
        if self.list:
            self.play(None)

    def play(self,event):
        if event:
            try:
                core.archive(self.current(),event)
            except core.Problem as exc:
                self.message(str(exc))
                return
        channels=self.list
        index=self.ci
        if self.query:
            channels=[c for c in self.channels if not self.group or c.group==self.group]
            index=channels.index(self.current())
        if self.watching is not None:
            self.close((self.cfg,channels,index,event,self.source,self.group))
            return
        self.session.openWithCallback(self.returned,MartinezPlayer,self.cfg,channels,index,event,self.source,self.group)

    def returned(self,c=None,new_cfg=None):
        if new_cfg is not None:
            self.reset(new_cfg)
            return
        self.tick()
        if c and c!=self.current():
            if self.group and self.group!=c.group:
                self.group=c.group
            self.query=''
            self.filter(c)
        else:
            self.draw()

    def groups(self):
        if not self.channels:
            return
        names=list(dict.fromkeys(c.group for c in self.channels))
        choices=[('Wszystkie kanały','')]+[(name,name) for name in names]
        def chosen(item):
            if item:
                self.group=item[1]
                self.query=''
                self.filter()
        self.session.openWithCallback(chosen,ChoiceBox,title='Grupy kanałów',list=choices)

    def keyboard(self,title,text,callback):
        self.session.openWithCallback(callback,VirtualKeyBoard,title=title,text=text)

    def find(self):
        if self.focus:
            def select_event(s):
                if not s:
                    return
                result=[('%s   %s   %s'%(dt.date.fromtimestamp(e.start).strftime('%d.%m'),hm(e.start),short(e.title,46)),e)
                        for e in reversed(self.guide()) if core.norm(s) in core.norm(e.title) and e.start<=time.time()]
                if not result:
                    self.message('Brak takiej emisji w pobranym EPG tego kanału.')
                    return
                def go(item):
                    if item:
                        self.day=dt.date.fromtimestamp(item[1].start)
                        self.load_day()
                        self.ei=next((i for i,e in enumerate(self.events) if e.start==item[1].start),0)
                        self.draw()
                self.session.openWithCallback(go,ChoiceBox,title='Wybierz emisję',list=result[:250])
            self.keyboard('Szukaj audycji na tym kanale we wszystkich pobranych dniach','',select_event)
        elif self.channels:
            def search(s):
                if s is not None:
                    self.query=s.strip()
                    self.filter()
            self.keyboard('Nazwa kanału w wybranej grupie',self.query,search)

    def manual(self):
        c=self.current()
        if not c:
            return
        if not c.days:
            self.message('Ten kanał nie ma archiwum.')
            return
        def go(s):
            if not s:
                return
            try:
                t=dt.datetime.strptime(self.day.strftime('%Y%m%d')+' '+s.strip().replace(':',''),'%Y%m%d %H%M')
                start=int(t.timestamp())
            except (ValueError,OverflowError):
                self.message('Wpisz godzinę w formacie 1830.')
                return
            self.play(core.Event(start,start+3600,c.name,''))
        self.keyboard('Archiwum %s • godzina, np. 1830 • do 60 minut'%self.day.strftime('%d.%m'),'',go)

    def setup(self):
        items=[('Wpisz link do listy M3U / M3U8','list'),('Wpisz osobny link EPG (XMLTV)','epg'),
               ('Automatyczne EPG z listy (TV.TEAM do 7 dni)','auto'),
               ('TV.TEAM • lżejsze EPG, 3 dni wstecz','light'),
               ('Odśwież listę i EPG teraz','reload'),('Odtwarzacz • '+self.cfg.player,'player'),
               ('Sprawdź aktualizacje • '+updates.VERSION,'update')]
        if os.path.isfile(core.LOCAL):
            items.append(('Użyj lokalnej listy martinez.m3u','local'))
        if self.current() and self.current().days:
            items.append(('Odtwórz od godziny • '+self.day.strftime('%d.%m'),'manual'))
        self.session.openWithCallback(self.configure,ChoiceBox,title='Martinez IPTV  '+updates.VERSION,list=items)

    def configure(self,item):
        if not item:
            return
        op=item[1]
        if op=='update':
            self.update()
        elif op=='reload':
            self.start_reload()
        elif op=='manual':
            self.manual()
        elif op=='player':
            choices=[('4097 • systemowy GStreamer','4097'),('5001 • gstplayer (jeśli zainstalowany)','5001'),
                     ('5002 • exteplayer3 (jeśli zainstalowany)','5002')]
            self.session.openWithCallback(lambda x:self.change(player=x[1]) if x else None,ChoiceBox,title='Odtwarzacz',list=choices)
        elif op=='list':
            self.keyboard('Pełny adres listy M3U • wpisz nowy link','',lambda s:self.change(playlist=s.strip()) if s else None)
        elif op=='epg':
            self.keyboard('Pełny adres XMLTV lub XMLTV.GZ','',lambda s:self.change(guide=s.strip()) if s else None)
        elif op=='local':
            self.change(playlist=core.LOCAL)
        else:
            self.change(guide='' if op=='auto' else 'https://epg.team/3.1.xml.gz')

    def start_reload(self):
        try:
            cfg=core.settings()
        except (OSError,UnicodeError):
            self.message('Nie można odczytać pliku ustawień.')
            return
        if cfg!=self.cfg:
            self.reset(cfg)
        else:
            self.connect(True)

    def change(self,**changes):
        cfg=self.cfg._replace(**changes)
        if not cfg.playlist:
            self.cfg=cfg
            self.message('Wpisz też link do listy M3U, aby zapisać ustawienia.')
            return
        try:
            core.save(cfg)
        except (core.Problem,OSError,UnicodeError) as exc:
            self.message(core.explain(exc))
            return
        self.reset(cfg)

    def reset(self,cfg):
        if self.watching is not None:
            self.close(cfg)
            return
        self.cfg=cfg
        self.source=self.snap=None
        self.group=None
        self.query=''
        self.channels=[]
        self.filter()
        self.connect(True)

    def update(self,meta=None):
        if self.updating:
            return
        self.updating=True
        self.checkLabel='Instalowanie aktualizacji…' if meta else 'Sprawdzanie wersji na GitHubie…'
        self['status'].setText(self.checkLabel)
        self['actions'].setEnabled(False)
        def run():
            try:
                self.result=updates.install(meta) if meta else updates.check()
            except updates.UpdateError as exc:
                self.result=str(exc)
            except Exception:
                self.result='Nie udało się wykonać aktualizacji. Sprawdź połączenie z GitHubem i dostępność opkg.'
        threading.Thread(target=run,daemon=True).start()

    def update_result(self):
        result=self.result
        self['actions'].setEnabled(True)
        self.updating=False
        self.result=None
        self['status'].setText(self.source.status if self.source else 'Pierwsze uruchomienie')
        if isinstance(result,dict):
            if updates.number(result['version'])<=updates.number(updates.VERSION):
                self.message('Masz aktualną wersję Martinez IPTV '+updates.VERSION+'.')
            else:
                prompt='Martinez IPTV   '+updates.VERSION+'  →  '+result['version']+'\n\n'+str(result.get('message',''))[:450]+'\n\nZainstalować aktualizację?'
                self.session.openWithCallback(lambda yes:self.update(result) if yes else None,MessageBox,prompt,
                                              type=MessageBox.TYPE_YESNO,default=False)
        else:
            self.message(result)

    def draw(self):
        now=int(time.time())
        c=self.current()
        today=dt.date.today()
        delta=(self.day-today).days
        date={-1:'Wczoraj',0:'Dzisiaj',1:'Jutro'}.get(delta,DAYS[self.day.weekday()])
        group=re.sub(r'^\d+\.\s*','',self.group or 'Wszystkie kanały')
        if group.casefold()=='poland':
            group='Polska'
        self['section'].setText(short('Szukaj: '+self.query if self.query else group,19))
        self['count'].setText('%d / %d'%(self.ci+1,len(self.list)) if c else '')
        self['day'].setText('%s   /   %s'%(date,self.day.strftime('%d.%m.%Y')))
        self['range'].setText(('Archiwum '+span(c) if c.days else 'Bez archiwum') if c else 'Archiwum')
        self['yellow'].setText('Szukaj audycji' if self.focus else 'Szukaj kanału')
        self['help'].setText('Lewo / prawo   Zmień dzień     EXIT   Lista' if self.focus else 'Lewo   Wczoraj     Prawo   Program TV')
        def page(index,items):
            return max(0,min(index-view.ROWS//2,len(items)-view.ROWS))
        cs=page(self.ci,self.list)
        es=page(self.ei,self.events)
        view.cursor(self,'chan',self.ci-cs if c else -1,not self.focus)
        view.cursor(self,'prog',self.ei-es if self.events else -1,self.focus)
        visible=self.list[cs:cs+view.ROWS]
        guide=self.snap[1] if self.snap else None
        view.icons(self,visible,c,guide)
        def clean(s):
            return re.sub(r'^\s*[A-Za-z]{2,3}\s*[:|]\s*','',s).strip()
        for i in range(view.ROWS):
            ci,ei=cs+i,es+i
            key=str(i)
            sel=ci==self.ci and not self.focus
            name=short(clean(visible[i].name),22) if i<len(visible) else ''
            view.put(self['num'+key],str(ci+1) if name else '',view.INK if sel else view.DIM)
            view.put(self['c'+key],name,view.INK if sel else view.WHITE)
            view.put(self['initial'+key],None,view.INK if sel else view.TEAL)
            label=mark=stamp=''
            tint=view.DIM
            if ei<len(self.events):
                e=self.events[ei]
                label=short(e.title,42)
                stamp=hm(e.start)
                if e.start<=now<e.stop:
                    mark,tint='NA ŻYWO','#FF938D'
                elif c.days and now-c.days*core.DAY<=e.start<now:
                    mark,tint='ARCHIWUM',view.TEAL
                elif e.start>now:
                    mark='PÓŹNIEJ'
            sel=ei==self.ei and self.focus
            view.put(self['time'+key],stamp,view.INK if sel else view.DIM)
            view.put(self['e'+key],label,view.INK if sel else view.WHITE)
            view.put(self['tag'+key],mark,view.INK if sel else tint)
        meta=action=duration=''
        self['welcome'].hide()
        if not self.cfg.playlist:
            self['welcome'].show()
            self['help'].setText('OK   Wybierz źródło     EXIT   Zamknij')
            title='Wolisz wkleić link na komputerze?'
            meta='MARTINEZ IPTV   /   '+updates.VERSION
            desc='Wklej adres w pierwszym wierszu pliku tekstowego i prześlij go na dekoder do '+core.CONFIG
            action='M3U / M3U8'
            duration='XMLTV / GZ'
            self['status'].setText('Pierwsze uruchomienie')
        elif not c:
            title='Brak wyników' if self.query else 'Lista kanałów'
            desc='EXIT usuwa filtr wyszukiwania.' if self.query else 'Niebieski przycisk otwiera ustawienia źródła i odświeżanie.'
        elif self.events:
            e=self.events[self.ei]
            title=short(e.title,52)
            meta='%s    /    %s    /    %s – %s'%(short(clean(c.name),26),self.day.strftime('%d.%m'),hm(e.start),hm(e.stop))
            duration='%d min'%max(1,(e.stop-e.start)//60)
            if not self.focus:
                action='OK   Na żywo'
            elif e.start>now:
                action='Wkrótce'
            elif c.days and now-c.days*core.DAY<=e.start:
                action='OK   Od początku' if e.stop>now else 'OK   Odtwórz'
            else:
                action='OK   Na żywo' if e.stop>now else 'Brak nagrania'
            desc=short(e.desc,148) or 'Brak opisu audycji.'
        else:
            title=clean(c.name)
            desc='Brak audycji na ten dzień. Zielony włącza kanał na żywo.'
            if c.days:
                desc+=' Możesz wybrać godzinę w ustawieniach.'
            if self.snap and not self.snap[1]:
                desc='Po załadowaniu EPG pojawi się program dnia. Zielony włącza kanał na żywo.'
            action='OK   Na żywo' if not self.focus else ('OK   Godzina' if c.days else '')
        if self.watching is not None and not self.focus and self.watching_selected() and not (self.watching.failed or self.watching.ended):
            action='OK   Pełny ekran'
        if self.hasVideo:
            title=short(title,47)
            desc=short(desc,137)
            if duration:
                meta+='    /    '+duration
        else:
            self['duration'].setText(duration)
        for k,v in [('title',title),('desc',desc),('action',action),('meta',meta)]:
            self[k].setText(v)


def main(session,**kwargs):
    session.open(MartinezIPTV)


def Plugins(**kwargs):
    return [PluginDescriptor(name='Martinez IPTV',description='Telewizja na żywo, EPG i archiwum',
                             where=PluginDescriptor.WHERE_PLUGINMENU,icon='plugin.png',fnc=main)]
