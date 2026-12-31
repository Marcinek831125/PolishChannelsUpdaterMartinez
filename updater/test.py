from pathlib import Path
import tempfile, subprocess, hashlib, os
for path in Path('MartinezUpdater').glob('*.py'):
    compile(path.read_bytes(), str(path), 'exec')
assert b"'skins'" not in Path('MartinezUpdater/interface.py').read_bytes()
with tempfile.TemporaryDirectory() as d:
    root = Path(d)/'etc/enigma2'
    root.mkdir(parents=True)
    body = b'<skin><ePixmap pixmap="/usr/lib/enigma2/python/Plugins/Extensions/MartinezUpdater/art/hd/aurora.png"/></skin>'
    data = b'<!-- Martinez Aurora v1 ' + hashlib.sha256(body).hexdigest().encode() + b' -->\n' + body
    for name in ['skin_user.xml','skin_user_PLi-HD.xml','skin_user_MetrixHD.xml','other.xml']:
        (root/name).write_bytes(data)
    (root/'skin_user_custom.xml').write_bytes(data+b' ')
    (root/'skin_user_own.xml').write_bytes(b'<skin/>')
    (root/'skin_user_link.xml').symlink_to(root/'other.xml')
    for _ in range(2):
        subprocess.run(['sh','postinst'],env=dict(os.environ,IPKG_INSTROOT=d),check=True)
    assert sorted(p.name for p in root.iterdir()) == ['other.xml','skin_user_custom.xml','skin_user_link.xml','skin_user_own.xml']
    assert (root/'skin_user_custom.xml').read_bytes()==data+b' '
