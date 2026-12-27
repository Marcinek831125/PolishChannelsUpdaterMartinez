# -*- coding: utf-8 -*-
import time
from enigma import eTimer, eServiceReference, iPlayableService
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.ServiceEventTracker import ServiceEventTracker
from . import core, view


class MartinezPlayer(Screen):
    def __init__(self,session,cfg,channels,index,event,source=None,group=None):
        Screen.__init__(self,session)
        view.skin(self,True)
        self.cfg,self.channels,self.index,self.event = cfg,channels,index,event
        self.source=source
        self.group=channels[index].group if group is None else group
        self.ended=False
        self.browsing=False
        self.back = session.nav.getCurrentlyPlayingServiceReference()
        self.paused,self.failed,self.started = False,False,False
        self.fade=eTimer()
        self.fade.callback.append(self.hide)
        self.startTimer=eTimer()
        self.startTimer.callback.append(self.play)
        self.leaveTimer=eTimer()
        self.leaveTimer.callback.append(self.leave)
        self['actions']=ActionMap(['OkCancelActions','ColorActions','DirectionActions','InfobarEPGActions'],{
            'cancel':self.leave,'red':self.leave,'ok':self.ok,'yellow':self.pause,
            'showEventInfo':self.toggle,'InfoPressed':self.toggle,'IPressed':self.toggle,
            'green':self.live,'up':lambda:self.zap(-1),'down':lambda:self.zap(1),
            'left':lambda:self.seek(-60),'right':lambda:self.seek(60),'blue':self.play},-2)
        events={iPlayableService.evEOF:self.eof}
        if hasattr(iPlayableService,'evTuneFailed'):
            events[iPlayableService.evTuneFailed]=self.error
        self.tracker=ServiceEventTracker(screen=self,eventmap=events)
        self.onLayoutFinish.append(self.begin)
        self.onClose.append(self.restore)

    def begin(self):
        self.startTimer.start(100,True)

    def ok(self):
        if self.browsing or not self.started and not self.failed:
            return
        from .plugin import MartinezIPTV
        self.fade.stop()
        self.leaveTimer.stop()
        self.hide()
        self.browsing=True
        try:
            self.session.openWithCallback(self.from_guide,MartinezIPTV,self)
        except Exception as exc:
            self.browsing=False
            self.info('Nie można otworzyć EPG (%s). EXIT wraca do listy.'%type(exc).__name__)

    def from_guide(self,choice=None):
        self.browsing=False
        if isinstance(choice,core.Settings):
            self.close(self.channels[self.index],choice)
            return
        if choice is not None:
            cfg,channels,index,event,source,group=choice
            current=self.channels[self.index]
            target=channels[index]
            same=(target.name,target.ident)==(current.name,current.ident) and self.cfg==cfg
            self.cfg,self.channels,self.index,self.source,self.group=cfg,channels,index,source,group
            if self.failed or self.ended or not same or event!=self.event:
                self.event=event
                self.play()
                return
        if self.ended:
            self.leaveTimer.start(100,True)
        elif self.failed:
            self.info()
        elif self.paused:
            self.info('Pauza   •   Żółty wznawia odtwarzanie')
        else:
            self.hide()

    def play(self):
        self.startTimer.stop()
        self.ended=False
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
                message='OK  kanały i EPG     •     Góra / dół  zmiana kanału     •     INFO  pasek     •     EXIT  do EPG'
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
                self.ended=True
                if not self.browsing:
                    self.leaveTimer.start(150,True)

    def live(self):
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
        self.started=False
        self.fade.stop()
        self.leaveTimer.stop()
        self.startTimer.stop()
        self.session.nav.stopService()
        if self.back is not None:
            self.session.nav.playService(self.back)
