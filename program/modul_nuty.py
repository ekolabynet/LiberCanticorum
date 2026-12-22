# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Autorzy projektu Liber Canticorum
"""
Moduł nut dla programu Liber Canticorum.

1. ScoreSearchDialog – wyszukiwanie nut:
   * CPDL (Choral Public Domain Library) – wyszukiwanie w programie, lista plików (PDF, MIDI,
     MusicXML, MuseScore) i pobranie ich jako załączników pieśni,
   * MuseScore.com, IMSLP, Google – wyszukiwanie w przeglądarce (te serwisy nie udostępniają
     otwartego API; pobrany plik dołączasz przyciskiem „Dodaj pliki…”).
2. MidiPlayerDialog – odtwarzacz MIDI do nauki głosów (np. czterogłos SATB):
   wyciszanie głosów, ćwiczenie jednego głosu (pozostałe ciszej), tempo, transpozycja,
   rozdzielanie akordów na głosy, wałek pianoli z kursorem, zapis do WAV.

Zależności: mido, numpy; odtwarzanie dźwięku: sounddevice (bez niego – zapis WAV i odtworzenie
w systemowym odtwarzaczu).
"""
import html
import io
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
import zipfile
from dataclasses import dataclass, field

from PySide6.QtCore import Qt, QElapsedTimer, QFileSystemWatcher, QRectF, QTimer, QUrl, Signal, QPointF
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QImage, QKeySequence, QPainter, QPen, QPixmap,
                           QShortcut)
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QScrollArea, QTabWidget, QSlider, QSpinBox, QVBoxLayout, QWidget,
                               QApplication)

USER_AGENT = "LiberCanticorum/0.15.1 (program parafialny; GPL)"
BROWSER_HEADERS = {
    'User-Agent': "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36 LiberCanticorum/0.15.1",
    'Accept': "application/json,text/html;q=0.9,*/*;q=0.8", 'Accept-Language': "pl,en;q=0.8",
}
VOICE_COLORS = ['#e05656', '#e0a030', '#4caf50', '#3f7fd9', '#a05ad9', '#30b0b0', '#c0c040', '#d070a0']
SATB = ["Sopran", "Alt", "Tenor", "Bas"]
SCORE_EXT = ('.mscz', '.mscx', '.musicxml', '.mxl', '.xml')           # MuseScore otwiera i przelicza
VIEW_EXT = ('.pdf', '.png', '.jpg', '.jpeg') + SCORE_EXT
DOWNLOAD_EXT = ('.pdf', '.mid', '.midi', '.kar') + SCORE_EXT


# =====================================================================
# MuseScore: wyszukanie programu, konwersja do PDF / MIDI, miniatura
# =====================================================================

APPIMAGE_DIRS = ["~/Applications", "~/Aplikacje", "~/Programy", "~/Programs", "~/AppImages", "~/bin", "~/.local/bin",
                 "~/Pobrane", "~/Downloads", "~/Pulpit", "~/Desktop", "~/Dokumenty", "~/Documents", "~", "/opt",
                 "/opt/appimages", "/usr/local/bin"]


def _version_key(path):
    nums = re.findall(r'\d+', os.path.basename(path))
    return [int(n) for n in nums[:4]] + [os.path.getmtime(path) if os.path.exists(path) else 0]


def find_appimages():
    """Pliki MuseScore*.AppImage w typowych miejscach (najnowsza wersja pierwsza)."""
    import glob
    found = []
    for d in APPIMAGE_DIRS:
        for pat in ("MuseScore*.AppImage", "MuseScore*.appimage", "musescore*.AppImage", "mscore*.AppImage"):
            found += glob.glob(os.path.join(os.path.expanduser(d), pat))
    found = sorted(set(os.path.realpath(f) for f in found if os.path.isfile(f)), key=_version_key, reverse=True)
    return found


def ensure_executable(path):
    """AppImage pobrany z sieci zwykle nie ma prawa do uruchamiania – nadaj je (chmod u+x)."""
    import stat
    if not path or path.startswith('flatpak:') or not os.path.isfile(path) or os.access(path, os.X_OK):
        return True
    try:
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return True
    except OSError:
        return False


def find_musescore(custom=""):
    """Ścieżka do MuseScore (4 lub 3, także AppImage i Flatpak) albo None."""
    import glob
    import shutil
    if custom and (os.path.exists(custom) or shutil.which(custom) or custom.startswith('flatpak:')):
        return custom
    for name in ('MuseScore4', 'mscore4portable', 'musescore4', 'mscore', 'MuseScore3', 'mscore3', 'musescore3', 'musescore'):
        path = shutil.which(name)
        if path:
            return path
    apps = find_appimages()
    if apps:
        return apps[0]
    pats = []
    for pf in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)'), os.environ.get('LOCALAPPDATA')):
        if pf:
            pats += [os.path.join(pf, 'MuseScore*', 'bin', 'MuseScore*.exe'), os.path.join(pf, 'Programs', 'MuseScore*', 'bin', 'MuseScore*.exe')]
    pats += ['/Applications/MuseScore*.app/Contents/MacOS/mscore']
    for pat in pats:
        found = sorted(glob.glob(pat), reverse=True)
        if found:
            return found[0]
    if shutil.which('flatpak') and any(os.path.isdir(d) for d in ('/var/lib/flatpak/app/org.musescore.MuseScore',
                                                                  os.path.expanduser('~/.local/share/flatpak/app/org.musescore.MuseScore'))):
        return 'flatpak:org.musescore.MuseScore'
    return None


_APPIMAGE_NOFUSE = set()          # AppImage, które działają tylko w trybie bez FUSE
_MS_MODE = {}                     # exe -> (bez_FUSE, offscreen) – wariant, który ostatnio zadziałał
LAST_LOG = []                     # dziennik ostatnich uruchomień MuseScore (do diagnostyki)


def _log(line):
    LAST_LOG.append(line)
    del LAST_LOG[:-60]


def last_log_text():
    return "\n".join(LAST_LOG[-40:])


def _ms_command(exe, args, folder=None):
    if exe.startswith('flatpak:'):
        return ['flatpak', 'run'] + ([f'--filesystem={folder}'] if folder else []) + [exe.split(':', 1)[1]] + args
    return [exe] + args


def _run_once(cmd, env, timeout, expect=None):
    """Jedno uruchomienie. Wyjście idzie do pliku (nie do potoku) – MuseScore 4 zostawia w tle proces
    obsługi awarii, który trzymałby potok otwarty. Gdy oczekiwany plik już powstał i przestał rosnąć,
    nie czekamy na zakończenie programu dłużej niż kilka sekund."""
    import subprocess
    import sys
    t0 = time.time()
    with tempfile.TemporaryFile() as out:
        kw = {'creationflags': 0x08000000} if sys.platform == 'win32' else {'start_new_session': True}
        try:
            proc = subprocess.Popen(cmd, env=env, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)
        except OSError as e:
            _log(f"$ {' '.join(cmd)}\n  BŁĄD uruchomienia: {e}")
            return None, str(e), False
        last_size, stable_since, ready = -1, None, False
        while True:
            rc = proc.poll()
            if rc is not None:
                break
            if expect and os.path.exists(expect):
                size = os.path.getsize(expect)
                if size > 0 and size == last_size:
                    stable_since = stable_since or time.time()
                    if time.time() - stable_since > 4:        # plik gotowy, a program nie kończy pracy
                        ready = True
                        break
                else:
                    stable_since = None
                last_size = size
            if time.time() - t0 > timeout:
                break
            time.sleep(0.25)
        if proc.poll() is None:                              # zakończ (razem z procesami potomnymi)
            try:
                if sys.platform == 'win32':
                    proc.kill()
                else:
                    import signal
                    os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        out.seek(0)
        text = out.read()[-4000:].decode('utf-8', 'replace')
    rc = proc.returncode
    ok = (expect is not None and os.path.exists(expect) and os.path.getsize(expect) > 0) or (expect is None and rc == 0)
    _log(f"$ {' '.join(cmd)}\n  kod: {rc}{' (zatrzymany po zapisaniu pliku)' if ready else ''}"
         f"{' (przekroczony czas)' if time.time() - t0 > timeout else ''}, {time.time() - t0:.1f} s, "
         f"{'OK' if ok else 'BRAK WYNIKU'}\n  " + "\n  ".join(text.strip().splitlines()[-8:]))
    return rc, text, ok


def run_musescore(exe, args, timeout=180, folder=None, expect=None):
    """Uruchamia MuseScore w linii poleceń, próbując po kolei wariantów:
    zwykły / bez FUSE (AppImage na Ubuntu 24.04, Mint 22) / bez okien (QT_QPA_PLATFORM=offscreen).
    Zapamiętuje wariant, który zadziałał. Zwraca (powodzenie, tekst wyjścia)."""
    import sys
    ensure_executable(exe)
    base = dict(os.environ)
    headless = sys.platform.startswith('linux') and not (base.get('DISPLAY') or base.get('WAYLAND_DISPLAY'))
    is_appimage = exe.lower().endswith('.appimage')
    variants = [(False, headless)]
    if sys.platform.startswith('linux') and not headless:
        variants.append((False, True))
    if is_appimage:
        variants += [(True, v[1]) for v in list(variants)]
    if exe in _MS_MODE:
        variants.remove(_MS_MODE[exe]) if _MS_MODE[exe] in variants else None
        variants.insert(0, _MS_MODE[exe])
    text = ""
    for nofuse, offscreen in variants:
        env = dict(base)
        if nofuse:
            env['APPIMAGE_EXTRACT_AND_RUN'] = '1'
        if offscreen:
            env['QT_QPA_PLATFORM'] = 'offscreen'
        rc, text, ok = _run_once(_ms_command(exe, args, folder), env, timeout, expect)
        if ok:
            _MS_MODE[exe] = (nofuse, offscreen)
            if nofuse:
                _APPIMAGE_NOFUSE.add(exe)
            return True, text
        if rc is None and not is_appimage:
            break                                            # programu w ogóle nie da się uruchomić
    return False, text


def musescore_version(exe):
    """Wersja MuseScore (np. 'MuseScore4 4.4.4') albo None, gdy programu nie da się uruchomić."""
    ok, out = run_musescore(exe, ['--version'], timeout=90)
    if ok:
        lines = [l for l in out.strip().splitlines() if 'musescore' in l.lower() or re.search(r'\d+\.\d+', l)]
        return (lines or ["MuseScore"])[-1].strip()
    return None


def open_in_musescore(exe, path):
    """Otwiera plik w MuseScore (do edycji) – także gdy to AppImage nieskojarzony z .mscz."""
    import subprocess
    ensure_executable(exe)
    env = dict(os.environ)
    if exe in _APPIMAGE_NOFUSE:
        env['APPIMAGE_EXTRACT_AND_RUN'] = '1'
    env.pop('QT_QPA_PLATFORM', None)                         # tu chcemy zwykłe okno MuseScore
    try:
        subprocess.Popen(_ms_command(exe, [path], os.path.dirname(path)), env=env, start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def convert_score(exe, name, data, outs=('pdf', 'mid', 'spos'), timeout=180):
    """Konwersja pliku MuseScore / MusicXML przez MuseScore (linia poleceń).
    Zwraca {'pdf': bajty, 'mid': bajty, 'spos': bajty} – spos to pozycje nut na stronach (do kursora)."""
    ext = os.path.splitext(name)[1].lower() or '.mscz'
    result = {}
    with tempfile.TemporaryDirectory(prefix="spiewnik_ms_") as tmp:
        src = os.path.join(tmp, "nuty" + ext)
        with open(src, 'wb') as f:
            f.write(data)
        for out in outs:
            dst = os.path.join(tmp, "wynik." + out)
            run_musescore(exe, ['-o', dst, src], timeout=timeout, folder=tmp, expect=dst)
            if os.path.exists(dst) and os.path.getsize(dst) > 0:
                with open(dst, 'rb') as f:
                    result[out] = f.read()
    return result


TEST_XML = ('<?xml version="1.0" encoding="UTF-8"?><score-partwise version="3.1"><work><work-title>Test</work-title></work>'
            '<part-list><score-part id="P1"><part-name>Sopran</part-name></score-part></part-list><part id="P1">'
            '<measure number="1"><attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time>'
            '<clef><sign>G</sign><line>2</line></clef></attributes>'
            + "".join(f'<note><pitch><step>{s}</step><octave>4</octave></pitch><duration>1</duration><type>quarter</type>'
                      f'<lyric><text>{t}</text></lyric></note>' for s, t in zip("CDEF", ("Al", "le", "lu", "ja")))
            + '</measure></part></score-partwise>')


def test_musescore(exe):
    """Próbna konwersja krótkiego utworu: zwraca (raport tekstowy, czy_wszystko_ok)."""
    import platform
    LAST_LOG.clear()
    t0 = time.time()
    ver = musescore_version(exe)
    res = convert_score(exe, "test.musicxml", TEST_XML.encode("utf-8"), timeout=240)
    lines = [f"System: {platform.platform()}", f"MuseScore: {exe}", f"Wersja: {ver or '(nie odpowiada na --version)'}",
             f"Tryb: {'bez FUSE' if exe in _APPIMAGE_NOFUSE else 'zwykły'}"
             f"{', bez okien (offscreen)' if _MS_MODE.get(exe, (0, 0))[1] else ''}",
             f"PDF: {'OK' if res.get('pdf') else 'BRAK'}   MIDI: {'OK' if res.get('mid') else 'BRAK'}   "
             f"pozycje nut (.spos): {'OK' if res.get('spos') else 'BRAK'}", f"Czas: {time.time() - t0:.1f} s",
             "", "Dziennik:", last_log_text()]
    return "\n".join(lines), bool(res.get('pdf') and res.get('mid'))


def mscz_thumbnail(data):
    """Miniatura pierwszej strony zapisana przez MuseScore w pliku .mscz (PNG) albo None."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                if n.lower().startswith('thumbnails/') and n.lower().endswith('.png'):
                    return z.read(n)
    except zipfile.BadZipFile:
        pass
    return None


def score_info(name, data):
    """Tytuł, kompozytor i nazwy partii z pliku MuseScore (bez MuseScore)."""
    import xml.etree.ElementTree as ET
    xml = None
    low = name.lower()
    try:
        if low.endswith('.mscz'):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                inner = [n for n in z.namelist() if n.lower().endswith('.mscx')]
                xml = z.read(inner[0]) if inner else None
        elif low.endswith('.mscx'):
            xml = data
        if not xml:
            return {}
        root = ET.fromstring(xml)
        meta = {m.get('name'): (m.text or '').strip() for m in root.iter('metaTag')}
        parts = [(p.findtext('trackName') or p.findtext('Instrument/longName') or '').strip() for p in root.iter('Part')]
        return {'title': meta.get('workTitle', ''), 'composer': meta.get('composer', ''),
                'parts': [x for x in parts if x]}
    except (ET.ParseError, zipfile.BadZipFile, KeyError, IndexError):
        return {}


# ---------------------------------------------------------------------
# Pięciolinie ukryte w pliku MuseScore (np. akompaniament, który gra, ale go nie widać)
# ---------------------------------------------------------------------

_RE_PART = re.compile(r"<Part\b[^>]*>.*?</Part>", re.S)


def _mscx_of(name, data):
    """(tekst .mscx, nazwa w archiwum albo None) – główna partytura."""
    low = name.lower()
    if low.endswith('.mscx'):
        return data.decode('utf-8', 'replace'), None
    if low.endswith('.mscz'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = [n for n in z.namelist() if n.lower().endswith('.mscx')]
            inner = [n for n in names if not n.lower().startswith('excerpts')] or names
            if inner:
                return z.read(inner[0]).decode('utf-8', 'replace'), inner[0]
    return None, None


def staves_visibility(name, data):
    """[(nazwa partii, widoczna?)] z pliku MuseScore albo [] (inne formaty)."""
    try:
        xml, _ = _mscx_of(name, data)
    except (zipfile.BadZipFile, KeyError):
        return []
    if not xml:
        return []
    out = []
    for k, m in enumerate(_RE_PART.finditer(xml)):
        block = m.group(0)
        nm = re.search(r"<trackName>([^<]*)</trackName>", block) or re.search(r"<longName>([^<]*)</longName>", block)
        hidden = bool(re.search(r"<show>0</show>", block)) or bool(re.search(r"<invisible>1</invisible>", block))
        out.append(((nm.group(1).strip() if nm and nm.group(1).strip() else f"Partia {k + 1}"), not hidden))
    return out


def set_staves_visibility(name, data, visible):
    """Kopia pliku MuseScore z widocznością partii wg listy visible (True/False w kolejności partii)."""
    xml, inner = _mscx_of(name, data)
    if not xml:
        return None
    k = [0]

    def fix(m):
        block = m.group(0)
        i = k[0]
        k[0] += 1
        if i >= len(visible):
            return block
        block = re.sub(r"\s*<show>0</show>", "", block)
        block = re.sub(r"\s*<invisible>1</invisible>", "", block)
        if not visible[i]:
            pos = block.rfind("</Staff>")
            pos = pos + len("</Staff>") if pos >= 0 else block.find(">") + 1
            block = block[:pos] + "\n      <show>0</show>" + block[pos:]
        return block
    new = _RE_PART.sub(fix, xml)
    if inner is None:
        return new.encode('utf-8')
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as zin, zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zout:
        for it in zin.infolist():
            if it.filename == inner:
                zout.writestr(it, new.encode('utf-8'))
            elif it.filename.lower().startswith('thumbnails/'):
                continue                                  # miniatura byłaby nieaktualna
            else:
                zout.writestr(it, zin.read(it.filename))
    return buf.getvalue()


KEY_MAJOR = {-7: 'Ces', -6: 'Ges', -5: 'Des', -4: 'As', -3: 'Es', -2: 'B', -1: 'F', 0: 'C', 1: 'G', 2: 'D', 3: 'A', 4: 'E',
             5: 'H', 6: 'Fis', 7: 'Cis'}
KEY_MINOR = {-7: 'as', -6: 'es', -5: 'b', -4: 'f', -3: 'c', -2: 'g', -1: 'd', 0: 'a', 1: 'e', 2: 'h', 3: 'fis', 4: 'cis',
             5: 'gis', 6: 'dis', 7: 'ais'}


def key_name(fifths, minor=False):
    """Nazwa tonacji po polsku (notacja niemiecka): 2 → „D-dur”, (−1, moll) → „d-moll”."""
    f = max(-7, min(7, fifths))
    return f"{KEY_MINOR[f]}-moll" if minor else f"{KEY_MAJOR[f]}-dur"


def score_key(name, data, midi=None):
    """Tonacja z pliku nut (MuseScore / MusicXML): (liczba znaków −7…7, moll?) albo None.
    Gdy plik nie mówi, czy dur czy moll – rozstrzyga najniższy dźwięk ostatniego akordu z MIDI (jeśli jest)."""
    low = name.lower()
    xml = None
    try:
        if low.endswith(('.mscz', '.mscx')):
            xml, _ = _mscx_of(name, data)
        elif low.endswith(('.musicxml', '.xml')):
            xml = data.decode('utf-8', 'replace')
        elif low.endswith('.mxl'):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                inner = [n for n in z.namelist() if n.lower().endswith(('.xml', '.musicxml'))
                         and not n.upper().startswith('META-INF')]
                xml = z.read(inner[0]).decode('utf-8', 'replace') if inner else None
    except Exception:
        xml = None
    if not xml:
        return None
    fifths, mode = None, None
    if low.endswith(('.mscz', '.mscx')):
        m = re.search(r"<KeySig\b[^>]*>(.*?)</KeySig>", xml, re.S)
        if m:
            k = re.search(r"<(?:concertKey|accidental|actualKey)>(-?\d+)<", m.group(1))
            fifths = int(k.group(1)) if k else 0
            md = re.search(r"<mode>(\w+)</mode>", m.group(1))
            mode = md.group(1).lower() if md else None
        elif re.search(r"<Chord\b", xml):
            fifths = 0                                      # brak znaku przykluczowego = C-dur / a-moll
    else:
        m = re.search(r"<key\b[^>]*>(.*?)</key>", xml, re.S)
        if m:
            k = re.search(r"<fifths>(-?\d+)</fifths>", m.group(1))
            fifths = int(k.group(1)) if k else 0
            md = re.search(r"<mode>(\w+)</mode>", m.group(1))
            mode = md.group(1).lower() if md else None
    if fifths is None:
        return None
    if mode in ('minor', 'aeolian'):
        return fifths, True
    if mode in ('major', 'ionian'):
        return fifths, False
    minor = False
    if midi:
        try:
            voices, _ = load_midi(midi)
            notes = [n for v in voices if not v.chords for n in v.notes]
            if notes:
                end = max(n[0] for n in notes)
                last = [n for n in notes if n[0] + n[1] >= end - 0.05]
                pc = min(n[2] for n in last) % 12
                major_pc = (fifths * 7) % 12
                minor = pc == (major_pc + 9) % 12
        except Exception:
            pass
    return fifths, minor


def transposed_key(key, k):
    """Tonacja po transpozycji o k półtonów (jak w transpose_score)."""
    if key is None:
        return None
    return _norm_key(key[0] + 7 * k) if k else key[0], key[1]


def _norm_key(f):
    """Tonacja w zakresie −6…5 (Ges-dur zamiast Fis-dur, bez 7 znaków)."""
    return (f + 6) % 12 - 6


def transpose_score(name, data, k, visible=None):
    """Kopia pliku nut (MuseScore .mscz/.mscx albo MusicXML .musicxml/.xml/.mxl) przetransponowana o k półtonów:
    nuty, tonacja i symbole akordów. visible – opcjonalnie widoczność partii (MuseScore). None, gdy się nie da."""
    low = name.lower()
    if low.endswith(('.mscz', '.mscx')):
        if visible is not None:
            data = set_staves_visibility(name, data, visible) or data
        if not k:
            return data
        xml, inner = _mscx_of(name, data)
        if not xml:
            return None
        new = _transpose_mscx(xml, k)
        if inner is None:
            return new.encode('utf-8')
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as zin, zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zout:
            for it in zin.infolist():
                if it.filename == inner:
                    zout.writestr(it, new.encode('utf-8'))
                elif not it.filename.lower().startswith('thumbnails/'):
                    zout.writestr(it, zin.read(it.filename))
        return buf.getvalue()
    if low.endswith(('.musicxml', '.xml')):
        return _transpose_musicxml(data.decode('utf-8', 'replace'), k).encode('utf-8') if k else data
    if low.endswith('.mxl'):
        if not k:
            return data
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as zin, zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zout:
            for it in zin.infolist():
                raw = zin.read(it.filename)
                if it.filename.lower().endswith(('.xml', '.musicxml')) and not it.filename.upper().startswith('META-INF'):
                    raw = _transpose_musicxml(raw.decode('utf-8', 'replace'), k).encode('utf-8')
                zout.writestr(it, raw)
        return buf.getvalue()
    return None


def _first_key(xml, pattern):
    m = re.search(pattern, xml, re.S)
    return int(m.group(1)) if m else 0


def _transpose_mscx(xml, k):
    old = _first_key(xml, r"<KeySig>.*?<(?:concertKey|accidental)>(-?\d+)</")
    new = _norm_key(old + 7 * k)
    d = new - old                                        # przesunięcie na kole kwintowym (TPC)

    def tpc(v):
        v += d
        while v > 33:
            v -= 12
        while v < -1:
            v += 12
        return v

    def keyfix(m):
        def one(mm):
            v = int(mm.group(2)) + d
            while v > 7:
                v -= 12
            while v < -7:
                v += 12
            return f"<{mm.group(1)}>{v}</{mm.group(1)}>"
        return re.sub(r"<(accidental|concertKey|actualKey|key)>(-?\d+)</\1>", one, m.group(0))
    xml = re.sub(r"<KeySig>.*?</KeySig>", keyfix, xml, flags=re.S)
    xml = re.sub(r"<pitch>(\d+)</pitch>", lambda m: f"<pitch>{int(m.group(1)) + k}</pitch>", xml)
    xml = re.sub(r"<(tpc2?)>(-?\d+)</\1>", lambda m: f"<{m.group(1)}>{tpc(int(m.group(2)))}</{m.group(1)}>", xml)

    def harm(m):
        return re.sub(r"<(root|base)>(-?\d+)</\1>", lambda mm: f"<{mm.group(1)}>{tpc(int(mm.group(2)))}</{mm.group(1)}>",
                      m.group(0))
    return re.sub(r"<Harmony\b.*?</Harmony>", harm, xml, flags=re.S)


_STEPS = "CDEFGAB"
_SEMI = [0, 2, 4, 5, 7, 9, 11]


def _spell_pc(pc, fifths):
    """Klasa wysokości → (krok, znak) zgodnie z tonacją (♯ w tonacjach krzyżykowych, ♭ w bemolowych)."""
    order = [3, 0, 4, 1, 5, 2, 6] if fifths >= 0 else [6, 2, 5, 1, 4, 0, 3]
    key_alt = {st: (1 if fifths > 0 else -1) for st in order[:abs(fifths)]}
    best = None
    for st in range(7):
        for alt in (-1, 0, 1):
            if (_SEMI[st] + alt) % 12 == pc % 12:
                score = 0 if alt == key_alt.get(st, 0) else (1 if alt == 0 else (2 if (alt > 0) == (fifths >= 0) else 3))
                if best is None or score < best[0]:
                    best = (score, st, alt)
    return best[1], best[2]


def _transpose_musicxml(xml, k):
    old = _first_key(xml, r"<key>.*?<fifths>(-?\d+)</fifths>")
    new = _norm_key(old + 7 * k)
    xml = re.sub(r"(<key>.*?<fifths>)(-?\d+)(</fifths>)",
                 lambda m: m.group(1) + str(_norm_key(int(m.group(2)) + new - old)) + m.group(3), xml, flags=re.S)

    def pitch(m):
        block = m.group(0)
        st = re.search(r"<step>([A-G])</step>", block).group(1)
        alt = re.search(r"<alter>(-?[\d.]+)</alter>", block)
        alt = int(float(alt.group(1))) if alt else 0
        octv = int(re.search(r"<octave>(-?\d+)</octave>", block).group(1))
        p = 12 * (octv + 1) + _SEMI[_STEPS.index(st)] + alt + k
        s2, a2 = _spell_pc(p % 12, new)
        o2 = (p - _SEMI[s2] - a2) // 12 - 1
        return (f"<pitch><step>{_STEPS[s2]}</step>" + (f"<alter>{a2}</alter>" if a2 else "") +
                f"<octave>{o2}</octave></pitch>")
    xml = re.sub(r"<pitch>.*?</pitch>", pitch, xml, flags=re.S)
    xml = re.sub(r"\s*<accidental\b[^>]*>[^<]*</accidental>", "", xml)   # znaki ustawi program z nut

    def root(m, tag):
        block = m.group(0)
        st = re.search(rf"<{tag}-step>([A-G])</{tag}-step>", block)
        if not st:
            return block
        alt = re.search(rf"<{tag}-alter>(-?[\d.]+)</{tag}-alter>", block)
        pc = _SEMI[_STEPS.index(st.group(1))] + (int(float(alt.group(1))) if alt else 0) + k
        s2, a2 = _spell_pc(pc % 12, new)
        return f"<{tag}><{tag}-step>{_STEPS[s2]}</{tag}-step>" + (f"<{tag}-alter>{a2}</{tag}-alter>" if a2 else "") + f"</{tag}>"
    xml = re.sub(r"<root>.*?</root>", lambda m: root(m, 'root'), xml, flags=re.S)
    xml = re.sub(r"<bass>.*?</bass>", lambda m: root(m, 'bass'), xml, flags=re.S)
    # symbol z tekstem (kind text="D7") – tekst pomijamy, program zapisze nazwę z prymy
    xml = re.sub(r'(<kind\b[^>]*?)\s+text="[^"]*"', r"\1", xml)
    return xml


def _voice_base(nm):
    """'Sopran (kanał 2) – głos 3' → ('sopran', 3)."""
    m = re.search(r"\s+–\s+głos\s+(\d+)\s*$", nm)
    k = int(m.group(1)) if m else 1
    base = re.sub(r"\s+–\s+głos\s+\d+\s*$", "", nm)
    base = re.sub(r"\s*\(kanał \d+\)\s*$", "", base)
    base = re.sub(r"^(Sopran|Alt|Tenor|Bas)\s+\((.*)\)$", r"\2", base)    # nazwy SATB nadane przez odtwarzacz
    return base.strip().lower(), k


def _hex(c):
    c = c.lstrip('#')
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def voice_color_map(part_names, voice_specs):
    """[(nazwa partii)] + [(nazwa głosu z MIDI, kolor)] → {indeks partii: {głos 1–4: kolor}}.
    Dopasowanie po nazwie (bez „(kanał n)”, z „– głos k” jako głosem w pięciolinii), a gdy nic nie pasuje – po kolei."""
    parts = [n.strip().lower() for n in part_names]
    out = {}
    for nm, col in voice_specs:
        if nm.lower().startswith("akordy (symbole"):
            continue
        base, k = _voice_base(nm)
        idx = next((i for i, p in enumerate(parts) if p and (p == base or base.startswith(p) or p.startswith(base))), None)
        if idx is not None:
            out.setdefault(idx, {}).setdefault(k, col)
    if not out:                                           # nazwy się nie zgadzają – po kolei
        groups = []
        for nm, col in voice_specs:
            if nm.lower().startswith("akordy (symbole"):
                continue
            base, k = _voice_base(nm)
            if not groups or groups[-1][0] != base:
                groups.append((base, {}))
            groups[-1][1].setdefault(k, col)
        out = {i: g for i, (_, g) in enumerate(groups[:len(parts)])}
    return out


def color_score(name, data, voice_specs):
    """Kopia pliku nut z główkami nut w kolorach głosów z odtwarzacza (MuseScore i MusicXML)."""
    low = name.lower()
    if low.endswith(('.mscz', '.mscx')):
        xml, inner = _mscx_of(name, data)
        if not xml:
            return None
        names = [n for n, _ in staves_visibility(name, data)]
        cmap = voice_color_map(names, voice_specs)
        cut = xml.rfind("</Part>")
        cut = cut + len("</Part>") if cut >= 0 else -1
        head, body = (xml[:cut], xml[cut:]) if cut >= 0 else (xml, "")
        staff_part = {}
        for pi, m in enumerate(_RE_PART.finditer(head)):
            for sid in re.findall(r'<Staff id="(\d+)"', m.group(0)):
                staff_part[sid] = pi

        def staff(m):
            pcols = cmap.get(staff_part.get(m.group(1)), {})
            if not pcols:
                return m.group(0)
            first = pcols[min(pcols)]

            def measure(mm):
                vi = [0]

                def voice(vm):
                    vi[0] += 1
                    r, g, b = _hex(pcols.get(vi[0], first))
                    tag = f'<color r="{r}" g="{g}" b="{b}" a="255"/>'
                    return re.sub(r"<Note>(?!\s*<color)", "<Note>\n" + tag, vm.group(0))
                return re.sub(r"<voice>.*?</voice>", voice, mm.group(0), flags=re.S)
            return re.sub(r"<Measure\b.*?</Measure>", measure, m.group(0), flags=re.S)
        body = re.sub(r'<Staff id="(\d+)">.*?</Staff>', staff, body, flags=re.S)
        new = head + body
        if inner is None:
            return new.encode('utf-8')
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as zin, zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zout:
            for it in zin.infolist():
                if it.filename == inner:
                    zout.writestr(it, new.encode('utf-8'))
                elif not it.filename.lower().startswith('thumbnails/'):
                    zout.writestr(it, zin.read(it.filename))
        return buf.getvalue()

    def color_xml(xml):
        names = re.findall(r"<score-part\b.*?<part-name[^>]*>([^<]*)</part-name>", xml, re.S)
        cmap = voice_color_map(names, voice_specs)
        ids = re.findall(r'<score-part\s+id="([^"]+)"', xml)

        def part(m):
            try:
                pcols = cmap.get(ids.index(m.group(1)), {})
            except ValueError:
                pcols = {}
            if not pcols:
                return m.group(0)
            first = pcols[min(pcols)]

            def note(nm):
                block = nm.group(0)
                if "<rest" in block:
                    return block
                v = re.search(r"<voice>(\d+)</voice>", block)
                col = pcols.get(int(v.group(1)) if v else 1, first)
                return re.sub(r"^<note\b", f'<note color="{col.upper()}"', re.sub(r'\s+color="[^"]*"', "", block, count=1), count=1)
            return re.sub(r"<note\b.*?</note>", note, m.group(0), flags=re.S)
        return re.sub(r'<part\s+id="([^"]+)">.*?</part>', part, xml, flags=re.S)
    if low.endswith(('.musicxml', '.xml')):
        return color_xml(data.decode('utf-8', 'replace')).encode('utf-8')
    if low.endswith('.mxl'):
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as zin, zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zout:
            for it in zin.infolist():
                raw = zin.read(it.filename)
                if it.filename.lower().endswith(('.xml', '.musicxml')) and not it.filename.upper().startswith('META-INF'):
                    raw = color_xml(raw.decode('utf-8', 'replace')).encode('utf-8')
                zout.writestr(it, raw)
        return buf.getvalue()
    return None


def _icons(widget):
    try:
        import ikony
        ikony.apply_icons(widget)
    except ImportError:
        pass


def _icon(name):
    try:
        import ikony
        return ikony.fa_icon(name)
    except ImportError:
        from PySide6.QtGui import QIcon
        return QIcon()


def is_pdf(data):
    return bool(data) and data[:5] == b'%PDF-'


# =====================================================================
# Wyszukiwanie nut
# =====================================================================

_WEB_PROFILE = None


def webengine_installed():
    try:
        import importlib.util
        return importlib.util.find_spec("PySide6.QtWebEngineWidgets") is not None
    except Exception:
        return False


def _pyside_version():
    try:
        import PySide6
        return PySide6.__version__
    except Exception:
        return "?"


def webengine_available():
    """Czy wbudowana przeglądarka (QtWebEngine) jest zainstalowana I sprawdzona w osobnym procesie.
    Bez sprawdzenia jej nie wczytujemy – gdyby się wysypała, wysypałby się cały program."""
    if not webengine_installed():
        return False
    from PySide6.QtCore import QSettings
    return QSettings("LiberCanticorum", "LiberCanticorum").value("webengine_ok", "") == _pyside_version()


WEB_TEST = r"""
import sys
from PySide6.QtCore import QCoreApplication, Qt, QTimer
QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
app = QApplication(sys.argv)
v = QWebEngineView()
ok = []
v.loadFinished.connect(lambda r: (ok.append(r), app.quit()))
v.setHtml("<p>test</p>")
v.resize(200, 100)
v.show()
QTimer.singleShot(20000, app.quit)
app.exec()
print("WEBENGINE_OK" if ok and ok[0] else "WEBENGINE_FAIL")
"""


def test_webengine(timeout=60):
    """Próba wbudowanej przeglądarki w osobnym procesie → (ok, dziennik). Zapisuje wynik w ustawieniach."""
    import subprocess
    import sys
    from PySide6.QtCore import QSettings
    try:
        r = subprocess.run([sys.executable, "-c", WEB_TEST], capture_output=True, text=True, timeout=timeout)
        log = (r.stdout + "\n" + r.stderr).strip()
        ok = r.returncode == 0 and "WEBENGINE_OK" in r.stdout
        if not ok and r.returncode < 0:
            log += f"\n(proces przerwany sygnałem {-r.returncode})"
    except subprocess.TimeoutExpired:
        ok, log = False, "Przekroczony czas próby."
    except Exception as e:
        ok, log = False, str(e)
    QSettings("LiberCanticorum", "LiberCanticorum").setValue("webengine_ok", _pyside_version() if ok else "")
    return ok, log[-3000:]


def web_search_urls(q):
    e = urllib.parse.quote_plus
    return {
        'MuseScore': f"https://musescore.com/sheetmusic?text={e(q)}",
        'IMSLP': f"https://imslp.org/index.php?title=Special:Search&search={e(q)}",
        'CPDL (strona)': f"https://www.cpdl.org/wiki/index.php?search={e(q)}",
        'Google: nuty PDF / MIDI': f"https://www.google.com/search?q={e(q + ' nuty pdf midi')}",
    }


CPDL_API = "https://www.cpdl.org/wiki/api.php"


class Blocked(Exception):
    """Serwis odrzuca zapytania z programów (np. ochrona przed botami)."""


def _get_json(url, params, timeout=20):
    full = url + "?" + urllib.parse.urlencode(dict(params, format='json'))
    req = urllib.request.Request(full, headers=BROWSER_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429, 503):
            raise Blocked(f"HTTP {e.code}")
        raise
    try:
        return json.loads(body.decode('utf-8'))
    except ValueError:
        raise Blocked("serwer zwrócił stronę zamiast danych (ochrona przed botami)")


def cpdl_search(query, limit=25):
    """[(tytuł strony, fragment)] – MediaWiki API (list=search)."""
    d = _get_json(CPDL_API, {'action': 'query', 'list': 'search', 'srsearch': query, 'srlimit': limit,
                             'srprop': 'snippet'})
    out = []
    for r in d.get('query', {}).get('search', []):
        snippet = r.get('snippet', '')
        for tag in ('<span class="searchmatch">', '</span>'):
            snippet = snippet.replace(tag, '')
        out.append((r['title'], snippet))
    return out


def cpdl_files(page_title):
    """Pliki podpięte do strony utworu w CPDL: [(nazwa, url)]."""
    d = _get_json(CPDL_API, {'action': 'query', 'generator': 'images', 'titles': page_title, 'gimlimit': 100,
                             'prop': 'imageinfo', 'iiprop': 'url'})
    files = []
    for p in d.get('query', {}).get('pages', {}).values():
        info = (p.get('imageinfo') or [{}])[0]
        name = p.get('title', '').split(':', 1)[-1]
        if info.get('url') and os.path.splitext(name)[1].lower() in DOWNLOAD_EXT + ('.mp3', '.ly'):
            files.append((name, info['url']))
    return sorted(files)


def download(url, limit=60 * 1024 * 1024):
    """Pobiera plik; zwraca (bajty, typ zawartości, nazwa z nagłówka lub None)."""
    req = urllib.request.Request(url, headers=BROWSER_HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(limit + 1)
        ctype = r.headers.get_content_type()
        disp = r.headers.get('Content-Disposition', '')
    if len(data) > limit:
        raise RuntimeError("Plik jest za duży (ponad 60 MB).")
    m = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", disp)
    return data, ctype, (urllib.parse.unquote(m.group(1)) if m else None)


def downloads_dir():
    from PySide6.QtCore import QStandardPaths
    d = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
    return d if d and os.path.isdir(d) else os.path.expanduser("~")


class ScoreSearchDialog(QDialog):
    """Okno NIEMODALNE: można w nim szukać, a jednocześnie pracować w programie.
    Pobrane w przeglądarce pliki z nutami pojawiają się tu same (folder Pobrane);
    można je też przeciągnąć do okna albo wskazać przyciskiem."""
    files_downloaded = Signal(list)          # [(nazwa, bajty)]

    def __init__(self, query, settings=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Szukaj i dołącz nuty")
        self.setModal(False)
        self.setAcceptDrops(True)
        self.resize(1000, 820)
        self.opened_at = time.time() - 5
        self.dl_dir = downloads_dir()
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        query = re.sub(r"\s+[–—-]\s+", " ", query or "")      # „Msza Rycerska – Kyrie” → „Msza Rycerska Kyrie”
        self.q = QLineEdit(query)
        self.q.setPlaceholderText("Tytuł pieśni")
        self.q.returnPressed.connect(self.search_musescore)
        row.addWidget(QLabel("Tytuł:"))
        row.addWidget(self.q, 1)
        b = QPushButton("🔎 Szukaj w MuseScore")
        b.setDefault(True)
        b.clicked.connect(self.search_musescore)
        row.addWidget(b)
        lay.addLayout(row)

        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 5)
        # --- MuseScore (najważniejsze)
        ms = QWidget()
        ml = QVBoxLayout(ms)
        ml.setContentsMargins(0, 4, 0, 0)
        self.web = None
        if webengine_available():
            try:
                self._build_web(ml)
            except Exception as e:                       # nie działa – zwykła przeglądarka
                print("Wbudowana przeglądarka niedostępna:", e)
                self.web = None
                from PySide6.QtCore import QSettings
                QSettings("LiberCanticorum", "LiberCanticorum").setValue("webengine_ok", "")
        if self.web is None:
            steps = QLabel(
                "<b>Jak to działa:</b><ol>"
                "<li>Kliknij <b>„Szukaj w MuseScore”</b> – otworzy się przeglądarka z wynikami dla tytułu.</li>"
                "<li>Wybierz nuty: <i>melodia</i> (melody, lead sheet, „śpiew”), <i>chór</i> (SATB, choir), "
                "<i>organy / fortepian</i> (organ, piano).</li>"
                "<li>Kliknij <b>Download</b> i wybierz <b>PDF</b> albo <b>MuseScore</b> (.mscz – da się z niego "
                "zrobić MIDI i odczytać słowa). Pobieranie wymaga darmowego konta w MuseScore.</li>"
                "<li>Pobrany plik pojawi się poniżej na liście sam – kliknij duży przycisk <b>„💾 ZAPISZ nuty w pieśni”</b>.</li>"
                "</ol>", wordWrap=True)
            ml.addWidget(steps)
            if webengine_installed():
                inst = QPushButton("Sprawdź i włącz MuseScore w oknie programu (moduł przeglądarki jest zainstalowany)…")
                inst.clicked.connect(self.check_webengine)
            else:
                inst = QPushButton("Wygodniej: otwieraj MuseScore w oknie programu (jednorazowo pobierze ok. 150 MB)…")
                inst.clicked.connect(self.install_webengine)
            ml.addWidget(inst)
            ml.addStretch(1)
        self.tabs.addTab(ms, "MuseScore")
        # --- inne źródła
        other = QWidget()
        ol = QVBoxLayout(other)
        ol.addWidget(QLabel("<b>CPDL</b> – darmowe nuty chóralne (głównie dawna muzyka, łacina). Szuka się tu bez "
                            "przeglądarki: wybierz utwór, potem plik, i „Pobierz z CPDL i dołącz”.<br>"
                            "<b>IMSLP</b> – nuty klasyczne w domenie publicznej. <b>Google</b> – wszystko inne "
                            "(PDF, MIDI ze stron parafii, chórów).", wordWrap=True))
        web = QHBoxLayout()
        b = QPushButton("Szukaj w CPDL")
        b.clicked.connect(self.search_cpdl)
        web.addWidget(b)
        for name in ('IMSLP', 'Google: nuty PDF / MIDI'):
            bb = QPushButton(name)
            bb.clicked.connect(lambda _=False, n=name: self.open_web(n))
            web.addWidget(bb)
        web.addStretch()
        ol.addLayout(web)
        self.results = QListWidget()
        self.results.currentItemChanged.connect(self.load_files)
        self.results.itemDoubleClicked.connect(self.open_page)
        ol.addWidget(self.results, 1)
        self.files = QListWidget()
        self.files.setSelectionMode(QListWidget.ExtendedSelection)
        ol.addWidget(self.files, 1)
        bb = QHBoxLayout()
        self.b_page = QPushButton("Otwórz stronę utworu")
        self.b_page.clicked.connect(lambda: self.open_page(self.results.currentItem()))
        self.b_get = QPushButton("Pobierz z CPDL i dołącz")
        self.b_get.clicked.connect(self.download_selected)
        bb.addWidget(self.b_page)
        bb.addStretch()
        bb.addWidget(self.b_get)
        ol.addLayout(bb)
        self.tabs.addTab(other, "Inne źródła")

        # --- pobrane pliki (tu trafiają nuty z przeglądarki)
        box = QLabel(f"<b>Pobrane pliki</b> – nuty zapisane w folderze <i>{self.dl_dir}</i> pojawią się tu same. "
                     "Możesz też <b>przeciągnąć plik do tego okna</b>.", wordWrap=True)
        lay.addWidget(box)
        self.local = QListWidget()
        self.local.setSelectionMode(QListWidget.ExtendedSelection)
        self.local.setMinimumHeight(80)
        lay.addWidget(self.local, 1)
        lrow = QHBoxLayout()
        b_att = QPushButton("💾  ZAPISZ nuty w pieśni")
        b_att.setToolTip("Zapisuje zaznaczone pliki (albo jedyny plik z listy) jako nuty bieżącej pieśni")
        b_att.setMinimumHeight(46)
        b_att.setMinimumWidth(260)
        b_att.setStyleSheet("QPushButton { background: #7A2E3A; color: white; font-size: 16px; font-weight: bold;"
                            " border-radius: 6px; padding: 6px 18px; }"
                            "QPushButton:hover { background: #8E3846; } QPushButton:pressed { background: #5E2330; }")
        b_att.clicked.connect(self.attach_local)
        self.b_save = b_att
        b_pick = QPushButton("Wskaż plik…")
        b_pick.clicked.connect(self.pick_files)
        b_all = QPushButton("Pokaż też starsze pobrane")
        b_all.clicked.connect(lambda: self.scan_downloads(all_recent=True))
        close = QPushButton("Zamknij")
        close.clicked.connect(self.close)
        lrow.addWidget(b_pick)
        lrow.addWidget(b_all)
        lrow.addStretch()
        lrow.addWidget(b_att)
        lrow.addWidget(close)
        lay.addLayout(lrow)
        self.status = QLabel(wordWrap=True)
        lay.addWidget(self.status)
        lay.setStretchFactor(self.tabs, 5 if self.web is not None else 2)
        if self.web is not None and query:
            QTimer.singleShot(100, self.search_musescore)

        _icons(self)
        self.watcher = QFileSystemWatcher([self.dl_dir], self)
        self.watcher.directoryChanged.connect(lambda _: QTimer.singleShot(800, self.scan_downloads))
        self.poll = QTimer(self, interval=3000, timeout=self.scan_downloads)     # zapas, gdy watcher milczy
        self.poll.start()
        self.scan_downloads()

    # --- pliki lokalne
    def scan_downloads(self, all_recent=False):
        since = time.time() - 7 * 86400 if all_recent else self.opened_at
        have = {self.local.item(i).data(Qt.UserRole) for i in range(self.local.count())}
        try:
            names = os.listdir(self.dl_dir)
        except OSError:
            return
        found = []
        for n in names:
            path = os.path.join(self.dl_dir, n)
            low = n.lower()
            if path in have or not low.endswith(DOWNLOAD_EXT) or low.endswith(('.crdownload', '.part', '.tmp')):
                continue
            try:
                st = os.stat(path)
            except OSError:
                continue
            if st.st_mtime >= since and st.st_size > 0:
                found.append((st.st_mtime, path))
        for _, path in sorted(found, reverse=True):
            self.add_local(path, select=True)
        if found:
            self.status.setText(f"Nowe pliki w Pobranych: {len(found)} – zaznacz i kliknij „💾 ZAPISZ nuty w pieśni”.")

    def add_local(self, path, select=False):
        for i in range(self.local.count()):
            if self.local.item(i).data(Qt.UserRole) == path:
                return
        it = QListWidgetItem(f"{os.path.basename(path)}   ({os.path.getsize(path) // 1024 + 1} KB)")
        it.setData(Qt.UserRole, path)
        self.local.insertItem(0, it)
        it.setSelected(select)

    def pick_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Wskaż pliki z nutami", self.dl_dir,
                                                "Nuty (" + " ".join("*" + e for e in DOWNLOAD_EXT) + ");;Wszystkie pliki (*)")
        for p in paths:
            self.add_local(p, select=True)
        if paths:
            self.attach_local()

    def attach_local(self):
        items = self.local.selectedItems() or ([self.local.item(0)] if self.local.count() == 1 else [])
        if not items:
            self.status.setText("Zaznacz pliki na liście „Pobrane pliki” i kliknij „💾 ZAPISZ nuty w pieśni”.")
            return
        got = []
        for it in items:
            path = it.data(Qt.UserRole)
            try:
                with open(path, 'rb') as f:
                    got.append((os.path.basename(path), f.read()))
            except OSError as e:
                self.status.setText(f"Nie można odczytać {path}: {e}")
        if got:
            self.files_downloaded.emit(got)
            for it in items:
                it.setText("✓ " + it.text().lstrip("✓ "))
            self.status.setText(f"Dołączono: {', '.join(n for n, _ in got)}")

    # --- przeciągnij i upuść
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        got = []
        for url in e.mimeData().urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                if os.path.isfile(path):
                    with open(path, 'rb') as f:
                        got.append((os.path.basename(path), f.read()))
            elif url.scheme() in ('http', 'https'):
                try:
                    QApplication.setOverrideCursor(Qt.WaitCursor)
                    data, ctype, fname = download(url.toString())
                finally:
                    QApplication.restoreOverrideCursor()
                if ctype == 'text/html':
                    self.status.setText("To link do strony, a nie do pliku. Pobierz plik w przeglądarce – pojawi się na liście sam.")
                    continue
                got.append((fname or os.path.basename(urllib.parse.urlparse(url.toString()).path) or "nuty", data))
        if got:
            self.files_downloaded.emit(got)
            self.status.setText(f"Dołączono: {', '.join(n for n, _ in got)}")
        e.acceptProposedAction()

    # --- MuseScore
    def _build_web(self, lay):
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEnginePage
        from PySide6.QtCore import QStandardPaths
        nav = QHBoxLayout()
        self.web = QWebEngineView(self)
        root = os.path.join(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation) or
                            os.path.expanduser("~/.local/share/LiberCanticorum"), "przegladarka")
        os.makedirs(root, exist_ok=True)
        global _WEB_PROFILE
        if _WEB_PROFILE is None:            # jeden profil na cały program – logowanie w MuseScore zostaje
            _WEB_PROFILE = QWebEngineProfile("LiberCanticorum", QApplication.instance())
            _WEB_PROFILE.setPersistentStoragePath(root)
            _WEB_PROFILE.setCachePath(os.path.join(root, "cache"))
            _WEB_PROFILE.setDownloadPath(tempfile.mkdtemp(prefix="lc_nuty_"))
        self.web.setPage(QWebEnginePage(_WEB_PROFILE, self.web))
        _WEB_PROFILE.downloadRequested.connect(self._web_download)
        for txt, fn in (("◀", self.web.back), ("▶", self.web.forward), ("⟳", self.web.reload)):
            b = QPushButton(txt)
            b.setFixedWidth(36)
            b.clicked.connect(fn)
            nav.addWidget(b)
        self.addr = QLabel()
        self.addr.setStyleSheet("color: gray;")
        nav.addWidget(self.addr, 1)
        b = QPushButton("Otwórz w zwykłej przeglądarce")
        b.clicked.connect(lambda: QDesktopServices.openUrl(self.web.url()))
        nav.addWidget(b)
        lay.addLayout(nav)
        lay.addWidget(self.web, 1)
        hint = QLabel("Wybierz nuty i kliknij <b>Download</b> (PDF albo MuseScore) – plik od razu trafi do pieśni. "
                      "Pobieranie wymaga darmowego konta w MuseScore; zalogujesz się raz, program to zapamięta.",
                      wordWrap=True)
        lay.addWidget(hint)
        self.web.urlChanged.connect(lambda u: self.addr.setText(u.toString()[:120]))

    def check_webengine(self, after_install=False):
        """Próba przeglądarki w osobnym procesie; gdy działa – włącza ją, gdy nie – pokazuje dlaczego."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok, log = test_webengine()
        finally:
            QApplication.restoreOverrideCursor()
        if ok:
            QMessageBox.information(self, "MuseScore w programie",
                                    "Przeglądarka działa. Zamknij to okno i otwórz „Szukaj nut” ponownie – "
                                    "MuseScore otworzy się w oknie programu.")
            self.status.setText("Przeglądarka sprawdzona – otwórz okno ponownie.")
            return
        box = QMessageBox(self)
        box.setWindowTitle("MuseScore w programie")
        box.setIcon(QMessageBox.Warning)
        box.setText("Moduł przeglądarki " + ("zainstalował się, ale " if after_install else "") +
                    "nie uruchamia się na tym komputerze, więc program go nie używa – MuseScore otwiera się "
                    "w zwykłej przeglądarce (to działa tak samo, tylko plik dołączasz z listy pobranych).")
        box.setDetailedText(log or "(brak komunikatu)")
        b_rm = box.addButton("Odinstaluj moduł przeglądarki", QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if box.clickedButton() is b_rm:
            import subprocess
            import sys
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", "PySide6-Addons"],
                               capture_output=True, timeout=300)
            finally:
                QApplication.restoreOverrideCursor()
            self.status.setText("Moduł przeglądarki odinstalowany.")

    def search_musescore(self):
        q = self.q.text().strip()
        if not q:
            return
        url = web_search_urls(q)['MuseScore']
        self.tabs.setCurrentIndex(0)
        if self.web is not None:
            self.web.load(QUrl(url))
            self.status.setText("Szukam w MuseScore…")
        else:
            QDesktopServices.openUrl(QUrl(url))
            self.status.setText("Otworzyłem MuseScore w przeglądarce. Pobierz nuty (Download → PDF albo MuseScore) – "
                                "plik pojawi się poniżej.")

    def _web_download(self, req):
        if req.page() is not None and self.web is not None and req.page() is not self.web.page():
            return                                    # pobieranie z innego okna
        try:
            req.setDownloadDirectory(tempfile.mkdtemp(prefix="lc_nuty_"))
        except Exception:
            pass
        req.isFinishedChanged.connect(lambda r=req: self._web_done(r))
        req.accept()
        self.status.setText(f"Pobieram: {req.downloadFileName()}…")

    def _web_done(self, req):
        from PySide6.QtWebEngineCore import QWebEngineDownloadRequest
        if req.state() != QWebEngineDownloadRequest.DownloadCompleted:
            self.status.setText(f"Pobieranie przerwane: {req.downloadFileName()}")
            return
        path = os.path.join(req.downloadDirectory(), req.downloadFileName())
        try:
            with open(path, 'rb') as f:
                data = f.read()
        except OSError as e:
            self.status.setText(f"Nie można odczytać pobranego pliku: {e}")
            return
        self.add_local(path)
        if self.local.count():
            self.local.item(0).setText("✓ " + self.local.item(0).text())
        self.files_downloaded.emit([(req.downloadFileName(), data)])
        self.status.setText(f"Dołączono do pieśni: {req.downloadFileName()}")

    def install_webengine(self):
        """Doinstaluj QtWebEngine (PySide6-Addons w tej samej wersji co PySide6) do środowiska programu."""
        import sys
        import PySide6
        from PySide6.QtCore import QProcess
        if QMessageBox.question(self, "MuseScore w programie",
                                "Program pobierze i zainstaluje moduł przeglądarki (PySide6-Addons, ok. 150 MB).\n"
                                "Potrzebny jest internet. Po instalacji uruchom program ponownie.\n\nZainstalować teraz?") \
                != QMessageBox.Yes:
            return
        self.proc = QProcess(self)
        self.status.setText("Instaluję moduł przeglądarki… (to potrwa kilka minut)")
        log = []
        self.proc.readyReadStandardOutput.connect(lambda: log.append(bytes(self.proc.readAllStandardOutput()).decode(
            'utf-8', 'replace')) or self.status.setText("Instaluję… " + log[-1].strip().splitlines()[-1][:100]
                                                         if log[-1].strip() else self.status.text()))
        self.proc.readyReadStandardError.connect(lambda: log.append(bytes(self.proc.readAllStandardError()).decode(
            'utf-8', 'replace')))

        def done(code, _status):
            if code == 0:
                self.status.setText("Zainstalowano – sprawdzam, czy przeglądarka działa…")
                QApplication.processEvents()
                self.check_webengine(after_install=True)
            else:
                QMessageBox.warning(self, "MuseScore w programie", "Instalacja się nie udała:\n" +
                                    "".join(log)[-1500:])
        self.proc.finished.connect(done)
        self.proc.start(sys.executable, ["-m", "pip", "install", "--disable-pip-version-check",
                                         f"PySide6-Addons=={PySide6.__version__}"])

    # --- sieć
    def open_web(self, name):
        QDesktopServices.openUrl(QUrl(web_search_urls(self.q.text())[name]))
        self.status.setText("Pobierz plik w przeglądarce (PDF, MuseScore .mscz, MIDI) – pojawi się powyżej na liście „Pobrane”.")

    def _busy(self, on, msg=""):
        self.status.setText(msg)
        if on:
            QApplication.setOverrideCursor(Qt.WaitCursor)
        else:
            QApplication.restoreOverrideCursor()
        QApplication.processEvents()

    def search_cpdl(self):
        self.results.clear()
        self.files.clear()
        self._busy(True, "Szukam w CPDL…")
        try:
            res = cpdl_search(self.q.text().strip())
        except Blocked as e:
            self._busy(False, f"CPDL nie pozwala programom na wyszukiwanie ({e}) – otwieram CPDL w przeglądarce. "
                              "Pobrany tam plik pojawi się powyżej na liście „Pobrane”.")
            self.open_web('CPDL (strona)')
            return
        except Exception as e:
            self._busy(False, f"Brak połączenia z CPDL ({e}) – otwieram CPDL w przeglądarce. "
                              "Pobrany tam plik pojawi się powyżej na liście „Pobrane”.")
            self.open_web('CPDL (strona)')
            return
        self._busy(False, f"Znaleziono: {len(res)}" if res else "Brak wyników – spróbuj tytułu łacińskiego lub nazwiska kompozytora.")
        for title, snip in res:
            it = QListWidgetItem(title)
            it.setToolTip(snip)
            it.setData(Qt.UserRole, title)
            self.results.addItem(it)

    def load_files(self, item, _prev=None):
        self.files.clear()
        if not item:
            return
        self._busy(True, "Pobieram listę plików…")
        try:
            files = cpdl_files(item.data(Qt.UserRole))
        except Exception as e:
            self._busy(False, f"Błąd: {e} – użyj „Otwórz stronę utworu”.")
            return
        self._busy(False, f"Plików: {len(files)}" if files else "Ta strona nie ma plików (może to strona kompozytora).")
        for name, url in files:
            it = QListWidgetItem(name)
            it.setData(Qt.UserRole, url)
            self.files.addItem(it)

    def open_page(self, item):
        if item:
            QDesktopServices.openUrl(QUrl("https://www.cpdl.org/wiki/index.php/" + urllib.parse.quote(item.data(Qt.UserRole).replace(' ', '_'))))

    def download_selected(self):
        items = self.files.selectedItems()
        if not items:
            return
        got = []
        self._busy(True, "Pobieram…")
        try:
            for it in items:
                data, _, _ = download(it.data(Qt.UserRole))
                got.append((it.text(), data))
        except Exception as e:
            self._busy(False, f"Błąd pobierania: {e} – pobierz w przeglądarce („Otwórz stronę utworu”).")
            if not got:
                return
        else:
            self._busy(False, f"Pobrano: {len(got)}")
        self.files_downloaded.emit(got)

    def closeEvent(self, e):
        self.poll.stop()
        if self.web is not None and _WEB_PROFILE is not None:
            try:
                _WEB_PROFILE.downloadRequested.disconnect(self._web_download)
            except Exception:
                pass
        super().closeEvent(e)


# =====================================================================
# Przeglądarka nut (PDF, obrazy, MuseScore po konwersji)
# =====================================================================

class ScoreViewer(QDialog):
    """Podgląd nut: strona po stronie (strzałki, spacja, pedał Bluetooth, kliknięcie),
    dopasowanie do szerokości lub całej strony, dwie strony obok siebie, pełny ekran."""

    def __init__(self, title, pages, info="", midi=None, open_external=None, parent=None, score=None):
        super().__init__(parent)
        self.score = score
        self.setWindowTitle(f"Nuty – {title}")
        self.setModal(False)
        self.pages = [QImage.fromData(p) for p in pages]
        self.pages = [p for p in self.pages if not p.isNull()]
        self.i, self.mode = 0, 'page'          # 'page' (cała strona) | 'width' (do szerokości, przewijanie)
        self.midi, self.title = midi, title
        self.resize(1000, 800)
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        for txt, fn in (("◀", lambda: self.step(-1)), ("▶", lambda: self.step(1))):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            bar.addWidget(b)
        self.lbl = QLabel()
        bar.addWidget(self.lbl)
        self.b_mode = QPushButton("Do szerokości")
        self.b_mode.clicked.connect(self.toggle_mode)
        bar.addWidget(self.b_mode)
        self.two = QCheckBox("Dwie strony")
        self.two.setChecked(True)
        self.two.toggled.connect(self.draw)
        bar.addWidget(self.two)
        bfs = QPushButton("Pełny ekran (F11)")
        bfs.clicked.connect(self.toggle_fs)
        bar.addWidget(bfs)
        bar.addStretch()
        if midi:
            bm = QPushButton("MIDI – odtwarzanie głosów")
            bm.clicked.connect(self.play_midi)
            bar.addWidget(bm)
        if open_external:
            be = QPushButton("Otwórz w MuseScore / programie")
            be.clicked.connect(open_external)
            bar.addWidget(be)
        lay.addLayout(bar)
        if info:
            il = QLabel(info, wordWrap=True)
            il.setStyleSheet("color: gray;")
            lay.addWidget(il)
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignCenter)
        self.scroll.setStyleSheet("background:#5a5a5a;")
        self.canvas = QLabel()
        self.canvas.setAlignment(Qt.AlignCenter)
        self.scroll.setWidget(self.canvas)
        self.scroll.setWidgetResizable(True)
        lay.addWidget(self.scroll, 1)
        for key, fn in (("Right", lambda: self.step(1)), ("PgDown", lambda: self.step(1)), ("Space", lambda: self.step(1)),
                        ("Left", lambda: self.step(-1)), ("PgUp", lambda: self.step(-1)), ("Home", lambda: self.go(0)),
                        ("End", lambda: self.go(len(self.pages) - 1)), ("F11", self.toggle_fs), ("Esc", self.esc)):
            QShortcut(QKeySequence(key), self, activated=fn)
        self.canvas.mousePressEvent = lambda e: self.step(-1 if e.position().x() < self.canvas.width() / 3 else 1)
        _icons(self)
        QTimer.singleShot(0, self.draw)

    def per_view(self):
        vp = self.scroll.viewport()
        return 2 if self.mode == 'page' and self.two.isChecked() and vp.width() > vp.height() * 1.15 and len(self.pages) > 1 else 1

    def draw(self):
        if not self.pages:
            self.canvas.setText("Brak podglądu.")
            return
        vp = self.scroll.viewport()
        n = self.per_view()
        imgs = self.pages[self.i:self.i + n]
        if self.mode == 'width':
            w = vp.width() - 20
            img = imgs[0].scaledToWidth(max(100, w), Qt.SmoothTransformation)
            self.canvas.setPixmap(QPixmap.fromImage(img))
        else:
            W, H = vp.width() - 10, vp.height() - 10
            scaled = [im.scaled(max(50, (W - 8 * (n - 1)) // n), max(50, H), Qt.KeepAspectRatio, Qt.SmoothTransformation) for im in imgs]
            pm = QPixmap(sum(s.width() for s in scaled) + 8 * (len(scaled) - 1), max(s.height() for s in scaled))
            pm.fill(QColor('#5a5a5a'))
            p = QPainter(pm)
            x = 0
            for s in scaled:
                p.drawImage(x, 0, s)
                x += s.width() + 8
            p.end()
            self.canvas.setPixmap(pm)
        last = min(len(self.pages), self.i + n)
        self.lbl.setText(f"strona {self.i + 1}{'–' + str(last) if last > self.i + 1 else ''} / {len(self.pages)}")

    def step(self, d):
        self.go(self.i + d * self.per_view())

    def go(self, i):
        self.i = max(0, min(len(self.pages) - 1, i))
        self.scroll.verticalScrollBar().setValue(0)
        self.draw()

    def toggle_mode(self):
        self.mode = 'width' if self.mode == 'page' else 'page'
        self.b_mode.setText("Cała strona" if self.mode == 'width' else "Do szerokości")
        self.draw()

    def toggle_fs(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()
        QTimer.singleShot(100, self.draw)

    def esc(self):
        if self.isFullScreen():
            self.toggle_fs()
        else:
            self.close()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.draw)

    def play_midi(self):
        try:
            dlg = MidiPlayerDialog(self.midi, self.title, self, score=self.score)
            dlg.show()
        except Exception as e:
            QLabel(str(e)).show()


# =====================================================================
# Nuty PDF -> obrazy stron (tablet, telefon, śpiewnik HTML)
# =====================================================================

def pdf_page_count(data):
    try:
        import pypdfium2 as pdfium
        return len(pdfium.PdfDocument(data))
    except ImportError:
        from pypdf import PdfReader
        return len(PdfReader(io.BytesIO(data)).pages)


def pdf_pages_to_jpeg(data, width=1400, quality=80, max_pages=60):
    """Renderuje strony PDF do JPEG (pypdfium2). Zwraca listę bajtów; [] gdy brak biblioteki."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return []
    out = []
    doc = pdfium.PdfDocument(data)
    try:
        for i in range(min(len(doc), max_pages)):
            page = doc[i]
            w_pt = page.get_width()
            bmp = page.render(scale=width / w_pt)
            img = bmp.to_pil().convert("RGB")
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=quality, optimize=True)
            out.append(buf.getvalue())
    finally:
        doc.close()
    return out


# =====================================================================
# MIDI: wczytanie, głosy, synteza
# =====================================================================

@dataclass
class Voice:
    name: str
    notes: list = field(default_factory=list)       # (start_s, dur_s, pitch, velocity)
    enabled: bool = True
    volume: float = 1.0
    instrument: str = None                           # None = brzmienie wspólne
    program: int = None                              # program GM zapisany w pliku (gdy plik o to prosi)
    chords: bool = False                             # podkład z symboli akordów (MuseScore: osobny kanał)

    @property
    def mean_pitch(self):
        return sum(n[2] for n in self.notes) / len(self.notes) if self.notes else 0

    def polyphony(self):
        ev = sorted([(n[0], 1) for n in self.notes] + [(n[0] + n[1] - 1e-4, -1) for n in self.notes])
        cur = best = 0
        for _, d in ev:
            cur += d
            best = max(best, cur)
        return best


def _need(module):
    try:
        return __import__(module)
    except ImportError:
        raise RuntimeError(f"Ta funkcja wymaga pakietu {module}:\n  pip install {module}")


def load_midi(data):
    """Zwraca (lista głosów, długość w s). Głos = (ścieżka, kanał); perkusja (kanał 10) pomijana."""
    mido = _need('mido')
    mid = mido.MidiFile(file=io.BytesIO(data))
    events = []
    names = {}
    for ti, tr in enumerate(mid.tracks):
        tick = 0
        for msg in tr:
            tick += msg.time
            if msg.type == 'track_name' and msg.name.strip():
                names.setdefault(ti, msg.name.strip())
            events.append((tick, 0 if msg.type == 'set_tempo' else 1, ti, msg))
    events.sort(key=lambda e: (e[0], e[1]))
    tempo, last, t = 500000, 0, 0.0
    open_notes, groups, progs = {}, {}, {}
    use_prog = any(m.type == 'marker' and m.text.startswith('lc:programs') for tr in mid.tracks for m in tr)
    for tick, _, ti, msg in events:
        if tick != last:
            t += mido.tick2second(tick - last, mid.ticks_per_beat, tempo)
            last = tick
        if msg.type == 'set_tempo':
            tempo = msg.tempo
        elif msg.type == 'program_change' and use_prog:
            progs.setdefault((ti, msg.channel), msg.program)
        elif msg.type in ('note_on', 'note_off') and msg.channel != 9:
            key = (ti, msg.channel, msg.note)
            if key in open_notes:
                start, vel = open_notes.pop(key)
                groups.setdefault((ti, msg.channel), []).append((start, max(0.03, t - start), msg.note, vel))
            if msg.type == 'note_on' and msg.velocity > 0:
                open_notes[key] = (t, msg.velocity)
    for (ti, ch, note), (start, vel) in open_notes.items():
        groups.setdefault((ti, ch), []).append((start, 0.5, note, vel))
    chord_keys = _chord_channels(groups)
    voices = []
    per_track = {}
    for ti, ch in groups:
        per_track[ti] = per_track.get(ti, 0) + 1
    for (ti, ch), notes in sorted(groups.items()):
        name = names.get(ti, f"Ścieżka {ti + 1}")
        if per_track[ti] > 1:
            name += f" (kanał {ch + 1})"
        if (ti, ch) in chord_keys:
            voices.append(Voice("Akordy (symbole akordów)", sorted(notes), program=PROG_CHORDS, chords=True))
            continue
        voices.append(Voice(name, sorted(notes), program=progs.get((ti, ch))))
    length = max((n[0] + n[1] for v in voices for n in v.notes), default=0)
    return voices, length


PROG_CHORDS = 19                                     # podkład akordowy gra na organach (Church Organ)


def _chord_channels(groups):
    """Kanały, które są podkładem z symboli akordów: w tej samej ścieżce jest inny kanał (melodia),
    a ten gra prawie wyłącznie akordy (≥ 3 dźwięki naraz) – tak MuseScore 4 zapisuje odtwarzanie symboli akordów."""
    out = set()
    for (ti, ch), notes in groups.items():
        others = [k for k in groups if k[0] == ti and k != (ti, ch)]
        if not others or len(notes) < 6:
            continue
        starts = {}
        for n in notes:
            starts.setdefault(round(n[0], 2), []).append(n)
        chordal = sum(1 for g in starts.values() if len(g) >= 3)
        if chordal >= 0.7 * len(starts):
            out.add((ti, ch))
    return out


def midi_bpm(data):
    """Tempo z pliku MIDI w ćwierćnutach na minutę: (początkowe, czy zmienia się w utworze)."""
    try:
        mido = _need('mido')
        mid = mido.MidiFile(file=io.BytesIO(data))
        tempos = []
        for tr in mid.tracks:
            tick = 0
            for msg in tr:
                tick += msg.time
                if msg.type == 'set_tempo':
                    tempos.append((tick, msg.tempo))
        tempos.sort(key=lambda x: x[0])
        if not tempos:
            return 120.0, False
        return 60_000_000 / tempos[0][1], len({t for _, t in tempos}) > 1
    except Exception:
        return 120.0, False


def midi_timing(data):
    """Mapa tempa i chwile wejścia nut z pliku MIDI: (tpb, [(tick, us/ćwierćnutę)], ticki wejść, ms wejść)."""
    mido = _need('mido')
    mid = mido.MidiFile(file=io.BytesIO(data))
    tempos, onsets = [(0, 500000)], set()
    for tr in mid.tracks:
        tick = 0
        for msg in tr:
            tick += msg.time
            if msg.type == 'set_tempo':
                tempos.append((tick, msg.tempo))
            elif msg.type == 'note_on' and msg.velocity > 0:      # z perkusją: w nutach też ma swoje pozycje
                onsets.add(tick)
    tempos.sort(key=lambda x: x[0])                      # stabilnie: tempo z pliku w ticku 0 zastępuje domyślne 120
    tpb = mid.ticks_per_beat
    pts, ms = [], 0.0                                   # punkty załamania: (tick, ms, us/ćwierćnutę)
    last_tick, cur = 0, 500000
    for tk, tp in tempos:
        ms += (tk - last_tick) * cur / tpb / 1000
        pts.append((tk, ms, tp))
        last_tick, cur = tk, tp

    def tick2ms(t):
        i = max(0, sum(1 for p in pts if p[0] <= t) - 1)
        tk, base, tp = pts[i]
        return base + (t - tk) * tp / tpb / 1000

    ot = sorted(onsets)
    return tpb, tick2ms, ot, [tick2ms(t) for t in ot]


def load_midi_lyrics(data):
    """Słowa zapisane w pliku MIDI (karaoke .kar / meta 'lyrics'): [(czas_s, sylaba)]."""
    mido = _need('mido')
    mid = mido.MidiFile(file=io.BytesIO(data))
    out, tempo, t, last = [], 500000, 0.0, 0
    events = []
    for tr in mid.tracks:
        tick = 0
        for msg in tr:
            tick += msg.time
            events.append((tick, msg))
    events.sort(key=lambda e: e[0])
    for tick, msg in events:
        if tick != last:
            t += mido.tick2second(tick - last, mid.ticks_per_beat, tempo)
            last = tick
        if msg.type == 'set_tempo':
            tempo = msg.tempo
        elif msg.type in ('lyrics', 'text') and msg.text.strip() and not msg.text.startswith('@'):
            raw = msg.text.encode('latin-1', 'replace')          # mido czyta tekst jako latin-1
            for enc in ('utf-8', 'cp1250'):                     # polskie pliki: UTF-8 albo Windows-1250
                try:
                    txt = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            out.append((t, txt))
    lyr = [x for x in out if x[1] not in ('\r', '\n')]
    return lyr if sum(1 for _ in lyr) >= 4 else []


def _syllable(w):
    """Sylaba z MIDI: '/' i '\\' (karaoke) = podział wiersza; dywiz na końcu = część słowa."""
    w = w.replace('/', ' ').replace('\\', ' ').replace('\r', ' ').replace('\n', ' ')
    if w.rstrip().endswith('-') and not w.endswith(' '):
        return w.rstrip()[:-1]
    return w


def lyric_layout(lyrics, max_len=11, gap=1.6):
    """Grupuje sylaby śpiewane jednocześnie (różne zwrotki) i dzieli na frazy.
    Zwraca (grupy: [(czas, [sylaba_zwrotki1, sylaba_zwrotki2, …])], frazy: [(początek, koniec)])."""
    groups = []
    for t, w in lyrics:
        w = _syllable(w)
        if groups and abs(t - groups[-1][0]) < 0.03:
            groups[-1][1].append(w)
        else:
            groups.append((t, [w]))
    # sylaba bez spacji na końcu = dalsza część słowa (MuseScore dzieli słowa na sylaby bez dywizu)
    chunks, start = [], 0
    punct = re.compile(r'[.,;:!?…]["”»)]?\s*$')
    for k in range(len(groups)):
        syl = groups[k][1]
        word_end = all(w.endswith(' ') or punct.search(w) for w in syl)      # koniec słowa we wszystkich zwrotkach
        sentence = any(re.search(r'[.!?…]["”»)]?\s*$', w) for w in syl)
        end_phrase = word_end and (sentence or (any(punct.search(w) for w in syl) and k + 1 - start >= 6))
        long_gap = k + 1 < len(groups) and groups[k + 1][0] - groups[k][0] > gap
        too_long = k + 1 - start >= max_len and word_end
        if end_phrase or long_gap or too_long or k == len(groups) - 1:
            chunks.append((start, k + 1))
            start = k + 1
    return groups, chunks or [(0, len(groups))]


def split_chords(voice, n=None):
    """Rozdziela akordy jednej ścieżki na osobne głosy wg wysokości (góra = 1. głos).
    Nuty zaczynające się razem są sortowane od najwyższej; wytrzymane nuty z wcześniejszych
    akordów przesuwają numerację (np. gdy bas trzyma, a górne głosy się ruszają)."""
    n = n or min(4, voice.polyphony())
    if n <= 1:
        return [Voice(voice.name, list(voice.notes), program=voice.program)]
    out = [Voice(f"{voice.name} – głos {k + 1}", program=voice.program) for k in range(n)]
    notes = sorted(voice.notes, key=lambda x: (x[0], -x[2]))
    assigned = []                                  # (koniec, wysokość, głos)
    i = 0
    while i < len(notes):
        t0 = notes[i][0]
        group = []
        while i < len(notes) and notes[i][0] - t0 < 0.03:
            group.append(notes[i])
            i += 1
        held = [a for a in assigned if a[0] > t0 + 0.03]
        free = [k for k in range(n) if k not in {a[2] for a in held}] or list(range(n))
        # wolne głosy po kolei od góry; jeśli nut więcej niż głosów – nadmiar do najniższego
        for j, nt in enumerate(group):
            k = free[min(j, len(free) - 1)]
            out[k].notes.append(nt)
            assigned.append((nt[0] + nt[1], nt[2], k))
    return [v for v in out if v.notes]


def _revoice_below(notes, sung):
    """Akordy pod melodią: bas zostaje, wyższe dźwięki akordu, które sięgają ponad najniższy śpiewany
    w tym czasie dźwięk, schodzą o oktawę (aż będą pod nim, ale nad basem). Dźwięki się nie dublują."""
    groups = {}
    for n in notes:
        groups.setdefault(round(n[0], 2), []).append(n)
    out = []
    for t0, g in sorted(groups.items()):
        end = max(n[0] + n[1] for n in g)
        during = [n[2] for n in sung if n[0] < end - 0.02 and n[0] + n[1] > t0 + 0.02]
        g = sorted(g, key=lambda n: n[2])
        bass = g[0][2]
        used = {bass}
        out.append(g[0])
        lim = min(during) if during else None
        for a, b, p, c in g[1:]:
            if lim is not None:
                while p >= lim and p - 12 > bass:
                    p -= 12
            if p not in used:
                used.add(p)
                out.append((a, b, p, int(c * 0.85)))
    return sorted(out)


def prepare_voices(raw, split=True, chords_low=True):
    """Głosy do odtwarzania. Podkład z symboli akordów nie jest dzielony; gdy wchodzi w zakres melodii,
    gra oktawę niżej i ciszej, żeby nie zagłuszał i nie krzyżował się z głosami śpiewanymi."""
    voices, acc = [], []
    for v in raw:
        if v.chords:
            acc.append(v)
            continue
        voices += split_chords(v) if split else [Voice(v.name, list(v.notes), program=v.program)]
    voices = [Voice(v.name, sorted(v.notes), program=v.program) for v in voices]
    sung = sorted((n for v in voices for n in v.notes), key=lambda n: n[0])
    for v in acc:
        notes = sorted(v.notes)
        if chords_low and sung:
            notes = _revoice_below(notes, sung)
        nv = Voice(v.name, notes, program=v.program, chords=True)
        nv.volume = 0.6
        voices.append(nv)
    sing = [v for v in voices if not v.chords]
    if len(sing) == 4:                         # czterogłos: nazwij S A T B wg średniej wysokości
        for name, v in zip(SATB, sorted(sing, key=lambda v: -v.mean_pitch)):
            v.name = f"{name}  ({v.name})" if not v.name.startswith(tuple(SATB)) else v.name
        voices = sorted(sing, key=lambda v: -v.mean_pitch) + [v for v in voices if v.chords]
    return voices


def synthesize(voices, tempo=1.0, transpose=0, practice=None, sr=None, instrument='wb:proste', organ=0.0,
               organ_instr='sf:0:19', sf=None, progress=None):
    """Synteza głosów wybranym brzmieniem (wbudowanym lub z SoundFontu – modul_brzmienia).
    practice – indeks ćwiczonego głosu (reszta ciszej); organ – głośność podkładu organowego 0..1
    dublującego głosy śpiewane."""
    np = _need('numpy')
    import modul_brzmienia as B
    sr = sr or B.SR
    active = [(i, v) for i, v in enumerate(voices) if v.enabled and v.notes]
    length = max((n[0] + n[1] for _, v in active for n in v.notes), default=0) / tempo + 3.0
    buf = np.zeros(int(length * sr) + 1, np.float32)
    total = sum(len(v.notes) for _, v in active) or 1
    done = 0
    for i, v in active:
        gain = v.volume * (1.0 if practice is None or practice == i else 0.25)
        instr = v.instrument or instrument
        layer = organ if organ > 0 and sf is not None and not B.is_organ(instr) else 0.0
        for k, (start, dur, pitch, vel) in enumerate(v.notes):
            s, d = start / tempo, max(0.03, dur / tempo)
            seg = B.render_note(instr, pitch + transpose, d, vel, sf, sr, seed=i * 1000 + k) * gain
            if layer:
                seg2 = B.render_note(organ_instr, pitch + transpose, d, 80, sf, sr, seed=k) * (gain * layer)
                m = max(len(seg), len(seg2))
                seg = np.pad(seg, (0, m - len(seg))) + np.pad(seg2, (0, m - len(seg2)))
            a = int(s * sr)
            if a < len(buf):
                buf[a:a + len(seg)] += seg[:len(buf) - a]
            done += 1
            if progress and done % 40 == 0:
                progress(done, total)
    nz = np.nonzero(np.abs(buf) > 1e-4)[0]
    buf = buf[:nz[-1] + int(0.3 * sr)] if len(nz) else buf[:sr]
    peak = float(np.abs(buf).max()) if len(buf) else 0
    if peak > 0:
        buf *= 0.8 / peak
    return buf, sr


def write_wav(path, buf, sr):
    np = _need('numpy')
    pcm = (np.clip(buf, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def midi_note_name(p):
    return ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "B", "H"][p % 12] + str(p // 12 - 1)


# =====================================================================
# Wałek pianoli
# =====================================================================

class PianoRoll(QWidget):
    seek = Signal(float)

    PX_PER_S = 90

    def __init__(self):
        super().__init__()
        self.voices, self.length, self.pos, self.tempo, self.transpose = [], 0, 0.0, 1.0, 0
        self.setMinimumHeight(260)

    def set_data(self, voices, length, tempo, transpose):
        self.voices, self.length, self.tempo, self.transpose = voices, length, tempo, transpose
        self.setMinimumWidth(int(length / tempo * self.PX_PER_S) + 80)
        self.update()

    def set_pos(self, s):
        self.pos = s
        self.update()

    def mousePressEvent(self, e):
        self.seek.emit(max(0.0, (e.position().x() - 40) / self.PX_PER_S))

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#16181d'))
        notes = [n for v in self.voices for n in v.notes]
        if not notes:
            p.setPen(QColor('#aaa'))
            p.drawText(self.rect(), Qt.AlignCenter, "Brak nut")
            return
        lo = min(n[2] for n in notes) + self.transpose - 2
        hi = max(n[2] for n in notes) + self.transpose + 2
        h = self.height() - 20
        rowh = h / (hi - lo + 1)
        x0 = 40
        # linie oktaw C
        p.setFont(QFont("Sans", 8))
        for pitch in range(lo, hi + 1):
            y = 10 + (hi - pitch) * rowh
            if pitch % 12 == 0:
                p.setPen(QColor('#3a3f4a'))
                p.drawLine(x0, int(y + rowh), self.width(), int(y + rowh))
                p.setPen(QColor('#8a93a3'))
                p.drawText(QRectF(0, y - 2, x0 - 4, rowh + 4), Qt.AlignRight | Qt.AlignVCenter, midi_note_name(pitch))
        # takty co sekundę
        p.setPen(QColor('#22262d'))
        for sec in range(int(self.length / self.tempo) + 1):
            x = x0 + sec * self.PX_PER_S
            p.drawLine(int(x), 0, int(x), self.height())
        for i, v in enumerate(self.voices):
            c = QColor(VOICE_COLORS[i % len(VOICE_COLORS)])
            if not v.enabled:
                c.setAlpha(45)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            for start, dur, pitch, vel in v.notes:
                pp = pitch + self.transpose
                p.drawRoundedRect(QRectF(x0 + start / self.tempo * self.PX_PER_S, 10 + (hi - pp) * rowh + 1,
                                         max(3, dur / self.tempo * self.PX_PER_S - 1), max(2, rowh - 2)), 2, 2)
        x = x0 + self.pos * self.PX_PER_S
        p.setPen(QPen(QColor('#ffffff'), 2))
        p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        p.end()


# =====================================================================
# Nuty ze słowami zsynchronizowane z odtwarzaniem
# =====================================================================

class _ScoreCanvas(QWidget):
    """Wszystkie strony nut jedna pod drugą + kursor."""
    def __init__(self, owner):
        super().__init__()
        self.o = owner

    def paintEvent(self, e):
        o = self.o
        p = QPainter(self)
        p.fillRect(e.rect(), QColor(106, 106, 106))
        x0 = o._x0()
        st = getattr(o, 'sketch', None)
        for i, (top, pm) in enumerate(o._layout()):
            if top + pm.height() < e.rect().top() or top > e.rect().bottom():
                continue
            p.drawPixmap(int(x0), int(top), pm)
            p.setPen(QColor(230, 230, 230))
            p.drawText(QRectF(x0 + pm.width() + 6, top, 60, 20), Qt.AlignLeft, str(i + 1))
            if st is not None and st.visible:                 # szkic na tej stronie (modul_szkic)
                import modul_szkic as SK
                sid, name = o.sketch_key()
                items = list(st.items(sid, name, i)) + (o.sk_input.drawing(i) if o.sk_input else [])
                SK.paint(p, items, QRectF(int(x0), int(top), pm.width(), pm.height()))
        r = o.cursor_rect()
        if r is not None:
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(r, QColor(255, 200, 0, 70))
            p.setPen(QPen(QColor(220, 40, 30), 3))
            p.drawLine(QPointF(r.left() + 2, r.top()), QPointF(r.left() + 2, r.bottom()))
        p.end()

    def mousePressEvent(self, e):
        o = self.o
        if o.sk_input is not None and o.sk_input.press(e.position()):
            return
        o._click(e.position())

    def mouseMoveEvent(self, e):
        o = self.o
        if o.sk_input is not None:
            o.sk_input.move(e.position())

    def mouseReleaseEvent(self, e):
        o = self.o
        if o.sk_input is not None:
            o.sk_input.release(e.position())


class ScoreFollow(QScrollArea):
    """Strony nut (PDF z MuseScore) jedna pod drugą, z kursorem na bieżącej nucie.
    Widok sam podąża za kursorem; po ręcznym przewinięciu kilka sekund czeka, aż skończysz oglądać.
    Pozycje nut pochodzą z pliku .spos MuseScore."""
    seek = Signal(float)                          # czas w nutach (ms)
    GAP = 14

    def __init__(self, pdf, spos, timing=None):
        """timing – wynik midi_timing() pliku MIDI z tego samego utworu; służy do ustalenia,
        w jakich jednostkach MuseScore zapisał czasy pozycji (ms w MuseScore 3, inne w MuseScore 4)."""
        super().__init__()
        import bisect
        import xml.etree.ElementTree as ET
        self.bisect = bisect
        self.setWidgetResizable(False)
        self.setStyleSheet("QScrollArea{background:#6a6a6a;}")
        self.canvas = _ScoreCanvas(self)
        self.setWidget(self.canvas)
        self.sketch, self.sk_input = None, None
        self.sketch_key = lambda: (None, None)
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(pdf)
        self.page_pts = [(doc[i].get_width(), doc[i].get_height()) for i in range(len(doc))]
        doc.close()
        self.pages = [QImage.fromData(b) for b in pdf_pages_to_jpeg(pdf, width=1600, quality=88)]
        root = ET.fromstring(spos)
        self.el = {}
        for e in root.iter('element'):
            self.el[e.get('id')] = tuple(float(e.get(a)) for a in ('x', 'y', 'sx', 'sy')) + (int(float(e.get('page', 0))),)
        raw = sorted((float(e.get('position')), e.get('elid')) for e in root.iter('event') if e.get('elid') in self.el)
        conv, self.unit = self._choose_units([p for p, _ in raw], timing)
        self.events = [(conv(p), elid) for p, elid in raw]
        self.times = [t for t, _ in self.events]
        self.k = self._choose_scale()
        self.cur_page, self.cur_ev, self._cache = 0, -1, {}
        self._user_until = 0.0                     # do kiedy nie przewijać automatycznie (ręczne przewijanie)
        self._auto = False
        for sb in (self.verticalScrollBar(), self.horizontalScrollBar()):
            sb.valueChanged.connect(self._scrolled)
        QTimer.singleShot(0, lambda: self.set_time(0, force=True))

    # ---------- jednostki ----------
    def _choose_scale(self):
        """Ile punktów PDF na jednostkę współrzędnych .spos. MuseScore 3: 1/12 px przy 300 DPI;
        MuseScore 4 zapisuje w innej skali – wybieramy tę, przy której nuty mieszczą się na stronie."""
        if not self.el or not self.page_pts:
            return 72 / 3600
        W, H = self.page_pts[0]
        far_x = max(x + sx for x, y, sx, sy, pg in self.el.values()) or 1
        far_y = max(y + sy for x, y, sx, sy, pg in self.el.values()) or 1
        cands = [72 / 3600, 72 / 4320, 72 / 12000, 72 / 14400, 72 / 300, 72 / 360, 72 / 1200, 1.0]
        ok = [k for k in cands if 0.55 <= far_x * k / W <= 1.0 and far_y * k <= H * 1.02]
        if ok:
            return min(ok, key=lambda k: abs(far_x * k / W - 0.88))
        return 0.88 * W / far_x                      # nieznana skala – dopasuj do szerokości strony

    def _choose_units(self, positions, timing):
        """Wybiera przeliczenie czasu pozycji na ms, które najlepiej trafia w wejścia nut w MIDI."""
        ident = (lambda p: float(p)), "ms"
        if not timing or not positions or not timing[3]:
            return ident
        tpb, tick2ms, on_ticks, on_ms = timing
        pmax = max(positions) or 1
        cands = [ident, ((lambda p: p * 1000.0), "s"), ((lambda p: tick2ms(p)), "tiki"),
                 ((lambda p: tick2ms(p * tpb / 480.0)), "tiki/480"),
                 ((lambda p: tick2ms(p * on_ticks[-1] / pmax)), "tiki (skala)"),
                 ((lambda p: p * on_ms[-1] / pmax), "liniowo")]
        sample = positions[:: max(1, len(positions) // 300)]
        best, best_err = ident, 1e18
        for f, name in cands:
            errs = []
            for p in sample:
                t = f(p)
                j = self.bisect.bisect_left(on_ms, t)
                d = min(abs(t - on_ms[k]) for k in (j - 1, j) if 0 <= k < len(on_ms))
                errs.append(d)
            errs.sort()
            err = errs[len(errs) // 2] + 0.2 * errs[int(len(errs) * 0.9)]
            if f(pmax) > on_ms[-1] * 1.5 + 2000:            # wyraźnie dłużej niż utwór – odrzuć
                err += 1e9
            if err < best_err:
                best, best_err = (f, name), err
        return best

    # ---------- powiększenie i układ ----------
    zoom = 1.0                       # 1.0 = szerokość okna; mniej = widać więcej taktów (cała fraza / strona)
    zoom_changed = Signal(float)

    def _width(self):
        return max(150, int((self.viewport().width() - 40) * self.zoom))

    def _layout(self):
        """[(góra strony w pikselach, pixmapa)] dla bieżącej szerokości."""
        w = self._width()
        if self._cache.get('w') != w:
            pms, top = [], self.GAP
            for img in self.pages:
                pm = QPixmap.fromImage(img.scaledToWidth(w, Qt.SmoothTransformation))
                pms.append((top, pm))
                top += pm.height() + self.GAP
            self._cache = {'w': w, 'pages': pms, 'h': top}
        size = (max(self.viewport().width(), w + 80), self._cache['h'])
        if self.canvas.size().toTuple() != size:
            self.canvas.resize(*size)
        return self._cache['pages']

    def _x0(self):
        return max(10, (self.canvas.width() - self._width()) / 2)

    def set_sketch(self, store, key_fn):
        """Szkic na nutach (modul_szkic) – ten sam co w widoku stron bez kursora."""
        import modul_szkic as SK
        self.sketch, self.sketch_key = store, key_fn
        self.sk_input = SK.SketchInput(self, store, key_fn, self._page_at, self.canvas.update)
        store.changed.connect(self.canvas.update)

    def _page_at(self, pt):
        x0 = self._x0()
        for i, (top, pm) in enumerate(self._layout()):
            if top - self.GAP / 2 <= pt.y() <= top + pm.height() + self.GAP / 2:
                return i, QRectF(int(x0), int(top), pm.width(), pm.height())
        return None

    def set_zoom(self, z):
        self.zoom = max(0.2, min(3.0, z))
        self.zoom_changed.emit(self.zoom)
        self._layout()
        self.canvas.update()
        self._user_until = 0
        self._follow()

    def fit_page(self):
        """Cała strona w oknie."""
        if not self.pages:
            return
        img = self.pages[min(self.cur_page, len(self.pages) - 1)]
        vw, vh = self.viewport().width() - 40, self.viewport().height() - 2 * self.GAP
        self.set_zoom(min(1.0, (vh * img.width() / img.height()) / max(1, vw)))

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:                # Ctrl + kółko = powiększ / pomniejsz
            self.set_zoom(self.zoom * (1.1 if e.angleDelta().y() > 0 else 1 / 1.1))
            e.accept()
        else:
            super().wheelEvent(e)

    def _scrolled(self, *_):
        if not self._auto:                                   # przewinięte ręcznie – nie przeszkadzaj
            self._user_until = time.monotonic() + 5.0

    # ---------- kursor ----------
    def _rect(self, elid):
        x, y, sx, sy, pg = self.el[elid]
        pages = self._layout()
        pg = min(pg, len(pages) - 1)
        top, pm = pages[pg]
        s = self.k * pm.width() / self.page_pts[pg][0]
        return QRectF(self._x0() + x * s - 3, top + y * s - 4, max(sx * s, 8) + 6, sy * s + 8)

    def cursor_rect(self):
        if self.cur_ev < 0 or not self.events:
            return None
        return self._rect(self.events[self.cur_ev][1])

    def _follow(self):
        r = self.cursor_rect()
        if r is None or time.monotonic() < self._user_until:
            return
        self._auto = True
        vb, vh = self.verticalScrollBar(), self.viewport().height()
        top = r.top() - vb.value()
        if top < vh * 0.08 or r.bottom() - vb.value() > vh * 0.85:   # system poza wygodnym pasem –
            vb.setValue(int(r.top() - vh * 0.22))                     # ustaw go w górnej części okna
        self.ensureVisible(int(r.center().x()), int(r.center().y()), 60, 0)
        self._auto = False

    def set_time(self, ms, force=False):
        if not self.events or not self.pages:
            return
        i = max(0, self.bisect.bisect_right(self.times, ms) - 1)
        if i == self.cur_ev and not force:
            return
        old = self.cursor_rect()
        self.cur_ev = i
        self.cur_page = self.el[self.events[i][1]][4]
        r = self.cursor_rect()
        if old is not None:
            self.canvas.update(old.adjusted(-4, -4, 4, 4).toAlignedRect())
        self.canvas.update(r.adjusted(-4, -4, 4, 4).toAlignedRect())
        self._follow()

    def _click(self, pt):
        """Kliknięcie w nuty = przewiń odtwarzanie do tego miejsca."""
        if not self.events:
            return
        pages = self._layout()
        pg = next((i for i, (top, pm) in enumerate(pages) if top - self.GAP <= pt.y() <= top + pm.height()), None)
        if pg is None:
            return
        best, bd = None, 1e18
        for t, elid in self.events:
            if min(self.el[elid][4], len(pages) - 1) != pg:
                continue
            r = self._rect(elid)
            if r.top() - 20 <= pt.y() <= r.bottom() + 20:
                d = abs(r.center().x() - pt.x())
                if d < bd:
                    best, bd = t, d
        if best is not None:
            self._user_until = 0
            self.seek.emit(float(best))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, lambda: (self._layout(), self.canvas.update(), self._follow()))


# =====================================================================
# Okno odtwarzacza
# =====================================================================

class MidiPlayerDialog(QDialog):
    def __init__(self, data, title="MIDI", parent=None, score=None, staves=None, transposer=None):
        """score – (pdf, spos) z MuseScore: nuty ze słowami z kursorem podczas odtwarzania.
        staves – ([(nazwa, widoczna)], funkcja(lista_bool) → (pdf, spos)): odkrywanie ukrytych pięciolinii."""
        super().__init__(parent)
        self.staves, self.data_bytes = staves, data
        self.transposer = transposer                  # (półtony, widoczność partii) → (pdf, spos): nuty po transpozycji
        self.cur_want = [v for _, v in staves[0]] if staves else None
        self._score_cache = {(0, tuple(self.cur_want) if self.cur_want else None): score} if score else {}
        _need('mido')
        _need('numpy')
        self.setWindowTitle(f"MIDI – odtwarzanie głosów – {title}")
        self.resize(1000, 640)
        self.raw, self.length = load_midi(data)
        if not self.raw:
            raise RuntimeError("Plik MIDI nie zawiera nut.")
        self.buf, self.sr, self.dirty = None, 22050, True
        self.offset = 0.0                    # pozycja startu (s, w czasie po zmianie tempa)
        self.playing = False
        self.clock = QElapsedTimer()
        self.timer = QTimer(self, interval=40, timeout=self.tick)
        self.tmp_wav = None

        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.split = QCheckBox("Rozdziel akordy na głosy")
        self.split.setChecked(any(v.polyphony() > 1 for v in self.raw))
        self.split.toggled.connect(self.rebuild_voices)
        self.tempo = QSpinBox(minimum=25, maximum=200, value=100, suffix=" %", singleStep=5)
        self.tempo.valueChanged.connect(self.params_changed)
        self.tempo.valueChanged.connect(self._pct_changed)
        self.transpose = QSpinBox(minimum=-12, maximum=12, value=0, suffix=" półt.")
        self.transpose.valueChanged.connect(self.params_changed)
        self.practice = QComboBox()
        self.practice.currentIndexChanged.connect(self.params_changed)
        top.addWidget(self.split)
        top.addWidget(QLabel("Tempo:"))
        top.addWidget(self.tempo)
        top.addWidget(QLabel("Transpozycja:"))
        top.addWidget(self.transpose)
        top.addWidget(QLabel("Ćwicz głos:"))
        top.addWidget(self.practice)
        top.addStretch()
        lay.addLayout(top)

        # --- brzmienie
        from PySide6.QtCore import QSettings
        import modul_brzmienia as B
        self.B = B
        self.qs = QSettings("LiberCanticorum", "LiberCanticorum")
        self.sf = None
        snd = QHBoxLayout()
        self.instr = QComboBox()
        self.instr.setMinimumWidth(260)
        self.organ = QSlider(Qt.Horizontal, minimum=0, maximum=100)
        self.organ.setMaximumWidth(140)
        self.organ.setValue(int(self.qs.value("midi_organ", 0)))
        self.organ.setToolTip("Podkład organowy pod głosami śpiewanymi (0 = bez organów)")
        self.sf_lbl = QLabel()
        self.sf_lbl.setStyleSheet("color: gray;")
        b_sf = QPushButton("SoundFont…")
        b_sf.setToolTip("Wskaż plik .sf2 / .sf3 z prawdziwymi próbkami chóru i organów")
        b_sf.clicked.connect(self.choose_sf)
        b_get = QPushButton("Skąd pobrać?")
        b_get.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(B.GENERALUSER_URL)))
        snd.addWidget(QLabel("Brzmienie:"))
        snd.addWidget(self.instr)
        snd.addWidget(QLabel("Podkład organowy:"))
        snd.addWidget(self.organ)
        snd.addWidget(b_sf)
        snd.addWidget(b_get)
        snd.addStretch()
        lay.addLayout(snd)
        lay.addWidget(self.sf_lbl)
        self.load_sf(self.qs.value("soundfont", ""))
        self.instr.currentIndexChanged.connect(self.instr_changed)
        self.organ.sliderReleased.connect(self.instr_changed)

        self.voice_box = QGridLayout()
        lay.addLayout(self.voice_box)

        self.roll = PianoRoll()
        self.roll.seek.connect(self.seek_to)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.roll)
        self.scroll.setWidgetResizable(True)
        self.follow = None
        if score and score[0] and score[1]:
            try:
                self.follow = ScoreFollow(score[0], score[1], midi_timing(data))
                self.follow.seek.connect(lambda ms: self.seek_to(ms / 1000 / (self.tempo.value() / 100)))
            except Exception as e:
                self.follow = None
                print("Nuty z kursorem niedostępne:", e)
        views = QHBoxLayout()
        self.show_score = QCheckBox("Nuty ze słowami (kursor podczas odtwarzania; kliknij nutę, by tam przeskoczyć)")
        self.show_roll = QCheckBox("Wałek pianoli")
        self.show_kbd = QCheckBox("Klawiatura")
        self.show_kbd.setToolTip("Klawiatura z podświetlonymi dźwiękami w kolorach głosów")
        self.show_score.setChecked(self.follow is not None)
        self.show_score.setEnabled(self.follow is not None)
        if self.follow is None:
            self.show_score.setToolTip("Nuty z kursorem są dostępne dla plików MuseScore (.mscz) – otwórz głosy z pliku MuseScore.")
        self.show_roll.setChecked(self.follow is None)
        views.addWidget(self.show_score)
        views.addWidget(self.show_roll)
        views.addWidget(self.show_kbd)
        self.show_col = QCheckBox("Kolory głosów")
        self.show_col.setToolTip("Nuty każdego głosu w kolorze z listy głosów (nuty przelicza MuseScore – chwilę to trwa)")
        views.addWidget(self.show_col)
        self.show_lyr = QCheckBox("Słowa na dole")
        self.show_lyr.setToolTip("Duże słowa bieżącej frazy pod nutami (wszystkie zwrotki)")
        views.addWidget(self.show_lyr)
        views.addStretch()
        from PySide6.QtCore import QSettings
        self._qs = QSettings("LiberCanticorum", "LiberCanticorum")
        if self.follow:
            views.addWidget(QLabel("Nuty:"))
            self.zoom_lbl = QLabel()
            for txt, tip, fn in (("−", "Pomniejsz (Ctrl + kółko myszy)", lambda: self.follow.set_zoom(self.follow.zoom / 1.15)),
                                 ("+", "Powiększ (Ctrl + kółko myszy)", lambda: self.follow.set_zoom(self.follow.zoom * 1.15)),
                                 ("Szerokość", "Dopasuj do szerokości okna", lambda: self.follow.set_zoom(1.0)),
                                 ("Strona", "Cała strona w oknie", lambda: self.follow.fit_page())):
                b = QPushButton(txt)
                b.setToolTip(tip)
                b.setMaximumWidth(90 if len(txt) > 1 else 34)
                b.clicked.connect(fn)
                if txt == "+":
                    views.addWidget(self.zoom_lbl)
                views.addWidget(b)
            self.follow.zoom_changed.connect(lambda z: (self.zoom_lbl.setText(f"{int(z * 100)}%"),
                                                        self._qs.setValue("score_zoom", z)))
            if self.staves and len(self.staves[0]) > 1:
                n_hid = sum(1 for _, v in self.staves[0] if not v)
                self.b_staves = QPushButton("👁 Pięciolinie" + (f" ({n_hid} ukr.)" if n_hid else ""))
                self.b_staves.setToolTip("Pokaż albo ukryj pięciolinie w nutach (np. ukryty akompaniament, który gra,\n"
                                         "ale go nie widać). Dźwięk się nie zmienia – głosy wyciszasz wyżej.")
                self.b_staves.clicked.connect(self.choose_staves)
                views.addWidget(self.b_staves)
            self.follow.zoom = float(self._qs.value("score_zoom", 0.75))
            self.zoom_lbl.setText(f"{int(self.follow.zoom * 100)}%")
        self.lyr_size = int(self._qs.value("lyrics_size", 30))
        self.lyr_buttons = []
        for txt, d in (("A−", -3), ("A+", 3)):
            b = QPushButton(txt)
            b.setToolTip("Wielkość słów pod nutami")
            b.setMaximumWidth(40)
            b.clicked.connect(lambda _=False, d=d: self.set_lyrics_size(self.lyr_size + d))
            views.addWidget(b)
            self.lyr_buttons.append(b)
        self.b_more = QPushButton("⚙ Więcej ustawień")
        self.b_more.setCheckable(True)
        self.b_more.setToolTip("Tempo, transpozycja, ćwiczenie głosu, brzmienia, SoundFont, głosy")
        self.b_more.toggled.connect(self.set_settings_visible)
        views.addWidget(self.b_more)
        b_fs = QPushButton("⛶ Pełny ekran")
        b_fs.setToolTip("Okno na cały ekran (F11, Esc – wyjście)")
        b_fs.clicked.connect(self.toggle_fullscreen)
        views.addWidget(b_fs)
        self.b_fs = b_fs
        self._views_lay = views
        lay.addLayout(views)
        from PySide6.QtWidgets import QSplitter
        lay.addLayout(self._build_transport())        # pasek odtwarzania – nad nutami, zawsze widoczny
        from modul_instrumenty import Keyboard
        self.kbd = Keyboard()
        self.kbd.setVisible(self._qs.value("show_keyboard", "false") == "true")
        self.show_kbd.setChecked(self.kbd.isVisible())
        self.show_kbd.toggled.connect(lambda on: (self.kbd.setVisible(on), self._qs.setValue("show_keyboard", on),
                                                  self.update_pos(self.current_pos())))
        split = QSplitter(Qt.Vertical)
        self.vsplit = split
        if self.follow:
            split.addWidget(self.follow)
        split.addWidget(self.scroll)
        lay.addWidget(split, 1)
        lay.addWidget(self.kbd)                        # klawiatura pod nutami
        self.show_col.setEnabled(bool(self.transposer and self.follow))
        if not self.show_col.isEnabled():
            self.show_col.setToolTip("Kolorowanie nut działa dla plików MuseScore i MusicXML (potrzebny MuseScore)")
        if self.transposer and self.follow:
            self.show_col.setChecked(self._qs.value("score_colors", "false") == "true")
            self.show_col.toggled.connect(lambda on: (self._qs.setValue("score_colors", on), self._rerender()))
            if self.show_col.isChecked():
                QTimer.singleShot(400, lambda: self._rerender())
            self._tr_timer = QTimer(self)
            self._tr_timer.setSingleShot(True)
            self._tr_timer.setInterval(700)
            self._tr_timer.timeout.connect(lambda: self._rerender())
            self.transpose.valueChanged.connect(lambda _: self._tr_timer.start())
            self.transpose.setToolTip("Transpozycja dźwięku i nut (nuty przelicza MuseScore – chwilę to trwa)")
        self.show_score.toggled.connect(lambda on: self.follow and self.follow.setVisible(on))
        self.show_roll.toggled.connect(self.scroll.setVisible)
        self.scroll.setVisible(self.show_roll.isChecked())
        self.lyrics = load_midi_lyrics(data)
        self.lyr_groups, self.lyr_chunks = lyric_layout(self.lyrics)
        self.lyr_times = [t for t, _ in self.lyr_groups]
        self.lyr_state = None
        self.lyr_lbl = QLabel()
        self.lyr_lbl.setAlignment(Qt.AlignCenter)
        self.lyr_lbl.setTextFormat(Qt.RichText)
        self.lyr_lbl.setStyleSheet(f"font-size: {self.lyr_size}px; padding: 8px;")
        self.lyr_lbl.setWordWrap(True)
        want_lyr = self._qs.value("show_lyrics_bottom", "true") == "true"
        self.lyr_lbl.setVisible(bool(self.lyrics) and want_lyr)
        self.show_lyr.setChecked(want_lyr)
        self.show_lyr.setEnabled(bool(self.lyrics))
        if not self.lyrics:
            self.show_lyr.setToolTip("Ten plik nie ma słów zapisanych w MIDI")
        self.show_lyr.toggled.connect(lambda on: (self.lyr_lbl.setVisible(on and bool(self.lyrics)),
                                                  self._qs.setValue("show_lyrics_bottom", on),
                                                  [b.setEnabled(on) for b in self.lyr_buttons]))
        for b in self.lyr_buttons:
            b.setVisible(bool(self.lyrics))
        lay.addWidget(self.lyr_lbl)
        self.set_settings_visible(False)               # dodatkowe ustawienia pod przyciskiem „Więcej ustawień”
        if self.follow:
            self.resize(1150, 900)
        try:                                              # nie większe niż ekran – pasek odtwarzania ma być widać
            av = (self.screen() or QApplication.primaryScreen()).availableGeometry()
            self.resize(min(self.width(), av.width() - 40), min(self.height(), av.height() - 60))
        except Exception:
            pass

        self.rebuild_voices()
        _icons(self)

    # --- głosy
    def rebuild_voices(self):
        self.stop()
        self.voices = prepare_voices(self.raw, self.split.isChecked())
        if getattr(self, 'kbd', None) is not None:
            ps = [n[2] for v in self.voices for n in v.notes]
            if ps:
                self.kbd.set_range(min(ps) + self.transpose.value(), max(ps) + self.transpose.value())
        while self.voice_box.count():
            w = self.voice_box.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        names = self._voice_names()
        for v in self.voices:
            v.orig_name = v.name
            v.name = names.get(v.name, v.name)
        for i, v in enumerate(self.voices):
            c = VOICE_COLORS[i % len(VOICE_COLORS)]
            cb = QCheckBox(f"{v.name}   [{midi_note_name(min(n[2] for n in v.notes))}–{midi_note_name(max(n[2] for n in v.notes))}]")
            cb.setChecked(True)
            cb.setStyleSheet(f"QCheckBox {{ color: {c}; font-weight: bold; }}")
            cb.toggled.connect(lambda on, v=v: (setattr(v, 'enabled', on), self.params_changed()))
            sl = QSlider(Qt.Horizontal, minimum=0, maximum=100, value=int(v.volume * 100))
            sl.setMaximumWidth(140)
            sl.sliderReleased.connect(lambda sl=sl, v=v: (setattr(v, 'volume', sl.value() / 100), self.params_changed()))
            vc = QComboBox()
            vc.addItem("(jak wszystkie)", None)
            for key, label in self.instrument_list():
                vc.addItem(label, key)
            vc.currentIndexChanged.connect(lambda _=0, vc=vc, v=v: (setattr(v, 'instrument', vc.currentData()), self.params_changed()))
            if v.program is not None:                     # plik z edytora melodii: chór / organy
                k = vc.findData(f"sf:0:{v.program}")
                if k >= 0:
                    vc.blockSignals(True)
                    vc.setCurrentIndex(k)
                    vc.blockSignals(False)
                    v.instrument = vc.currentData()
            ed = QPushButton("✎")
            ed.setFixedWidth(28)
            ed.setToolTip("Zmień nazwę głosu (np. „Sopran”, „Organy – lewa ręka”); program ją zapamięta dla tego pliku")
            ed.clicked.connect(lambda _=False, v=v: self.rename_voice(v))
            self.voice_box.addWidget(cb, i // 2, (i % 2) * 4)
            self.voice_box.addWidget(ed, i // 2, (i % 2) * 4 + 1)
            self.voice_box.addWidget(sl, i // 2, (i % 2) * 4 + 2)
            self.voice_box.addWidget(vc, i // 2, (i % 2) * 4 + 3)
        self.practice.blockSignals(True)
        self.practice.clear()
        self.practice.addItem("(wszystkie równo)", None)
        for i, v in enumerate(self.voices):
            self.practice.addItem(v.name.split('  (')[0], i)
        self.practice.blockSignals(False)
        if hasattr(self, '_settings_on') and not self._settings_on:
            # nowe wiersze głosów też schowane (Qt pokazuje nowo dodane widżety z opóźnieniem – stąd timer)
            QTimer.singleShot(0, lambda: hasattr(self, '_settings_on') and not self._settings_on
                              and self.set_settings_visible(False))
        if getattr(self, '_tr_timer', None) is not None and self.show_col.isChecked():
            self._tr_timer.start()                     # inny podział na głosy – inne kolory w nutach
        self.params_changed()

    def _voice_key(self):
        import hashlib
        return "voice_names/" + hashlib.md5(self.data_bytes or b"").hexdigest()

    def _voice_names(self):
        try:
            return json.loads(self._qs.value(self._voice_key(), "") or "{}")
        except (ValueError, TypeError):
            return {}

    def rename_voice(self, v):
        from PySide6.QtWidgets import QInputDialog
        orig = getattr(v, 'orig_name', v.name)
        name, ok = QInputDialog.getText(self, "Nazwa głosu", f"Nowa nazwa głosu „{orig}”\n(puste – nazwa z pliku):",
                                        text=v.name)
        if not ok:
            return
        names = self._voice_names()
        if name.strip() and name.strip() != orig:
            names[orig] = name.strip()
        else:
            names.pop(orig, None)
        self._qs.setValue(self._voice_key(), json.dumps(names, ensure_ascii=False))
        enabled = {getattr(x, 'orig_name', x.name): (x.enabled, x.volume, x.instrument) for x in self.voices}
        self.rebuild_voices()
        for x in self.voices:                          # zachowaj włączenie, głośność i brzmienie głosów
            st = enabled.get(getattr(x, 'orig_name', x.name))
            if st:
                x.enabled, x.volume, x.instrument = st
        self._sync_voice_widgets()

    def _sync_voice_widgets(self):
        for i, v in enumerate(self.voices):
            row, col = i // 2, (i % 2) * 4
            items = [self.voice_box.itemAtPosition(row, col + j) for j in range(4)]
            if not all(items):
                continue
            cb, _, sl, vc = (it.widget() for it in items)
            for w, fn in ((cb, lambda: cb.setChecked(v.enabled)), (sl, lambda: sl.setValue(int(v.volume * 100))),
                          (vc, lambda: vc.setCurrentIndex(max(0, vc.findData(v.instrument))))):
                w.blockSignals(True)
                fn()
                w.blockSignals(False)
        self.params_changed()

    # --- brzmienia
    def instrument_list(self):
        items = []
        if self.sf is not None:
            for bank, prog, label in self.B.GM_PRESETS:
                if self.sf.preset_name(bank, prog):
                    items.append((f"sf:{bank}:{prog}", f"♫ {label}"))
        return items or list(self.B.BUILTIN)

    def load_sf(self, path):
        found = self.B.find_soundfonts(path or "")
        self.sf, err = None, ""
        for p in found:
            try:
                self.sf = self.B.load_soundfont(p)
                break
            except Exception as e:
                err = str(e)
        if self.sf:
            self.sf_lbl.setText(f"SoundFont: {self.sf.name}  ({os.path.basename(self.sf.path)}) – barwy oznaczone ♫ to prawdziwe próbki.")
        else:
            self.sf_lbl.setText("⚠ Brak SoundFontu – gra prosty ton. Chór i organy: kliknij „Skąd pobrać?” (darmowy GeneralUser GS), "
                                "pobierz plik .sf2 i wskaż go przyciskiem „SoundFont…”." + (f" ({err})" if err else ""))
            self.sf_lbl.setStyleSheet("color: #b05000;")
        cur = self.instr.currentData() or self.qs.value("midi_instrument", "")
        self.instr.blockSignals(True)
        self.instr.clear()
        for key, label in self.instrument_list():
            self.instr.addItem(label, key)
        idx = self.instr.findData(cur)
        if idx < 0:
            idx = self.instr.findData("sf:0:52" if self.sf else "wb:aa")
        self.instr.setCurrentIndex(max(0, idx))
        self.instr.blockSignals(False)

    def choose_sf(self):
        path, _ = QFileDialog.getOpenFileName(self, "Plik SoundFont", os.path.expanduser("~"), "SoundFont (*.sf2 *.sf3)")
        if not path:
            return
        try:
            self.B.load_soundfont(path)
        except Exception as e:
            self.sf_lbl.setText(f"Nie można wczytać: {e}")
            return
        self.qs.setValue("soundfont", path)
        self.load_sf(path)
        self.rebuild_voices()

    def instr_changed(self, *_):
        self.qs.setValue("midi_instrument", self.instr.currentData())
        self.qs.setValue("midi_organ", self.organ.value())
        self.params_changed()

    def params_changed(self, *_):
        was = self.playing
        cur = self.current_pos()
        self.stop()
        self.dirty = True
        self.roll.set_data(self.voices, self.length, self.tempo.value() / 100, self.transpose.value())
        self.offset = cur
        self.update_pos(cur)
        if was:
            self.play()

    def render(self):
        if self.dirty or self.buf is None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            self.setEnabled(False)            # w trakcie przeliczania kliknięcia nie mogą zmieniać głosów ani pozycji
            try:
                organ_instr = 'sf:0:19'
                self.buf, self.sr = synthesize(self.voices, self.tempo.value() / 100, self.transpose.value(),
                                               self.practice.currentData(), instrument=self.instr.currentData() or 'wb:proste',
                                               organ=self.organ.value() / 100, organ_instr=organ_instr, sf=self.sf,
                                               progress=lambda d, t: (self.pos_lbl.setText(f"Przygotowuję dźwięk… {100 * d // t}%"),
                                                                      QApplication.processEvents()))
            finally:
                self.setEnabled(True)
                QApplication.restoreOverrideCursor()
            self.dirty = False
        return self.buf

    def _build_transport(self):
        bar = QHBoxLayout()
        bar.setSpacing(4)

        def btn(txt, tip, fn, w=None):
            b = QPushButton(txt)
            b.setToolTip(tip)
            if w:
                b.setFixedWidth(w)
            b.clicked.connect(fn)
            bar.addWidget(b)
            return b
        btn("⏮", "Od początku (Home)", lambda: self.seek_to(0), 40)
        btn("⏪", "5 sekund wstecz (←)", lambda: self.seek_to(self.current_pos() - 5), 40)
        self.b_play = btn("Odtwórz", "Odtwórz / pauza (spacja)", self.toggle)
        self.b_play.setIcon(_icon("play"))
        self.b_play.setMinimumWidth(110)
        f = self.b_play.font()
        f.setBold(True)
        self.b_play.setFont(f)
        btn("⏹", "Zatrzymaj i wróć na początek", lambda: (self.stop(), self.seek_to(0)), 40)
        btn("⏩", "5 sekund do przodu (→)", lambda: self.seek_to(self.current_pos() + 5), 40)
        # tempo zawsze pod ręką: ćwierćnuty na minutę (♩ = …), połączone z tempem w % w „Więcej ustawień”
        self.base_bpm, varying = midi_bpm(self.data_bytes) if self.data_bytes else (120.0, False)
        bar.addWidget(QLabel("  Tempo ♩ ="))
        self.bpm = QSpinBox(minimum=max(10, int(self.base_bpm * 0.25 + 0.5)), maximum=int(self.base_bpm * 2 + 0.5),
                            value=int(round(self.base_bpm)), suffix=" /min", singleStep=2)
        self.bpm.setToolTip(f"Ćwierćnut na minutę. W nutach: ♩ = {round(self.base_bpm)}"
                            + (" (tempo zmienia się w utworze – to tempo początkowe)" if varying else "")
                            + ".\nStrzałki / kółko myszy zmieniają tempo; dźwięk przeliczy się sam.")
        self.bpm.setKeyboardTracking(False)
        self.bpm.valueChanged.connect(self._bpm_changed)
        bar.addWidget(self.bpm)
        b_orig = QPushButton("↺")
        b_orig.setFixedWidth(30)
        b_orig.setToolTip("Tempo z nut")
        b_orig.clicked.connect(lambda: self.bpm.setValue(int(round(self.base_bpm))))
        bar.addWidget(b_orig)
        self.pos_slider = QSlider(Qt.Horizontal)
        self.pos_slider.setRange(0, 1000)
        self.pos_slider.setToolTip("Przesuń, aby przejść w inne miejsce utworu")
        self.pos_slider.sliderReleased.connect(
            lambda: self.seek_to(self.pos_slider.value() / 1000 * self.total_time()))
        bar.addWidget(self.pos_slider, 1)
        self.time_lbl = QLabel("0:00 / 0:00")
        self.time_lbl.setMinimumWidth(90)
        bar.addWidget(self.time_lbl)
        self.pos_lbl = QLabel()
        bar.addWidget(self.pos_lbl)
        btn("Zapisz MP3 / WAV…", "Zapisz to, co słychać (wybrane głosy, brzmienia, tempo, transpozycja):\n"
            "MP3, OGG, FLAC albo WAV", self.save_wav)
        return bar

    def total_time(self):
        if self.buf is not None and not self.dirty:
            return len(self.buf) / self.sr
        return self.length / max(0.01, self.tempo.value() / 100)

    def _bpm_changed(self, v):
        pct = max(25, min(200, int(round(v / self.base_bpm * 100))))
        if pct != self.tempo.value():
            self.tempo.setValue(pct)                       # przelicza dźwięk (params_changed)

    def _pct_changed(self, pct):
        if not hasattr(self, 'bpm'):
            return
        v = int(round(self.base_bpm * pct / 100))
        if abs(v - self.bpm.value()) > max(1, self.base_bpm * 0.006):
            self.bpm.blockSignals(True)
            self.bpm.setValue(v)
            self.bpm.blockSignals(False)

    def set_settings_visible(self, on):
        """Ustawienia (tempo, transpozycja, brzmienia, głosy) – pokazane albo schowane pod „Więcej ustawień”."""
        self._settings_on = on
        lay = self.layout()
        stop = lay.indexOf(self._views_lay) if hasattr(self, '_views_lay') else -1

        def walk(item):
            w = item.widget()
            if w is not None:
                if on:
                    if getattr(w, '_lc_hidden_by_us', False):
                        w._lc_hidden_by_us = False
                        w.setVisible(True)
                elif not w.isHidden():
                    w._lc_hidden_by_us = True
                    w.hide()
            elif item.layout() is not None:
                for j in range(item.layout().count()):
                    walk(item.layout().itemAt(j))
        for i in range(max(0, stop)):
            walk(lay.itemAt(i))
        if hasattr(self, 'b_more'):
            self.b_more.blockSignals(True)
            self.b_more.setChecked(on)
            self.b_more.blockSignals(False)
            self.b_more.setText("⚙ Mniej ustawień" if on else "⚙ Więcej ustawień")

    def toggle_fullscreen(self):
        """Pełny ekran (F11, Esc – wyjście); ustawienia osobno – przycisk „Więcej ustawień”."""
        full = not self.isFullScreen()
        self.b_fs.setText("✕ Zamknij pełny ekran" if full else "⛶ Pełny ekran")
        self._qs.setValue("player_fullscreen", full)       # następnym razem tak samo
        if full:
            self.showFullScreen()
        else:
            self.showMaximized()
        if self.follow:
            QTimer.singleShot(150, lambda: self.follow and self.follow.set_zoom(self.follow.zoom))

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, '_shown_once', False):          # pierwszy raz: od razu pełny ekran
            self._shown_once = True
            if self._qs.value("player_fullscreen", "true") == "true":
                QTimer.singleShot(0, lambda: (self.showFullScreen(),
                                              self.b_fs.setText("✕ Zamknij pełny ekran")))

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_F11 or (k == Qt.Key_Escape and self.isFullScreen()):
            self.toggle_fullscreen()
            return
        if k == Qt.Key_Space:
            self.toggle()
        elif k == Qt.Key_Home:
            self.seek_to(0)
        elif k == Qt.Key_Left:
            self.seek_to(self.current_pos() - 5)
        elif k == Qt.Key_Right:
            self.seek_to(self.current_pos() + 5)
        else:
            super().keyPressEvent(e)

    # --- odtwarzanie
    def current_pos(self):
        return self.offset + (self.clock.elapsed() / 1000 if self.playing else 0)

    def play(self):
        buf = self.render()
        start = int(self.offset * self.sr)
        if start >= len(buf) - 10:
            self.offset, start = 0.0, 0
        try:
            import sounddevice as sd
            sd.stop()
            sd.play(buf[start:], self.sr)
        except Exception as e:
            self.play_external(buf, str(e))
            return
        self.playing = True
        self.clock.start()
        self.timer.start()
        self.b_play.setText("Pauza")
        self.b_play.setIcon(_icon("pause"))

    def play_external(self, buf, why):
        """Brak sounddevice / urządzenia audio – zapis WAV i systemowy odtwarzacz."""
        self.tmp_wav = os.path.join(tempfile.gettempdir(), "spiewnik_glosy.wav")
        write_wav(self.tmp_wav, buf, self.sr)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.tmp_wav))
        hint = "zainstaluj pakiet sounddevice" if "No module" in why else \
            "na Linuksie: sudo apt install libportaudio2" if "PortAudio" in why else why
        self.pos_lbl.setText(f"Odtwarzam w systemowym odtwarzaczu – dźwięk w programie niedostępny ({hint}).")

    def stop(self):
        if self.playing:
            self.offset = self.current_pos()
            try:
                import sounddevice as sd
                sd.stop()
            except Exception:
                pass
        self.playing = False
        self.timer.stop()
        self.b_play.setText("Odtwórz")
        self.b_play.setIcon(_icon("play"))

    def toggle(self):
        if self.playing:
            self.stop()
        else:
            self.play()

    def seek_to(self, s):
        was = self.playing
        self.stop()
        self.offset = max(0.0, min(s, self.total_time()))
        self.update_pos(self.offset)
        if was:
            self.play()

    def tick(self):
        pos = self.current_pos()
        total = len(self.buf) / self.sr if self.buf is not None else 0
        if pos >= total:
            self.stop()
            self.offset = 0.0
            pos = 0.0
        self.update_pos(pos)

    def update_pos(self, pos):
        tot = self.total_time()
        if hasattr(self, 'pos_slider') and not self.pos_slider.isSliderDown():
            self.pos_slider.blockSignals(True)
            self.pos_slider.setValue(int(1000 * pos / tot) if tot else 0)
            self.pos_slider.blockSignals(False)
        if hasattr(self, 'time_lbl'):
            self.time_lbl.setText(f"{int(pos) // 60}:{int(pos) % 60:02d} / {int(tot) // 60}:{int(tot) % 60:02d}")
        self.roll.set_pos(pos)
        if getattr(self, 'kbd', None) is not None and self.kbd.isVisible():
            self.kbd.set_active(self.sounding(pos))
        if self.follow:
            self.follow.set_time(pos * (self.tempo.value() / 100) * 1000)
        if self.lyrics:
            self.show_lyrics(pos * (self.tempo.value() / 100))

    def sounding(self, pos):
        """Dźwięki brzmiące w chwili pos (s, w tempie odtwarzania): {wysokość: kolor głosu}."""
        t = pos * (self.tempo.value() / 100)
        k = self.transpose.value()
        out = {}
        for i, v in enumerate(self.voices):
            if not v.enabled:
                continue
            col = VOICE_COLORS[i % len(VOICE_COLORS)]
            for start, dur, p, _ in v.notes:
                if start > t:
                    break
                if t < start + dur:
                    out.setdefault(p + k, col)
        return out

    def _rerender(self, want=None):
        """Nuty od nowa: inna widoczność pięciolinii (want) i/lub bieżąca transpozycja."""
        if want is not None:
            self.cur_want = want
        want = self.cur_want
        k = self.transpose.value()
        colors = None
        if getattr(self, 'show_col', None) is not None and self.show_col.isChecked():
            colors = tuple((getattr(v, 'orig_name', v.name), VOICE_COLORS[i % len(VOICE_COLORS)])
                           for i, v in enumerate(self.voices))
        key = (k, tuple(want) if want else None) + ((colors,) if colors else ())
        res = self._score_cache.get(key)
        if res is None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            self.pos_lbl.setText("MuseScore przelicza nuty…")
            QApplication.processEvents()
            try:
                if k == 0 and want is not None and self.staves and not colors:
                    res = self.staves[1](want)              # zapamiętuje widoczność na stałe
                elif self.transposer:
                    res = self.transposer(k, want, list(colors) if colors else None)
            except Exception as e:
                res = None
                print("Przeliczanie nut:", e)
            finally:
                QApplication.restoreOverrideCursor()
                self.pos_lbl.setText("")
            if res and res[0] and res[1]:
                self._score_cache[key] = res
        if not res or not res[0] or not res[1]:
            QMessageBox.warning(self, "Nuty", "MuseScore nie przeliczył nut.")
            return
        try:
            new = ScoreFollow(res[0], res[1], midi_timing(self.data_bytes))
        except Exception as e:
            QMessageBox.warning(self, "Nuty", f"Nie udało się pokazać nut: {e}")
            return
        new.seek.connect(lambda ms: self.seek_to(ms / 1000 / (self.tempo.value() / 100)))
        new.zoom_changed.connect(lambda z: (self.zoom_lbl.setText(f"{int(z * 100)}%"), self._qs.setValue("score_zoom", z)))
        new.zoom = self.follow.zoom
        old = self.follow
        self.vsplit.replaceWidget(self.vsplit.indexOf(old), new)
        old.deleteLater()
        self.follow = new
        new.setVisible(self.show_score.isChecked())
        new.set_time(self.current_pos() * (self.tempo.value() / 100) * 1000)

    def choose_staves(self):
        """Okno z listą partii: zaznaczone są widoczne w nutach."""
        from PySide6.QtWidgets import QDialogButtonBox
        parts, render = self.staves
        d = QDialog(self)
        d.setWindowTitle("Pięciolinie w nutach")
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel("Zaznacz pięciolinie, które mają być widoczne w nutach.\n"
                             "Ukryte w pliku są odznaczone. Odtwarzanie się nie zmienia."))
        boxes = []
        for nm, vis in parts:
            cb = QCheckBox(nm + ("" if vis else "   (ukryta w pliku)"))
            cb.setChecked(vis)
            lay.addWidget(cb)
            boxes.append(cb)
        row = QHBoxLayout()
        b_all = QPushButton("Pokaż wszystkie")
        b_all.clicked.connect(lambda: [b.setChecked(True) for b in boxes])
        row.addWidget(b_all)
        row.addStretch()
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        if not d.exec():
            return
        want = [b.isChecked() for b in boxes]
        if not any(want) or want == [v for _, v in parts]:
            return
        self._rerender(want)
        self.staves = ([(nm, w) for (nm, _), w in zip(parts, want)], render)
        n_hid = sum(1 for w in want if not w)
        self.b_staves.setText("👁 Pięciolinie" + (f" ({n_hid} ukr.)" if n_hid else ""))

    def set_lyrics_size(self, px):
        self.lyr_size = max(14, min(72, px))
        self._qs.setValue("lyrics_size", self.lyr_size)
        self.lyr_lbl.setStyleSheet(f"font-size: {self.lyr_size}px; padding: 8px;")

    def show_lyrics(self, t):
        """Tekst pod nutami: cała fraza naraz (osobny wiersz dla każdej zwrotki); zmienia się dopiero
        po zaśpiewaniu frazy, w środku przesuwa się tylko podświetlenie bieżącej sylaby."""
        g = max(0, self.bisect_groups(t) - 1)
        ci = next((k for k, (a, b) in enumerate(self.lyr_chunks) if a <= g < b), len(self.lyr_chunks) - 1)
        state = (ci, g)
        if state == self.lyr_state:
            return                                       # nic się nie zmieniło – bez przerysowania
        self.lyr_state = state
        a, b = self.lyr_chunks[ci]
        nverses = max(len(self.lyr_groups[k][1]) for k in range(a, b))
        rows = []
        for v in range(nverses):
            parts = []
            for k in range(a, b):
                syl = self.lyr_groups[k][1]
                w = syl[v] if v < len(syl) else (syl[0] if len(syl) == 1 else "")
                if not w:
                    continue
                txt = html.escape(w)
                parts.append(f"<span style='color:#c0281c'>{txt}</span>" if k == g else txt)
            if parts:
                label = f"<span style='color:#8a8a8a;font-size:{max(12, self.lyr_size // 2)}px'>{v + 1}.&nbsp;</span>" if nverses > 1 else ""
                rows.append(label + "".join(parts))
        self.lyr_lbl.setText("<br>".join(rows))

    def bisect_groups(self, t):
        import bisect
        return bisect.bisect_right(self.lyr_times, t) if hasattr(self, 'lyr_times') else 0

    def save_wav(self):
        """Zapis nagrania tego, co słychać (głosy, brzmienia, tempo, transpozycja): MP3, OGG, FLAC albo WAV."""
        import modul_audio as MA
        fmts = MA.audio_formats()
        names = {'mp3': "MP3 – do telefonu i wysyłki (*.mp3)", 'ogg': "OGG Vorbis (*.ogg)",
                 'flac': "FLAC – bez strat jakości (*.flac)", 'wav': "WAV – bez kompresji (*.wav)"}
        filters = [names[f] for f in fmts]
        last = self._qs.value("audio_format", "mp3")
        first = last if last in fmts else fmts[0]
        title = re.sub(r'[\\/:*?"<>|]+', " ", self.windowTitle().split(" – ", 1)[-1]).strip() or "nagranie"
        if self.tempo.value() != 100:
            title += f" (tempo {self.bpm.value()})" if hasattr(self, 'bpm') else f" (tempo {self.tempo.value()}%)"
        start = os.path.join(self._qs.value("audio_dir", os.path.expanduser("~")), f"{title}.{first}")
        path, flt = QFileDialog.getSaveFileName(self, "Zapisz nagranie", start, ";;".join(filters), names[first])
        if not path:
            return
        fmt = os.path.splitext(path)[1].lower().lstrip('.')
        if fmt not in fmts:
            fmt = fmts[filters.index(flt)] if flt in filters else first
            path = os.path.splitext(path)[0] + "." + fmt
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            MA._write(path, self.render(), self.sr, fmt)
        except Exception as e:
            QMessageBox.warning(self, "Zapisz nagranie", f"Nie udało się zapisać:\n{e}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        self._qs.setValue("audio_format", fmt)
        self._qs.setValue("audio_dir", os.path.dirname(path))
        self.pos_lbl.setText(f"Zapisano: {os.path.basename(path)}")

    def closeEvent(self, e):
        self.stop()
        super().closeEvent(e)

    def reject(self):
        self.stop()
        super().reject()
