# -*- coding: utf-8 -*-
import os
import re
from Components.Label import Label
from Components.Pixmap import Pixmap
from enigma import getDesktop
from . import picons

BG='#070A0E'
TEAL='#56E6D0'
INK='#062330'
DIM='#A7B9CE'
WHITE='#F2F7FC'
ROWS=7


def skin(screen,player=False,preview=False):
    desk=getDesktop(0).size()
    scale=min(desk.width()/1280.,desk.height()/720.)
    def n(v):
        return int(v*scale+0.5)
    screen.px=n
    def pos(x,y,w,h):
        return 'position="%d,%d" size="%d,%d"'%(n(x),n(y),n(x+w)-n(x),n(y+h)-n(y))
    xml=['<screen name="%s" position="center,center" size="%d,%d" flags="wfNoBorder" backgroundColor="%s">'%
         (screen.__class__.__name__,n(1280),n(720),'#FF000000' if player else BG)]
    def label(key,x,y,w,h,font,fg=WHITE,align='left',value='',wrap=False):
        screen[key]=Label(value)
        xml.append('<widget name="%s" %s zPosition="5" font="Regular;%d" halign="%s" valign="center" foregroundColor="%s" transparent="1" noWrap="%d"/>' %
                  (key,pos(x,y,w,h),max(8,n(font)),align,fg,int(not wrap)))
    def image(key,x,y,w,h,z=1,asset=None):
        screen[key]=Pixmap()
        if asset:
            filename=asset+('_fhd.png' if scale>1 else '.png')
            file=os.path.join(os.path.dirname(os.path.abspath(__file__)),filename)
            extra='pixmap="%s" scale="1"'%file
        else:
            extra='scale="1" scaleFlags="scaleCenter"'
        xml.append('<widget name="%s" %s zPosition="%d" alphatest="blend" transparent="1" %s/>'%
                   (key,pos(x,y,w,h),z,extra))
    if player:
        image('strip',40,536,1200,144,1,'osd')
        label('station',94,546,744,28,19,TEAL)
        label('timing',846,546,360,28,18,DIM,'right')
        label('title',93,574,1112,39,27,WHITE)
        label('info',94,614,1110,54,19,'#CBDCEB',wrap=True)
    else:
        image('background',0,0,1280,720,0,'screen')
        image('logo',30,16,64,50,1,'logo')
        label('status',350,15,747,52,17,DIM,'right',wrap=True)
        label('clock',1123,14,121,54,34,WHITE,'right')
        label('section',92,90,241,43,22)
        label('count',337,90,107,43,17,DIM,'right')
        label('day',545,90,462,43,22)
        label('range',1058,90,181,43,17,TEAL)
        for tag,x,width in [('chan',40,420),('prog',492,748)]:
            for typ in ('sel','dim'):
                image(tag+typ,x,145,width,50,2,tag+typ)
        for i in range(ROWS):
            k=str(i)
            y=145+i*52
            label('num'+k,44,y,51,50,16,DIM,'center')
            image('pic'+k,100,y+3,72,44,4)
            label('initial'+k,100,y,72,50,16,TEAL,'center')
            label('c'+k,184,y,264,50,20)
            label('time'+k,503,y,83,50,19,DIM,'center')
            label('e'+k,605,y,505,50,20)
            label('tag'+k,1115,y,113,50,15,TEAL,'center')
        image('hero',46,543,120,100,4)
        label('initialHero',46,543,120,100,25,TEAL,'center')
        screen.hasVideo=False
        if preview:
            try:
                from Components.VideoWindow import VideoWindow
                screen['preview']=VideoWindow(decoder=0,fb_width=desk.width(),fb_height=desk.height())
                screen.hasVideo=True
            except (ImportError,AttributeError,TypeError):
                pass
        if screen.hasVideo:
            # The decoder plane sits behind the OSD. Clear an opaque widget's area
            # to fully transparent black so the underlying screen bitmap is cut out.
            xml.append('<widget name="preview" %s zPosition="9" backgroundColor="#FF000000" transparent="0"/>'%pos(992,524,256,144))
            label('meta',206,539,555,25,16,TEAL)
            label('action',763,539,211,25,16,TEAL,'right')
            label('title',205,564,765,36,25)
            label('desc',206,601,760,47,17,'#CCDBE9',wrap=True)
        else:
            label('meta',206,539,824,25,16,TEAL)
            label('title',205,564,830,36,26)
            label('desc',206,601,822,47,17,'#CCDBE9',wrap=True)
            label('action',1048,554,183,45,21,TEAL,'center')
            label('duration',1048,599,183,32,17,WHITE,'center')
        for k,x,w,value in [('red',62,115,'Grupy'),('green',217,126,'Na żywo'),
                            ('yellow',387,208,'Szukaj kanału'),('blue',637,162,'Ustawienia')]:
            label(k,x,666,w,42,18,WHITE,value=value)
        label('help',812,666,430,42,17,DIM,align='right')
        image('welcome',30,80,1220,444,8,'welcome')
        screen.piconKeys={}
        screen.displayed={}
        screen.generation=-1
    screen.skin=''.join(xml)+'</screen>'


def put(widget,text,color):
    from skin import parseColor
    if text is not None:
        widget.setText(text)
    if widget.instance is not None:
        widget.instance.setForegroundColor(parseColor(color))


def cursor(screen,tag,index,focus):
    for typ,active in (('sel',focus),('dim',not focus)):
        w=screen[tag+typ]
        if active and index>=0:
            w.move(screen.px(40 if tag=='chan' else 492),screen.px(145+index*52))
            w.show()
        else:
            w.hide()


def letters(name):
    parts=re.findall(r'[^\W_]+',re.sub(r'^\w{2,3}\s*[:|]\s*','',name))
    return (''.join(t[0] for t in parts[:3]) if len(parts)>1 else ''.join(parts)[:3]).upper()


def show_icons(screen,force=False):
    store=picons.store
    if not force and screen.generation==store.generation:
        return
    screen.generation=store.generation
    for i in list(map(str,range(ROWS)))+(['Hero'] if 'hero' in screen else []):
        key=screen.piconKeys.get(i)
        path=store.get(key) if key else None
        image=screen['hero' if i=='Hero' else 'pic'+i]
        fallback=screen['initial'+i]
        if screen.displayed.get(i)==(key,path):
            continue
        screen.displayed[i]=(key,path)
        image.hide()
        fallback.setText(letters(key[0]) if key else '')
        if path and image.instance is not None:
            try:
                if path.endswith('.png'):
                    from enigma import loadPNG
                    pic=loadPNG(path,0,0)
                else:
                    from enigma import loadJPG
                    pic=loadJPG(path,0)
                if pic is not None:
                    image.instance.setPixmap(pic)
                    fallback.setText('')
                    image.show()
            except Exception:
                pass


def icons(screen,visible,selected,guide):
    keys={}
    if selected:
        keys['Hero']=picons.key(selected,guide)
    for i,c in enumerate(visible):
        keys[str(i)]=picons.key(c,guide)
    if keys!=screen.piconKeys or screen.generation<0:
        screen.piconKeys=keys
        picons.store.request(keys.values())
    show_icons(screen,True)
