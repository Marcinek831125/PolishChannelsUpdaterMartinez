# -*- coding: utf-8 -*-
"""Install only the OE-Alliance source after OK on the dedicated tab."""
import glob
import hashlib
import os
import re
import select
import shutil
import signal
import subprocess
import tarfile
import tempfile
import time

from . import camfeed

TITLE = 'SoftCam Instalator'
COMMAND = 'wget -O - -q http://updates.mynonpublic.com/oea/feed | bash'
# SusanOV/softcamfeed, oea/feed. Check the actual downloaded bytes before Bash.
SCRIPT_SHA256 = '022d29264ff1ed566a22b909485222852ca7484975cea3d3a3d7c6370dcc2c1b'
NEXT_STEPS = ('1. Otwórz menu Wtyczki.\n'
              '2. Naciśnij zielony przycisk.\n'
              '3. Wybierz kategorię „Pakiety softcam”.')


def _backup():
    base = camfeed.ETC
    targets = []
    for pattern in ('*.emu', 'opkg/*-3rdparty-secret-feed.conf', 'opkg/secret-feed.conf',
                    'opkg/deb-feed.conf', 'init.d/softcam', 'init.d/softcam.cam1',
                    'init.d/softcam.cam2'):
        targets.extend(p for p in glob.glob(os.path.join(base, pattern))
                       if os.path.islink(p) or os.path.isfile(p))
    if not targets:
        return ''
    folder = os.path.join(base, 'enigma2-martinez-backup')
    os.makedirs(folder, mode=0o700, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix='softcam-', suffix='.tar.gz', dir=folder)
    try:
        with os.fdopen(fd, 'wb') as f:
            with tarfile.open(fileobj=f, mode='w:gz', dereference=False) as archive:
                for p in targets:
                    archive.add(p, arcname='etc/' + os.path.relpath(p, base), recursive=False)
    except Exception:
        os.unlink(path)
        raise
    return path


def _read_script(proc, timeout):
    # Bound memory even if the HTTP server sends an endless response.
    deadline = time.monotonic() + timeout
    data = bytearray()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([proc.stdout], [], [], remaining)[0]:
            raise subprocess.TimeoutExpired(proc.args, timeout)
        block = os.read(proc.stdout.fileno(), 8192)
        if not block:
            break
        data.extend(block)
        if len(data) > 65536:
            raise RuntimeError('Pobrany plik jest za duży. Przerwano pobieranie skryptu.')
    proc.wait(timeout=max(0.01, deadline - time.monotonic()))
    return bytes(data)


def _run(args, timeout, data=None):
    env = dict(os.environ, LC_ALL='C')
    for key in ('BASH_ENV', 'ENV', 'D'):
        env.pop(key, None)
    with subprocess.Popen(args, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE if data is not None else subprocess.DEVNULL, env=env,
                          start_new_session=True) as proc:
        try:
            if data is None:
                stdout, stderr = _read_script(proc, timeout), b''
            else:
                stdout, stderr = proc.communicate(input=data, timeout=timeout)
        except (subprocess.TimeoutExpired, RuntimeError, OSError) as exc:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            if not isinstance(exc, subprocess.TimeoutExpired):
                raise
            raise RuntimeError('Przekroczono czas oczekiwania na %s. Sprawdź połączenie i stan OPKG.' % args[0])
    if proc.returncode:
        if data is None:
            raise RuntimeError('Pobieranie nie powiodło się (wget, kod %d). Sprawdź internet i dostępność serwera.' % proc.returncode)
        log = (stderr or stdout).decode('utf-8', 'replace').strip()
        raise RuntimeError('Skrypt zakończył się błędem (kod %d).\n%s' % (proc.returncode, log[-300:]))
    return stdout


def run():
    # Keep wget's arguments and Bash stdin (including $0) exactly as in the
    # supplied pipeline. Buffer it once so neither partial nor altered downloads run.
    download, interpreter = (part.split() for part in COMMAND.split('|'))
    for binary in (download[0], interpreter[0], 'opkg'):
        if not shutil.which(binary):
            raise RuntimeError('W systemie brakuje programu %s.' % binary)
    script = _run(download, 45)
    if not script:
        raise RuntimeError('Serwer nie zwrócił skryptu. Nie uruchomiono instalacji.')
    if hashlib.sha256(script).hexdigest() != SCRIPT_SHA256:
        raise RuntimeError('Pobrany plik różni się od sprawdzonego skryptu. Instalacja zatrzymana przed uruchomieniem Bash.')
    path = _backup()
    info = ('\n\nKopia plików\n' + path) if path else ''
    try:
        _run(interpreter, 300, data=script)
        # Upstream suppresses some OPKG errors, so exit status alone is not enough.
        configured = any(p[0] in ('src', 'src/gz') and p[1].endswith('-3rdparty-secret-feed')
                         and re.fullmatch(r'https?://updates\.mynonpublic\.com/oea/[0-9.]+/[a-zA-Z0-9_-]+/?', p[2])
                         for p in camfeed._config())
        installed = camfeed._opkg('list-installed', 'softcam-feed-universal')
        present = any(l.split(' - ', 1)[0].strip() == 'softcam-feed-universal' for l in installed.splitlines())
        if not configured or not present:
            missing = []
            if not configured:
                missing.append('wpisu źródła OE-Alliance')
            if not present:
                missing.append('pakietu softcam-feed-universal')
            raise RuntimeError('Skrypt zakończył pracę, ale nie potwierdzono ' + ' ani '.join(missing) +
                               '. Sprawdź zgodność obrazu i dostęp do serwera OPKG.')
    except Exception as error:
        raise RuntimeError(str(error) + info) from error
    return 'Zainstalowano źródło SoftCam.\n\n' + NEXT_STEPS + info
