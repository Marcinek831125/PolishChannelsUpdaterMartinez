import ast,sys,tempfile
from pathlib import Path
from types import SimpleNamespace as N
from xml.etree import ElementTree as ET
from MartinezUpdater import aurora as a
for p in Path("MartinezUpdater").glob('*.py'):
    ast.parse(p.read_text(),feature_version=(3,8))
class Obj:
    def __init__(self,*args):pass
    def show(self): self.visible=True
    def hide(self): self.visible=False
sys.modules['enigma']=N(getDesktop=lambda _:N(size=lambda:N(width=lambda:w,height=lambda:w*9//16)))
sys.modules['Components.config']=N(config=N(skin=N(primary_skin=N(value='PLi-HD/skin.xml'))))
sys.modules['Tools.Directories']=N(SCOPE_CURRENT_SKIN=5,resolveFilename=lambda _,name:str(a.ROOT/name))
sys.modules['Components.Label']=N(Label=Obj)
sys.modules['Components.Pixmap']=N(Pixmap=Obj)
from MartinezUpdater import interface as ui
class Screen(dict): pass
assert ui.TABS[:4]==('list','plugin','mine','skins')
for w in (1280,1920):
    sc=Screen()
    ui.setup(sc,main=True,tab='skins')
    assert [t for t in ui.TABS if sc['nav_'+t].visible]==['skins']
    for node in ET.fromstring(sc.skin):
        if 'pixmap' in node.attrib: assert Path(node.get('pixmap')).exists()
    with tempfile.TemporaryDirectory() as d:
        a.ROOT=Path(d)
        assert not a.active()
        a.apply(True)
        assert a.active()
        a.apply(True)
        bar=ET.parse(a.target()).find('screen')
        assert bar.get('name')=='InfoBar'
        for node in bar:
            x,y=map(int,node.get('position').split(','))
            dx,dy=map(int,node.get('size').split(','))
            assert x+dx<=w and y+dy<=w*200//1280
        a.apply(False)
        assert not a.target().exists()
        for p in (a.target(),a.ROOT/'skin_user.xml'):
            p.write_text('<skin/>')
            try:a.apply(True)
            except ValueError:pass
            else:raise AssertionError
            assert p.read_text()=='<skin/>'
            p.unlink()
        a.apply(True)
        a.target().write_bytes(a.target().read_bytes()+b' ')
        try:a.apply(False)
        except ValueError:pass
        else:raise AssertionError
        print(w,'OK')
