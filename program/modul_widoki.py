#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Liber Canticorum – proste widoki dla każdego (zakładki u dołu okna):
Start (kafle najważniejszych funkcji), Teksty, Slajdy, Nuty; „Zaawansowane” to dotychczasowy pełny interfejs.
Wygląd: jasny pergamin bez ozdobników, monogram „C” w rogu.

Licencja: GPL-3.0-or-later.
"""
import html as H

import modul_akordy as ak
import modul_style as MS

import os

from PySide6.QtCore import Qt, Signal, QSize, QRect, QPoint
from PySide6.QtGui import QColor, QFont, QPalette, QPixmap, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QComboBox, QTextBrowser, QScrollArea,
                               QSplitter, QSizePolicy, QApplication, QStyleFactory, QTabBar, QTabWidget, QLayout)


class FlowLayout(QLayout):
    """Układ „jak tekst”: przyciski w rzędzie, a gdy okno jest węższe – przechodzą do następnego wiersza.
    Dzięki temu długie paski przycisków nie wymuszają szerokości okna (np. przy skalowaniu 125 %)."""

    def __init__(self, parent=None, spacing=6, stretch=True):
        super().__init__(parent)
        self._items = []
        self._sp = spacing
        self._stretch = stretch                     # True – wiersz wypełnia szerokość (jak pasek przycisków)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def addWidget(self, w, *_):                     # rozciąganie / wyrównanie z QHBoxLayout – pomijane
        super().addWidget(w)

    def addLayout(self, lay, *_):
        holder = QWidget()
        holder.setLayout(lay)
        super().addWidget(holder)

    def addStretch(self, *_):                       # zgodność z QHBoxLayout – w układzie płynnym bez znaczenia
        pass

    def addSpacing(self, *_):
        pass

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self):
        w = h = 0
        for it in self._items:
            if it.widget() is not None and not it.widget().isVisible() and it.widget().parent() is not None \
                    and it.widget().isHidden():
                continue
            sh = it.sizeHint()
            w += sh.width() + self._sp
            h = max(h, sh.height())
        m = self.contentsMargins()
        return QSize(w + m.left() + m.right(), h + m.top() + m.bottom())

    def minimumSize(self):
        size = QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do(self, rect, test):
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = r.x(), r.y(), 0
        rows, row = [], []
        for it in self._items:
            wdg = it.widget()
            if wdg is not None and wdg.isHidden():
                continue
            sh = it.sizeHint()
            nx = x + sh.width() + self._sp
            if nx - self._sp > r.right() + 1 and line_h > 0:
                rows.append((row, line_h))
                row = []
                x, y = r.x(), y + line_h + self._sp
                nx, line_h = x + sh.width() + self._sp, 0
            row.append((it, QPoint(x, y), sh))
            x, line_h = nx, max(line_h, sh.height())
        if row:
            rows.append((row, line_h))
        if not test:                                   # rozciągnij wiersz na całą szerokość (jak dotychczasowy pasek)
            for row_, lh in rows:
                used = sum(sh.width() for _, _, sh in row_) + self._sp * (len(row_) - 1)
                extra = max(0, r.width() - used)
                grow = [k for k, (it, _, _) in enumerate(row_)
                        if not (it.widget() and it.widget().maximumWidth() < 10000)]
                add = extra // len(grow) if grow and self._stretch else 0
                xx = r.x()
                for k, (it, pt, sh) in enumerate(row_):
                    wdt = sh.width() + (add if k in grow else 0)
                    it.setGeometry(QRect(QPoint(xx, pt.y()), QSize(wdt, lh)))
                    xx += wdt + self._sp
        return y + line_h - rect.y() + m.bottom()

# --- kolory: jasny pergamin
PARCHMENT = "#F5EEDC"      # tło okna
PAPER = "#FBF8F1"          # pola tekstowe, listy
BUTTON = "#ECE2CC"
LINE = "#D6C7A6"
INK = "#2F261D"            # tekst
MUTED = "#7A6A55"
ACCENT = "#7A2E3A"         # bordo – zaznaczenie
GOLD = "#A8803A"           # monogram


# --- skórki (zestawy kolorów); klucze: okno, pole, alt, przycisk, linia, tekst, przygaszony, akcent, złoto,
#     tekst na akcencie, wyłączony, kafel-hover, wsparcie-tło, wsparcie-linia, czcionka nagłówków
THEMES = {
    'pergamin': ("Jasny pergamin (domyślny)", dict(
        win="#F5EEDC", base="#FBF8F1", alt="#F3EAD6", btn="#ECE2CC", line="#D6C7A6", ink="#2F261D", muted="#7A6A55",
        accent="#7A2E3A", gold="#A8803A", hl_text="#FFFFFF", disabled="#A89A84", hover="#FFFDF7", sup="#FBF4E6",
        sup_line="#B8893A")),
    'biel_zloto': ("Biel i złoto (Boże Narodzenie, Wielkanoc)", dict(
        win="#FFFDF8", base="#FFFFFF", alt="#FBF6E9", btn="#F4ECD8", line="#E2D3A8", ink="#2B2418", muted="#7D6E52",
        accent="#A67C1A", gold="#C9A23A", hl_text="#FFFFFF", disabled="#B9AE98", hover="#FFFBEF", sup="#FFF7E2",
        sup_line="#C9A23A")),
    'fiolet': ("Fiolet (Adwent, Wielki Post)", dict(
        win="#F1ECF5", base="#FBF9FD", alt="#EDE5F3", btn="#E3D8EC", line="#C9B7D9", ink="#2A2033", muted="#6E5F7D",
        accent="#5B2C83", gold="#9C7A3C", hl_text="#FFFFFF", disabled="#A99BB7", hover="#FDFBFF", sup="#F5EEFA",
        sup_line="#7D4CA6")),
    'zielony': ("Zieleń (okres zwykły)", dict(
        win="#EEF3EA", base="#FAFCF8", alt="#E9F0E3", btn="#DFE9D6", line="#BFD1B0", ink="#1F2A1B", muted="#5F6E55",
        accent="#2F6B3A", gold="#9C8A3C", hl_text="#FFFFFF", disabled="#9DAE92", hover="#FBFFF8", sup="#F1F7EC",
        sup_line="#4C8A56")),
    'czerwony': ("Czerwień (męczennicy, Duch Święty, Męka Pańska)", dict(
        win="#F7ECEA", base="#FDF9F8", alt="#F4E4E1", btn="#EDD7D3", line="#D9B6AF", ink="#2E1A17", muted="#7A5A54",
        accent="#A3172C", gold="#B8893A", hl_text="#FFFFFF", disabled="#B39A95", hover="#FFFBFA", sup="#FBEFEC",
        sup_line="#A3172C")),
    'rozowy': ("Róż (Gaudete, Laetare)", dict(
        win="#F9EEF2", base="#FEFAFB", alt="#F6E6EC", btn="#F0D9E2", line="#DDB9C7", ink="#2E1D24", muted="#7D5F6B",
        accent="#B04A78", gold="#B8893A", hl_text="#FFFFFF", disabled="#B79FA9", hover="#FFFBFD", sup="#FCF0F5",
        sup_line="#B04A78")),
    'niebieski': ("Błękit maryjny", dict(
        win="#ECF1F8", base="#FAFCFE", alt="#E5EDF7", btn="#D9E4F2", line="#B4C7E0", ink="#18233A", muted="#56657F",
        accent="#2B5DA8", gold="#C2A04A", hl_text="#FFFFFF", disabled="#9CAAC0", hover="#FCFDFF", sup="#EEF3FA",
        sup_line="#C2A04A")),
    'czarny': ("Czerń i srebro (Msza żałobna)", dict(
        win="#202022", base="#2A2A2D", alt="#262628", btn="#333336", line="#55555A", ink="#ECECEE", muted="#A6A6AD",
        accent="#B9BCC4", gold="#C9CCD4", hl_text="#18181A", disabled="#6A6A70", hover="#303034", sup="#29292C",
        sup_line="#B9BCC4")),
    'witraz': ("Witraż (granat, rubin i złoto)", dict(
        win="#1C2540", base="#26314F", alt="#222C48", btn="#2E3A5C", line="#4A5A86", ink="#F2EAD3", muted="#B9B09A",
        accent="#B8233F", gold="#E0B54A", hl_text="#FFFFFF", disabled="#6E7795", hover="#2C3960", sup="#2A2A45",
        sup_line="#E0B54A")),
    'nocny': ("Nocny (ciemny, ciepły)", dict(
        win="#1F1B17", base="#2A251F", alt="#26211C", btn="#352E26", line="#4F4437", ink="#EDE3D0", muted="#A89A84",
        accent="#C9A050", gold="#C9A050", hl_text="#1F1B17", disabled="#6B6052", hover="#332C25", sup="#2E2820",
        sup_line="#C9A050")),
    'nowoczesny': ("Nowoczesny jasny (biel i błękit)", dict(
        win="#F4F6F9", base="#FFFFFF", alt="#F0F3F7", btn="#E6EBF2", line="#CBD4E1", ink="#1D2530", muted="#5E6B7C",
        accent="#2563A8", gold="#C08A2E", hl_text="#FFFFFF", disabled="#A0AAB8", hover="#FFFFFF", sup="#EEF4FB",
        sup_line="#2563A8")),
    'kontrast': ("Wysoki kontrast (dla słabowidzących)", dict(
        win="#000000", base="#000000", alt="#141414", btn="#1A1A1A", line="#FFFFFF", ink="#FFFFFF", muted="#FFFF66",
        accent="#FFD700", gold="#FFD700", hl_text="#000000", disabled="#8C8C8C", hover="#1A1A1A", sup="#0A0A0A",
        sup_line="#FFD700")),
}
THEME_EXTRA = [('liturgia', "Kolor okresu liturgicznego (zmienia się sam)"), ('system', "Wygląd systemowy")]
_SYSTEM = {}


def theme_names():
    """[(klucz, nazwa)] skórek – do menu."""
    return [(k, v[0]) for k, v in THEMES.items()] + THEME_EXTRA


def liturgical_theme(d=None):
    """Skórka w kolorze okresu liturgicznego dnia."""
    import datetime
    try:
        import modul_liturgia as ml
        okres = ml.okres_liturgiczny(d or datetime.date.today())['okres'].lower()
    except Exception:
        return 'pergamin'
    try:                                                   # dni w kolorze różowym i czerwonym
        import datetime as _dt
        d = d or _dt.date.today()
        e = ml.wielkanoc(d.year)
        if d in (ml.poczatek_adwentu(d.year) + _dt.timedelta(days=14), e - _dt.timedelta(days=21)):
            return 'rozowy'                                # Gaudete, Laetare
        if d in (e - _dt.timedelta(days=7), e - _dt.timedelta(days=2), e + _dt.timedelta(days=49)):
            return 'czerwony'                              # Niedziela Palmowa, Wielki Piątek, Zesłanie Ducha Świętego
    except Exception:
        pass
    if 'adwent' in okres or 'wielki post' in okres:
        return 'fiolet'
    if 'narodzeni' in okres or 'wielkanoc' in okres:
        return 'biel_zloto'
    return 'zielony'


LIT_UI = {'fiolet': "#7B3FA8", 'biel_zloto': "#C9A23A", 'zielony': "#3E8C49", 'czerwony': "#C0213A",
          'rozowy': "#D06A98"}
LIT_ACCENT = [None]                                     # kolor okresu w interfejsie (kreski) albo None


def apply_theme(app, on=True, lit_ui='akcent'):
    """Skórka programu: on = klucz z THEMES / 'liturgia' / 'system' (True = pergamin, False = system).
    Działa od razu (paleta i style); kolory zapisane na sztywno w pojedynczych oknach zmieniają się po ponownym starcie."""
    global PARCHMENT, PAPER, BUTTON, LINE, INK, MUTED, ACCENT, GOLD
    name = 'pergamin' if on is True else 'system' if on is False or not on else on
    if not _SYSTEM:                                      # wygląd systemowy – do powrotu bez ponownego startu
        _SYSTEM['style'] = app.style().name() if hasattr(app.style(), 'name') else ""
        _SYSTEM['palette'] = QPalette(app.palette())
    if name == 'liturgia' or lit_ui == 'pelny':
        name = liturgical_theme()
    LIT_ACCENT[0] = LIT_UI.get(liturgical_theme()) if lit_ui in ('akcent', 'pelny') else None
    if name not in THEMES:
        if _SYSTEM.get('style'):
            st = QStyleFactory.create(_SYSTEM['style'])
            if st:
                app.setStyle(st)
        app.setPalette(_SYSTEM['palette'])
        app.setStyleSheet("")
        return
    c = THEMES[name][1]
    PARCHMENT, PAPER, BUTTON, LINE, INK, MUTED, ACCENT, GOLD = (c['win'], c['base'], c['btn'], c['line'], c['ink'],
                                                               c['muted'], c['accent'], c['gold'])
    app.setStyle(QStyleFactory.create("Fusion"))
    pal = QPalette()
    for role, col in ((QPalette.Window, c['win']), (QPalette.Base, c['base']), (QPalette.AlternateBase, c['alt']),
                      (QPalette.Button, c['btn']), (QPalette.Text, c['ink']), (QPalette.WindowText, c['ink']),
                      (QPalette.ButtonText, c['ink']), (QPalette.ToolTipBase, c['base']), (QPalette.ToolTipText, c['ink']),
                      (QPalette.Highlight, c['accent']), (QPalette.HighlightedText, c['hl_text']),
                      (QPalette.PlaceholderText, c['muted']), (QPalette.Link, c['accent']),
                      (QPalette.BrightText, c['gold']), (QPalette.Light, c['hover']), (QPalette.Mid, c['line']),
                      (QPalette.Dark, c['line']), (QPalette.Shadow, c['line'])):
        pal.setColor(role, QColor(col))
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        pal.setColor(QPalette.Disabled, role, QColor(c['disabled']))
    app.setPalette(pal)
    app.setStyleSheet(f"""
        QToolTip {{ color: {c['ink']}; background: {c['base']}; border: 1px solid {c['line']}; }}
        QTabWidget#views > QTabBar::tab {{ min-width: 120px; padding: 9px 18px; font-size: 11pt;
            background: {c['btn']}; color: {c['ink']}; border: 1px solid {c['line']}; border-top: none; margin-right: 2px;
            border-bottom-left-radius: 6px; border-bottom-right-radius: 6px; }}
        QTabWidget#views > QTabBar::tab:selected {{ background: {c['base']}; color: {c['accent']}; font-weight: bold; }}
        QTabWidget#views::pane {{ border: none; }}
        QFrame#tile {{ background: {c['base']}; border: 1px solid {c['line']}; border-radius: 10px; }}
        QFrame#tile:hover {{ border: 1px solid {c['accent']}; background: {c['hover']}; }}
        QFrame#tile[support="true"] {{ background: {c['sup']}; border: 1px solid {c['line']};
            border-left: 4px solid {c['sup_line']}; }}
        QFrame#tile[support="true"]:hover {{ border: 1px solid {c['accent']}; border-left: 4px solid {c['accent']}; }}
        QLabel#supportHead {{ font-size: 15pt; color: {c['ink']}; }}
        QLabel#tileTitle {{ font-size: 14pt; font-weight: bold; color: {c['ink']}; }}
        QLabel#tileText {{ font-size: 10pt; color: {c['muted']}; }}
        QLabel#tileIcon {{ font-size: 26pt; }}
        QLabel#homeTitle {{ font-family: 'Cormorant Garamond', 'EB Garamond', 'Crimson Text', 'Georgia', serif;
            font-size: 26pt; color: {c['ink']}; }}
        QLabel#homeSub {{ color: {c['muted']}; font-size: 11pt; }}
        QPushButton#big {{ font-size: 12pt; padding: 8px 16px; }}
        QListWidget#picker {{ font-size: 12pt; }}
    """ + (f"""
        QMenuBar {{ border-bottom: 2px solid {LIT_ACCENT[0]}; }}
        QToolBar {{ border-bottom: 1px solid {LIT_ACCENT[0]}; }}
        QFrame#tile {{ border-top: 3px solid {LIT_ACCENT[0]}; }}
        QFrame#tile:hover {{ border: 1px solid {LIT_ACCENT[0]}; border-top: 3px solid {LIT_ACCENT[0]}; }}
        QLabel#homeTitle {{ border-bottom: 2px solid {LIT_ACCENT[0]}; }}
    """ if LIT_ACCENT[0] else ""))


def serif_font(px, bold=False):
    f = QFont()
    f.setFamilies(["Cormorant Garamond", "EB Garamond", "Crimson Text", "Linux Libertine O", "Georgia",
                   "Noto Serif", "DejaVu Serif", "Liberation Serif", "Times New Roman", "serif"])
    f.setStyleHint(QFont.Serif)
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def logo_path(size=512):
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    for s in (size, 512, 256, 128):
        p = os.path.join(here, "ikony", f"liber_canticorum_{s}.png")
        if os.path.exists(p):
            return p
    return ""


TAB_PASTELS = ["#F6E7C8", "#DDEBF8", "#EADFF5", "#DDF0E2", "#FBE3D6", "#FCEBC9", "#D9EEF0", "#F6DCE3", "#E6E6E6",
               "#E9F3D2", "#F3E0EE"]


def _mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


PASTEL_TABS = [False]                                   # Ustawienia → „Pastelowe zakładki” (domyślnie wyłączone)


class PastelTabBar(QTabBar):
    """Zakładki w delikatnych pastelowych kolorach (każda inna); wybrana – mocniejsza, z linią w kolorze akcentu.
    Na ciemnych skórkach pastele są przyciemnione, żeby tekst był czytelny."""

    def paintEvent(self, e):
        from PySide6.QtWidgets import QStylePainter, QStyleOptionTab, QStyle
        if not PASTEL_TABS[0]:                           # zwykłe zakładki (styl skórki) + kreska okresu liturgicznego
            super().paintEvent(e)
            self._lit_line()
            return
        p = QStylePainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        win, txt = pal.color(QPalette.Window), pal.color(QPalette.WindowText)
        dark = win.lightness() < 110
        for i in range(self.count()):
            opt = QStyleOptionTab()
            self.initStyleOption(opt, i)
            r = self.tabRect(i).adjusted(1, 0, -1, -2)
            base = TAB_PASTELS[i % len(TAB_PASTELS)]
            sel = i == self.currentIndex()
            col = _mix(win, base, 0.28 if dark else 1.0) if not sel else (_mix(win, base, 0.5) if dark else QColor(base).darker(108))
            hover = opt.state & QStyle.State_MouseOver
            if hover and not sel:
                col = col.lighter(104) if not dark else col.lighter(125)
            p.setPen(QPen(_mix(col, txt, 0.18), 1))
            p.setBrush(col)
            p.drawRoundedRect(r, 6, 6)
            if sel:
                p.fillRect(r.x() + 6, r.bottom() - 3, r.width() - 12, 3,
                           QColor(LIT_ACCENT[0]) if LIT_ACCENT[0] else pal.color(QPalette.Highlight))
            f = self.font()
            f.setBold(sel)
            p.setFont(f)
            p.setPen(txt)
            p.drawText(r, Qt.AlignCenter, opt.text)
        self._lit_line()

    def _lit_line(self):
        if LIT_ACCENT[0] and self.count():               # delikatna kreska w kolorze okresu liturgicznego
            c = QColor(LIT_ACCENT[0])
            c.setAlpha(170)
            last = self.tabRect(self.count() - 1)
            p2 = QPainter(self)
            p2.fillRect(0, 0, last.right(), 2, c)
            p2.end()


class PastelTabs(QTabWidget):
    """QTabWidget z pastelowym paskiem zakładek (zakładki widoków na dole okna).

    Zakładki można przestawiać (przeciąganiem albo strzałkami z menu kontekstowego), więc program
    posługuje się stałymi numerami stron (V_START, V_SET…), a nie pozycją zakładki: setCurrentIndex,
    currentIndex, widget, setTabVisible i isTabVisible przyjmują/zwracają numer strony,
    a sygnał pageChanged podaje numer strony. Zmiana kolejności → sygnał orderChanged(lista numerów)."""

    pageChanged = Signal(int)
    orderChanged = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTabBar(PastelTabBar())
        self._pages = []
        self.tabBar().setMovable(True)
        self._quiet = False
        self.tabBar().tabMoved.connect(lambda *_: None if self._quiet else self.orderChanged.emit(self.order()))
        self.tabBar().setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabBar().customContextMenuRequested.connect(self._menu)
        self.default_order = None
        self.tabBar().setToolTip("Kolejność zakładek: przeciągnij zakładkę myszą albo kliknij ją prawym przyciskiem")
        super().currentChanged.connect(lambda i: self.pageChanged.emit(self.page_of(i)))

    # --- numer strony ↔ pozycja zakładki
    def addPage(self, page_id, w, name):
        while len(self._pages) <= page_id:
            self._pages.append(None)
        self._pages[page_id] = w
        return super().addTab(w, name)

    def pos_of(self, page_id):
        w = self._pages[page_id] if 0 <= page_id < len(self._pages) else None
        return super().indexOf(w) if w is not None else -1

    def page_of(self, pos):
        w = super().widget(pos)
        return self._pages.index(w) if w in self._pages else -1

    def setCurrentIndex(self, page_id):
        super().setCurrentIndex(self.pos_of(page_id))

    def currentIndex(self):
        return self.page_of(super().currentIndex())

    def widget(self, page_id):
        return self._pages[page_id] if 0 <= page_id < len(self._pages) else None

    def setTabVisible(self, page_id, on):
        super().setTabVisible(self.pos_of(page_id), on)

    def isTabVisible(self, page_id):
        return super().isTabVisible(self.pos_of(page_id))

    # --- kolejność
    def order(self):
        return [self.page_of(i) for i in range(self.count())]

    def apply_order(self, order):
        """Ustaw kolejność zakładek wg listy numerów stron (nieznane/brakujące – na końcu, w dotychczasowej kolejności)."""
        bar = self.tabBar()
        self._quiet = True                  # (nie blokować sygnałów paska – QTabWidget przestawia strony po tabMoved)
        want = [p for p in order if 0 <= p < len(self._pages) and self._pages[p] is not None]
        want += [p for p in self.order() if p not in want]
        cur = self.currentIndex()
        for target, p in enumerate(want):
            pos = self.pos_of(p)
            if pos != target:
                bar.moveTab(pos, target)
        self._quiet = False
        if cur >= 0:
            self.setCurrentIndex(cur)
        self.orderChanged.emit(self.order())

    def move_tab(self, pos, step):
        new = pos + step
        while 0 <= new < self.count() and not super().isTabVisible(new):   # pomiń ukryte (np. Msza)
            new += step
        if 0 <= new < self.count():
            self.tabBar().moveTab(pos, new)

    def _menu(self, pt):
        from PySide6.QtWidgets import QMenu
        from modul_i18n import tr as _t
        pos = self.tabBar().tabAt(pt)
        m = QMenu(self)
        if pos >= 0:
            a = m.addAction(_t("◀  Przesuń w lewo"), lambda: self.move_tab(pos, -1))
            a.setEnabled(pos > 0)
            a = m.addAction(_t("Przesuń w prawo  ▶"), lambda: self.move_tab(pos, +1))
            a.setEnabled(pos < self.count() - 1)
            m.addSeparator()
        a = m.addAction(_t("↺  Przywróć domyślną kolejność zakładek"),
                        lambda: self.default_order and self.apply_order(self.default_order))
        a.setEnabled(bool(self.default_order) and self.order() != list(self.default_order))
        m.exec(self.tabBar().mapToGlobal(pt))


class Monogram(QLabel):
    """Monogram programu: inicjałowe „C” z kancjonału (logo Liber Canticorum)."""

    def __init__(self, size=30, parent=None):
        super().__init__(parent)
        path = logo_path(512 if size > 64 else 128)
        pm = QPixmap(path) if path else QPixmap()
        if pm.isNull():                                    # brak pliku – sama litera
            self.setText("C")
            self.setFont(serif_font(size, True))
            self.setStyleSheet(f"color: {GOLD}; background: transparent; padding: 0 10px;")
        else:
            dpr = self.devicePixelRatioF() if hasattr(self, 'devicePixelRatioF') else 1.0
            pm = pm.scaled(int(size * dpr), int(size * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
            self.setPixmap(pm)
            self.setStyleSheet("background: transparent; padding: 2px 8px;")
        self.setToolTip("Liber Canticorum")
        self.setAlignment(Qt.AlignCenter)


def monogram_icon(size=256):
    """Ikona okna: logo programu (inicjał „C” z kancjonału)."""
    path = logo_path(size)
    if path:
        return QIcon(path)
    pm = QPixmap(size, size)
    pm.fill(QColor(PARCHMENT))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor(GOLD))
    p.setFont(serif_font(int(size * 0.8), True))
    p.drawText(pm.rect(), Qt.AlignCenter, "C")
    p.end()
    return QIcon(pm)


class Tile(QFrame):
    clicked = Signal()

    def __init__(self, icon, title, text, parent=None):
        super().__init__(parent)
        self.setObjectName("tile")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(230, 96)
        self.setMaximumHeight(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        ic = QLabel()
        if icon.lower().endswith('.png'):                   # obrazek zamiast emoji (np. znak Scholi adHoc)
            path = icon if os.path.isabs(icon) else os.path.join(os.path.dirname(os.path.abspath(__file__)), icon)
            pm = QPixmap(path)
            if not pm.isNull():
                ic.setPixmap(pm.scaledToHeight(64, Qt.SmoothTransformation))
        else:
            ic.setText(icon)
        ic.setObjectName("tileIcon")
        ic.setAlignment(Qt.AlignTop)
        lay.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(4)
        t = QLabel(title)
        t.setObjectName("tileTitle")
        d = QLabel(text)
        d.setObjectName("tileText")
        d.setWordWrap(True)
        col.addWidget(t)
        col.addWidget(d)
        col.addStretch(1)
        lay.addLayout(col, 1)
        self.setAccessibleName(title)
        self.setToolTip(text)
        self.setFocusPolicy(Qt.StrongFocus)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)


class HomePage(QWidget):
    """Start: kafle najważniejszych funkcji."""

    def __init__(self, tiles, info="", parent=None, support=None, basic=None, settings=None):
        """basic – tytuły kafli widoku podstawowego (te same co zakładki na dole); settings – zapamiętany widok."""
        super().__init__(parent)
        self.basic, self.basic_order, self.qs = set(basic or []), list(basic or []), settings
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        sc.setWidget(inner)
        page.addWidget(sc)
        outer = QVBoxLayout(inner)
        outer.setContentsMargins(36, 24, 36, 20)
        head = QHBoxLayout()
        head.addWidget(Monogram(84))
        tl = QVBoxLayout()
        t = QLabel("Liber Canticorum")
        t.setObjectName("homeTitle")
        t.setFont(serif_font(40))
        tl.addWidget(t)
        self.sub = QLabel(info or "Śpiewnik, slajdy i nuty dla scholi i chóru")
        self.sub.setObjectName("homeSub")
        tl.addWidget(self.sub)
        self.tl = tl
        head.addLayout(tl, 1)
        self.head = head
        outer.addLayout(head)
        outer.addSpacing(8)
        vrow = QHBoxLayout()                         # widok podstawowy (zakładki z dołu) / wszystkie funkcje
        self.b_basic = QPushButton("Widok podstawowy")
        self.b_all = QPushButton("Wszystkie funkcje")
        for b in (self.b_basic, self.b_all):
            b.setCheckable(True)
            b.setAutoExclusive(True)
            vrow.addWidget(b)
        self.b_basic.setToolTip("Tylko to, co jest w zakładkach na dole programu")
        self.b_all.setToolTip("Wszystkie kafle: eksport, liturgia, porządki, import, akordy, pilot, edytor melodii…")
        self.b_basic.clicked.connect(lambda: self.set_mode('basic'))
        self.b_all.clicked.connect(lambda: self.set_mode('all'))
        vrow.addStretch(1)
        outer.addLayout(vrow)
        outer.addSpacing(8)
        self.grid = QGridLayout()
        self.grid.setSpacing(14)
        self.tiles = []
        for icon, title, text, fn in tiles:
            tile = Tile(icon, title, text)
            tile.clicked.connect(fn)
            self.tiles.append((title, tile))
        outer.addLayout(self.grid)
        mode = (settings.value("start_widok", "basic") if settings is not None else "basic") if self.basic else 'all'
        self.set_mode(mode)
        if support:
            outer.addSpacing(22)
            h = QLabel("Wesprzyj")
            h.setObjectName("supportHead")
            h.setFont(serif_font(22))
            outer.addWidget(h)
            outer.addSpacing(4)
            sg = QGridLayout()
            sg.setSpacing(14)
            for k, (icon, title, text, fn) in enumerate(support):
                tile = Tile(icon, title, text)
                tile.setProperty("support", True)
                tile.setMaximumHeight(190)
                tile.clicked.connect(fn)
                sg.addWidget(tile, k // 2, k % 2)
            outer.addLayout(sg)
        outer.addStretch(1)

    def set_basic_order(self, titles):
        """Kolejność kafli widoku podstawowego = kolejność zakładek na dole (po przestawieniu zakładek)."""
        self.basic_order = [t for t in titles if t in self.basic] + [t for t in self.basic_order if t not in titles]
        if getattr(self, 'mode', 'all') == 'basic':
            self.set_mode('basic')

    def set_mode(self, mode):
        self.mode = mode
        if self.qs is not None:
            self.qs.setValue("start_widok", mode)
        (self.b_basic if mode == 'basic' else self.b_all).setChecked(True)
        while self.grid.count():
            self.grid.takeAt(0)
        k = 0
        order = self.tiles if mode != 'basic' else sorted(       # podstawowy – w kolejności zakładek na dole
            self.tiles, key=lambda t: self.basic_order.index(t[0]) if t[0] in self.basic else 99)
        for title, tile in order:
            show = mode != 'basic' or title in self.basic
            tile.setVisible(show)
            if show:
                self.grid.addWidget(tile, k // 3, k % 3)
                k += 1

    def set_info(self, text):
        self.sub.setText(text)

    def add_link(self, text, url):
        """Link pod podtytułem ekranu Start (np. strona internetowa programu)."""
        lab = QLabel(f'<a href="{url}">{text}</a>')
        lab.setObjectName("homeLink")
        lab.setStyleSheet("font-size: 11pt;")
        lab.setOpenExternalLinks(True)
        lab.setToolTip(url)
        self.tl.addWidget(lab)
        return lab

    def add_corner(self, w):
        """Widżet w prawym górnym rogu ekranu Start (np. wybór języka)."""
        self.head.addWidget(w, 0, Qt.AlignTop | Qt.AlignRight)


class SongPicker(QWidget):
    """Szukaj + lista pieśni (wszystkie albo z bieżącego zestawu). Sygnał chosen(id)."""
    chosen = Signal(int)
    bulk = Signal(str, list)        # ('merge' | 'category' | 'tags', [id…]) – działania na kilku zaznaczonych pieśniach

    def __init__(self, db, set_ids=None, parent=None):
        super().__init__(parent)
        self.db, self.set_ids = db, set_ids or (lambda: [])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.mode = QComboBox()
        self.mode.addItems(["Wszystkie pieśni", "Pieśni z bieżącego zestawu"])
        self.mode.currentIndexChanged.connect(self.refresh)
        lay.addWidget(self.mode)
        self.cat = QComboBox()
        self.cat.setToolTip("Kategoria pieśni")
        self.cat.currentIndexChanged.connect(self.refresh)
        crow = QHBoxLayout()
        crow.addWidget(self.cat, 1)
        b_cat = QPushButton("⚙")
        b_cat.setFixedWidth(32)
        b_cat.setToolTip("Menedżer kategorii: zmiana nazw, łączenie podobnych, usuwanie")
        b_cat.clicked.connect(lambda: self.bulk.emit('categories', []))
        crow.addWidget(b_cat)
        lay.addLayout(crow)
        self.src = QComboBox()
        self.src.setToolTip("Źródło pieśni – śpiewnik, zbiór")
        self.src.setProperty("i18n_no", True)
        self.src.currentIndexChanged.connect(self.refresh)
        srow = QHBoxLayout()
        srow.addWidget(self.src, 1)
        self.b_src = QPushButton("⚙")
        self.b_src.setFixedWidth(32)
        self.b_src.setToolTip("Menedżer źródeł: zmiana nazw, łączenie podobnych, usuwanie")
        self.b_src.clicked.connect(lambda: self.bulk.emit('sources', []))
        srow.addWidget(self.b_src)
        lay.addLayout(srow)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Szukaj: tytuł albo słowa pieśni…")
        self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(self.refresh)
        lay.addWidget(self.q)
        self.list = QListWidget()
        self.list.setObjectName("picker")
        self.list.currentItemChanged.connect(self._pick)
        self.list.setSelectionMode(QListWidget.ExtendedSelection)
        self.list.setToolTip("Shift+klik – zaznacz zakres, Ctrl+klik – pojedyncze pieśni; potem: połącz albo nadaj kategorię")
        self.list.itemSelectionChanged.connect(self._sel_changed)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        lay.addWidget(self.list, 1)
        self.multi = QWidget()
        ml = QVBoxLayout(self.multi)
        ml.setContentsMargins(0, 2, 0, 2)
        ml.setSpacing(3)
        self.multi_lbl = QLabel()
        self.multi_lbl.setStyleSheet("font-weight: bold;")
        ml.addWidget(self.multi_lbl)
        row = QHBoxLayout()
        for txt, act, tip in (("🔗 Połącz", 'merge', "To ta sama pieśń – połącz w jedną (teksty jako wersje, nuty, nagrania, zestawy)"),
                              ("🏷 Kategoria…", 'category', "Ta sama kategoria dla wszystkich zaznaczonych"),
                              ("Tagi…", 'tags', "Dodaj albo usuń tagi zaznaczonym pieśniom"),
                              ("📚 Źródło…", 'source', "To samo źródło (śpiewnik) dla wszystkich zaznaczonych"),
                              ("📦 Paczka…", 'lcpak', "Eksport zaznaczonych pieśni ze wszystkimi materiałami do pliku "
                                                     "dla innej instancji Liber Canticorum")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, a=act: self.bulk.emit(a, self.selected_ids()))
            row.addWidget(b)
        ml.addLayout(row)
        self.multi.setVisible(False)
        lay.addWidget(self.multi)
        self.count = QLabel()
        self.count.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(self.count)

    def fill_categories(self):
        keep = self.cat.currentData()
        self.cat.blockSignals(True)
        self.cat.clear()
        self.cat.addItem("Wszystkie kategorie", None)
        for name, n in self.db.categories():
            self.cat.addItem(f"{name or '(bez kategorii)'}  ({n})", name)
        k = self.cat.findData(keep)
        self.cat.setCurrentIndex(k if k >= 0 else 0)
        self.cat.blockSignals(False)
        keep = self.src.currentData()
        self.src.blockSignals(True)
        self.src.clear()
        from modul_i18n import tr as _t
        self.src.addItem(_t("Wszystkie źródła"), None)
        for name, n in (self.db.sources() if hasattr(self.db, 'sources') else []):
            self.src.addItem(f"{name or _t('(bez źródła)')}  ({n})", name)
        k = self.src.findData(keep) if keep is not None else 0
        self.src.setCurrentIndex(k if k >= 0 else 0)
        self.src.setVisible(self.src.count() > 2)
        self.b_src.setVisible(self.src.count() > 2)
        self.src.blockSignals(False)

    def refresh(self, *_):
        if self.cat.count() == 0 or not _:
            self.fill_categories()
        cat = self.cat.currentData()
        src = self.src.currentData()
        cur = self.current()
        self.list.blockSignals(True)
        self.list.clear()
        if self.mode.currentIndex() == 1:
            rows = []
            for label, sid in self.set_ids():
                s = self.db.get(sid)
                if s and (not self.q.text().strip() or self.q.text().lower() in (s['title'] + s['zwrotki_raw']).lower()) \
                        and (cat is None or (s.get('kategoria') or '') == cat) \
                        and (src is None or (s.get('spiewnik') or '') == src):
                    rows.append((sid, f"{label}: {s['title']}" if label else s['title']))
        else:
            rows = [(r['id'], r['title'] + (f"  · {r['spiewnik']}" if 'spiewnik' in r.keys() and r['spiewnik'] else ""))
                    for r in self.db.search(self.q.text(), category=cat, source=src)]
        for sid, title in rows:
            it = QListWidgetItem(title)
            it.setData(Qt.UserRole, sid)
            self.list.addItem(it)
            if sid == cur:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        self._sel_changed()
        self.count.setText(f"{len(rows)} pieśni")

    def selected_ids(self):
        return [it.data(Qt.UserRole) for it in self.list.selectedItems() if it.data(Qt.UserRole)]

    def _sel_changed(self):
        n = len(self.list.selectedItems())
        self.multi.setVisible(n > 1)
        self.multi_lbl.setText(f"Zaznaczone pieśni: {n}")

    def _menu(self, pos):
        from PySide6.QtWidgets import QMenu
        ids = self.selected_ids()
        if not ids:
            return
        m = QMenu(self)
        if len(ids) > 1:
            m.addAction(f"🔗 Połącz zaznaczone ({len(ids)}) w jedną pieśń…", lambda: self.bulk.emit('merge', ids))
        m.addAction(f"🏷 Kategoria dla zaznaczonych ({len(ids)})…", lambda: self.bulk.emit('category', ids))
        m.addAction(f"Tagi dla zaznaczonych ({len(ids)})…", lambda: self.bulk.emit('tags', ids))
        m.addAction(f"📚 Źródło dla zaznaczonych ({len(ids)})…", lambda: self.bulk.emit('source', ids))
        m.addAction(f"📦 Eksport zaznaczonych ({len(ids)}) do paczki dla innej instancji…",
                    lambda: self.bulk.emit('lcpak', ids))
        m.addSeparator()
        m.addAction("Znajdź duplikaty w całej bazie…", lambda: self.bulk.emit('duplicates', ids))
        m.addAction("Menedżer kategorii…", lambda: self.bulk.emit('categories', []))
        m.addAction("Menedżer źródeł…", lambda: self.bulk.emit('sources', []))
        m.exec(self.list.viewport().mapToGlobal(pos))

    def current(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def select(self, sid):
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == sid:
                self.list.blockSignals(True)
                self.list.setCurrentRow(i)
                self.list.blockSignals(False)
                self.list.scrollToItem(self.list.item(i))
                return True
        return False

    def reset_filters(self):
        for w in (self.mode, self.cat):
            w.blockSignals(True)
            w.setCurrentIndex(0)
            w.blockSignals(False)
        self.q.blockSignals(True)
        self.q.clear()
        self.q.blockSignals(False)
        self.refresh()

    def _pick(self, it, _prev=None):
        if it:
            self.chosen.emit(it.data(Qt.UserRole))


def _with_picker(page, picker, right):
    sp = QSplitter()
    sp.addWidget(picker)
    sp.addWidget(right)
    sp.setSizes([320, 900])
    sp.setStretchFactor(1, 1)
    lay = QVBoxLayout(page)
    lay.setContentsMargins(10, 10, 10, 6)
    lay.addWidget(sp)


def _marks(text):
    """Fragment wiersza → HTML ze stylami w tekście (kolory przyciemnione do jasnego tła widoku Teksty)."""
    return MS.to_html(text, light_bg=True)


class TextsPage(QWidget):
    """Przeglądanie tekstów pieśni – duże, czytelne litery; akordy na życzenie."""

    def __init__(self, db, set_ids, on_slides, on_edit, parent=None, on_format=None):
        super().__init__(parent)
        self.db, self.sid, self.size, self.chords = db, None, 20, False
        self.picker = SongPicker(db, set_ids)
        self.picker.chosen.connect(self.show_song)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(6, 0, 0, 0)
        bar = QHBoxLayout()
        for txt, fn in (("A−", lambda: self.zoom(-2)), ("A+", lambda: self.zoom(2))):
            b = QPushButton(txt)
            b.setFixedWidth(44)
            b.clicked.connect(fn)
            bar.addWidget(b)
        self.b_ch = QPushButton("🎸 Akordy")
        self.b_ch.setCheckable(True)
        self.b_ch.toggled.connect(self._chords)
        bar.addWidget(self.b_ch)
        bar.addStretch(1)
        self.b_slides = QPushButton("🖥 Slajdy tej pieśni")
        self.b_slides.clicked.connect(lambda: self.sid and on_slides(self.sid))
        bar.addWidget(self.b_slides)
        if on_format:                                  # style w tekście (akcent, tłumaczenie…) i twarde łamania „//”
            self.b_fmt = QPushButton("🎨 Style w tekście")
            self.b_fmt.setToolTip("Oznacz fragmenty stylami (akcent, uwaga, podtytuł, tłumaczenie, pogrubienie, "
                                  "kursywa…) i wstaw twarde łamania wiersza „//” – z podglądem slajdów")
            self.b_fmt.clicked.connect(lambda: self.sid and on_format(self.sid, self.render))
            bar.addWidget(self.b_fmt)
        self.b_edit = QPushButton("✎ Edytuj")
        self.b_edit.clicked.connect(lambda: self.sid and on_edit(self.sid))
        bar.addWidget(self.b_edit)
        rl.addLayout(bar)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(False)
        rl.addWidget(self.view, 1)
        _with_picker(self, self.picker, right)

    def refresh(self):
        self.picker.refresh()
        if self.sid is None and self.picker.list.count():
            self.picker.list.setCurrentRow(0)

    def zoom(self, d):
        self.size = max(12, min(48, self.size + d))
        self.render()

    def _chords(self, on):
        self.chords = on
        self.render()

    def show_song(self, sid):
        self.sid = sid
        self.render()

    def render(self):
        s = self.db.get(self.sid) if self.sid else None
        if not s:
            self.view.setHtml("")
            return
        has = bool((s.get('akordy') or '').strip())
        self.b_ch.setEnabled(has)
        if self.chords and has:
            self.view.setHtml(ak.chordpro_html(s['title'], s['akordy'], 0, self.size))
            return
        z = self.size
        out = [f"<h2 style='font-size:{int(z * 1.35)}px;margin-bottom:.4em'>{H.escape(s['title'])}</h2>"]
        if s.get('refren'):
            out.append(f"<p style='font-size:{z}px;font-style:italic'><b>Ref.:</b> "
                       + "<br>".join(ak.lyric_line_html(l, esc=_marks, tpl=ak.QT_TITLE) for l in s['refren'].splitlines())
                       + "</p>")
        for v in [v for v in (s.get('zwrotki_raw') or '').split("\n\n") if v.strip()]:
            out.append(f"<p style='font-size:{z}px'>" + "<br>".join(ak.lyric_line_html(l, esc=_marks, tpl=ak.QT_TITLE)
                                                                   for l in v.splitlines()) + "</p>")
        meta = " · ".join(x for x in (s.get('kategoria'), s.get('uwagi')) if x)
        if meta:
            out.append(f"<p style='color:{MUTED};font-size:{max(11, z // 2)}px'>{H.escape(meta)}</p>")
        self.view.setHtml(f"<div style='color:{INK}'>{''.join(out)}</div>")


class SlidesPage(QWidget):
    """Slajdy do pieśni: podgląd, miniatury, pokaz jednym przyciskiem."""

    def __init__(self, db, set_ids, build_deck, slide_view_cls, slide_pixmap, on_present, on_present_set,
                 parent=None):
        super().__init__(parent)
        self.db, self.build_deck, self.pix, self.deck, self.sid = db, build_deck, slide_pixmap, [], None
        self.on_present = on_present
        self.picker = SongPicker(db, set_ids)
        self.picker.chosen.connect(self.show_song)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(6, 0, 0, 0)
        bar = QHBoxLayout()
        b = QPushButton("▶ Pokaż na ekranie")
        b.setObjectName("big")
        b.setToolTip("Pokaz na rzutniku / drugim ekranie od zaznaczonego slajdu. Strzałki – kolejny slajd, Esc – koniec.")
        b.clicked.connect(lambda: self.deck and on_present(self.deck, max(0, self.thumbs.currentRow())))
        bar.addWidget(b)
        b = QPushButton("▶ Pokaz całego zestawu")
        b.setObjectName("big")
        b.clicked.connect(on_present_set)
        bar.addWidget(b)
        bar.addStretch(1)
        for txt, d in (("◀", -1), ("▶", 1)):
            bb = QPushButton(txt)
            bb.setFixedWidth(44)
            bb.clicked.connect(lambda _=False, d=d: self.step(d))
            bar.addWidget(bb)
        rl.addLayout(bar)
        self.view = slide_view_cls()
        rl.addWidget(self.view, 3)
        self.thumbs = QListWidget()
        self.thumbs.setViewMode(QListWidget.IconMode)
        self.thumbs.setIconSize(QSize(176, 99))
        self.thumbs.setResizeMode(QListWidget.Adjust)
        self.thumbs.setMovement(QListWidget.Static)
        self.thumbs.setFlow(QListWidget.LeftToRight)
        self.thumbs.setWrapping(False)
        self.thumbs.setFixedHeight(140)
        self.thumbs.currentRowChanged.connect(self._thumb)
        rl.addWidget(self.thumbs)
        self.info = QLabel()
        self.info.setStyleSheet(f"color: {MUTED};")
        rl.addWidget(self.info)
        _with_picker(self, self.picker, right)

    def refresh(self):
        self.picker.refresh()
        if self.sid is None and self.picker.list.count():
            self.picker.list.setCurrentRow(0)

    def show_song(self, sid):
        self.sid = sid
        s = self.db.get(sid)
        self.deck = self.build_deck(s)[0] if s else []
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        for i, sl in enumerate(self.deck):
            self.thumbs.addItem(QListWidgetItem(QIcon(self.pix(sl, 176)), str(i + 1)))
        self.thumbs.blockSignals(False)
        self.thumbs.setCurrentRow(0 if self.deck else -1)
        self.view.set_slide(self.deck[0] if self.deck else None)
        self.info.setText(f"{len(self.deck)} slajdów. Wygląd slajdów zmienisz w zakładce „Zaawansowane”."
                          if self.deck else "Ta pieśń nie ma tekstu.")

    def _thumb(self, row):
        if 0 <= row < len(self.deck):
            self.view.set_slide(self.deck[row])

    def step(self, d):
        r = self.thumbs.currentRow() + d
        if 0 <= r < len(self.deck):
            self.thumbs.setCurrentRow(r)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Right, Qt.Key_Down, Qt.Key_PageDown):
            self.step(1)
        elif e.key() in (Qt.Key_Left, Qt.Key_Up, Qt.Key_PageUp):
            self.step(-1)
        else:
            super().keyPressEvent(e)


class SketchPageLabel(QLabel):
    """Strona nut z warstwą szkicu (modul_szkic) – rysowanie, gdy wybrane jest narzędzie szkicu."""

    def __init__(self, owner, page):
        super().__init__()
        self.owner, self.page = owner, page
        self.setMouseTracking(False)

    def _rect(self):
        pm = self.pixmap()
        if pm is None or pm.isNull():
            return None
        cr = self.contentsRect()
        from PySide6.QtCore import QRectF
        return QRectF(cr.left() + (cr.width() - pm.width()) / 2, cr.top() + (cr.height() - pm.height()) / 2,
                      pm.width(), pm.height())

    def paintEvent(self, e):
        super().paintEvent(e)
        o = self.owner
        st = getattr(o, 'sketch', None)
        if st is None or not st.visible:
            return
        r = self._rect()
        if r is None:
            return
        import modul_szkic as SK
        from PySide6.QtGui import QPainter
        sid, name = o.sketch_key()
        items = list(st.items(sid, name, self.page)) + (o.sk_input.drawing(self.page) if o.sk_input else [])
        if items:
            p = QPainter(self)
            SK.paint(p, items, r)
            p.end()

    def mousePressEvent(self, e):
        o = self.owner
        o.sender_label = self
        if o.sk_input and o.sk_input.press(e.position()):
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        o = self.owner
        if o.sk_input and o.sk_input.move(e.position()):
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        o = self.owner
        if o.sk_input and o.sk_input.release(e.position()):
            return
        super().mouseReleaseEvent(e)


class ScoresPage(QWidget):
    """Przeglądanie nut: pliki nut pieśni, strony do przewijania, odsłuch."""

    def __init__(self, db, set_ids, pages_fn, on_play, on_open, on_search, on_omr, on_melody=None, parent=None,
                 on_edit=None, minimal=False):
        """minimal – tylko oglądanie nut (zakładka „Występ”): bez przycisków edycji, MuseScore i szukania nut."""
        super().__init__(parent)
        self.db, self.pages_fn, self.sid, self.minimal = db, pages_fn, None, minimal
        if minimal:
            on_melody = on_edit = None
        self.on_play, self.on_open = on_play, on_open
        self.picker = SongPicker(db, set_ids)
        self.picker.chosen.connect(self.show_song)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(6, 0, 0, 0)
        bar = FlowLayout(stretch=False)              # wąskie okno – przyciski przechodzą do drugiego wiersza
        bar.addWidget(QLabel("Nuty:"))
        self.files = QComboBox()
        self.files.setMinimumContentsLength(12)
        self.files.setMinimumWidth(220)
        self.files.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.files.currentIndexChanged.connect(self.show_file)
        bar.addWidget(self.files, 1)
        self.b_play = QPushButton("▶ Posłuchaj")
        self.b_play.clicked.connect(lambda: self.aid() and on_play(self.sid, self.aid()))
        bar.addWidget(self.b_play)
        self.b_edit = QPushButton("✎ Edytuj nuty")
        self.b_edit.setToolTip("Prosta melodia – we wbudowanym edytorze; pozostałe nuty – w MuseScore, a po zapisaniu "
                               "program wczyta je z powrotem do bazy")
        self.b_edit.clicked.connect(lambda: self.aid() and on_edit and on_edit(self.sid, self.aid()))
        self.b_edit.setVisible(on_edit is not None)
        bar.addWidget(self.b_edit)
        self.b_open = QPushButton("Otwórz w MuseScore")
        self.b_open.setToolTip("Otwórz nuty w MuseScore albo w programie do tego pliku")
        self.b_open.clicked.connect(lambda: self.aid() and on_open(self.sid, self.aid()))
        bar.addWidget(self.b_open)
        self.b_open.setVisible(not minimal)
        if on_melody:
            b = QPushButton("🎼 Edytor melodii")
            b.setToolTip("Nowa melodia albo dalsza edycja zaznaczonej (z edytora): nuty, słowa, akordy")
            b.clicked.connect(lambda: self.sid and on_melody(self.sid, self.aid()))
            bar.addWidget(b)
        self.b_sketch = QPushButton("✏️ Szkic")
        self.b_sketch.setCheckable(True)
        self.b_sketch.setToolTip("Szkicuj na nutach: odręcznie albo znakami (akcent, oddech, crescendo, tempo, akord, "
                                 "uwaga…). Szkic jest zapisywany przy tych nutach.")
        self.b_sketch.toggled.connect(self._sketch_toggled)
        self.b_sketch.setVisible(not minimal)
        bar.addWidget(self.b_sketch)
        zl = QHBoxLayout()                           # − + razem, nie rozdzielane przy zawijaniu
        zl.setContentsMargins(0, 0, 0, 0)
        for txt, d in (("−", -0.15), ("+", 0.15)):
            b = QPushButton(txt)
            b.setFixedWidth(36)
            b.clicked.connect(lambda _=False, d=d: self.zoom(d))
            zl.addWidget(b)
        bar.addLayout(zl)
        rl.addLayout(bar)
        self.sketch, self.sk_input, self.sk_bar = None, None, None
        self._sk_row = QVBoxLayout()                 # tu pojawia się pasek narzędzi szkicu
        self._sk_row.setContentsMargins(0, 0, 0, 0)
        rl.addLayout(self._sk_row)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.pages = QWidget()
        self.pl = QVBoxLayout(self.pages)
        self.pl.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.scroll.setWidget(self.pages)
        rl.addWidget(self.scroll, 1)
        self.empty = QWidget()
        el = QHBoxLayout(self.empty)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        el.addWidget(self.msg, 1)
        b = QPushButton("🔎 Szukaj nut w MuseScore")
        b.clicked.connect(lambda: self.sid and on_search(self.sid))
        b.setVisible(not minimal)
        el.addWidget(b)
        b = QPushButton("📷 Rozpoznaj nuty ze skanu")
        b.clicked.connect(lambda: self.sid and on_omr(self.sid))
        b.setVisible(not minimal)
        el.addWidget(b)
        if on_melody:
            b = QPushButton("🎼 Wpisz melodię")
            b.clicked.connect(lambda: self.sid and on_melody(self.sid, None))
            el.addWidget(b)
        rl.addWidget(self.empty)
        self.scale, self._imgs = 1.0, []
        _with_picker(self, self.picker, right)

    def refresh(self):
        self.picker.refresh()
        if self.sid is None and self.picker.list.count():
            self.picker.list.setCurrentRow(0)

    def aid(self):
        return self.files.currentData()

    # ---- szkic na nutach
    def set_sketch_store(self, store):
        import modul_szkic as SK
        self.sketch = store
        self.sk_input = SK.SketchInput(self, store, self.sketch_key, self._page_at, self._repaint_pages)
        store.changed.connect(self._repaint_pages)

    def sketch_key(self):
        aid = self.aid()
        return self.sid, (getattr(self, '_att_names', {}) or {}).get(aid)

    def _page_labels(self):
        return [self.pl.itemAt(i).widget() for i in range(self.pl.count())
                if isinstance(self.pl.itemAt(i).widget(), SketchPageLabel)]

    def _page_at(self, pt):
        w = self.sender_label if getattr(self, 'sender_label', None) else None
        return None if w is None else (w.page, w._rect())

    def _repaint_pages(self):
        for w in self._page_labels():
            w.update()
        f = getattr(self, 'follow_view', None)
        if f is not None:
            f.canvas.update()

    def _sketch_toggled(self, on):
        import modul_szkic as SK
        if self.sketch is None:
            return
        if on and self.sk_bar is None:
            self.sk_bar = SK.SketchBar(self.sketch, self.sketch_key,
                                       to_score=(lambda: self.on_sketch_to_score(self.sid, self.aid()))
                                       if getattr(self, 'on_sketch_to_score', None) else None)
            self._sk_row.addWidget(self.sk_bar)
        if self.sk_bar is not None:
            self.sk_bar.setVisible(on)
        if not on:
            self.sketch.set_tool(None)
        elif self.sketch.tool is None:
            self.sketch.set_tool('pen')

    def show_song(self, sid):
        from liber_canticorum import SCORE_EXT
        atts = [a for a in self.db.attachments(sid)
                if a['name'].lower().endswith(('.pdf', '.png', '.jpg', '.jpeg', '.mid', '.midi', '.kar') + SCORE_EXT)]
        atts.sort(key=lambda a: a['name'].lower().endswith(('.mid', '.midi', '.kar')))   # nuty przed samym MIDI
        key = (sid, tuple(a['id'] for a in atts))
        if key == getattr(self, '_shown', None):
            self.sid = sid
            return                                         # ta sama pieśń i te same nuty – bez przeliczania
        self._shown = key
        self.sid = sid
        self._att_names = {a['id']: a['name'] for a in atts}
        self.files.blockSignals(True)
        self.files.clear()
        for a in atts:
            self.files.addItem((f"{a['opis']}: " if a['opis'] else "") + a['name'], a['id'])
        self.files.blockSignals(False)
        if self.minimal:
            self.msg.setText("Ta pieśń nie ma nut." if not atts else "")
            self.empty.setVisible(not atts)
        else:
            self.msg.setText("Ta pieśń nie ma jeszcze nut. Możesz je znaleźć w MuseScore albo rozpoznać ze skanu."
                             if not atts else "Brakuje nut? Poszukaj innych albo rozpoznaj ze skanu.")
        self.show_file()

    def show_file(self, *_):
        while self.pl.count():
            w = self.pl.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._imgs = []
        aid = self.aid()
        has_play = False
        if aid:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                pages, info, has_play = self.pages_fn(self.sid, aid)
            except Exception as e:                         # uszkodzony plik – nie wywracaj widoku
                pages, info, has_play = [], f"Nie da się pokazać tego pliku: {e}", False
            finally:
                QApplication.restoreOverrideCursor()
            for data in pages:
                pm = QPixmap()
                pm.loadFromData(data)
                self._imgs.append(pm)
            if info:
                lab = QLabel(info)
                lab.setStyleSheet(f"color: {MUTED};")
                self.pl.addWidget(lab)
            self._layout_pages()
        self.b_play.setEnabled(bool(aid) and has_play)
        self.b_open.setEnabled(bool(aid))

    def _layout_pages(self):
        for i in reversed(range(self.pl.count())):
            w = self.pl.itemAt(i).widget()
            if isinstance(w, SketchPageLabel):
                self.pl.takeAt(i)
                w.deleteLater()
        width = max(300, int((self.scroll.viewport().width() - 30) * self.scale))
        for k, pm in enumerate(self._imgs):
            lab = SketchPageLabel(self, k)
            lab.setPixmap(pm.scaledToWidth(width, Qt.SmoothTransformation))
            lab.setStyleSheet("background: white; border: 1px solid #D6C7A6;")
            self.pl.addWidget(lab, 0, Qt.AlignHCenter)

    def zoom(self, d):
        self.scale = max(0.4, min(2.5, self.scale + d))
        self._layout_pages()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._imgs:
            self._layout_pages()
