# Liber Canticorum – paczka pieśni do przeniesienia na inny komputer (inną instancję programu)
# Copyright (C) 2026  Liber Canticorum contributors
# GPL-3.0-or-later
"""Paczka pieśni (.lcpak) – wszystkie materiały wybranych pieśni w jednym pliku.

Format: ZIP, w środku
  manifest.json            – opis paczki i pieśni (tekst, akordy, ustawienia slajdów, wersje tekstu, opisy plików)
  pliki/NNNN/…             – załączniki: nuty (PDF, MuseScore, MusicXML), nagrania, obrazy…
  pochodne/NNNN.pdf|mid|pos – podgląd nut przeliczony przez MuseScore (na drugim komputerze MuseScore niepotrzebny)
  pochodne/NNNN.musicxml – MusicXML z pliku MuseScore (aplikacja na telefon rysuje z niego nuty z akordami)
  tla/…                    – własne tło slajdów (obraz spoza folderu tla programu)

Paczka na telefon (od 0.65.2) ma w manifeście także 'zestawy' (kolejność występu, części, uwagi, tekst dnia,
fragmenty tekstowe – pozycja 'piesn' to numer pieśni na liście 'piesni') i 'style_tekstu'; program na komputerze
te pola pomija, czyta je aplikacja Liber Canticorum na Androida.
Bezpieczeństwo przy imporcie: nic nie jest rozpakowywane na dysk ani uruchamiane; czytane są tylko pliki wymienione
w manifeście, każdy sprawdzany sumą SHA-256, z limitami rozmiaru (ochrona przed „bombą ZIP”); nazwy plików
i ustawienia są oczyszczane, rodzaj załącznika ustala program po rozszerzeniu."""

import datetime
import hashlib
import json
import os
import re
import zipfile

FORMAT = "liber-canticorum/piesni"
FORMAT_VERSION = 1
EXT = ".lcpak"
FILTER = "Paczka pieśni Liber Canticorum (*.lcpak)"

MAX_MANIFEST = 64 * 1024 * 1024          # manifest (teksty wszystkich pieśni)
MAX_MEMBER = 1024 * 1024 * 1024          # jeden plik w paczce
MAX_TOTAL = 8 * 1024 * 1024 * 1024       # cała paczka po rozpakowaniu
MAX_RATIO = 200                          # podejrzanie dobra kompresja dużego pliku
MAX_TEXT = 2 * 1024 * 1024               # jedno pole tekstowe
MAX_SONGS = 20000

SONG_FIELDS = ('title', 'refren', 'zwrotki_raw', 'uwagi', 'tagi', 'zrodlo', 'kategoria', 'youtube', 'akordy',
               'spiewnik')
IMG_EXT = ('.jpg', '.jpeg', '.png')
# rodzaje plików przyjmowane z cudzej paczki (nuty, nagrania, obrazy, dokumenty) – bez programów i skryptów
ALLOWED_EXT = {'.pdf', '.mscz', '.mscx', '.musicxml', '.mxl', '.xml', '.mid', '.midi', '.kar', '.mp3', '.ogg', '.oga',
               '.opus', '.wav', '.flac', '.m4a', '.aac', '.aif', '.aiff', '.wma', '.mp4', '.m4v', '.webm', '.mkv',
               '.png', '.jpg', '.jpeg', '.gif', '.webp', '.tif', '.tiff', '.bmp', '.txt', '.md', '.odt', '.docx',
               '.doc', '.rtf', '.ods', '.xlsx', '.odp', '.pptx', '.ppt', '.omr', '.abc', '.ly', '.cho', '.chopro',
               '.chordpro', '.sib', '.gp', '.gpx', '.gp5', '.mus', '.nwc', '.json', '.csv', '.lrc', '.srt'}


class PackageError(Exception):
    pass


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(name, default="plik"):
    """Sama nazwa pliku: bez folderów, znaków sterujących i znaków niedozwolonych w Windows."""
    name = os.path.basename(str(name or "").replace("\\", "/"))
    name = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*]', "_", name).strip(" .")
    if not name or name in (".", ".."):
        name = default
    if len(name) > 150:
        base, ext = os.path.splitext(name)
        name = base[:150 - len(ext)] + ext
    return name


def _same(path, data):
    with open(path, "rb") as f:
        return f.read() == data


def _text(v):
    return v[:MAX_TEXT] if isinstance(v, str) else ""


# ---------------------------------------------------------------------------------------------------------------
# eksport
# ---------------------------------------------------------------------------------------------------------------
def export_package(db, ids, path, app_version="", attachments=True, derived=True, versions=True, progress=None,
                   att_filter=None, cfg_extra=None, sets=None, styles=None, kind=None, liturgy=None):
    """Zapisuje pieśni o podanych id do paczki. Zwraca {'piesni', 'pliki', 'bajty'}.
    att_filter(sid, załącznik) → False – pomiń plik (np. nuty innej aranżacji); cfg_extra – {sid: {klucz: wartość}}
    dopisane do ustawień pieśni w paczce (np. preferowana aranżacja).
    sets – zestawy na telefon: [{'nazwa', 'data', 'rodzaj', 'pozycje': [{'czesc', 'sid' albo None, 'uwagi', …}]}];
    w paczce 'sid' zamienia się na 'piesn' – numer pieśni w tej paczce. styles – style tekstu (modul_style).
    kind – 'wystep' (paczka na występ) albo 'baza' (cała baza; w telefonie zastępuje poprzednią)."""
    tmp = path + ".part"
    n_files, n_bytes = 0, 0
    songs_out = []
    sid_out = []                                   # id pieśni w kolejności listy 'piesni' (do zestawów)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
            def put(member, data, compress=True):
                nonlocal n_files, n_bytes
                z.writestr(zipfile.ZipInfo(member, date_time=datetime.datetime.now().timetuple()[:6]), data,
                           compress_type=zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED)
                n_files += 1
                n_bytes += len(data)
                return {'plik': member, 'sha256': _sha(data), 'rozmiar': len(data)}

            for k, sid in enumerate(ids):
                if progress:
                    progress(k, len(ids))
                s = db.get(sid)
                if not s:
                    continue
                rec = {f: s.get(f, '') or '' for f in SONG_FIELDS}
                cfg = dict(s.get('config') or {})
                tlo = cfg.get('tlo') or ''
                if tlo and os.path.isabs(tlo):              # własne tło spoza folderu programu – do paczki
                    if os.path.isfile(tlo) and os.path.splitext(tlo)[1].lower() in IMG_EXT:
                        with open(tlo, "rb") as f:
                            rec['tlo'] = put(f"tla/{len(songs_out):04d}_{safe_name(os.path.basename(tlo))}", f.read(),
                                             compress=False)
                    cfg['tlo'] = ''
                cfg.update((cfg_extra or {}).get(sid) or {})
                rec['config'] = cfg
                rec['att'] = []
                sid_out.append(sid)
                if attachments:
                    for a in db.attachments(sid):
                        if att_filter is not None and not att_filter(sid, a):
                            continue
                        row = db.attachment(a['id'])
                        data = bytes(row['data'] or b'')
                        base = f"pliki/{n_files:05d}"
                        name = safe_name(row['name'])
                        ext = os.path.splitext(name)[1].lower()
                        att = {'nazwa': name, 'opis': a['opis'] or '', 'dodano': row['added'] or '',
                               **put(f"{base}/{name}", data, compress=ext not in ('.mp3', '.ogg', '.m4a', '.jpg',
                                                                                  '.jpeg', '.png', '.mscz', '.mxl'))}
                        if derived:
                            d = db.get_derived(a['id'])
                            kinds = [('pdf', 'pdf'), ('mid', 'mid'), ('pos', 'pos')]
                            if d is not None and 'xml' in d.keys():
                                kinds.append(('musicxml', 'xml'))
                            if d and any(d[col] for _, col in kinds):
                                att['pochodne'] = {kind: put(f"pochodne/{base[6:]}.{kind}", bytes(d[col]))
                                                   for kind, col in kinds if d[col]}
                        rec['att'].append(att)
                if versions:
                    rec['wersje'] = [{'nazwa': v['nazwa'] or '', 'refren': v['refren'] or '', 'zwrotki': v['zwrotki'] or '',
                                      'uwagi': v['uwagi'] or '', 'zrodlo': v['zrodlo'] or ''} for v in db.versions(sid)]
                songs_out.append(rec)
            manifest = {'format': FORMAT, 'wersja_formatu': FORMAT_VERSION, 'program': f"Liber Canticorum {app_version}",
                        'utworzono': datetime.datetime.now().isoformat(timespec='seconds'), 'piesni': songs_out}
            if sets:
                index = {sid: k for k, sid in enumerate(sid_out)}
                manifest['zestawy'] = [dict({k: v for k, v in z_.items() if k != 'pozycje'}, pozycje=[
                    dict({k: v for k, v in p_.items() if k != 'sid'}, piesn=index.get(p_.get('sid')))
                    for p_ in z_.get('pozycje', []) if p_.get('sid') is None or p_.get('sid') in index])
                    for z_ in sets]
            if styles is not None:
                manifest['style_tekstu'] = styles
            if kind:
                manifest['rodzaj_paczki'] = kind
            if liturgy:                                  # teksty liturgii dnia zapisane w programie: {data: {meta, sekcje}}
                manifest['liturgia'] = liturgy
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return {'piesni': len(songs_out), 'pliki': n_files, 'bajty': n_bytes}


# ---------------------------------------------------------------------------------------------------------------
# odczyt
# ---------------------------------------------------------------------------------------------------------------
class Package:
    """Otwarta paczka: .songs – pieśni do przeglądu, .read(ref) – bajty pliku sprawdzone sumą kontrolną."""

    def __init__(self, path):
        self.path = path
        try:
            self.zip = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile) as e:
            raise PackageError(f"To nie jest paczka pieśni (uszkodzony albo inny plik): {e}")
        self.members = {i.filename: i for i in self.zip.infolist()}
        info = self.members.get("manifest.json")
        if info is None:
            raise PackageError("W pliku nie ma manifestu – to nie jest paczka pieśni Liber Canticorum.")
        if info.file_size > MAX_MANIFEST:
            raise PackageError("Manifest paczki jest podejrzanie duży.")
        total = sum(i.file_size for i in self.members.values())
        if total > MAX_TOTAL:
            raise PackageError("Paczka po rozpakowaniu byłaby za duża.")
        try:
            m = json.loads(self.zip.read(info).decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            raise PackageError(f"Manifest paczki jest uszkodzony: {e}")
        if not isinstance(m, dict) or m.get('format') != FORMAT:
            raise PackageError("To nie jest paczka pieśni Liber Canticorum.")
        if not isinstance(m.get('wersja_formatu'), int) or m['wersja_formatu'] > FORMAT_VERSION:
            raise PackageError("Paczka pochodzi z nowszej wersji programu – zaktualizuj Liber Canticorum.")
        self.program = _text(m.get('program'))[:100]
        self.created = _text(m.get('utworzono'))[:40]
        raw = m.get('piesni')
        if not isinstance(raw, list) or len(raw) > MAX_SONGS:
            raise PackageError("Lista pieśni w paczce jest uszkodzona.")
        self.rejected = []                          # pliki pominięte (rodzaj, którego program nie przyjmuje)
        self.songs = [self._song(r, i) for i, r in enumerate(raw) if isinstance(r, dict)]
        zs = m.get('zestawy')                        # występy (paczki na telefon; od 0.65.4 także zwykły eksport)
        self.zestawy = [z for z in zs if isinstance(z, dict)][:500] if isinstance(zs, list) else []

    def _ref(self, r):
        """Odwołanie do pliku w paczce – tylko istniejący plik spoza manifestu, z sumą kontrolną."""
        if not isinstance(r, dict):
            return None
        name, sha = r.get('plik'), r.get('sha256')
        if not isinstance(name, str) or name == "manifest.json" or name not in self.members:
            return None
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
            return None
        return {'plik': name, 'sha256': sha, 'rozmiar': self.members[name].file_size}

    def _song(self, r, idx):
        s = {f: _text(r.get(f)) for f in SONG_FIELDS}
        s['title'] = (s['title'].strip() or "Bez tytułu")[:300]
        cfg = r.get('config') if isinstance(r.get('config'), dict) else {}
        s['config'] = {str(k)[:60]: v for k, v in cfg.items()
                       if isinstance(v, (str, int, float, bool)) and not (isinstance(v, str) and len(v) > 2000)}
        tlo = s['config'].get('tlo')
        if isinstance(tlo, str) and (os.path.isabs(tlo) or "/" in tlo or "\\" in tlo or ".." in tlo):
            s['config']['tlo'] = ''                 # ścieżki z innego komputera nie mają tu sensu
        s['_tlo'] = self._ref(r.get('tlo'))
        att = []
        for a in r.get('att') or []:
            ref = self._ref(a)
            if not ref:
                continue
            if os.path.splitext(safe_name(a.get('nazwa'), os.path.basename(ref['plik'])))[1].lower() not in ALLOWED_EXT:
                self.rejected.append(f"{s['title']}: {safe_name(a.get('nazwa'))}")
                continue
            d = a.get('pochodne') if isinstance(a.get('pochodne'), dict) else {}
            att.append({'nazwa': safe_name(a.get('nazwa'), os.path.basename(ref['plik'])),
                        'opis': _text(a.get('opis'))[:500], 'ref': ref,
                        'pochodne': {k: self._ref(d.get(k)) for k in ('pdf', 'mid', 'pos') if self._ref(d.get(k))}})
        s['_att'] = att
        s['_wersje'] = [{k: _text(v.get(k)) for k in ('nazwa', 'refren', 'zwrotki', 'uwagi', 'zrodlo')}
                        for v in (r.get('wersje') or []) if isinstance(v, dict)]
        s['_idx'] = idx
        return s

    def read(self, ref):
        info = self.members[ref['plik']]
        if info.file_size > MAX_MEMBER or (info.file_size > 10 * 1024 * 1024 and
                                           info.file_size > MAX_RATIO * max(1, info.compress_size)):
            raise PackageError(f"Plik {ref['plik']} w paczce jest podejrzany (rozmiar).")
        data = self.zip.read(info)
        if _sha(data) != ref['sha256']:
            raise PackageError(f"Plik {ref['plik']} w paczce jest uszkodzony (zła suma kontrolna).")
        return data

    def summary(self):
        n_att = sum(len(s['_att']) for s in self.songs)
        size = sum(a['ref']['rozmiar'] for s in self.songs for a in s['_att'])
        return len(self.songs), n_att, size

    def close(self):
        self.zip.close()


# ---------------------------------------------------------------------------------------------------------------
# import do bazy
# ---------------------------------------------------------------------------------------------------------------
def apply_package(db, pkg, chosen, default_cfg, bg_dir, merge_fn=None, progress=None):
    """chosen – pieśni z okna przeglądu (z '_akcja' 'new'/'merge', '_cel', '_idx'). Zwraca raport."""
    rep = {'nowe': [], 'dolaczone': [], 'pliki': 0, 'wersje': 0, 'bledy': [],
           'pominiete': list(getattr(pkg, 'rejected', []))}
    by_idx = {s['_idx']: s for s in pkg.songs}
    done = set()
    for k, sg in enumerate(chosen):
        if progress and progress(k, len(chosen)) is False:
            break
        src = by_idx.get(sg.get('_idx'), {})
        cfg = dict(default_cfg, **(src.get('config') or {}))
        try:
            if src.get('_tlo'):
                data = pkg.read(src['_tlo'])
                os.makedirs(bg_dir, exist_ok=True)
                name = safe_name(os.path.basename(src['_tlo']['plik']))
                dst = os.path.join(bg_dir, name)
                if not (os.path.exists(dst) and _same(dst, data)):
                    base, ext = os.path.splitext(dst)
                    n = 2
                    while os.path.exists(dst):
                        dst = f"{base}_{n}{ext}"
                        n += 1
                    with open(dst, "wb") as f:
                        f.write(data)
                cfg['tlo'] = dst
            song = {f: sg.get(f, src.get(f, '')) or '' for f in SONG_FIELDS}
            song['config'] = cfg
            if sg.get('_akcja') == 'merge' and sg.get('_cel') and db.get(sg['_cel']):
                label = f"Paczka: {song['spiewnik'] or song['zrodlo'] or song['title']}"
                song, what = (merge_fn or db.merge_import)(sg['_cel'], song, version_name=label)
                rep['dolaczone'].append(f"{sg['title']} → {song['title']}" + (f" ({', '.join(what)})" if what else ""))
            else:
                db.save(song)
                rep['nowe'].append(song['title'])
            sid = song['id']
            rep.setdefault('mapa', {}).setdefault(sg.get('_idx'), sid)     # pieśń z paczki → pieśń w bazie (do występów)
            if not src or src['_idx'] in done:          # pieśń rozdzielona w przeglądzie: pliki tylko do pierwszej części
                continue
            done.add(src['_idx'])
            have = {(a['name'], a['size']) for a in db.attachments(sid)}
            for a in src['_att']:
                if (a['nazwa'], a['ref']['rozmiar']) in have:
                    continue
                aid = db.add_attachment_bytes(sid, a['nazwa'], pkg.read(a['ref']), a['opis'])
                rep['pliki'] += 1
                d = a['pochodne']
                if d:
                    db.set_derived(aid, pkg.read(d['pdf']) if 'pdf' in d else None,
                                   pkg.read(d['mid']) if 'mid' in d else None,
                                   pkg.read(d['pos']) if 'pos' in d else None)
            for v in src['_wersje']:
                if db.add_version(sid, v['nazwa'], v['refren'], v['zwrotki'], v['uwagi'], v['zrodlo']):
                    rep['wersje'] += 1
        except (PackageError, OSError, zipfile.BadZipFile) as e:
            rep['bledy'].append(f"{sg.get('title')}: {e}")
    return rep


# ---------------------------------------------------------------------------------------------------------------
# okno wyboru pieśni do paczki
# ---------------------------------------------------------------------------------------------------------------
def _human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def export_dialog(db, preselected, parent=None):
    """Okno: lista pieśni z bazy (zaznaczone = do paczki) i opcje. Zwraca (ids, opcje) albo None."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                                   QListWidgetItem, QPushButton, QVBoxLayout)
    dlg = QDialog(parent)
    dlg.setWindowTitle("Paczka pieśni dla innej instancji Liber Canticorum")
    dlg.resize(720, 680)
    lay = QVBoxLayout(dlg)
    head = QLabel("Zaznacz pieśni, które mają trafić do paczki. Paczka (.lcpak) zawiera <b>wszystkie materiały</b> "
                  "pieśni: tekst, akordy, ustawienia slajdów, inne wersje tekstu, nuty (PDF, MuseScore, MusicXML), "
                  "nagrania i pozostałe załączniki. Na drugim komputerze: Plik → „📦 Import paczki pieśni…” "
                  "albo przeciągnij plik na okno programu.")
    head.setWordWrap(True)
    lay.addWidget(head)
    q = QLineEdit()
    q.setPlaceholderText("Szukaj w tytułach i tekstach…")
    lay.addWidget(q)
    lst = QListWidget()
    lay.addWidget(lst, 1)
    pre = set(preselected or [])
    sizes = {r[0]: r[1] for r in db.con.execute("SELECT song_id, SUM(length(data)) FROM attachments GROUP BY song_id")}
    items = {}

    def fill():
        rows = db.search(q.text())
        if not q.text().strip():
            rows = sorted(rows, key=lambda r: (r['id'] not in pre and not items.get(r['id'], (None, False))[1],
                                               r['title'].lower()))
        lst.blockSignals(True)
        lst.clear()
        for r in rows:
            checked = items.get(r['id'], (None, r['id'] in pre))[1]
            extra = f"   · {_human(sizes[r['id']])}" if sizes.get(r['id']) else ""
            it = QListWidgetItem(f"{r['title']}{extra}")
            it.setData(Qt.UserRole, r['id'])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            lst.addItem(it)
            items[r['id']] = (r['title'], checked)
        lst.blockSignals(False)
        count()

    def changed(it):
        sid = it.data(Qt.UserRole)
        items[sid] = (items[sid][0], it.checkState() == Qt.Checked)
        count()

    def chosen():
        return [sid for sid, (_, c) in items.items() if c]

    info = QLabel()

    def count():
        ids = chosen()
        info.setText(f"Zaznaczone: <b>{len(ids)}</b> pieśni, załączniki ok. "
                     f"<b>{_human(sum(sizes.get(i, 0) for i in ids))}</b>")
        bb.button(QDialogButtonBox.Ok).setEnabled(bool(ids))

    def set_visible(state):
        for i in range(lst.count()):
            lst.item(i).setCheckState(Qt.Checked if state else Qt.Unchecked)

    row = QHBoxLayout()
    for txt, st in (("Zaznacz widoczne", True), ("Odznacz widoczne", False)):
        b = QPushButton(txt)
        b.clicked.connect(lambda _=False, s=st: set_visible(s))
        row.addWidget(b)
    row.addStretch(1)
    row.addWidget(info)
    lay.addLayout(row)
    o_att = QCheckBox("Nuty, nagrania i inne załączniki")
    o_der = QCheckBox("Gotowe podglądy nut z MuseScore (PDF, MIDI) – na drugim komputerze MuseScore nie będzie potrzebny")
    o_ver = QCheckBox("Inne wersje tekstu")
    o_set = QCheckBox("Zapisane występy z tymi pieśniami (kolejność, uwagi, data, godzina, miejsce)")
    for o in (o_att, o_der, o_ver, o_set):
        o.setChecked(True)
        lay.addWidget(o)
    o_att.toggled.connect(o_der.setEnabled)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText("Zapisz paczkę…")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    lst.itemChanged.connect(changed)
    q.textChanged.connect(lambda *_: fill())
    fill()
    if not dlg.exec():
        return None
    ids = chosen()
    # kolejność jak na liście bazy (alfabetycznie)
    ids.sort(key=lambda i: items[i][0].lower())
    return ids, {'attachments': o_att.isChecked(), 'derived': o_att.isChecked() and o_der.isChecked(),
                 'versions': o_ver.isChecked(), 'with_sets': o_set.isChecked()}
