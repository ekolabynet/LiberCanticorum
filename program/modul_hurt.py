"""Materiały hurtem: wiele plików (nuty, PDF, MIDI, nagrania, filmy, obrazy) do wielu pieśni naraz.

Program dopasowuje pliki do pieśni po nazwie pliku (bez polskich znaków, z tolerancją literówek, z pominięciem
dopisków typu „_2L”, „akordy”, „(1)”, „rozpoznane”), grupuje warianty tego samego pliku (X.mscz, X.pdf, X.mp4)
i pokazuje tabelę do sprawdzenia: przy każdej grupie pieśń (do zmiany), pole „dodaj”, uwagi
(już jest w bazie, PDF z MuseScore powstanie sam…). Nieznane pieśni można założyć jako nowe.
Nic nie trafia do bazy przed „Dodaj zaznaczone”.
"""
import difflib
import os
import re
import unicodedata

from PySide6.QtCore import Qt, QStringListModel
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
                               QHeaderView, QLineEdit, QCompleter, QFileDialog, QCheckBox, QAbstractItemView,
                               QMessageBox, QApplication, QProgressDialog)

MATERIAL_EXT = ('.pdf', '.mscz', '.mscx', '.musicxml', '.mxl', '.xml', '.mid', '.midi', '.kar', '.mp3', '.ogg', '.oga',
                '.wav', '.flac', '.m4a', '.opus', '.png', '.jpg', '.jpeg', '.mp4', '.webm', '.mkv', '.mov', '.docx',
                '.odt', '.txt')
SCORE_EXT = ('.mscz', '.mscx', '.musicxml', '.mxl', '.xml')
NOISE = {'akordy', 'akord', 'rozpoznane', 'rozpoznana', 'czysta', 'czystsa', 'czysty', 'satb', 'partytura', 'nuty',
         'glosy', 'glos', 'wersja', 'final', 'kopia', 'copy', 'scan', 'skan', 'iwo', 'piesni', 'anonymous', 'nowa',
         'poprawione', 'poprawiona', 'legato', 'repetycje', 'calosc', 'tekst', 'slowa', 'mp', 'ver', 'v', 'bongosy',
         'chor', 'organy', 'akompaniament', 'melodia', 'pdf', 'midi', 'org', 'mscz', 'the', 'a', 'z', 'w', 'i', 'o', 'na',
         'do', 'sie', 'ze', 'we'}
STOP = {'z', 'w', 'i', 'o', 'na', 'do', 'sie', 'ze', 'we', 'a', 'u', 'nam', 'nas', 'ty', 'ci', 'mi', 'to'}


def _tr(s, **kw):
    try:
        import modul_i18n
        t = modul_i18n.tr_template(s) or s
    except Exception:
        t = s
    for k, v in kw.items():
        t = t.replace("{" + k + "}", str(v))
    return t


def fold(text):
    t = unicodedata.normalize('NFKD', (text or "").replace('ł', 'l').replace('Ł', 'L'))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def file_tokens(name, keep_noise=False):
    """Słowa nazwy pliku, które mogą być tytułem (bez dopisków wersji, chyba że keep_noise)."""
    stem = os.path.splitext(os.path.basename(name))[0]
    stem = re.sub(r"\(\d+\)", " ", stem)                    # „(1)” – kopia z przeglądarki
    stem = re.sub(r"(?<=[a-ząćęłńóśźż])(?=[A-ZĄĆĘŁŃÓŚŹŻ])", " ", stem)   # CamelCase
    out = []
    for t in fold(stem).split():
        if (t in NOISE and not keep_noise) or re.fullmatch(r"\d+[a-z]?", t) or re.fullmatch(r"\d+l", t) or len(t) < 2:
            continue
        out.append(t)
    return out


def title_tokens(title):
    return [t for t in fold(title).split() if t not in STOP and not re.fullmatch(r"\d+", t)]


def _tok_match(a, b):
    if a == b:
        return 1.0
    if len(a) >= 4 and len(b) >= 4 and (a.startswith(b) or b.startswith(a)):
        return 0.9
    if len(a) >= 4 and len(b) >= 4:
        r = difflib.SequenceMatcher(None, a, b).ratio()
        if r >= 0.78:
            return r
    return 0.0


def match_score(ftoks, ttoks, all_toks=None):
    """Jak dobrze nazwa pliku pasuje do tytułu (0..1): ile słów tytułu jest w nazwie i ile nazwy wyjaśnia tytuł.
    Każde słowo nazwy może pasować tylko do jednego słowa tytułu („Sanctis” nie jest jednocześnie „Sanctus”).
    all_toks – słowa nazwy razem z dopiskami („czysta”), które też mogą być częścią tytułu."""
    pool = list(all_toks or ftoks)
    if not ftoks or not ttoks:
        return 0.0
    pairs = sorted(((_tok_match(t, f), i, j) for i, t in enumerate(ttoks) for j, f in enumerate(pool)), reverse=True)
    used_t, used_f, got = set(), set(), 0.0
    for sc, i, j in pairs:
        if sc <= 0 or i in used_t or j in used_f:
            continue
        used_t.add(i)
        used_f.add(j)
        got += sc
    cover_t = got / len(ttoks)
    used = sum(1 for j in used_f if pool[j] in ftoks)
    cover_f = min(1.0, used / len(ftoks))
    if len(ttoks) == 1 and cover_f < 0.5:                   # jednowyrazowy tytuł („Barka”) – nazwa musi być prawie nim
        return cover_t * cover_f
    return 0.75 * cover_t + 0.25 * cover_f


class Matcher:
    """Dopasowanie nazw plików do pieśni z bazy: [(id, tytuł, śpiewnik)] + nazwy już dołączonych plików."""

    def __init__(self, songs, attached=None):
        self.songs = [(sid, title, src, title_tokens(title)) for sid, title, src in songs]
        self.index = {}
        for k, (_, _, _, toks) in enumerate(self.songs):
            for t in toks:
                self.index.setdefault(t[:4], set()).add(k)
        self.attached = {}                                   # rdzeń nazwy pliku → id pieśni (pliki już w bazie)
        for sid, name in attached or []:
            self.attached.setdefault(fold(os.path.splitext(name)[0]), sid)

    def best(self, name, n=3):
        """[(wynik, id, tytuł)] najlepsze dopasowania."""
        stem = fold(os.path.splitext(os.path.basename(name))[0])
        out = []
        if stem in self.attached:
            sid = self.attached[stem]
            t = next((s[1] for s in self.songs if s[0] == sid), "")
            out.append((1.0, sid, t))
        ft = file_tokens(name)
        fa = file_tokens(name, keep_noise=True)
        cand = set()
        for f in ft:
            cand |= self.index.get(f[:4], set())
            for key in self.index:                            # literówki w pierwszych literach są rzadkie – wystarczy
                if len(f) >= 5 and key[:3] == f[:3]:
                    cand |= self.index[key]
        scored = []
        for k in cand:
            sid, title, src, tt = self.songs[k]
            sc = match_score(ft, tt, fa)
            if sc > 0:
                scored.append((round(sc, 3), len(tt), sid, title))
        scored.sort(reverse=True)
        for sc, _, sid, title in scored:
            if all(sid != o[1] for o in out):
                out.append((sc, sid, title))
            if len(out) >= n:
                break
        return out


def group_files(paths):
    """Warianty tego samego materiału (ta sama nazwa, różne rozszerzenia) razem: {rdzeń: [ścieżki]}."""
    groups = {}
    for p in sorted(paths):
        groups.setdefault(os.path.splitext(p)[0], []).append(p)
    return groups


def collect(paths):
    """Pliki materiałów z podanych plików i folderów (z podfolderami)."""
    out = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if not d.startswith('.')]
                for f in files:
                    if f.lower().endswith(MATERIAL_EXT) and not f.startswith(('.', '~$')):
                        out.append(os.path.join(root, f))
        elif os.path.isfile(p) and p.lower().endswith(MATERIAL_EXT):
            out.append(p)
    return sorted(set(out))


def _human(n):
    for unit in ("B", "kB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


class BulkDialog(QDialog):
    """Okno „Materiały do wielu pieśni naraz”."""

    THRESHOLD = 0.72
    NEW = "➕ nowa pieśń: "                                # (stały znacznik – wpisywany w pole)

    def __init__(self, mw, paths=None):
        super().__init__(mw)
        self.mw, self.db = mw, mw.db
        self.setWindowTitle("Materiały do wielu pieśni naraz")
        self.resize(1250, 720)
        lay = QVBoxLayout(self)
        info = QLabel("Wskaż folder albo pliki (nuty MuseScore / MusicXML, PDF, MIDI, nagrania, filmy, obrazy) – albo "
                      "przeciągnij je tutaj. Program dopasuje je do pieśni po nazwie pliku. Sprawdź kolumnę „Pieśń” "
                      "(wpisz kilka liter, żeby wybrać inną) i kliknij „Dodaj zaznaczone”.")
        info.setWordWrap(True)
        lay.addWidget(info)
        row = QHBoxLayout()
        for txt, fn in (("📁 Folder…", self.pick_folder), ("📄 Pliki…", self.pick_files)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        self.skip_pdf = QCheckBox("Pomiń PDF-y, które są też jako plik MuseScore (program zrobi PDF sam)")
        self.skip_pdf.setChecked(True)
        self.skip_pdf.toggled.connect(self._defaults)
        row.addWidget(self.skip_pdf)
        row.addStretch(1)
        lay.addLayout(row)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Dodaj", "Pliki", "Pieśń", "Pewność", "Uwagi"])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        h.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(4, QHeaderView.Interactive)
        self.table.setColumnWidth(4, 260)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setWordWrap(True)
        self.table.itemChanged.connect(lambda it: it.column() == 0 and self._summary())
        lay.addWidget(self.table, 1)
        self.sum = QLabel()
        lay.addWidget(self.sum)
        row = QHBoxLayout()
        row.addStretch(1)
        self.b_ok = QPushButton("📥 Dodaj zaznaczone")
        self.b_ok.setObjectName("big")
        self.b_ok.clicked.connect(self.apply)
        row.addWidget(self.b_ok)
        b = QPushButton("Zamknij")
        b.clicked.connect(self.reject)
        row.addWidget(b)
        lay.addLayout(row)
        self.setAcceptDrops(True)
        songs = [(r['id'], r['title'], r['spiewnik'] or '') for r in self.db.search("")]
        att = [(r[0], r[1]) for r in self.db.con.execute("SELECT song_id, name FROM attachments")]
        self.have = {(r[0], r[1], r[2]) for r in self.db.con.execute("SELECT song_id, name, length(data) FROM attachments")}
        self.matcher = Matcher(songs, att)
        self.labels, self.by_label = [], {}
        counts = {}
        for sid, title, src in songs:
            counts[title] = counts.get(title, 0) + 1
        for sid, title, src in songs:
            lab = title if counts[title] == 1 else f"{title}  · {src or sid}"
            self.labels.append(lab)
            self.by_label[lab] = sid
        self.label_of = {v: k for k, v in self.by_label.items()}
        self.model = QStringListModel(sorted(self.labels, key=fold))
        self.rows = []
        if paths:
            self.add_paths(paths)

    # ---- wybór plików
    def pick_folder(self):
        last = self.mw.settings.value("bulk_dir", os.path.expanduser("~"))
        d = QFileDialog.getExistingDirectory(self, "Folder z materiałami", last)
        if d:
            self.mw.settings.setValue("bulk_dir", d)
            self.add_paths([d])

    def pick_files(self):
        last = self.mw.settings.value("bulk_dir", os.path.expanduser("~"))
        exts = " ".join("*" + e for e in MATERIAL_EXT)
        paths, _ = QFileDialog.getOpenFileNames(self, "Pliki z materiałami", last, f"Materiały ({exts});;Wszystkie (*)")
        if paths:
            self.mw.settings.setValue("bulk_dir", os.path.dirname(paths[0]))
            self.add_paths(paths)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_paths([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def add_paths(self, paths):
        files = collect(paths)
        known = {p for r in self.rows for p in r['files']}
        files = [f for f in files if f not in known]
        if not files:
            self.sum.setText(_tr("Brak nowych plików z materiałami w tym miejscu."))
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for stem, group in group_files(files).items():
                cands = self.matcher.best(group[0])
                sure = cands and cands[0][0] >= self.THRESHOLD and (len(cands) < 2 or cands[0][0] - cands[1][0] >= 0.05)
                self.rows.append({'files': group, 'cands': cands, 'sid': cands[0][1] if sure else None,
                                  'score': cands[0][0] if cands else 0.0, 'new_title': self._title_guess(group[0])})
        finally:
            QApplication.restoreOverrideCursor()
        self._fill()

    @staticmethod
    def _title_guess(path):
        stem = os.path.splitext(os.path.basename(path))[0]
        stem = re.sub(r"\(\d+\)|_\d+L\b|[_]+", " ", stem)
        stem = re.sub(r"\s*[-–]\s*(rozpoznane|akordy|czysta|czystsa)\b.*$", "", stem, flags=re.I)
        return re.sub(r"\s+", " ", stem).strip(" -–.") or "Nowa pieśń"

    # ---- tabela
    def _fill(self):
        t = self.table
        t.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            t.setItem(i, 0, chk)
            names = []
            for p in r['files']:
                try:
                    size = os.path.getsize(p)
                except OSError:
                    size = 0
                names.append(f"{os.path.basename(p)}  ({_human(size)})")
            it = QTableWidgetItem("\n".join(names))
            it.setToolTip(os.path.dirname(r['files'][0]))
            it.setFlags(Qt.ItemIsEnabled)
            t.setItem(i, 1, it)
            ed = QLineEdit()
            comp = QCompleter(self.model, ed)
            comp.setCaseSensitivity(Qt.CaseInsensitive)
            comp.setFilterMode(Qt.MatchContains)
            comp.setMaxVisibleItems(15)
            ed.setCompleter(comp)
            ed.setPlaceholderText(_tr("wpisz tytuł pieśni…"))
            if r['sid'] is not None:
                ed.setText(self.label_of.get(r['sid'], ""))
            alts = [f"{c[2]} ({int(c[0] * 100)}%)" for c in r['cands']]
            ed.setToolTip(_tr("Propozycje: {a}", a="; ".join(alts) if alts else _tr("brak")) + "\n" +
                          _tr("Nieznana pieśń? Wpisz „{a}”, żeby ją założyć.", a=self.NEW + r['new_title']))
            ed.textChanged.connect(lambda txt, i=i: self._song_edited(i, txt))
            box = QWidget()                                   # pole wyśrodkowane w pionie (wiersze z kilkoma plikami)
            bl = QVBoxLayout(box)
            bl.setContentsMargins(2, 0, 2, 0)
            bl.addStretch(1)
            bl.addWidget(ed)
            bl.addStretch(1)
            t.setCellWidget(i, 2, box)
            r['edit'] = ed
            sc = QTableWidgetItem(f"{int(r['score'] * 100)}%" if r['cands'] else "–")
            sc.setFlags(Qt.ItemIsEnabled)
            t.setItem(i, 3, sc)
            note = QTableWidgetItem()
            note.setFlags(Qt.ItemIsEnabled)
            t.setItem(i, 4, note)
        self.model.setStringList(sorted(self.labels, key=fold) +
                                 [self.NEW + r['new_title'] for r in self.rows])
        t.resizeRowsToContents()
        self._defaults()

    def _song_edited(self, i, txt):
        r = self.rows[i]
        txt = txt.strip()
        if txt.startswith(self.NEW.strip()):
            r['sid'], r['create'] = None, txt[len(self.NEW.strip()):].strip(" :") or r['new_title']
        else:
            r['create'] = None
            r['sid'] = self.by_label.get(txt)
        self._row_state(i)

    def _defaults(self, *_):
        for i in range(len(self.rows)):
            self._row_state(i, reset=True)

    def _row_state(self, i, reset=False):
        r = self.rows[i]
        notes = []
        skip = set()
        sid = r.get('sid')
        if sid is not None:
            for p in r['files']:
                try:
                    if (sid, os.path.basename(p), os.path.getsize(p)) in self.have:
                        skip.add(p)
                except OSError:
                    pass
            if skip:
                notes.append(_tr("już jest w bazie: {a}", a=", ".join(os.path.splitext(os.path.basename(p))[1] for p in skip)))
        exts = {os.path.splitext(p)[1].lower() for p in r['files']}
        if self.skip_pdf.isChecked() and '.pdf' in exts and exts & {'.mscz', '.mscx'}:
            pdfs = [p for p in r['files'] if p.lower().endswith('.pdf')]
            skip |= set(pdfs)
            notes.append(_tr("PDF pominięty – powstanie z pliku MuseScore"))
        big = [p for p in r['files'] if os.path.exists(p) and os.path.getsize(p) > 100 * 1024 * 1024]
        if big:
            notes.append(_tr("duży plik (> 100 MB) – baza urośnie"))
        if sid is None and not r.get('create'):
            notes.append(_tr("niepewne – kilka pieśni pasuje podobnie; wpisz tytuł") if len(r['cands']) > 1 and
                         r['cands'][0][0] >= self.THRESHOLD else _tr("nie wiem, do której pieśni – wpisz tytuł"))
        elif r.get('create'):
            notes.append(_tr("zostanie założona nowa pieśń „{a}”", a=r['create']))
        elif r['score'] < 0.85 and sid == (r['cands'][0][1] if r['cands'] else None):
            notes.append(_tr("sprawdź, czy to ta pieśń"))
        r['skip'] = skip
        todo = [p for p in r['files'] if p not in skip]
        chk = self.table.item(i, 0)
        if reset and chk is not None:
            chk.setCheckState(Qt.Checked if (sid is not None or r.get('create')) and todo else Qt.Unchecked)
        note = self.table.item(i, 4)
        if note is not None:
            note.setText("; ".join(notes))
        self._summary()

    def _summary(self):
        n_rows = sum(1 for i in range(len(self.rows)) if self.table.item(i, 0) and
                     self.table.item(i, 0).checkState() == Qt.Checked)
        n_files = sum(len([p for p in r['files'] if p not in r.get('skip', set())])
                      for i, r in enumerate(self.rows) if self.table.item(i, 0) and
                      self.table.item(i, 0).checkState() == Qt.Checked)
        unknown = sum(1 for r in self.rows if r.get('sid') is None and not r.get('create'))
        self.sum.setText(_tr("Grup plików: {a} · zaznaczone: {b} ({c} plików)", a=len(self.rows), b=n_rows, c=n_files) +
                         (_tr(" · bez pieśni: {a}", a=unknown) if unknown else ""))

    # ---- zapis
    def apply(self):
        jobs = []
        for i, r in enumerate(self.rows):
            if self.table.item(i, 0).checkState() != Qt.Checked:
                continue
            files = [p for p in r['files'] if p not in r.get('skip', set())]
            if files and (r.get('sid') is not None or r.get('create')):
                jobs.append((r, files))
        if not jobs:
            QMessageBox.information(self, self.windowTitle(), _tr("Nic nie zaznaczono (albo brak pieśni przy zaznaczonych)."))
            return
        n = sum(len(f) for _, f in jobs)
        prog = QProgressDialog(_tr("Dodaję materiały…"), _tr("Przerwij"), 0, n, self)
        prog.setWindowModality(Qt.WindowModal)
        done, songs, created, convert = 0, set(), 0, []
        for r, files in jobs:
            sid = r.get('sid')
            if sid is None:
                song = {'title': r['create'], 'refren': '', 'zwrotki_raw': '', 'tagi': '', 'uwagi': '',
                        'zrodlo': "materiały hurtem"}
                sid = self.db.save(song)
                r['sid'], created = sid, created + 1
            for p in files:
                if prog.wasCanceled():
                    break
                prog.setLabelText(os.path.basename(p))
                QApplication.processEvents()
                try:
                    aid = self.db.add_attachment(sid, p)
                except OSError as e:
                    QMessageBox.warning(self, self.windowTitle(), f"{os.path.basename(p)}: {e}")
                    continue
                self.have.add((sid, os.path.basename(p), os.path.getsize(p)))
                if p.lower().endswith(SCORE_EXT):
                    convert.append(aid)
                done += 1
                songs.add(sid)
                prog.setValue(done)
        prog.close()
        for aid in convert:                                   # PDF / MIDI z MuseScore – w tle, po kolei
            try:
                self.mw.convert_in_background(aid)
            except Exception:
                pass
        try:
            self.mw.pilot_invalidate()
            self.mw.refresh_list()
            if getattr(self.mw, 'song', None) and self.mw.song.get('id') in songs:
                self.mw.refresh_media()
        except Exception:
            pass
        QMessageBox.information(self, self.windowTitle(),
                                _tr("Dodano {a} plików do {b} pieśni", a=done, b=len(songs)) +
                                (_tr(" (nowe pieśni: {a})", a=created) if created else "") + "." +
                                ("\n" + _tr("MuseScore przelicza w tle {a} plików nut do PDF i MIDI.", a=len(convert))
                                 if convert else ""))
        for i in range(len(self.rows)):
            self._row_state(i, reset=True)
