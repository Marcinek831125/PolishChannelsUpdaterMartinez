# -*- coding: utf-8 -*-
"""Martinez • shared HD and Full HD Enigma2 views."""
import os
import textwrap

from enigma import getDesktop
from Components.Label import Label
from Components.Pixmap import Pixmap

WHITE = '#F6F9FC'
LIGHT = '#C1CBD6'
ACCENT = '#51E5D3'
TABS = ('list', 'plugin', 'mine', 'skins', 'caminstall', 'cam', 'dvb', 'backup', 'auto')
TAB_Y = (106, 158, 210, 262, 350, 402, 454, 506, 558)
ROWS = 8


def short(value, width):
    s = ' '.join(str(value).split())
    if len(s) <= width:
        return s
    return s[:width-1].rstrip() + '…'


def wrap(text, width):
    lines = []
    for line in (text or '').splitlines():
        # Keep paragraphs together without blank rows between long release notes.
        lines.extend(textwrap.wrap(' '.join(line.split()), width, break_on_hyphens=False))
    return lines or ['']


def box():
    try:
        from Components.SystemInfo import BoxInfo
        def get(name):
            return str(BoxInfo.getItem(name) or '').strip()
        brand = get('displaybrand')
        model = get('displaymodel') or get('model')
        if model.lower().startswith(brand.lower()):
            brand = ''
        hw = (brand + ' ' + model).strip()
        distro = get('displaydistro') or get('distro')
        distro = {'openatv':'OpenATV', 'openpli':'OpenPLi'}.get(distro.lower(), distro)
        return short(hw or 'Odbiornik', 18), short((distro + ' ' + get('imageversion')).strip() or 'Enigma2', 21)
    except Exception:
        return 'Odbiornik', 'Enigma2'


def show_tab(screen, key):
    for tab in TABS:
        item = screen['nav_' + tab]
        if tab == key:
            item.show()
        else:
            item.hide()


class Rows(Label):
    """Page counter and remote-controlled list, independent of global skin fonts."""
    def __init__(self, screen):
        Label.__init__(self, '')
        self.panel = screen
        self.list = []
        self.index = 0
        self.onSelectionChanged = []

    def setList(self, rows):
        old = self.getCurrent()
        self.list = list(rows)
        idx = next((i for i, row in enumerate(self.list) if old and row[1] == old[1]), 0)
        self.moveToIndex(idx)

    def getCurrent(self):
        return self.list[self.index] if self.list else None

    def step(self, delta):
        if self.list and not self.panel.busy:
            if abs(delta) == 1:
                self.moveToIndex((self.index + delta) % len(self.list))
            else:
                self.moveToIndex(self.index + delta)

    def moveToIndex(self, index):
        self.index = max(0, min(index, len(self.list) - 1))
        self.draw()
        for handler in self.onSelectionChanged:
            handler()

    def draw(self):
        first = self.index // ROWS * ROWS
        self.setText('%d / %d' % (self.index + 1, len(self.list)) if self.list else '')
        for offset in range(ROWS):
            i = first + offset
            row = self.list[i] if i < len(self.list) else ('', None)
            text = row[0]
            if len(text) > 68:
                text = text[:36].rstrip() + '…' + text[-28:]
            self.panel['row%d' % offset].setText(text)
        mark = self.panel['cursor']
        if not self.list:
            mark.hide()
        else:
            if mark.instance is not None:
                n = self.panel.px
                mark.move(n(356), n(184 + 43 * (self.index - first)))
            mark.show()


def setup(screen, main=False, tab='list', simple=False):
    """Each PNG occupies its own exact rectangle. Live text always sits above it."""
    desktop = getDesktop(0).size()
    scale = min(desktop.width()/1280., desktop.height()/720.)
    def n(v):
        return int(round(v * scale))
    screen.px = n
    art = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'art', 'fhd' if scale > 1 else 'hd')
    name = 'MartinezOrbit' + screen.__class__.__name__
    xml = ['<screen name="%s" position="center,center" size="%d,%d" flags="wfNoBorder" backgroundColor="#000000">' %
           (name, n(1280), n(720))]

    def widget(key, x, y, w, h, z, extra):
        xml.append('<widget name="%s" position="%d,%d" size="%d,%d" zPosition="%d" %s />' %
                   (key, n(x), n(y), n(x+w)-n(x), n(y+h)-n(y), z, extra))

    def image(key, filename, x, y, w, h, z=0):
        screen[key] = Pixmap()
        widget(key, x, y, w, h, z, 'pixmap="%s" scale="1" transparent="0"' %
               os.path.join(art, filename + '.png'))

    def text(key, x, y, w, h, size, color=WHITE, align='left', value='', component=None):
        screen[key] = component if component is not None else Label(value)
        widget(key, x, y, w, h, 5,
               'font="Regular;%d" foregroundColor="%s" transparent="1" halign="%s" valign="center" noWrap="1"' %
               (max(8, n(size)), color, align))

    image('shell', 'rail', 0, 0, 300, 720)
    image('art', 'home' if main else 'tools', 300, 0, 980, 720)
    for i, nav in enumerate(TABS):
        asset = {'mine': 'myplugins', 'skins': 'skins'}.get(nav, 'tab%d' % (i if i < 2 else i-2))
        image('nav_' + nav, asset, 24, TAB_Y[i], 254, 52, 2)
    show_tab(screen, tab)
    device, software = box()
    text('receiver', 90, 630, 195, 32, 19, value=device)
    text('subtitle', 90, 661, 198, 29, 16, LIGHT, value=software)
    for key, x, width in [('red', 370, 141), ('green', 551, 204), ('yellow', 795, 245), ('blue', 1080, 175)]:
        text(key, x, 653, width, 47, 19)
    if main:
        text('status', 365, 40, 480, 38, 20, ACCENT)
        text('day', 865, 38, 268, 38, 17, LIGHT, 'right')
        text('clock', 1140, 34, 98, 45, 28, WHITE, 'right')
        text('title', 338, 89, 520, 70, 49)
        text('installed_key', 341, 170, 192, 31, 18, LIGHT)
        text('latest_key', 559, 170, 194, 31, 18, LIGHT)
        text('installed', 340, 199, 205, 48, 26)
        text('latest', 558, 199, 200, 48, 26, ACCENT)
        text('summary1', 340, 170, 425, 35, 20, LIGHT)
        text('summary2', 340, 207, 425, 35, 20, LIGHT)
        text('cta', 410, 272, 232, 58, 21, '#00242B', 'center')
        text('description_title', 400, 389, 353, 42, 23)
        text('pages', 745, 390, 122, 40, 17, ACCENT, 'right')
        for i in range(4):
            text('note%d' % i, 364, 454+32*i, 506, 33, 19, '#E0E7EE')
        text('plugin_title', 969, 389, 244, 42, 23)
        text('local_key', 934, 451, 164, 37, 17, LIGHT, value='Zainstalowana')
        text('remote_key', 934, 491, 164, 37, 17, LIGHT, value='Najnowsza')
        text('plugin_installed', 1083, 451, 131, 37, 19, WHITE, 'right')
        text('plugin_latest', 1083, 491, 131, 37, 19, WHITE, 'right')
        text('plugin_status', 934, 548, 287, 39, 18, ACCENT)
    else:
        text('brand', 340, 31, 638, 52, 32)
        text('status', 341, 88, 625, 61, 18, LIGHT)
        # Allow two lines for OPKG's result and package count.
        xml[-1] = xml[-1].replace('noWrap="1"', 'noWrap="0"')
        image('cursor', 'cursor', 356, 184, 866, 42, 2)
        for i in range(ROWS):
            text('row%d' % i, 378, 184+43*i, 788, 42, 19)
        text('hint', 364, 548, 732, 42, 17, LIGHT)
        text('menu', 1100, 548, 112, 42, 18, ACCENT, 'right', component=Rows(screen))
        if simple:
            for i, x in enumerate((764, 1049)):
                screen['blank%d' % i] = Label('')
                widget('blank%d' % i, x, 666, 20, 21, 2, 'backgroundColor="#000000" transparent="0"')
        screen.onLayoutFinish.append(screen['menu'].draw)
    screen.skin = ''.join(xml) + '</screen>'
