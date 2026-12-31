"""Martinez Aurora: local InfoBar override. No plugin code runs inside the skin."""
import hashlib
import os
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path('/etc/enigma2')
ART = Path(__file__).resolve().parent / 'art'
TAG = b'<!-- Martinez Aurora v1 '


def layout(width):
    if width not in (1280, 1920):
        raise ValueError('Aurora wymaga interfejsu 1280×720 lub 1920×1080.')
    def pair(x, y):
        return '%d,%d' % (round(x*width/1280), round(y*width/1280))
    skin = ET.Element('skin')
    bar = ET.SubElement(skin, 'screen', name='InfoBar', flags='wfNoBorder',
                        position=pair(0,504), size=pair(1280,200), backgroundColor='#ff000000')
    bg = ART / ('fhd' if width == 1920 else 'hd') / 'aurora.png'
    if not bg.is_file():
        raise ValueError('Brak grafiki Aurora. Zainstaluj ponownie wtyczkę.')
    ET.SubElement(bar,'ePixmap',position='0,0',size=pair(1280,200),pixmap=str(bg),alphatest='blend',zPosition='0')
    def item(source,x,y,w,h,sz,chain=(),align='left',render='Label',**extra):
        attrs = dict(position=pair(x,y),size=pair(w,h),zPosition='3')
        if sz:
            attrs.update(font='Regular;%d' % round(sz*width/1280),halign=align,valign='center',
                         foregroundColor='#f6fbff',transparent='1',noWrap='1')
        if source:
            attrs.update(source=source,render=render)
        obj = ET.SubElement(bar,'widget' if source else 'eLabel',**attrs,**extra)
        for converter, token in chain:
            ET.SubElement(obj,'convert',type=converter).text=token
    svc='session.CurrentService'
    now='session.Event_Now'
    nxt='session.Event_Next'
    clock=('ClockToText','Format:%H:%M')
    item(svc,38,24,180,36,29,[('ServiceName','Number')],'center')
    item(svc,48,61,160,79,0,[('ServiceName','Reference')],render='Picon',scale='1',transparent='1')
    item(svc,36,141,184,30,18,[('ServiceName','Name')],'center')
    item(now,262,23,121,54,36,[('EventTime','StartTime'),clock])
    item(now,388,23,688,54,36,[('EventName','Name')])
    item('global.CurrentTime',1100,23,155,54,38,[clock],'center')
    item(now,264,90,600,14,0,[('EventTime','Progress')],render='Progress',borderWidth='0',
         foregroundColor='#00eddf',backgroundColor='#335275')
    item(now,878,75,204,44,23,[('EventTime','Remaining'),('RemainingToText','Default')],'right')
    item(nxt,262,124,104,48,28,[('EventTime','StartTime'),clock])
    item(nxt,370,124,476,48,28,[('EventName','Name')])
    item(svc,854,127,70,42,21,[('ServiceInfo','VideoWidth')],'right')
    item(None,926,127,22,42,19,text='×',align='center')
    item(svc,950,127,68,42,21,[('ServiceInfo','VideoHeight')])
    item(None,1020,127,60,42,21,text='SNR')
    item('session.FrontendStatus',1080,127,100,42,21,[('FrontendInfo','SNR')],'center')
    item('session.FrontendStatus',1184,142,58,12,0,[('FrontendInfo','SNR')],render='Progress',
         borderWidth='0',foregroundColor='#00eddf',backgroundColor='#335275')
    body=ET.tostring(skin,encoding='utf-8')
    return TAG + hashlib.sha256(body).hexdigest().encode() + b' -->\n' + body


def owned(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        return False
    line, _, body = path.read_bytes().partition(b'\n')
    return line == TAG + hashlib.sha256(body).hexdigest().encode() + b' -->'


def target():
    from Components.config import config
    folder=os.path.dirname(config.skin.primary_skin.value)
    if '/' in folder or not folder:
        return ROOT/'skin_user.xml'
    return ROOT/('skin_user_%s.xml' % folder)


def active():
    return owned(target())


def apply(enable):
    path=target()
    exists=os.path.lexists(path)
    if exists and not owned(path):
        raise ValueError('Zachowano istniejący plik użytkownika %s. Nie zmieniono paska.' % path)
    if not enable:
        if exists:
            path.unlink()
        return
    from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
    from enigma import getDesktop
    for name in {path.name,'skin_user.xml'}:
        other=resolveFilename(SCOPE_CURRENT_SKIN,name)
        if other and os.path.isfile(other) and Path(other)!=path:
            raise ValueError('Wykryto własne ustawienia %s. Nie zmieniono paska.' % other)
    size=getDesktop(0).size()
    if (size.width(),size.height()) not in ((1280,720),(1920,1080)):
        raise ValueError('Aurora obsługuje interfejs HD i Full HD.')
    data=layout(size.width())
    ET.fromstring(data)
    with tempfile.NamedTemporaryFile(dir=str(ROOT),delete=False) as out:
        tmp=Path(out.name)
        try:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            tmp.chmod(0o644)
            if exists and owned(path):
                os.replace(tmp,path)
            else:
                os.link(tmp,path)
        finally:
            if tmp.exists():
                tmp.unlink()
