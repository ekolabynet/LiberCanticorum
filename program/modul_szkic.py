"""Szkice na nutach (zakładki Nuty, Próba, Występ): odręczne rysowanie i proste znaki muzyczne nad nutami.

Szkic należy do pliku nut pieśni (klucz – nazwa pliku), więc ten sam szkic widać w każdym widoku tych nut
i trafia on razem z pieśnią do paczki .lcpak. Współrzędne są względne – x i y jako ułamek szerokości strony –
więc szkic trzyma się nut przy każdym powiększeniu.

Elementy (słowniki):
  {'t': 'pen' | 'hl', 'pts': [[x, y], …], 'c': '#rrggbb'}                 ołówek, zakreślacz
  {'t': 'text', 'x', 'y', 's': tekst, 'k': 'uwaga' | 'slowa' | 'akord' | 'tempo', 'c'}
  {'t': 'sym', 'x', 'y', 's': znak (akcent, staccato, oddech, fermata, ↑, ↓, +, −, p, mf…), 'c'}
  {'t': 'cresc' | 'decresc' | 'legato', 'pts': [[x1, y1], [x2, y2]], 'c'}  „widełki” i łuk legato
"""
import json
import math

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QHBoxLayout, QInputDialog, QLabel, QToolButton, QWidget)

try:
    from modul_i18n import tr as _tr
except Exception:                                             # pragma: no cover
    def _tr(s):
        return s

COLORS = (("#D0201A", "czerwony"), ("#1F5FD0", "niebieski"), ("#138A3A", "zielony"), ("#222222", "czarny"))

# narzędzia: (klucz, napis na przycisku, podpowiedź)
TOOLS = (
    ('pen', "✏️", "Ołówek – rysuj odręcznie"),
    ('hl', "🖍", "Zakreślacz – podkreśl fragment"),
    ('uwaga', "💬", "Uwaga nad nutą lub pięciolinią (tekst)"),
    ('slowa', "Aa", "Słowa (tekst pod nutami)"),
    ('akord', "C7", "Akord nad nutą"),
    ('tempo', "♩=", "Znacznik tempa (rit., a tempo, ♩ = 80…)"),
    ('up', "↑", "Nuta wyżej / podciągnąć intonację"),
    ('down', "↓", "Nuta niżej / nie zawyżać"),
    ('less', "−", "Mniej – ciszej / krócej"),
    ('more', "+", "Więcej – głośniej / dłużej"),
    ('accent', "›", "Akcent"),
    ('stacc', "•", "Staccato"),
    ('ten', "ten.", "Tenuto (pełna wartość)"),
    ('breath', "’", "Oddech"),
    ('ferm', "𝄐", "Fermata"),
    ('dyn', "mf", "Dynamika (p, mp, mf, f…)"),
    ('cresc', "＜", "Crescendo – przeciągnij od początku do końca"),
    ('decresc', "＞", "Decrescendo – przeciągnij od początku do końca"),
    ('legato', "⌒", "Legato (łuk) – przeciągnij od pierwszej do ostatniej nuty"),
    ('erase', "🧽", "Gumka – kliknij element, żeby go usunąć"),
)
SYMBOLS = {'up': "↑", 'down': "↓", 'less': "−", 'more': "+", 'accent': ">", 'stacc': "•", 'ten': "–",
           'breath': "’", 'ferm': "ferm"}
DRAG = ('cresc', 'decresc', 'legato')
TEXT = ('uwaga', 'slowa', 'akord', 'tempo')
TEMPO_PRESETS = ["rit.", "accel.", "a tempo", "wolniej", "szybciej", "♩ = 60", "♩ = 72", "♩ = 80", "♩ = 92",
                 "♩ = 100", "♩ = 120", "poco rit.", "molto rit.", "fermata dłuższa"]
DYN_PRESETS = ["pp", "p", "mp", "mf", "f", "ff", "sfz", "subito p"]


class SketchStore(QObject):
    """Szkice wszystkich nut: zapisywane w ustawieniach pieśni (config['szkice'][nazwa pliku][strona])."""
    changed = Signal()
    tool_changed = Signal()

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.tool = None                        # None – zwykłe oglądanie (kliknięcie = przeskok odtwarzania)
        self.color = COLORS[0][0]
        self.visible = True
        self._cache, self._undo = {}, {}
        self._dirty = set()
        self._t = QTimer(self)
        self._t.setSingleShot(True)
        self._t.setInterval(600)
        self._t.timeout.connect(self.flush)

    # --- dane
    def _load(self, sid):
        if sid not in self._cache:
            r = self.db.con.execute("SELECT config FROM songs WHERE id=?", (sid,)).fetchone()
            try:
                cfg = json.loads((r['config'] if r else None) or '{}')
            except Exception:
                cfg = {}
            self._cache[sid] = cfg.get('szkice') or {}
        return self._cache[sid]

    def items(self, sid, name, page):
        if not sid or not name:
            return []
        return self._load(sid).get(name, {}).get(str(page), [])

    def has_any(self, sid, name):
        return bool(sid and name and any(self._load(sid).get(name, {}).values()))

    def _set(self, sid, name, page, items):
        d = self._load(sid)
        self._undo.setdefault((sid, name), []).append(json.dumps(d.get(name, {})))
        del self._undo[(sid, name)][:-50]
        d.setdefault(name, {})[str(page)] = items
        if not items:
            d[name].pop(str(page), None)
        if not d.get(name):
            d.pop(name, None)
        self._dirty.add(sid)
        self._t.start()
        self.changed.emit()

    def add(self, sid, name, page, item):
        self._set(sid, name, page, list(self.items(sid, name, page)) + [item])

    def remove_near(self, sid, name, page, x, y, tol=0.02):
        its = list(self.items(sid, name, page))
        best, bd = None, tol
        for k, it in enumerate(its):
            d = _distance(it, x, y)
            if d < bd:
                best, bd = k, d
        if best is not None:
            its.pop(best)
            self._set(sid, name, page, its)
            return True
        return False

    def clear(self, sid, name, page=None):
        if page is None:
            d = self._load(sid)
            if d.get(name):
                self._undo.setdefault((sid, name), []).append(json.dumps(d.get(name, {})))
                d.pop(name, None)
                self._dirty.add(sid)
                self._t.start()
                self.changed.emit()
        else:
            self._set(sid, name, page, [])

    def undo(self, sid, name):
        st = self._undo.get((sid, name))
        if not st:
            return False
        d = self._load(sid)
        prev = json.loads(st.pop())
        if prev:
            d[name] = prev
        else:
            d.pop(name, None)
        self._dirty.add(sid)
        self._t.start()
        self.changed.emit()
        return True

    def flush(self):
        for sid in list(self._dirty):
            r = self.db.con.execute("SELECT config FROM songs WHERE id=?", (sid,)).fetchone()
            if not r:
                continue
            try:
                cfg = json.loads(r['config'] or '{}')
            except Exception:
                cfg = {}
            sk = self._cache.get(sid) or {}
            if sk:
                cfg['szkice'] = sk
            else:
                cfg.pop('szkice', None)
            self.db.con.execute("UPDATE songs SET config=? WHERE id=?", (json.dumps(cfg, ensure_ascii=False), sid))
        if self._dirty:
            self.db.con.commit()
        self._dirty.clear()

    def forget(self, sid=None):
        """Po zmianie pieśni z zewnątrz (import, edycja) – wczytaj szkice od nowa."""
        self.flush()
        if sid is None:
            self._cache.clear()
        else:
            self._cache.pop(sid, None)

    # --- narzędzie
    def set_tool(self, tool):
        self.tool = tool
        self.tool_changed.emit()

    def set_color(self, c):
        self.color = c
        self.tool_changed.emit()

    def set_visible(self, on):
        self.visible = on
        self.changed.emit()


def _distance(it, x, y):
    if it['t'] in ('text', 'sym'):
        return math.hypot(it['x'] - x, it['y'] - y) * 0.7
    pts = it.get('pts') or []
    if len(pts) == 1:
        return math.hypot(pts[0][0] - x, pts[0][1] - y)
    best = 1e9
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dx, dy = x2 - x1, y2 - y1
        L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / L))
        best = min(best, math.hypot(x1 + t * dx - x, y1 + t * dy - y))
    return best


# ---------------------------------------------------------------- rysowanie
def paint(p: QPainter, items, rect: QRectF):
    """Rysuje elementy szkicu na stronie rect (współrzędne względne → piksele)."""
    if not items:
        return
    W = rect.width()
    X = lambda x: rect.left() + x * W
    Y = lambda y: rect.top() + y * W
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    for it in items:
        col = QColor(it.get('c') or COLORS[0][0])
        t = it['t']
        if t in ('pen', 'hl'):
            pts = it.get('pts') or []
            if not pts:
                continue
            if t == 'hl':
                col.setAlpha(80)
            pen = QPen(col, max(1.0, W * (0.0028 if t == 'pen' else 0.014)))
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            path = QPainterPath(QPointF(X(pts[0][0]), Y(pts[0][1])))
            for x, y in pts[1:]:
                path.lineTo(X(x), Y(y))
            if len(pts) == 1:
                path.lineTo(X(pts[0][0]) + 0.5, Y(pts[0][1]))
            p.drawPath(path)
        elif t in ('cresc', 'decresc', 'legato'):
            (x1, y1), (x2, y2) = it['pts'][0], it['pts'][-1]
            a, b = QPointF(X(x1), Y(y1)), QPointF(X(x2), Y(y2))
            pen = QPen(col, max(1.2, W * 0.0024))
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            if t == 'legato':
                mid = (a + b) / 2
                ln = math.hypot(b.x() - a.x(), b.y() - a.y())
                path = QPainterPath(a)
                path.quadTo(QPointF(mid.x(), mid.y() - max(6.0, ln * 0.22)), b)
                p.drawPath(path)
            else:
                h = W * 0.011
                narrow, wide = (a, b) if t == 'cresc' else (b, a)
                dx, dy = wide.x() - narrow.x(), wide.y() - narrow.y()
                ln = math.hypot(dx, dy) or 1
                nx, ny = -dy / ln * h, dx / ln * h
                p.drawLine(narrow, QPointF(wide.x() + nx, wide.y() + ny))
                p.drawLine(narrow, QPointF(wide.x() - nx, wide.y() - ny))
        elif t == 'sym':
            s = it.get('s', '')
            c = QPointF(X(it['x']), Y(it['y']))
            if s == 'ferm':                                  # fermata: łuk z kropką
                r = W * 0.014
                pen = QPen(col, max(1.2, W * 0.0026))
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                p.drawArc(QRectF(c.x() - r, c.y() - r * 0.9, 2 * r, 2 * r), 0, 180 * 16)
                p.setBrush(col)
                p.drawEllipse(c + QPointF(0, r * 0.05), r * 0.17, r * 0.17)
                continue
            dyn = s not in SYMBOLS.values()
            f = QFont("DejaVu Serif" if dyn else "DejaVu Sans")
            f.setPixelSize(max(8, int(W * (0.024 if dyn else 0.045 if s == "’" else 0.026))))
            f.setBold(True)
            f.setItalic(dyn)
            p.setFont(f)
            p.setPen(col)
            box = QRectF(c.x() - W * 0.05, c.y() - W * 0.02, W * 0.1, W * 0.04)
            p.drawText(box, Qt.AlignCenter, s)
        elif t == 'text':
            k = it.get('k', 'uwaga')
            f = QFont("DejaVu Sans")
            f.setPixelSize(max(8, int(W * {'uwaga': 0.016, 'slowa': 0.017, 'akord': 0.019, 'tempo': 0.018}[k])))
            f.setBold(k in ('akord', 'tempo'))
            f.setItalic(k in ('uwaga', 'tempo'))
            p.setFont(f)
            txt = it.get('s', '')
            fm = p.fontMetrics()
            pos = QPointF(X(it['x']), Y(it['y']))
            if k == 'uwaga':                                 # uwaga na jasnym tle – czytelna na nutach
                br = QRectF(fm.boundingRect(txt)).translated(pos).adjusted(-3, -1, 3, 1)
                bg = QColor(255, 250, 215, 225)
                p.setPen(QPen(col, 1))
                p.setBrush(bg)
                p.drawRoundedRect(br, 3, 3)
            p.setPen(col)
            p.drawText(pos, txt)
    p.restore()


# ---------------------------------------------------------------- obsługa myszy
class SketchInput:
    """Wspólna obsługa myszy dla widoków nut. Widok podaje: store, klucz (sid, nazwa pliku), funkcję
    page_at(punkt) → (strona, QRectF strony) i odświeżenie."""

    def __init__(self, view, store, key_fn, page_at, repaint):
        self.view, self.store, self.key_fn, self.page_at, self.repaint = view, store, key_fn, page_at, repaint
        self.cur = None                                     # rysowany element: (strona, element)

    def active(self):
        return self.store is not None and self.store.tool is not None and all(self.key_fn() or (None,))

    def _rel(self, rect, pt):
        return [round((pt.x() - rect.left()) / rect.width(), 4), round((pt.y() - rect.top()) / rect.width(), 4)]

    def press(self, pt):
        if not self.active():
            return False
        hit = self.page_at(pt)
        if hit is None:
            return True
        page, rect = hit
        sid, name = self.key_fn()
        x, y = self._rel(rect, pt)
        tool, col = self.store.tool, self.store.color
        if tool == 'erase':
            self.store.remove_near(sid, name, page, x, y)
        elif tool in ('pen', 'hl'):
            self.cur = (page, rect, {'t': tool, 'pts': [[x, y]], 'c': col})
        elif tool in DRAG:
            self.cur = (page, rect, {'t': tool, 'pts': [[x, y], [x, y]], 'c': col})
        elif tool in SYMBOLS:
            self.store.add(sid, name, page, {'t': 'sym', 'x': x, 'y': y, 's': SYMBOLS[tool], 'c': col})
        elif tool == 'dyn':
            s, ok = QInputDialog.getItem(self.view, _tr("Dynamika"), _tr("Znak dynamiki:"), DYN_PRESETS, 3, True)
            if ok and s.strip():
                self.store.add(sid, name, page, {'t': 'sym', 'x': x, 'y': y, 's': s.strip(), 'c': col})
        elif tool in TEXT:
            if tool == 'tempo':
                s, ok = QInputDialog.getItem(self.view, _tr("Znacznik tempa"), _tr("Tempo:"), TEMPO_PRESETS, 0, True)
            else:
                label = {'uwaga': "Uwaga:", 'slowa': "Słowa:", 'akord': "Akord (np. G, D7, e):"}[tool]
                s, ok = QInputDialog.getText(self.view, _tr("Szkic na nutach"), _tr(label))
            if ok and s.strip():
                self.store.add(sid, name, page, {'t': 'text', 'k': tool, 'x': x, 'y': y, 's': s.strip(), 'c': col})
        self.repaint()
        return True

    def move(self, pt):
        if self.cur is None:
            return self.active()
        page, rect, it = self.cur
        x, y = self._rel(rect, pt)
        if it['t'] in ('pen', 'hl'):
            lx, ly = it['pts'][-1]
            if math.hypot(x - lx, y - ly) > 0.0015:
                it['pts'].append([x, y])
        else:
            it['pts'][-1] = [x, y]
        self.repaint()
        return True

    def release(self, pt):
        if self.cur is None:
            return self.active()
        page, rect, it = self.cur
        self.cur = None
        sid, name = self.key_fn()
        if it['t'] in DRAG:
            (x1, y1), (x2, y2) = it['pts'][0], it['pts'][-1]
            if math.hypot(x2 - x1, y2 - y1) < 0.01:          # samo kliknięcie – domyślna długość
                it['pts'][-1] = [x1 + 0.08, y1]
        self.store.add(sid, name, page, it)
        self.repaint()
        return True

    def drawing(self, page):
        """Element w trakcie rysowania na tej stronie (do pokazania przed zapisaniem)."""
        if self.cur is not None and self.cur[0] == page:
            return [self.cur[2]]
        return []


# ---------------------------------------------------------------- pasek narzędzi
class SketchBar(QWidget):
    """Pasek „✏️ Szkic”: narzędzia, kolor, cofnij, wyczyść, pokaż / ukryj szkice."""

    def __init__(self, store, key_fn, parent=None, to_score=None):
        super().__init__(parent)
        from modul_widoki import FlowLayout
        self.store, self.key_fn = store, key_fn
        lay = FlowLayout(stretch=False, spacing=3)
        self.setLayout(lay)
        self.grp = QButtonGroup(self)
        self.grp.setExclusive(False)
        self.btn = {}
        for key, txt, tip in TOOLS:
            b = QToolButton()
            b.setText(txt)
            b.setToolTip(_tr(tip))
            b.setAccessibleName(_tr(tip))
            b.setCheckable(True)
            b.setMinimumSize(34, 30)
            b.clicked.connect(lambda on, k=key: self._tool(k if on else None))
            lay.addWidget(b)
            self.btn[key] = b
        sep = QLabel("  ")
        lay.addWidget(sep)
        self.cbtn = {}
        for c, name in COLORS:
            b = QToolButton()
            b.setCheckable(True)
            b.setToolTip(_tr("Kolor: ") + _tr(name))
            b.setFixedSize(26, 26)
            b.setStyleSheet(f"QToolButton{{background:{c};border:2px solid #ffffff;border-radius:13px}}"
                            f"QToolButton:checked{{border:3px solid #FFC400}}")
            b.clicked.connect(lambda _=False, c=c: self.store.set_color(c))
            lay.addWidget(b)
            self.cbtn[c] = b
        for txt, tip, fn in (("↶", "Cofnij ostatnią zmianę szkicu", self._undo),
                             ("🗑", "Usuń cały szkic z tych nut", self._clear)):
            b = QToolButton()
            b.setText(txt)
            b.setToolTip(_tr(tip))
            b.setMinimumSize(34, 30)
            b.clicked.connect(fn)
            lay.addWidget(b)
        if to_score is not None:
            b = QToolButton()
            b.setText(_tr("➜ Do nut…"))
            b.setToolTip(_tr("Wpisz znaki ze szkicu do nut MuseScore (z potwierdzeniem każdego miejsca) – "
                             "powstanie nowy plik nut, oryginał zostaje"))
            b.setMinimumHeight(30)
            b.clicked.connect(to_score)
            lay.addWidget(b)
        self.show_chk = QCheckBox(_tr("pokaż szkice"))
        self.show_chk.setChecked(True)
        self.show_chk.toggled.connect(self.store.set_visible)
        lay.addWidget(self.show_chk)
        store.tool_changed.connect(self.sync)
        self.sync()

    def _tool(self, k):
        self.store.set_tool(k)

    def sync(self):
        for k, b in self.btn.items():
            b.setChecked(self.store.tool == k)
        for c, b in self.cbtn.items():
            b.setChecked(self.store.color == c)

    def _undo(self):
        sid, name = self.key_fn()
        if sid and name:
            self.store.undo(sid, name)

    def _clear(self):
        from PySide6.QtWidgets import QMessageBox
        sid, name = self.key_fn()
        if sid and name and self.store.has_any(sid, name) and QMessageBox.question(
                self, _tr("Szkic na nutach"), _tr("Usunąć cały szkic z tych nut (wszystkie strony)?")) == QMessageBox.Yes:
            self.store.clear(sid, name)


# ---------------------------------------------------------------- szkic na stronach PDF
def pdf_with_sketch(pdf_bytes, pages_items):
    """PDF nut z dorysowanym szkicem (wektorowo, jako warstwa na każdej stronie). pages_items – {strona: [elementy]}.
    Bez szkicu – PDF bez zmian."""
    if not pages_items or not any(pages_items.values()):
        return pdf_bytes
    import io
    from pypdf import PdfReader, PdfWriter
    from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter
    src = PdfReader(io.BytesIO(pdf_bytes))
    out = PdfWriter()
    for i, page in enumerate(src.pages):
        items = pages_items.get(str(i)) or pages_items.get(i) or []
        if items:
            w, h = float(page.mediabox.width), float(page.mediabox.height)
            buf = QBuffer()
            buf.open(QIODevice.WriteOnly)
            pw = QPdfWriter(buf)
            pw.setResolution(72)
            pw.setPageSize(QPageSize(QSizeF(w, h), QPageSize.Point))
            pw.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Point)
            p = QPainter(pw)
            paint(p, items, QRectF(0, 0, pw.width(), pw.width() * h / w))
            p.end()
            buf.close()
            ov = PdfReader(io.BytesIO(bytes(buf.data()))).pages[0]
            page.merge_page(ov)
        out.add_page(page)
    bio = io.BytesIO()
    out.write(bio)
    return bio.getvalue()
