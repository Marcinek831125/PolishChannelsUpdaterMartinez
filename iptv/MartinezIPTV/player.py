# -*- coding: utf-8 -*-
import time
import re
from enigma import eTimer, eServiceReference, iPlayableService
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.ServiceEventTracker import ServiceEventTracker
from . import core, view


class MartinezPlayer(Screen):
    def __init__(self,session,cfg,channels,index,event,source=None):
        Screen.__init__(self,session)
        view.skin(self,True)
        self.cfg,self.channels,self.index,self.event = cfg,channels,index,event
        self.source=source
        self.listTimer=eTimer()
        self.listTimer.callback.append(self.refreshList)
        self.browsing=False
        self.back = session.nav.getCurrentlyPlayingServiceReference()
        self.paused,self.failed,self.started = False,False,False
        self.fade=eTimer()
        self.fade.callback.append(self.hide)
        self.startTimer=eTimer()
        self.startTimer.callback.append(self.play)
        self.leaveTimer=eTimer()
        self.leaveTimer.callback.append(self.leave)
        self['actions']=ActionMap(['OkCancelActions','ColorActions','DirectionActions','ChannelSelectBaseActions','InfobarEPGActions'],{
            'cancel':self.cancel,'red':self.cancel,'ok':self.ok,'yellow':self.pause,
            'showEventInfo':self.toggle,'InfoPressed':self.toggle,'IPressed':self.toggle,
            'upRepeated':lambda:self.navigate(-1) if self.browsing else None,
            'downRepeated':lambda:self.navigate(1) if self.browsing else None,
            'chplus':lambda:self.navigate(-view.ROWS),'chminus':lambda:self.navigate(view.ROWS),
            'nextBouquet':lambda:self.navigate(-view.ROWS),'prevBouquet':lambda:self.navigate(view.ROWS),
            'green':self.live,'up':lambda:self.navigate(-1),'down':lambda:self.navigate(1),
            'left':lambda:self.seek(-60),'right':lambda:self.seek(60),'blue':self.play},-2)
        events={iPlayableService.evEOF:self.eof}
        if hasattr(iPlayableService,'evTuneFailed'):
            events[iPlayableService.evTuneFailed]=self.error
        self.tracker=ServiceEventTracker(screen=self,eventmap=events)
        self.onLayoutFinish.append(self.begin)
        self.onClose.append(self.restore)

    def begin(self):
        self.panel(False)
        self.startTimer.start(100,True)

    def panel(self,visible):
        self.browsing=visible
        for key in ('strip','title','info'):
            (self[key].hide if visible else self[key].show)()
        for key in self.quickWidgets:
            (self[key].show if visible else self[key].hide)()
        if visible:
            self.fade.stop()
            self.displayed.clear()
            self.generation=-1
            self.pick=self.index
            self.drawList()
            self.listTimer.start(400,False)
            self.show()
        else:
            self.listTimer.stop()
            self.hide()

    def refreshList(self):
        if self.browsing:
            guide=self.source.snapshot[1] if self.source else None
            if self.guide is not guide or self.minute!=int(time.time())//60:
                self.drawList()
            else:
                view.show_icons(self)

    def drawList(self):
        first=max(0,min(self.pick-view.ROWS//2,len(self.channels)-view.ROWS))
        visible=self.channels[first:first+view.ROWS]
        self.guide=self.source.snapshot[1] if self.source else None
        now=int(time.time())
        self.minute=now//60
        self['quickCount'].setText('%d / %d'%(self.pick+1,len(self.channels)))
        self['quickPick'].move(self.px(46),self.px(131+(self.pick-first)*68))
        view.icons(self,visible,None,self.guide)
        for i in range(view.ROWS):
            k=str(i)
            c=visible[i] if i<len(visible) else None
            active=i+first==self.pick
            playing=i+first==self.index
            name=subtitle=''
            if c:
                name=re.sub(r'^\s*[A-Za-z]{2,3}\s*[:|]\s*','',c.name).strip()
                if playing and self.event:
                    subtitle='Archiwum  ·  '+self.event.title
                elif self.guide:
                    subtitle=next((e.title for e in self.guide.get(c) if e.start<=now<e.stop),'')
                if not subtitle:
                    subtitle='Na żywo' if playing else 'Kanał '+str(first+i+1)
            ink=view.INK if active else view.WHITE
            tint='#154850' if active else view.DIM
            view.put(self['num'+k],str(first+i+1) if c else '',tint)
            view.put(self['initial'+k],None,view.INK if active else view.TEAL)
            view.put(self['c'+k],name if len(name)<=22 else name[:21]+'…',ink)
            view.put(self['now'+k],subtitle if len(subtitle)<=31 else subtitle[:30]+'…',tint)
            view.put(self['playing'+k],'●' if playing else '',view.INK if active else view.TEAL)

    def ok(self):
        if not self.browsing:
            self.panel(True)
            return
        self.panel(False)
        if self.pick!=self.index or self.failed:
            if self.pick!=self.index:
                self.event=None
            self.index=self.pick
            self.play()
        elif self.paused:
            self.info('Pauza   •   Żółty wznawia odtwarzanie')

    def cancel(self):
        if not self.browsing:
            self.leave()
            return
        self.panel(False)
        if self.failed or self.paused:
            self.info('Pauza   •   Żółty wznawia odtwarzanie' if self.paused else '')

    def navigate(self,delta):
        if self.browsing:
            n=len(self.channels)
            self.pick=(self.pick+delta)%n if abs(delta)==1 else max(0,min(n-1,self.pick+delta))
            self.drawList()
        elif abs(delta)==1:
            self.zap(delta)

    def play(self):
        self.startTimer.stop()
        if self.browsing:
            self.panel(False)
        self.leaveTimer.stop()
        c=self.channels[self.index]
        self.paused=self.failed=self.started=False
        self['title'].setText(c.name + ('   /   '+self.event.title if self.event else '   /   Na żywo'))
        try:
            url=core.archive(c,self.event) if self.event else c.url
            ref=eServiceReference(int(self.cfg.player),0,url)
            ref.setName(c.name if not self.event else self.event.title)
            self.session.nav.stopService()
            result=self.session.nav.playService(ref)
            self.started=True
            self.since=time.monotonic()
            if result:
                self.error()
            else:
                self.info()
        except core.Problem as exc:
            self.failed=True
            self.info(str(exc))
        except Exception:
            self.error()

    def info(self,message=''):
        if self.browsing:
            return
        self.fade.stop()
        if self.failed and not message:
            message='Nie udało się odtworzyć. Niebieski ponawia próbę. EXIT wraca do listy.'
        if not message:
            if self.event:
                message='OK  kanały    •    Lewo / prawo  ±1 min    •    Żółty  pauza    •    Zielony  na żywo    •    EXIT  EPG'
            else:
                message='OK  lista kanałów     •     Góra / dół  zmiana kanału     •     INFO  pasek     •     EXIT  do EPG'
        self['info'].setText(message)
        self.show()
        if not self.failed and not self.paused:
            self.fade.start(4500,True)

    def toggle(self):
        if self.browsing:
            return
        if self.shown:
            self.fade.stop()
            self.hide()
        else:
            self.info()

    def error(self):
        self.leaveTimer.stop()
        self.failed=True
        self.info()

    def eof(self):
        if self.started and not self.failed:
            if not self.event or time.monotonic()-self.since<4:
                self.error()
            else:
                self.leaveTimer.start(150,True)

    def live(self):
        if self.browsing:
            self.index=self.pick
        self.event=None
        self.play()

    def zap(self,delta):
        if self.event:
            self.info()
            return
        self.index=(self.index+delta)%len(self.channels)
        self.play()

    def pause(self):
        if self.browsing:
            return
        if not self.event:
            self.info()
            return
        try:
            p=self.session.nav.getCurrentService().pause()
            if p is None or (p.unpause() if self.paused else p.pause()):
                raise ValueError()
            self.paused=not self.paused
            self.info('Pauza   •   Żółty wznawia odtwarzanie' if self.paused else '')
        except Exception:
            self.info('Ten odtwarzacz nie obsługuje pauzy.')

    def seek(self,seconds):
        if self.browsing:
            self.navigate(-view.ROWS if seconds<0 else view.ROWS)
            return
        if not self.event:
            self.info()
            return
        try:
            s=self.session.nav.getCurrentService().seek()
            if not s or not s.isCurrentlySeekable() or s.seekRelative(1 if seconds>0 else -1,abs(seconds)*90000):
                raise ValueError()
            self.info('Przesunięcie o %d s'%seconds)
        except Exception:
            self.info('Ten strumień nie obsługuje przewijania.')

    def leave(self):
        self.close(self.channels[self.index])

    def restore(self):
        self.listTimer.stop()
        self.started=False
        self.fade.stop()
        self.leaveTimer.stop()
        self.startTimer.stop()
        self.session.nav.stopService()
        if self.back is not None:
            self.session.nav.playService(self.back)
