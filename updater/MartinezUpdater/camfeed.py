# -*- coding: utf-8 -*-
"""Read installed packages and the OPKG configuration. Enigma2 owns downloads."""
import glob
import os
import re
import subprocess

ETC = '/etc'
PACKAGE = re.compile(r'(?:enigma2-plugin-softcams?-|softcam-)[A-Za-z0-9][A-Za-z0-9._+-]{0,120}')


def is_cam(name):
    # Configuration packages are not CAMs and may replace other feeds.
    return bool(PACKAGE.fullmatch(name) and not re.search(r'-feed(?:$|[-_.])', name.lower()))


def _opkg(*args, timeout=60):
    try:
        result = subprocess.run(['opkg'] + list(args), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=dict(os.environ, LC_ALL='C'), timeout=timeout)
    except FileNotFoundError:
        raise RuntimeError('Ten system nie udostępnia menedżera pakietów OPKG.')
    except subprocess.TimeoutExpired:
        raise RuntimeError('OPKG przekroczył limit czasu. Sprawdź połączenie i odśwież listę.')
    output = result.stdout.decode('utf-8', 'replace')
    if result.returncode:
        # Keep feed URLs, which can contain credentials, out of the dialog.
        text = re.sub(r'\w+://\S+', '[adres źródła]', output)
        if 'lock' in text.lower() and 'opkg' in text.lower():
            raise RuntimeError('OPKG jest zajęty. Poczekaj na zakończenie innej operacji.')
        raise RuntimeError('OPKG %s (kod %d)\n%s' % (args[0], result.returncode, text.strip()[-450:]))
    return output


def installed_packages():
    listing = _opkg('list-installed', '*cam*')
    names = set()
    for line in listing.splitlines():
        fields = line.split(' - ', 2)
        if len(fields) >= 2 and is_cam(fields[0]) and fields[1].strip():
            names.add(fields[0])
    return sorted(names)


def _config():
    paths = [os.path.join(ETC, 'opkg.conf')] + sorted(glob.glob(os.path.join(ETC, 'opkg', '*.conf')))
    for path in paths:
        try:
            with open(path, encoding='utf-8', errors='replace') as f:
                for line in f:
                    fields = line.partition('#')[0].split()
                    if len(fields) >= 3:
                        yield fields
        except FileNotFoundError:
            continue
