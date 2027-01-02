#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Autorzy projektu Liber Canticorum
#
# Ten program jest wolnym oprogramowaniem: możesz go rozprowadzać i/lub modyfikować na warunkach
# Powszechnej Licencji Publicznej GNU (GNU GPL) w wersji 3 lub (według twojego wyboru) dowolnej
# późniejszej. Program rozpowszechniany jest BEZ JAKIEJKOLWIEK GWARANCJI – szczegóły w pliku LICENSE.
"""
Liber Canticorum – wolny śpiewnik liturgiczny dla muzyków, chórów i wspólnot Kościoła, wersja 0.15.1 (Qt6 / PySide6)
(łac. „księga pieśni”; liber – księga, a zarazem echo libre – wolny)

Następca skryptu SLAJDY_Generator_Binder 6.1:
- baza pieśni (SQLite, jeden plik) z wyszukiwaniem po tytule, tekście i tagach
  (bez względu na polskie znaki),
- import z DOCX / ODT / PDF / TXT / HTML, ze strony WWW oraz z plików JSON v6.1,
- podgląd na żywo, pokaz pełnoekranowy (także na drugim ekranie / rzutniku),
- eksport do PDF (wbudowany, bez LibreOffice) i PPTX (python-pptx),
- zestaw pieśni (np. na mszę): pokaz lub eksport w jednym pliku,
- kategorie i tagi, tła graficzne, eksport DOCX dostępny dla czytników ekranu (niewidomi),
- załączniki: nuty PDF, MuseScore, MusicXML, MIDI (moduł nut z odtwarzaczem głosów SATB),
- moduł YouTube: wyszukiwanie nagrań, odtwarzanie wideo lub samego dźwięku przy czystym tle.

Zależności: PySide6-Essentials (wymagane); python-pptx, python-docx, pypdf, mido, numpy,
sounddevice (poszczególne funkcje); PySide6-Addons (opcjonalnie: odtwarzacz YouTube w oknie).
"""

import collections
import datetime
import html as H

import json
import math
import os
import re
import shutil
import sqlite3
import sys
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from html.parser import HTMLParser

import io
import tempfile
import time
import threading

import modul_akordy as AK
import modul_style as MS

from PySide6.QtCore import Qt, QDate, QEvent, QKeyCombination, QRectF, QSizeF, QMarginsF, QTimer, Signal, QSettings, QSize, QUrl, QStringListModel
from PySide6.QtGui import QSyntaxHighlighter
from PySide6.QtGui import (QAction, QColor, QPen, QDesktopServices, QFont, QGuiApplication, QIcon, QImage,
                           QKeySequence, QPainter, QShortcut, QPageSize, QPdfWriter, QPixmap, QTextBlockFormat,
                           QTextCharFormat, QTextCursor, QTextDocument, QTextOption)
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QCompleter, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFontComboBox,
                               QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QProgressBar, QScrollArea, QFrame, QToolButton, QSizePolicy, QPlainTextEdit, QPushButton, QRadioButton, QSpinBox, QSplitter, QTabWidget, QTextBrowser,
                               QToolBar, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget, QAbstractItemView)

APP_NAME = "Liber Canticorum"
APP_MOTTO = "wolny śpiewnik liturgiczny dla muzyków, chórów i wspólnot Kościoła"
VERSION = "0.65.6"
# Linie wydań: parzysta druga liczba (0.64, 0.66…) – wersja stabilna, tylko poprawki błędów;
# nieparzysta (0.65, 0.67…) – wersja rozwojowa z nowymi funkcjami do wypróbowania.
VERSION_LINE = "stabilna" if int(VERSION.split(".")[1]) % 2 == 0 else "rozwojowa"
GITHUB_URL = "https://github.com/ekolabynet/LiberCanticorum"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
BG_DIR = os.path.join(APP_DIR, "tla")
# instalacja przez install.sh (folder programu tylko do odczytu): dane użytkownika w jego katalogu domowym
SYSTEM_INSTALL = os.path.exists(os.path.join(APP_DIR, ".instalacja-systemowa"))


def user_data_dir():
    """Folder danych użytkownika (baza pieśni przy instalacji systemowej)."""
    if sys.platform == "win32":
        root = os.environ.get('LOCALAPPDATA', os.path.expanduser('~'))
    else:
        root = os.environ.get('XDG_DATA_HOME', os.path.expanduser('~/.local/share'))
    return os.path.join(root, "LiberCanticorum")

# kafle „Wesprzyj” na ekranie Start: (ikona, tytuł, opis, adres). Adresy można zmienić w pliku wsparcie.json obok programu.
COPYRIGHT_HTML = """
<h2>Prawa autorskie do pieśni – krótko i życzliwie</h2>
<p>Program jest wolny, ale <b>teksty, melodie i nuty, które do niego wpisujesz, mają swoich autorów</b>.
Prawa do pieśni bywają złożone – jedna pieśń to często kilka utworów naraz:</p>
<ul>
<li><b>tekst</b> (autor słów, a w pieśniach tłumaczonych – także tłumacz),</li>
<li><b>melodia</b> (kompozytor),</li>
<li><b>opracowanie</b> – harmonizacja, aranżacja na chór lub organy, akompaniament,</li>
<li><b>wydanie</b> – redakcja tekstu, skład nut, opracowanie śpiewnika.</li>
</ul>
<p>Majątkowe prawa autorskie wygasają co do zasady <b>70 lat od śmierci twórcy</b> (a w pieśni napisanej razem przez
autora słów i kompozytora – od śmierci tego z nich, który zmarł później; art. 36 ustawy o prawie autorskim).
Dawna pieśń może więc być wolna, a jej <b>współczesne wydanie, nowy przekład czy harmonizacja – nie</b>.
Pieśni „ludowe” i „tradycyjne” też mają często nowsze, chronione wersje tekstu.</p>
<p>Ustawa pozwala <b>korzystać z utworów podczas ceremonii religijnych</b>, jeżeli nie łączy się z tym osiąganie
pośrednio lub bezpośrednio korzyści majątkowej (art. 31 ust. 1). Co innego jednak koncerty, nagrania udostępniane
w internecie, transmisje, kopiowanie i rozpowszechnianie śpiewników czy nut – tu zwykle potrzebna jest zgoda
autorów lub wydawców (np. przez ZAiKS albo bezpośrednio). Teksty liturgiczne (czytania, psalmy, modlitwy) należą
do wydawców ksiąg liturgicznych.</p>
<p><b>Prosimy:</b> szanuj pracę autorów i wydawców – podawaj źródło (w uwagach pieśni), nie publikuj w sieci cudzych
nut i nagrań bez zgody, a śpiewniki z programu (PDF, HTML) traktuj jako pomoc dla własnej wspólnoty.
To nie jest porada prawna – w razie wątpliwości zapytaj wydawcę, ZAiKS albo prawnika.</p>

<h2>Dobre źródła tekstów i nut</h2>
<p>Najlepiej korzystać ze <b>sprawdzonych, starannie opracowanych wydań</b> – mają poprawne teksty, zatwierdzone
do liturgii, i opisane źródła:</p>
<ul>
<li><b>Śpiewnik kościelny ks. Jana Siedleckiego</b> – <a href="https://spiewniksiedleckiego.pl/">spiewniksiedleckiego.pl</a>
(teksty z nagraniami melodii),</li>
<li><b>Śpiewnik Liturgiczny</b> (Lublin, KUL) – wydanie zatwierdzone do liturgii,</li>
<li><b>Mszał, Lekcjonarz, Graduał</b> – teksty liturgiczne (śpiewy międzylekcyjne, antyfony),</li>
<li>nuty w domenie publicznej: <a href="https://www.cpdl.org/">CPDL</a> (chóralne),
<a href="https://imslp.org/">IMSLP</a>; na <a href="https://musescore.com/">MuseScore</a> sprawdzaj licencję opracowania.</li>
</ul>
<p>Wszystkie śpiewy przeznaczone do liturgii powinny mieć aprobatę Konferencji Episkopatu Polski albo władzy
diecezjalnej (Instrukcja Episkopatu Polski z 1979 r., n. 10).</p>

<h2>Podziel się własną pracą</h2>
<p>Wpisałeś melodię albo przygotowałeś własne opracowanie (na scholę, chór, organy)? <b>Udostępnij je na
<a href="https://musescore.com/">MuseScore.com</a> z licencją otwartą</b> – CC0 (domena publiczna) albo CC BY /
CC BY-SA – żeby mogły z niej korzystać inne wspólnoty. W edytorze melodii: „🌍 Udostępnij na MuseScore.com…”.
Udostępniaj tylko to, do czego masz prawo: własne opracowania i melodie z domeny publicznej; w opisie podaj
źródło melodii i słów.</p>

<h2>Dokumenty Kościoła o muzyce</h2>
<ul>
<li>Sobór Watykański II, konstytucja <i>Sacrosanctum Concilium</i> (1963), rozdz. VI „Muzyka sakralna” – podstawa,</li>
<li>Instrukcja <i>Musicam sacram</i> (1967) – <a href="https://musicamsacram.pl/dokumenty/pobierz/ins">tekst</a>,</li>
<li>Instrukcja Episkopatu Polski o muzyce liturgicznej po Soborze Watykańskim II (1979) –
<a href="https://musicamsacram.pl/dokumenty/pobierz/instr79">tekst</a>,</li>
<li>św. Jan Paweł II, <i>List do artystów</i> (1999),</li>
<li>św. Jan Paweł II, <i>Chirograf na stulecie motu proprio „Tra le sollecitudini” o muzyce sakralnej</i> (22.11.2003)
– w serwisie <a href="https://www.vatican.va/">vatican.va</a>,</li>
<li>Benedykt XVI, adhortacja <i>Sacramentum caritatis</i> (2007), n. 42 – o śpiewie liturgicznym,</li>
<li><b>Instrukcja Konferencji Episkopatu Polski o muzyce kościelnej</b> (14.10.2017) – obowiązująca w Polsce –
<a href="https://musicamsacram.pl/dokumenty/pobierz/instr2017">tekst</a>,</li>
<li>Franciszek, list apostolski <i>Desiderio desideravi</i> o formacji liturgicznej (2022).</li>
</ul>
<p>Ustawa o prawie autorskim i prawach pokrewnych (tekst jednolity Dz.U. 2025 poz. 24):
<a href="https://api.sejm.gov.pl/eli/acts/DU/2025/24/text.pdf">PDF</a>.</p>
"""


SUPPORT = [
    ("🤍", "Wesprzyj Ośrodek dla Niewidomych w Laskach",
     "Ośrodek założony przez bł. Matkę Elżbietę Różę Czacką. Towarzystwo Opieki nad Ociemniałymi – szkoła i dom dla niewidomych dzieci. 1,5% podatku: KRS 0000054086.",
     "https://laski.edu.pl/",
     {'odbiorca': "Towarzystwo Opieki nad Ociemniałymi Stowarzyszenie, ul. Brzozowa 75, Laski, 05-080 Izabelin",
      'konta': [("mBank S.A. – konto do darowizn", "02 1140 1010 0000 4399 5800 1002")],
      'tytul': "Darowizna na cele statutowe",
      'inne': "BLIK na telefon: 572 896 588 · 1,5% podatku: KRS 0000054086",
      'zrodlo': "laski.edu.pl/kontakt"}),
    ("⛪", "Wesprzyj Parafię M.B. Królowej Meksyku",
     "Parafia Matki Bożej Królowej Meksyku (z Guadalupe) w Laskach, ul. 3 Maja 40/42.",
     "https://parafiawlaskach.pl/",
     {'odbiorca': "Parafia Matki Bożej Królowej Meksyku, ul. 3 Maja 40/42, 05-080 Laski",
      'konta': [("PKO BP", "18 1020 1026 0000 1102 0016 9920")],
      'szukaj_parafii': True,
      'tytul': "Ofiara na rzecz parafii",
      'zrodlo': "parafiawlaskach.pl/kontakt"}),
    ("ikony/adhoc_znak.png", "Wesprzyj Scholę adHoc",
     "Kochamy muzykę – zwłaszcza chóralną i tę, która towarzyszy liturgii – i nie możemy nie śpiewać :-). Śpiewem służymy wspólnocie parafii M.B. Królowej Meksyku w Laskach; promienie w naszym logo to zachwyt nad niepojętym działaniem Boga. Jesteśmy odpowiedzialni za Mszę o bogactwo łaski dla rodzin – byłych, obecnych i przyszłych, we wszystkich ich potrzebach (to nie jest prosperity gospel :-) ). Modlimy się także za Twoją rodzinę ;-).",
     "https://dowiaryprzezliturgie.pl/adhoc/",
     {'krotko': "Schola adHoc działa przy parafii M.B. Królowej Meksyku w Laskach. W każdą I niedzielę miesiąca modlimy się śpiewem w czasie Mszy o bogactwo łaski dla rodzin. Dołącz swoją intencję i pomódl się śpiewem razem z nami :-). UWAGA! Duch Święty działa potężnie za wstawiennictwem naszej Królowej.",
      'zaangazuj': "Najlepiej wesprzesz nas, śpiewając razem z nami: na Mszy w I niedzielę miesiąca w samo południe w kościele w Laskach (ul. 3 Maja 40/42), a próby mamy we wtorki o 19:00 w domu parafialnym. Zaproś też znajomych i rodzinę! Mieszkasz daleko – choćby na innym kontynencie? Módl się razem z nami w I niedzielę miesiąca i przyślij swoją intencję (kontakt na stronie scholi) – polecimy ją Bogu na Mszy.",
      'baner': "ikony/adhoc_baner.png"}),
    ("🌹", "Wesprzyj projekt Guadalupe500.org",
     "Nowa muzyka na 500-lecie objawień Matki Bożej na wzgórzu Tepeyac w Meksyku (w przygotowaniu).",
     "https://guadalupe500.org/",
     {'zaangazuj': "Komponujesz, śpiewasz, grasz, piszesz teksty albo tłumaczysz? Włącz się w przygotowanie nowej muzyki "
                   "na 500-lecie objawień Matki Bożej z Guadalupe (1531–2031). Zajrzyj na stronę projektu "
                   "i módl się z nami w tej intencji."}),
]


def support_url(title, default):
    """Adres z pliku wsparcie.json (obok programu), jeśli jest – inaczej domyślny."""
    try:
        with open(os.path.join(APP_DIR, "wsparcie.json"), encoding="utf-8") as f:
            return json.load(f).get(title, default)
    except (OSError, ValueError):
        return default


DEFAULT_CATEGORIES = [
    "Adwent", "Boże Narodzenie", "Wielki Post", "Triduum Paschalne", "Wielkanoc", "Zesłanie Ducha Świętego",
    "Okres zwykły", "Maryjne", "Eucharystyczne", "Do Serca Pana Jezusa", "O świętych",
    "Psalmy i śpiewy przed Ewangelią", "Części stałe Mszy", "Uwielbienie", "Pogrzebowe", "Ślubne",
    "Okolicznościowe", "Dla dzieci", "Inne",
]
DEFAULT_TAGS = ["wejście", "przygotowanie darów", "komunia", "dziękczynienie", "zakończenie", "psalm",
                "kyrie", "gloria", "sanctus", "agnus dei", "alleluja", "przed mszą", "po mszy",
                "kanon", "taizé", "schola", "chór", "dzieci", "młodzież", "łacina", "tradycyjna"]
# Zestaw na Mszę: (część, czy może mieć kilka pieśni). Części stałe oraz melodia psalmu i aklamacji – jedna pozycja.
MASS_PARTS = [("Przed mszą", True), ("Wejście", True), ("Kyrie", False), ("Gloria", False), ("Psalm", False),
              ("Alleluja", False), ("Ofiarowanie", True), ("Sanctus", False), ("Agnus Dei", False),
              ("Komunia", True), ("Uwielbienie", True), ("Wyjście", True), ("Po mszy", True)]
DEFAULT_MASS_PARTS = list(MASS_PARTS)
MASS_MULTI = dict(MASS_PARTS)
MASS_MULTI["Psalm"] = MASS_MULTI["Alleluja"] = True     # melodia + tekst psalmu / aklamacji z dnia
def _diag(text):
    """Wpis do dziennika diagnostyki zawieszeń (gdy jest włączona)."""
    md = sys.modules.get("modul_diagnostyka")
    if md:
        md.note(text)


FREE_PART = "Utwory"                         # zestaw bez okazji (koncert, próba, nabożeństwo): jedna lista
MASS_MULTI[FREE_PART] = True
ORDINARY = ("Kyrie", "Gloria", "Sanctus", "Agnus Dei")

# ---- teksty w zestawie (0.65.0): fragment tekstowy jako pozycja zestawu i tekst dnia do melodii pieśni
TEXT_SID = "tekst"                           # pozycja zestawu, która nie jest pieśnią (treść – w uwagach: 'fragment')
FRAG_TYPES = [('czytany', "Tekst czytany", "📖"), ('muzycy', "Uwaga dla muzyków", "🎼"),
              ('ogloszenie', "Ogłoszenie na slajd", "📢"), ('nauka', "Tekst do nauki", "🎓")]
DAY_KINDS = [('psalm', "Psalm responsoryjny"), ('aklamacja', "Aklamacja przed Ewangelią"), ('antyfona', "Antyfona"),
             ('inny', "Tekst na ten dzień")]
NOTE_EXTRA = ('dzien', 'fragmenty', 'fragment')   # klucze uwag zachowywane przy edycji pól wykonawca / tonacja …


def frag_kind(fr):
    t = (fr or {}).get('typ') or 'czytany'
    return next((x for x in FRAG_TYPES if x[0] == t), FRAG_TYPES[0])


def frag_title(fr):
    """Tytuł fragmentu: wpisany albo rodzaj (np. „Tekst czytany”)."""
    return ((fr or {}).get('tytul') or '').strip() or _ui(frag_kind(fr)[1])


def frag_label(fr):
    """Napis na liście zestawu: ikona rodzaju + tytuł."""
    return f"{frag_kind(fr)[2]} {frag_title(fr)}"


def day_kind_label(dz):
    k = (dz or {}).get('rodzaj') or 'inny'
    return _ui(next((lab for key, lab in DAY_KINDS if key == k), DAY_KINDS[-1][1]))


def day_verses(dz):
    return [v.strip() for v in re.split(r"\n\s*\n", ((dz or {}).get('zwrotki') or '').strip()) if v.strip()]


def has_day_text(dz):
    return bool(dz) and bool(((dz.get('refren') or '') + (dz.get('zwrotki') or '')).strip())


def day_blocks(dz):
    """Tekst dnia → [(etykieta, [wersy])] jak song_blocks: refren / antyfona, potem zwrotki."""
    out = []
    ref = [l.strip() for l in (dz.get('refren') or '').splitlines() if l.strip()]
    if ref:
        out.append((_ui("Refren:"), ref))
    vs = day_verses(dz)
    for i, v in enumerate(vs):
        lines = [l for l in v.split("\n") if l.strip()]
        m = re.match(r'^(\d+)\.\s*(.*)$', lines[0]) if lines else None
        if m:
            label, lines[0] = _ui(f"Zwrotka {m.group(1)}:"), m.group(2)
        else:
            label = _ui(f"Zwrotka {i + 1}:") if len(vs) > 1 else None
        out.append((label, [l for l in lines if l.strip()]))
    return out


def day_heading(dz, melody=""):
    """„Psalm responsoryjny (Ps 23) – XV niedziela zwykła · do melodii: …”."""
    h = day_kind_label(dz)
    if (dz.get('sigla') or '').strip():
        h += f" ({dz['sigla'].strip()})"
    if (dz.get('dzien') or '').strip():
        h += f" – {dz['dzien'].strip()}"
    if melody:
        h += " · " + _ui_t("do melodii: {a}", a=melody)
    return h


def frag_blocks(fr):
    paras = [p.strip() for p in re.split(r"\n\s*\n", (fr.get('tekst') or '').strip()) if p.strip()]
    return [(None, [l for l in p.split("\n") if l.strip()]) for p in paras]


def song_text_extras(song):
    """Fragmenty dołączone do pieśni w zestawie (notatki przy pieśni na ten występ)."""
    return [fr for fr in ((song.get('_uwagi') or {}).get('fragmenty') or []) if (fr.get('tekst') or '').strip()]


def texts_html(song, esc=None):
    """Strona „po nutach”: tekst dnia do melodii pieśni i fragmenty przy pieśni (albo sam fragment) – HTML."""
    esc = esc or H.escape
    h = []
    fr0 = song.get('_fragment')
    if fr0:
        h.append(f"<h2>{esc(frag_label(fr0))}</h2>")
        if song.get('_czesc') not in (None, FREE_PART):
            h.append(f"<p style='color:#666'><i>{esc(song['_czesc'])}</i></p>")
        for _, lines in frag_blocks(fr0):
            h.append("<p>" + "<br>".join(esc(l) for l in lines) + "</p>")
        return "".join(h)
    dz = (song.get('_uwagi') or {}).get('dzien') or {}
    if has_day_text(dz):
        h.append(f"<h2>{esc(day_heading(dz))}</h2><p style='color:#666'><i>"
                 f"{esc(_ui_t('do melodii: {a}', a=song.get('title', '')))}</i></p>")
        for label, lines in day_blocks(dz):
            body = "<br>".join(esc(l) for l in lines)
            if label == _ui("Refren:"):
                h.append(f"<p style='margin-left:18px'><b>{esc(_ui('Ref.'))}</b><br><b><i>{body}</i></b></p>")
            else:
                h.append(f"<p>{('<b>' + esc(label) + '</b><br>') if label else ''}{body}</p>")
    for fr in song_text_extras(song):
        h.append(f"<h3>{esc(frag_label(fr))}</h3>")
        for _, lines in frag_blocks(fr):
            h.append("<p>" + "<br>".join(esc(l) for l in lines) + "</p>")
    return "".join(h)


def liturgy_day_text(lit, key):
    """Psalm ('psalm') albo aklamacja ('aklamacja') z pobranej liturgii → {'refren', 'zwrotki', 'sigla', 'dzien'}."""
    sek = (lit or {}).get('sekcje', {})
    s_ = sek.get(key)
    if not s_:
        return {}
    r = (s_.get('refren') or '').strip()
    lines = [l.strip() for l in (s_.get('tekst') or '').split("\n")]
    if key == 'aklamacja':
        r = r or next((l for l in lines if re.match(r"(?i)^(alleluja|chwała tobie|chwała i cześć)", l)),
                      "Alleluja, alleluja, alleluja")
        body = (s_.get('werset') or "\n".join(l for l in lines if l and l != r)).strip()
    else:
        strophes, cur = [], []
        for l in lines:
            if not l or l == r or re.match(r"(?i)^(refren|r\.)\s*:?", l):
                if cur:
                    strophes.append("\n".join(cur))
                    cur = []
                continue
            cur.append(l)
        if cur:
            strophes.append("\n".join(cur))
        body = "\n\n".join(strophes)
    return {'rodzaj': key, 'sigla': s_.get('sigla', ''), 'refren': re.sub(r"(?i)^(refren|r\.)\s*:?\s*", "", r),
            'zwrotki': body, 'dzien': (lit or {}).get('meta', {}).get('dzien', '')}


def phone_positions(czesci, uwagi):
    """Zestaw (czesci: {część: [id pieśni albo TEXT_SID]}, uwagi: {część: [uwagi…]}) → pozycje paczki na telefon
    w kolejności części Mszy (albo „wolnej” listy): część, id pieśni, uwagi, tekst dnia, fragmenty."""
    order = [p for p, _ in MASS_PARTS] + [FREE_PART]
    parts = [p for p in order if p in (czesci or {})] + [p for p in (czesci or {}) if p not in order]
    pos = []
    for part in parts:
        nl = (uwagi or {}).get(part) or []
        for j, sid in enumerate(czesci.get(part) or []):
            n = (nl[j] if j < len(nl) else None) or {}
            item = {'czesc': part if part != FREE_PART else '', 'sid': None if sid == TEXT_SID else sid,
                    'uwagi': {k: n[k] for k, _ in NOTE_FIELDS if n.get(k)}}
            if sid == TEXT_SID:
                if not (n.get('fragment') or {}).get('tekst'):
                    continue
                item['fragment'] = n['fragment']
            else:
                if has_day_text(n.get('dzien')):
                    item['dzien'] = dict(n['dzien'], tytul=day_heading(n['dzien']))
                if n.get('fragmenty'):
                    item['fragmenty'] = n['fragmenty']
            pos.append(item)
    return pos


def set_for_package(nazwa, data, meta, czesci, uwagi):
    """Występ do paczki: nazwa, data, rodzaj, godzina, miejsce, okres, okazja i pozycje (albo None, gdy pusty)."""
    meta = meta or {}
    pos = phone_positions(czesci or {}, uwagi or {})
    if not pos:
        return None
    return {'nazwa': nazwa or meta.get('nazwa') or _ui("Zestaw"), 'data': data or meta.get('data') or '',
            'rodzaj': meta.get('rodzaj') or 'msza', 'godzina': meta.get('godzina') or '',
            'miejsce': (meta.get('miejsce') or '').strip().rstrip(',;'), 'okres': meta.get('okres') or '',
            'okazja': meta.get('nazwa') or '', 'pozycje': pos}


def set_from_package(z, mapa):
    """Występ z paczki → (nazwa, data, dane zestawu) do zapisanych występów; mapa: nr pieśni w paczce → id w bazie."""
    czesci, uwagi = {}, {}
    for p in z.get('pozycje') or []:
        if not isinstance(p, dict):
            continue
        part = p.get('czesc') or FREE_PART
        if p.get('piesn') is None:
            fr = p.get('fragment')
            if not (isinstance(fr, dict) and fr.get('tekst')):
                continue
            sid, n = TEXT_SID, {'fragment': fr}
        else:
            sid = mapa.get(p.get('piesn'))
            if sid is None:
                continue
            n = {k: v for k, v in (p.get('uwagi') or {}).items() if k in dict(NOTE_FIELDS)}
            if isinstance(p.get('dzien'), dict):
                n['dzien'] = {k: v for k, v in p['dzien'].items() if k != 'tytul'}
            if isinstance(p.get('fragmenty'), list):
                n['fragmenty'] = p['fragmenty']
        czesci.setdefault(part, []).append(sid)
        uwagi.setdefault(part, []).append(n)
    if not czesci:
        return None
    meta = {'rodzaj': str(z.get('rodzaj') or 'msza')[:20], 'nazwa': str(z.get('okazja') or '')[:200],
            'data': str(z.get('data') or '')[:10], 'godzina': str(z.get('godzina') or '')[:5],
            'miejsce': str(z.get('miejsce') or '')[:200], 'okres': str(z.get('okres') or '')[:60]}
    return str(z.get('nazwa') or _ui("Zestaw"))[:200], meta['data'], {'meta': meta, 'czesci': czesci, 'uwagi': uwagi}


PHONE_SKIP_EXT = ('.mp4', '.m4v', '.webm', '.mkv', '.avi', '.mov', '.wmv')   # filmy – nie na telefon


def html_pdf(html, title="", font_pt=13):
    """Krótki HTML → PDF A4 (bajty) – strona z tekstem do nut (tekst dnia, fragmenty)."""
    from PySide6.QtGui import QPageLayout
    from PySide6.QtCore import QBuffer, QIODevice
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    pw = QPdfWriter(buf)
    pw.setPageSize(QPageSize(QPageSize.A4))
    pw.setPageMargins(QMarginsF(18, 16, 18, 16), QPageLayout.Millimeter)
    pw.setResolution(72)
    pw.setTitle(title)
    pw.setCreator(f"{APP_NAME} {VERSION}")
    doc = QTextDocument()
    f = QFont("DejaVu Sans")
    f.setPointSizeF(font_pt)
    doc.setDefaultFont(f)
    doc.setHtml(html)
    doc.setPageSize(QSizeF(pw.width(), pw.height()))
    doc.print_(pw)
    buf.close()
    return bytes(buf.data())
NOTE_FIELDS = (("aranzacja", "Aranżacja"), ("wykonawca", "Wykonawca"), ("tonacja", "Tonacja"), ("uwagi", "Uwagi"),
               ("zwroc", "Na co zwrócić uwagę"))


SPIEWNIKI_ADRESY = (("siedlecki", "Siedlecki"), ("niezbednik", "Niezbędnik Katolika"),
                    ("niepojeta", "Niepojęta Trójco"), ("spiewnik-oazowy", "Śpiewnik oazowy"),
                    ("oaza", "Śpiewnik oazowy"), ("spiewnikreligijny", "Śpiewnik religijny"),
                    ("liturgia.pl", "Liturgia.pl"), ("adonai", "Adonai.pl"), ("wywrota", "Wywrota"))


def guess_spiewnik(zrodlo):
    """Nazwa źródła (śpiewnika) z adresu strony albo nazwy pliku importu – albo ""."""
    z = fold(zrodlo or "")
    if not z:
        return ""
    for key, name in SPIEWNIKI_ADRESY:
        if key in z:
            return name
    m = re.match(r"https?://(?:www\.)?([^/]+)", (zrodlo or "").strip(), re.I)
    return m.group(1) if m else ""


def source_combo(db, keep=None, all_label="Wszystkie źródła"):
    """Lista wyboru źródła (śpiewnika) – data: None = wszystkie, '' = bez źródła."""
    c = QComboBox()
    c.setProperty("i18n_no", True)
    c.setToolTip("Źródło pieśni – śpiewnik, zbiór")
    from modul_i18n import tr as _t
    c.addItem(_t(all_label), None)
    for name, n in db.sources():
        c.addItem(f"{name or _t('(bez źródła)')}  ({n})", name)
    k = c.findData(keep) if keep is not None else 0
    c.setCurrentIndex(max(0, k))
    return c


def notes_text(notes, sep="\n"):
    return sep.join(f"{lab}: {notes[k]}" for k, lab in NOTE_FIELDS if (notes or {}).get(k))


def apply_mass_parts(parts):
    """Własne części Mszy (kolejność, nazwy, „kilka pieśni”) – zmienia listę dla całego programu."""
    parts = [(str(n).strip(), bool(m)) for n, m in parts if str(n).strip()] or list(DEFAULT_MASS_PARTS)
    MASS_PARTS[:] = parts
    MASS_MULTI.clear()
    MASS_MULTI.update(dict(DEFAULT_MASS_PARTS))
    MASS_MULTI.update(dict(parts))
    MASS_MULTI[FREE_PART] = True
    for p_ in ("Psalm", "Alleluja"):                       # melodia + tekst z dnia
        if p_ in MASS_MULTI:
            MASS_MULTI[p_] = True


def load_mass_parts():
    try:
        raw = QSettings("LiberCanticorum", "LiberCanticorum").value("mass_parts", "")
        if raw:
            apply_mass_parts(json.loads(raw))
    except (ValueError, TypeError):
        pass          # części stałe – razem z jednej mszy („jeden motyw”)
# po czym rozpoznać część: (początki tytułu, tagi / kategorie) – wszystko po fold()
PART_HINTS = {
    "Kyrie": (("kyrie", "panie zmiluj sie"), ("kyrie",)),
    "Gloria": (("gloria", "chwala na wysokosci"), ("gloria",)),
    "Sanctus": (("sanctus", "swiety, swiety", "swiety swiety"), ("sanctus", "swiety")),
    "Agnus Dei": (("agnus dei", "baranku bozy"), ("agnus dei", "agnus", "baranku bozy")),
    "Psalm": (("psalm", "melodia psalmu"), ("psalm", "psalmy", "melodia psalmu", "psalmy i spiewy przed ewangelia")),
    "Alleluja": (("alleluja", "aklamacja", "melodia aklamacji"), ("alleluja", "aklamacja", "melodia aklamacji",
                                                                  "spiew przed ewangelia")),
    "Przed mszą": ((), ("przed msza",)),
    "Wejście": ((), ("wejscie", "na wejscie")),
    "Ofiarowanie": ((), ("ofiarowanie", "przygotowanie darow")),
    "Komunia": ((), ("komunia", "na komunie")),
    "Uwielbienie": ((), ("uwielbienie", "dziekczynienie")),
    "Wyjście": ((), ("wyjscie", "zakonczenie", "na zakonczenie")),
    "Po mszy": ((), ("po mszy",)),
}
PART_TAGS = {t for _, tags in PART_HINTS.values() for t in tags}


def guess_mass_part(song):
    """Na którą część Mszy pasuje pieśń (z tytułu, tagów, kategorii) – albo None."""
    title = fold(song.get('title', '') or '')
    tags = [fold(t) for t in (song.get('tagi', '') or '').split(',') if t.strip()] + [fold(song.get('kategoria', '') or '')]
    for part, (starts, tg) in PART_HINTS.items():          # najpierw tytuł (np. „Alleluja” w kategorii psalmów)
        if any(title.startswith(x) for x in starts):
            return part
    for part, (starts, tg) in PART_HINTS.items():
        if any(t in tg for t in tags):
            return part
    return None


SCORE_EXT = ('.mscz', '.mscx', '.musicxml', '.mxl', '.xml')     # pliki MuseScore / MusicXML
ARR_EXT = SCORE_EXT + ('.pdf', '.mid', '.midi', '.kar', '.png', '.jpg', '.jpeg')   # pliki, które są „nutami” aranżacji


def arrangements(db, sid):
    """Aranżacje pieśni: pliki nut o tej samej nazwie (X.mscz, X.pdf, X.mid, X.mp3…) to jedna aranżacja.
    [(klucz = nazwa bez rozszerzenia, etykieta, [załączniki])] – tylko grupy, w których są nuty."""
    groups = {}
    for a in db.attachments(sid) if sid else []:
        stem = os.path.splitext(a['name'])[0]
        groups.setdefault(stem, []).append(a)
    out = []
    for stem, atts in groups.items():
        if not any(a['name'].lower().endswith(ARR_EXT) for a in atts):
            continue
        opis = next((a['opis'] for a in atts if a['opis']), "")
        exts = ", ".join(sorted({os.path.splitext(a['name'])[1].lstrip('.').lower() for a in atts}))
        out.append((stem, (f"{opis} – " if opis else "") + f"{stem} ({exts})", atts))
    out.sort(key=lambda g: (not any(a['name'].lower().endswith(SCORE_EXT) for a in g[2]), g[0].lower()))
    return out
ATTACH_KINDS = {'.pdf': 'Nuty PDF', '.mscz': 'MuseScore', '.mscx': 'MuseScore', '.musicxml': 'MusicXML',
                '.mxl': 'MusicXML', '.xml': 'MusicXML', '.mid': 'MIDI', '.midi': 'MIDI', '.kar': 'MIDI',
                '.mp3': 'Nagranie', '.ogg': 'Nagranie', '.wav': 'Nagranie', '.flac': 'Nagranie', '.m4a': 'Nagranie',
                '.png': 'Obraz', '.jpg': 'Obraz', '.jpeg': 'Obraz', '.mp4': 'Film', '.webm': 'Film', '.mkv': 'Film',
                '.mov': 'Film', '.opus': 'Nagranie', '.oga': 'Nagranie', '.docx': 'Dokument', '.odt': 'Dokument'}

DEFAULT_CFG = {
    'format': '16:9', 'refren_osobno': False, 'powtarzaj_refren': True, 'refren_na_koncu': False,
    'zwrotek_na_slajd': 2, 'auto_interpunkcja': True, 'reflow': True, 'numeruj': True,
    'auto_size': True, 'jednolity_rozmiar': True, 'font_scale': 1.0, 'font_size': 54,
    'max_font': 80, 'font': 'Arial',
    'kolor_tekstu': '#ffffff', 'kolor_refrenu': '#ffff99', 'kolor_tla': '#000000',
    'tlo': '', 'przyciemnienie': 25, 'cien': True, 'margines_x': 7, 'margines_y': 5,
    'wersaliki': False, 'tytuly_czesci': True, 'kolor_lit': '',
}

# kolory liturgiczne na slajdach: (ramka, ciemne tło gdy brak obrazu tła)
LIT_COLORS = {'fioletowy': ("#7B3FA8", "#24123A"), 'bialy': ("#F2EAD2", "#2E2818"), 'zielony': ("#3E8C49", "#0F2A14"),
              'czerwony': ("#C0213A", "#3A0A12"), 'rozowy': ("#D06A98", "#3A1628"), 'niebieski': ("#3C6DBA", "#0F1F3A"),
              'czarny': ("#A4A6AE", "#050506"), 'zloty': ("#D4AF4A", "#2B220C")}
LIT_NAMES = [('', "bez koloru liturgicznego"), ('auto', "kolor okresu (z daty zestawu)"), ('fioletowy', "fioletowy"),
             ('bialy', "biały"), ('zielony', "zielony"), ('czerwony', "czerwony"), ('rozowy', "różowy"),
             ('niebieski', "niebieski (maryjny)"), ('zloty', "złoty (uroczystości)"), ('czarny', "czarny (żałobny)")]
LIT_DATE = [None]                              # data zestawu (dla „kolor okresu”); None = dziś
LIT_OVERRIDE = ['auto']                        # kolor dla wszystkich slajdów (Pokaz → Kolor liturgiczny); None = z pieśni
LIT_LEVEL = ['akcent']                         # akcent = delikatna kreska; ramka = ramka ze złotą linią; tlo = + tło w kolorze
LIT_LEVELS = [('akcent', "delikatna kreska (domyślnie)"), ('ramka', "ramka ze złotą linią"),
              ('tlo', "ramka i tło w kolorze liturgicznym")]


def lit_color_key(name):
    if name != 'auto':
        return name if name in LIT_COLORS else ''
    try:
        import modul_widoki
        th = modul_widoki.liturgical_theme(LIT_DATE[0])
    except Exception:
        return ''
    return {'fiolet': 'fioletowy', 'biel_zloto': 'bialy', 'zielony': 'zielony', 'czerwony': 'czerwony',
            'rozowy': 'rozowy'}.get(th, '')

# =====================================================================
# 1. TEKST: normalizacja, rozbiór pieśni, przygotowanie bloków
# =====================================================================

_FOLD = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")


def fold(text):
    """Do wyszukiwania: małe litery, bez polskich znaków i interpunkcji."""
    t = (text or "").translate(_FOLD).lower()
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def sanitize_name(name):
    name = name.translate(_FOLD).replace(' ', '_')
    return re.sub(r'[^a-zA-Z0-9_\-]', '', name) or "piesn"


RE_REF = re.compile(r'^(?:ref(?:ren)?\s*\.?\s*:?|r\s*[.:])\s*(.*)$', re.I)
RE_NUM = re.compile(r'^(\d{1,2})\s*[.)]\s*(.*)$')
RE_META = re.compile(r'^(?:\(.*\)|\[[^\]]*(?::|sł\.|muz\.)[^\]]*\]|[\w.]{1,10}\s*(?:pol\.)?\s*:\s.*|(?:sł|muz|tekst|melodia|t|m)\.?\s*:.*)$', re.I)


def tidy_line(line):
    line = line.replace(' ', ' ').replace('\t', ' ')
    line = re.sub(r'([,;:!?])(?=[^\s\d,.;:!?»”"\)\]])', r'\1 ', line)   # "Usłysz,Panie" -> "Usłysz, Panie"
    return re.sub(r'\s{2,}', ' ', line).strip()


def clean_title(t):
    t = t.strip().strip('„”"“\'«»')
    t = re.sub(r'[„”"“«»]', '', t)
    t = re.sub(r'\s*[-–—]\s*tekst( pie[sś]ni)?\s*$', '', t, flags=re.I)
    t = t.strip().rstrip(',.;:').strip()
    if t.isupper() and len(t) > 3:
        t = t[:1] + t[1:].lower()
    return t


def parse_song_text(text, first_line_is_title=True, title=""):
    """Dzieli surowy tekst na: tytuł, refren, zwrotki (surowe), uwagi."""
    lines = [l.replace(' ', ' ').rstrip() for l in text.replace('\r\n', '\n').replace('\r', '\n').split('\n')]
    nonempty = [l for l in lines if l.strip()]
    # tekst "z Worda" z pustą linią po każdym akapicie -> puste linie nic nie znaczą
    blanks = sum(1 for i in range(1, len(lines)) if not lines[i].strip() and lines[i - 1].strip())
    if nonempty and blanks >= 0.7 * len(nonempty):
        lines = nonempty
    if first_line_is_title:
        while lines and not lines[0].strip():
            lines.pop(0)
        if lines:
            t = lines.pop(0)
            title = title or t
    title = clean_title(title)

    pre, notes, ref, verses = [], [], [], []
    cur = None          # 'ref' | 'verse' | 'skip'
    numbered = False
    for raw in lines:
        line = tidy_line(raw)
        if not line:
            if cur in ('ref', 'verse', 'skip'):
                cur = None
            if cur is None and pre and pre[-1] != "":
                pre.append("")
            continue
        m_ref, m_num = RE_REF.match(line), RE_NUM.match(line)
        if m_ref:
            rest = m_ref.group(1).strip()
            if not ref:
                if rest:
                    ref.append(rest)
                cur = 'ref'
            else:
                cur = 'skip'            # powtórzony refren / samo "Ref."
            continue
        if m_num:
            numbered = True
            verses.append([f"{int(m_num.group(1))}. {m_num.group(2).strip()}".strip()])
            cur = 'verse'
            continue
        if not ref and not verses and RE_META.match(line):
            notes.append(line)
            continue
        if cur == 'ref':
            ref.append(line)
        elif cur == 'verse':
            verses[-1].append(line)
        elif cur == 'skip':
            continue
        elif ref or verses:             # nowa, nienumerowana zwrotka
            verses.append([line])
            cur = 'verse'
        else:
            pre.append(line)

    pre_blocks = [b for b in "\n".join(pre).split("\n\n") if b.strip()]
    if not ref and not verses:
        verses = [b.split("\n") for b in pre_blocks]
    else:
        notes += [b.replace("\n", " ") for b in pre_blocks]

    # zwrotki zaczynające się tytułem części ([Ikos 1 – solo]) – bez automatycznych numerów
    titled = bool(verses) and all(v and re.fullmatch(r'\[[^\[\]]+\]', v[0].strip()) and AK.is_part_title(v[0].strip()[1:-1])
                                  for v in verses)
    ref_txt = "\n".join(ref).replace(" * ", "\n").replace("*", "").strip()
    zw_txt = "\n\n".join("\n".join(v) for v in verses).strip()
    if not title:
        title = clean_title((ref + [l for v in verses for l in v] + ["Bez tytułu"])[0])[:60]
    return {'title': title, 'refren': ref_txt, 'zwrotki_raw': zw_txt, 'uwagi': " | ".join(notes),
            'config': dict(DEFAULT_CFG, numeruj=numbered or (len(verses) > 1 and not titled))}


def clean_refren_text(text):
    return re.sub(r'^(?:ref(?:ren)?\s*\.?\s*:?|r\s*[.:])\s*', '', text.strip(), flags=re.I)


def smart_punctuate_lines(text_block):
    lines = [l.strip() for l in text_block.splitlines() if l.strip()]
    out = []
    for i, line in enumerate(lines):
        # tytuły części na końcu wiersza ([Ikos 1]) – interpunkcja przed nimi; wiersz z samym tytułem bez zmian
        m = re.match(r'^(.*?)((?:\s*\[[^\[\]]+\])*)$', line)
        core, tail = m.group(1).rstrip(), m.group(2)
        if tail and not all(AK.is_part_title(x) for x in re.findall(r'\[([^\]]+)\]', tail)):
            core, tail = line, ''
        if core and not core.endswith(('.', ',', ';', ':', '!', '?', '-', '–')) and not MS.TRAILING.search(core):
            core += '.' if i == len(lines) - 1 else ','
        out.append(core + tail)
    return out


def process_verses(raw_text, auto_punctuate=True, reflow=True):
    processed = re.sub(r'(?m)^(\d+\.)', r'\n\n\1', raw_text or "")
    blocks = [b.strip() for b in processed.replace('\r\n', '\n').split('\n\n') if b.strip()]
    result = []
    for block in blocks:
        lines = smart_punctuate_lines(block) if auto_punctuate else [l.strip() for l in block.splitlines() if l.strip()]
        result.append(" ".join(lines) if reflow else "\n".join(lines))
    return result


SONG_EXTRA_CFG = ('aranzacja',)                       # ustawienia pieśni spoza okna wyglądu slajdów


def preferred_arrangement(song):
    return ((song or {}).get('config') or {}).get('aranzacja') or ""


def song_cfg(song):
    cfg = dict(DEFAULT_CFG)
    cfg.update(song.get('config') or {})
    return cfg


def number_verse(v, n):
    """„1. ” przed zwrotką; gdy zwrotka zaczyna się stylem w osobnym wierszu ({podtytuł: …}) – numer za nim."""
    m = MS.MARK.match(v)
    st = MS.style_props(m.group(1)) if m else None
    if st and st.get('line') and not re.match(r'^\s*\d+\.', v[m.end():]):
        return v[:m.end()] + f" {n}. " + v[m.end():].lstrip()
    return f"{n}. {v}"


def song_slide_items(song):
    """Lista slajdów; slajd = lista (rodzaj, tekst), rodzaj: 'ref' lub 'verse'."""
    cfg = song_cfg(song)
    verses = process_verses(song.get('zwrotki_raw', ''), cfg['auto_interpunkcja'], cfg['reflow'])
    if cfg['numeruj']:
        verses = [v if re.match(r'^\d+\.', v) else number_verse(v, i + 1) for i, v in enumerate(verses)]
    ref = clean_refren_text(song.get('refren', ''))
    if not cfg.get('tytuly_czesci', True):           # tytuły części ([Kondakion]) wyłączone – usuń z tekstu slajdów
        verses = [AK.strip_part_titles(v) for v in verses]
        verses = [v for v in verses if v.strip()]
        ref = AK.strip_part_titles(ref)
    if ref:
        rl = smart_punctuate_lines(ref) if cfg['auto_interpunkcja'] else [l.strip() for l in ref.splitlines() if l.strip()]
        ref = " ".join(rl) if cfg['reflow'] else "\n".join(rl)
    n = max(1, int(cfg['zwrotek_na_slajd']))
    slides = []
    for i in range(0, len(verses), n):
        batch = [('verse', v) for v in verses[i:i + n]]
        with_ref = bool(ref) and (i == 0 or cfg['powtarzaj_refren'])
        if with_ref and cfg['refren_osobno']:
            slides += [[('ref', ref)], batch]
        elif with_ref:
            slides.append([('ref', ref)] + batch)
        else:
            slides.append(batch)
    if ref and (not verses or cfg['refren_na_koncu']):
        slides.append([('ref', ref)])
    return slides


# =====================================================================
# 2. UKŁAD SLAJDU (Qt) – dopasowanie czcionki, rysowanie
# =====================================================================

TITLE_SCALE = 0.5          # tytuł części względem wielkości słów
H_LOGICAL = 1080           # współrzędne logiczne slajdu; 1 px = 0,5 pt w PPTX


@dataclass
class Slide:
    items: list
    cfg: dict
    W: int = 1920
    H: int = H_LOGICAL
    px: int = 0
    doc: QTextDocument = None
    title: str = ""
    index_in_song: int = 0
    song_id: int = None

    @property
    def mx(self):
        return self.W * float(self.cfg.get('margines_x', 7)) / 100

    @property
    def my(self):
        return self.H * float(self.cfg.get('margines_y', 5)) / 100


def slide_dims(cfg):
    return (1440, H_LOGICAL) if cfg.get('format') == '4:3' else (1920, H_LOGICAL)


def make_doc(items, px, cfg, width):
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    font = QFont(cfg['font'])
    font.setPixelSize(max(1, int(px)))
    font.setBold(True)
    doc.setDefaultFont(font)
    opt = QTextOption(Qt.AlignHCenter)
    opt.setWrapMode(QTextOption.WordWrap)
    doc.setDefaultTextOption(opt)
    tfont = QFont(cfg['font'])                      # tytuł części: mniejsza, zwykła kursywa nad słowami
    tfont.setPixelSize(max(1, int(px * TITLE_SCALE)))
    tfont.setItalic(True)
    cur = QTextCursor(doc)
    first = True
    for i, (kind, text) in enumerate(items):
        color = QColor(cfg['kolor_refrenu'] if kind == 'ref' else cfg['kolor_tekstu'])
        blocks = AK.part_blocks(text) or [(False, "")]
        for j, (is_t, chunk) in enumerate(blocks):
            bf = QTextBlockFormat()
            bf.setAlignment(Qt.AlignHCenter)
            if is_t:
                bf.setTopMargin(px * 0.25 if j else 0)
                bf.setBottomMargin(px * 0.04)
            else:
                bf.setBottomMargin(px * 0.45 if j == len(blocks) - 1 and i < len(items) - 1 else 0)
            cf = QTextCharFormat()
            cf.setFont(tfont if is_t else font)
            c = QColor(color)
            if is_t:
                c.setAlpha(215)
            cf.setForeground(c)
            if first:
                cur.setBlockFormat(bf)
                cur.setBlockCharFormat(cf)
                first = False
            else:
                cur.insertBlock(bf, cf)
            if is_t:
                cur.insertText(" ".join(chunk.split()), cf)
            else:
                insert_marked(cur, chunk, cf, px)
    doc.setTextWidth(width)
    return doc


def style_char_format(base, st, px):
    """Format znaków fragmentu w stylu (akcent, uwaga, podtytuł, tłumaczenie…) na podstawie formatu wiersza."""
    cf = QTextCharFormat(base)
    f = QFont(base.font())
    if st.get('font'):
        f.setFamily(st['font'])
    size = int(st.get('size') or 100)
    if size != 100:
        f.setPixelSize(max(1, int(px * size / 100)))
    if st.get('bold') is not None:
        f.setBold(bool(st['bold']))
    if st.get('italic') is not None:
        f.setItalic(bool(st['italic']))
    if st.get('underline') is not None:
        f.setUnderline(bool(st['underline']))
    cf.setFont(f)
    if st.get('color') and QColor(st['color']).isValid():
        c = QColor(st['color'])
        c.setAlpha(base.foreground().color().alpha())
        cf.setForeground(c)
    return cf


def insert_marked(cur, text, cf, px):
    """Tekst wiersza ze znacznikami {styl: …} i „//” → fragmenty z własnym formatem; styl „osobny wiersz”
    zaczyna i kończy się łamaniem wiersza (U+2028 – w tym samym akapicie slajdu)."""
    if not MS.has_marks(text):
        cur.insertText(text.replace('\n', '\u2028'), cf)
        return
    at_start, pending = True, False
    for seg, key in MS.parse(text):
        st = MS.style_props(key) if key else None
        line = bool(st and st.get('line'))
        if line or pending:
            seg = seg.lstrip()
            if not seg:
                continue
            if not at_start:
                cur.insertText('\u2028', cf)
        if line:
            seg = seg.rstrip()
        cur.insertText(seg.replace('\n', '\u2028'), style_char_format(cf, st, px) if st else cf)
        at_start, pending = False, line


def fit_px(items, cfg, W, H):
    aw = W * (1 - 2 * float(cfg.get('margines_x', 7)) / 100)
    ah = H * (1 - 2 * float(cfg.get('margines_y', 5)) / 100)

    def fits(px):
        d = make_doc(items, px, cfg, aw)
        return d.size().height() <= ah and d.idealWidth() <= aw + 0.5

    lo, hi = 12, max(14, int(cfg['max_font']) * 2)
    if not fits(lo):
        return lo
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fits(mid):
            lo = mid
        else:
            hi = mid - 1
    return lo


def build_song_deck(song):
    cfg = song_cfg(song)
    W, H = slide_dims(cfg)
    all_items = song_slide_items(song)
    if not all_items:
        return [], 0
    if cfg.get('wersaliki'):                        # cały tekst slajdów WIELKIMI LITERAMI (tekst w bazie bez zmian)
        all_items = [[(k, AK.upper_keep_titles(t)) for k, t in it] for it in all_items]
    if cfg['auto_size']:
        sizes = [fit_px(it, cfg, W, H) for it in all_items]
        if cfg['jednolity_rozmiar']:
            sizes = [min(sizes)] * len(sizes)
        sizes = [max(8, math.floor(s * float(cfg['font_scale']))) for s in sizes]
    else:
        sizes = [int(cfg['font_size']) * 2] * len(all_items)
    deck = []
    for i, (items, px) in enumerate(zip(all_items, sizes)):
        s = Slide(items=items, cfg=cfg, W=W, H=H, px=px, title=song.get('title', ''), index_in_song=i,
                  song_id=song.get('id'))
        s.doc = make_doc(items, px, cfg, W - 2 * s.mx)
        deck.append(s)
    return deck, min(sizes) // 2


def blank_slide(cfg, title=""):
    W, H = slide_dims(cfg)
    return Slide(items=[], cfg=cfg, W=W, H=H, title=title)


def announcement_deck(fr, cfg_song):
    """Ogłoszenie (fragment tekstowy „na slajd”) → slajdy bez id pieśni (pilot liczy je jak przerwę)."""
    d, _ = build_song_deck({'title': frag_title(fr), 'refren': '', 'zwrotki_raw': fr.get('tekst', ''),
                            'config': dict(cfg_song.get('config') or {}, numeruj=False)})
    for sl in d:
        sl.song_id = None
    return d


def build_set_deck(songs, separator=True):
    """Slajdy zestawu. Pieśń z tekstem dnia – na rzutniku tylko refren (antyfona) z dnia;
    fragmenty tekstowe – tylko ogłoszenia („na slajd”), także te dołączone do pieśni (przed nią)."""
    deck = []
    first = True
    for song in songs:
        fr = song.get('_fragment')
        if fr:
            if fr.get('typ') == 'ogloszenie' and (fr.get('tekst') or '').strip():
                if separator and not first:
                    deck.append(blank_slide(song_cfg(song), "— przerwa —"))
                deck += announcement_deck(fr, song)
                first = False
            continue
        pre = []
        for fr2 in song_text_extras(song):
            if fr2.get('typ') == 'ogloszenie':
                pre += announcement_deck(fr2, song)
        dz = (song.get('_uwagi') or {}).get('dzien') or {}
        if has_day_text(dz) and (dz.get('refren') or '').strip():
            song = dict(song, refren=dz['refren'].strip(), zwrotki_raw='')
        d, _ = build_song_deck(song)
        if separator and not first:
            deck.append(blank_slide(song_cfg(song), "— przerwa —"))
        deck += pre + d
        first = False
    return deck


_BG_CACHE = {}
_BG_LIGHT = {}


def background_presets():
    """Zalecane kolory i marginesy dla teł (tla/tla.json, tworzy generuj_tla.py)."""
    try:
        with open(os.path.join(BG_DIR, "tla.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def is_light_color(c):
    c = QColor(c)
    return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue() > 140


def list_backgrounds():
    """Nazwy teł z folderu tla/ (bez sufiksu proporcji)."""
    names = set()
    if os.path.isdir(BG_DIR):
        for f in os.listdir(BG_DIR):
            base, ext = os.path.splitext(f)
            if ext.lower() in ('.jpg', '.jpeg', '.png'):
                names.add(re.sub(r'_(16x9|4x3)$', '', base))
    return sorted(names)


def resolve_background(name, W, H):
    """Ścieżka pliku tła dla danej proporcji (nazwa z folderu tla/ albo pełna ścieżka)."""
    if not name:
        return None
    if os.path.isabs(name) and os.path.exists(name):
        return name
    tag = '4x3' if abs(W / H - 4 / 3) < 0.05 else '16x9'
    for cand in (f"{name}_{tag}", name, f"{name}_16x9", f"{name}_4x3"):
        for ext in ('.jpg', '.jpeg', '.png'):
            path = os.path.join(BG_DIR, cand + ext)
            if os.path.exists(path):
                return path
    return None


def background_image(slide):
    path = resolve_background(slide.cfg.get('tlo', ''), slide.W, slide.H)
    if not path:
        return None
    img = _BG_CACHE.get(path)
    if img is None:
        img = QImage(path)
        if img.isNull():
            return None
        _BG_CACHE[path] = img
    return img


def background_is_light(slide):
    img = background_image(slide)
    if img is None:
        return is_light_color(slide.cfg['kolor_tla'])
    key = img.cacheKey()
    if key not in _BG_LIGHT:
        px = img.scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).pixelColor(0, 0)
        _BG_LIGHT[key] = is_light_color(px)
    return _BG_LIGHT[key]


def paint_background(p, slide, rect):
    p.fillRect(rect, QColor(slide.cfg['kolor_tla']))
    lit = lit_color_key(LIT_OVERRIDE[0] if LIT_OVERRIDE[0] is not None else slide.cfg.get('kolor_lit', ''))
    level = LIT_LEVEL[0]
    img = background_image(slide)
    if lit and level == 'tlo' and img is None and not is_light_color(slide.cfg['kolor_tla']):   # ciemne tło w kolorze
        from PySide6.QtGui import QLinearGradient
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        g.setColorAt(0.0, QColor(LIT_COLORS[lit][1]))
        g.setColorAt(1.0, QColor(LIT_COLORS[lit][1]).darker(170))
        p.fillRect(rect, g)
    if img is not None:
        # "cover": wypełnij cały slajd, przytnij nadmiar
        sc = max(rect.width() / img.width(), rect.height() / img.height())
        sw, sh = rect.width() / sc, rect.height() / sc
        src = QRectF((img.width() - sw) / 2, (img.height() - sh) / 2, sw, sh)
        p.drawImage(rect, img, src)
        dim = int(slide.cfg.get('przyciemnienie', 0))
        if dim > 0:                     # wyciszenie: ciemne tło przyciemniamy, jasne – rozjaśniamy
            veil = QColor('#f6eed9') if background_is_light(slide) else QColor(0, 0, 0)
            veil.setAlpha(int(255 * dim / 100))
            p.fillRect(rect, veil)
        if lit and level == 'tlo':                  # delikatny welon w kolorze liturgicznym na obrazie tła
            v = QColor(LIT_COLORS[lit][1])
            v.setAlpha(70)
            p.fillRect(rect, v)
    if lit and level == 'akcent':                   # delikatna kreska: cienkie obramowanie w kolorze liturgicznym
        col, h = QColor(LIT_COLORS[lit][0]), rect.height()
        col.setAlpha(210)
        ins = h * 0.03
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(col, max(1.2, h * 0.005)))
        p.drawRoundedRect(rect.adjusted(ins, ins, -ins, -ins), h * 0.01, h * 0.01)
        p.restore()
    elif lit:                                       # ramka w kolorze liturgicznym ze złotą linią
        col, h = QColor(LIT_COLORS[lit][0]), rect.height()
        bw = max(2.0, h * 0.018)
        ins = h * 0.022
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(col, bw))
        p.drawRect(rect.adjusted(ins, ins, -ins, -ins))
        p.setPen(QPen(QColor("#D4AF4A") if lit != 'zloty' else QColor("#FFF4D0"), max(1.0, h * 0.004)))
        gi = ins + bw * 0.9
        p.drawRect(rect.adjusted(gi, gi, -gi, -gi))
        p.restore()


def shadow_doc(slide, light=False):
    if getattr(slide, '_shadow', None) is None:
        d = slide.doc.clone()
        c = QTextCursor(d)
        c.select(QTextCursor.Document)
        cf = QTextCharFormat()
        cf.setForeground(QColor(250, 244, 228, 150) if light else QColor(0, 0, 0, 190))
        c.mergeCharFormat(cf)
        slide._shadow = d
    return slide._shadow


def paint_slide(p, slide, target, black=False, clean=False):
    """Rysuje slajd w prostokącie target (zachowuje proporcje, czarne pasy).
    black – cały ekran czarny; clean – samo tło bez tekstu."""
    for _ in paint_slide_steps(p, slide, target, black, clean):
        pass


def paint_slide_steps(p, slide, target, black=False, clean=False):
    """Jak paint_slide, ale krokami (generator): tło, każda warstwa cienia / poświaty, tekst. Pokaz rysuje tak
    następne slajdy zawczasu, po kawałku, w przerwach między zdarzeniami – rzutnik nie staje."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.fillRect(target, Qt.black)
    if slide is None or black:
        p.restore()
        return
    s = min(target.width() / slide.W, target.height() / slide.H)
    w, h = slide.W * s, slide.H * s
    x0, y0 = target.x() + (target.width() - w) / 2, target.y() + (target.height() - h) / 2
    paint_background(p, slide, QRectF(x0, y0, w, h))
    yield
    if slide.doc is not None and not clean:
        p.translate(x0, y0)
        p.scale(s, s)
        p.translate(slide.mx, (slide.H - slide.doc.size().height()) / 2)
        if slide.cfg.get('cien') and slide.cfg.get('tlo'):
            if is_light_color(slide.cfg['kolor_tekstu']):          # jasny tekst: cień w prawo-dół
                off = max(2.0, slide.px * 0.045)
                p.translate(off, off)
                shadow_doc(slide).drawContents(p)
                p.translate(-off, -off)
                yield
            # ciemny tekst: bez jasnej poświaty – była 8 dodatkowymi warstwami tekstu i zatrzymywała pokaz
        slide.doc.drawContents(p)
    p.restore()


def background_layer_file(slide, cache):
    """Tło (z przyciemnieniem) jako plik JPG – do PPTX."""
    path = resolve_background(slide.cfg.get('tlo', ''), slide.W, slide.H)
    if not path:
        return None
    key = (path, int(slide.cfg.get('przyciemnienie', 0)), slide.W, slide.H, slide.cfg['kolor_tla'])
    if key not in cache:
        img = QImage(slide.W, slide.H, QImage.Format_RGB32)
        p = QPainter(img)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        paint_background(p, slide, QRectF(0, 0, slide.W, slide.H))
        p.end()
        fd, out = tempfile.mkstemp(suffix='.jpg', prefix='spiewnik_tlo_')
        os.close(fd)
        img.save(out, 'JPG', 88)
        cache[key] = out
    return cache[key]


def slide_pixmap(slide, w=320):
    h = int(w * slide.H / slide.W)
    pm = QPixmap(w, h)
    pm.fill(Qt.black)
    p = QPainter(pm)
    paint_slide(p, slide, QRectF(0, 0, w, h))
    p.end()
    return pm


# =====================================================================
# 3. EKSPORT: PDF (Qt) i PPTX (python-pptx)
# =====================================================================

def export_pdf(deck, path):
    if not deck:
        raise ValueError("Brak slajdów do eksportu.")
    wr = QPdfWriter(path)
    wr.setResolution(150)
    wr.setTitle(deck[0].title)
    wr.setCreator(f"{APP_NAME} {VERSION}")

    def page_size(s):
        return QPageSize(QSizeF(280.0, 280.0 * s.H / s.W), QPageSize.Millimeter, "Slajd")

    wr.setPageSize(page_size(deck[0]))
    wr.setPageMargins(QMarginsF(0, 0, 0, 0))
    p = QPainter(wr)
    for i, s in enumerate(deck):
        if i:
            wr.setPageSize(page_size(s))
            wr.newPage()
        paint_slide(p, s, QRectF(0, 0, wr.width(), wr.height()))
    p.end()


def export_pptx(deck, path):
    try:
        from pptx import Presentation
        from pptx.util import Emu, Pt
        from pptx.dml.color import RGBColor
        from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
    except ImportError:
        raise RuntimeError("Eksport PPTX wymaga pakietu python-pptx:\n  pip install python-pptx")
    if not deck:
        raise ValueError("Brak slajdów do eksportu.")
    K = 6350                                    # EMU na piksel logiczny (1080 px = 7,5 cala)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(deck[0].W * K), Emu(deck[0].H * K)
    layout = prs.slide_layouts[6]
    rgb = lambda c: RGBColor.from_string(QColor(c).name()[1:].upper())
    bg_cache = {}
    for s in deck:
        sl = prs.slides.add_slide(layout)
        sl.background.fill.solid()
        sl.background.fill.fore_color.rgb = rgb(s.cfg['kolor_tla'])
        bg = background_layer_file(s, bg_cache)
        if bg:
            sl.shapes.add_picture(bg, 0, 0, prs.slide_width, prs.slide_height)
        if s.title:
            sl.notes_slide.notes_text_frame.text = s.title
        if not s.items:
            continue
        sx = deck[0].W / s.W                        # inna proporcja niż prezentacja -> skala w poziomie
        mx = s.mx * sx
        tb = sl.shapes.add_textbox(Emu(int(mx * K)), Emu(int(s.my * K)),
                                   Emu(int((deck[0].W - 2 * mx) * K)), Emu(int((s.H - 2 * s.my) * K)))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        pt = s.px * 0.5 * 0.97                     # mały zapas na różnice w renderowaniu
        first = True
        for j, (kind, text) in enumerate(s.items):
            blocks = AK.part_blocks(text) or [(False, "")]
            for bi, (is_t, chunk) in enumerate(blocks):
                par = tf.paragraphs[0] if first else tf.add_paragraph()
                first = False
                par.alignment = PP_ALIGN.CENTER
                if is_t:
                    if bi:
                        par.space_before = Pt(pt * 0.25)
                elif bi == len(blocks) - 1 and j < len(s.items) - 1:
                    par.space_after = Pt(pt * 0.45)
                base_col = s.cfg['kolor_refrenu'] if kind == 'ref' else s.cfg['kolor_tekstu']
                if is_t:
                    runs = [(" ".join(chunk.split()), None)]
                else:                                   # style w tekście: fragmenty; „//” i osobne wiersze – łamanie
                    runs = []
                    for seg, key in (MS.parse(chunk) if MS.has_marks(chunk) else [(chunk, None)]):
                        st = MS.style_props(key) if key else None
                        if st and st.get('line'):
                            if runs:
                                runs.append(("\n", None))
                            runs += [(seg.strip(), st), ("\n", None)]
                        else:
                            if runs and runs[-1][0] == "\n":
                                seg = seg.lstrip()
                            runs.append((seg, st))
                    while runs and runs[-1][0] == "\n":
                        runs.pop()
                for seg, st in runs:
                    for li, line in enumerate(seg.split('\n')):
                        if li:
                            par.add_line_break()
                        if not line:
                            continue
                        r = par.add_run()
                        r.text = line
                        st_ = st or {}
                        r.font.size = Pt((pt * TITLE_SCALE if is_t else pt) * int(st_.get('size') or 100) / 100)
                        r.font.bold = (not is_t) if st_.get('bold') is None else bool(st_['bold'])
                        r.font.italic = is_t if st_.get('italic') is None else bool(st_['italic'])
                        if st_.get('underline'):
                            r.font.underline = True
                        r.font.name = st_.get('font') or s.cfg['font']
                        r.font.color.rgb = rgb(st_['color'] if st_.get('color') and QColor(st_['color']).isValid()
                                               else base_col)
    prs.save(path)
    for f in bg_cache.values():
        try:
            os.remove(f)
        except OSError:
            pass


def export_docx(songs, path, title=None, font_pt=14, subtitle=None):
    """Dokument przyjazny czytnikom ekranu i monitorom brajlowskim:
    prawdziwe nagłówki (nawigacja klawiszem H), język polski, bez tabel, obrazów, kolorów
    i pustych akapitów; wersy zachowane jak w oryginale, refren wyraźnie oznaczony."""
    try:
        from docx import Document
        from docx.shared import Pt
        from docx.oxml.ns import qn
        from docx.oxml import OxmlElement
    except ImportError:
        raise RuntimeError("Eksport DOCX wymaga pakietu python-docx:\n  pip install python-docx")
    if not songs:
        raise ValueError("Brak pieśni do eksportu.")
    doc = Document()
    title = title or songs[0].get('title', 'Śpiewnik')
    cp = doc.core_properties
    cp.title, cp.language, cp.author = title, 'pl-PL', APP_NAME
    cp.subject = "Teksty pieśni"

    def set_lang(style):
        rpr = style.element.get_or_add_rPr()
        lang = rpr.find(qn('w:lang'))
        if lang is None:
            lang = OxmlElement('w:lang')
            rpr.append(lang)
        for a in ('w:val', 'w:eastAsia', 'w:bidi'):
            lang.set(qn(a), 'pl-PL')

    for name in ('Normal', 'Title', 'Heading 1', 'Heading 2'):
        st = doc.styles[name]
        set_lang(st)
        st.font.name = 'Arial'
        st.font.color.rgb = None
    doc.styles['Normal'].font.size = Pt(font_pt)
    doc.styles['Normal'].paragraph_format.space_after = Pt(font_pt * 0.8)
    doc.styles['Heading 1'].font.size = Pt(font_pt + 6)
    doc.styles['Title'].font.size = Pt(font_pt + 10)
    # ustawienia domyślne dokumentu (docDefaults) też po polsku
    rpr_def = doc.styles.element.find(qn('w:docDefaults'))
    if rpr_def is not None:
        rpr = rpr_def.find(qn('w:rPrDefault'))
        if rpr is not None and rpr.find(qn('w:rPr')) is not None:
            r = rpr.find(qn('w:rPr'))
            lang = r.find(qn('w:lang'))
            if lang is None:
                lang = OxmlElement('w:lang')
                r.append(lang)
            lang.set(qn('w:val'), 'pl-PL')

    def lines_par(label, lines):
        par = doc.add_paragraph()
        if label:
            run = par.add_run(label)
            run.bold = True
            par.add_run().add_break()
        for i, line in enumerate(lines):
            if i:
                par.add_run().add_break()
            par.add_run(line)
        return par

    multi = len(songs) > 1
    if multi:
        doc.add_heading(title, level=0)
        if subtitle:
            doc.add_paragraph(subtitle)
        doc.add_paragraph(f"Liczba pieśni: {len(songs)}. Każda pieśń zaczyna się nagłówkiem pierwszego poziomu.")
    for k, song in enumerate(songs):
        part = f"{song['_czesc']}: " if song.get('_czesc') and song['_czesc'] != FREE_PART else ""
        h = doc.add_heading(f"{k + 1}. {part}{song.get('title', '')}" if multi else song.get('title', ''), level=1)
        if multi and k > 0:
            h.paragraph_format.page_break_before = True
        meta = [x for x in (song.get('kategoria', ''), song.get('uwagi', '')) if x]
        if meta:
            doc.add_paragraph(" • ".join(meta))
        cfg = song_cfg(song)
        ref = clean_refren_text(song.get('refren', ''))
        ref_lines = [l.strip() for l in ref.splitlines() if l.strip()]
        if ref_lines:
            lines_par("Refren:", ref_lines)
        verses = process_verses(song.get('zwrotki_raw', ''), auto_punctuate=False, reflow=False)
        for i, v in enumerate(verses):
            vl = v.split('\n')
            m = re.match(r'^(\d+)\.\s*(.*)$', vl[0])
            if m:
                label, vl[0] = f"Zwrotka {m.group(1)}:", m.group(2)
            else:
                label = f"Zwrotka {i + 1}:" if len(verses) > 1 else None
            lines_par(label, [l for l in vl if l.strip()])
            if ref_lines and cfg.get('powtarzaj_refren') and i < len(verses) - 1:
                doc.add_paragraph("(Refren)")
    doc.save(path)


# ---------------------------------------------------------------------
# Mszalik z pieśniami dla niewidomych (DOCX / TXT / HTML)
# ---------------------------------------------------------------------
MASS_ORDER = [('part', "Przed mszą"), ('part', "Wejście"), ('lit', 'ant_wej'), ('part', "Kyrie"), ('part', "Gloria"),
              ('lit', 'kolekta'), ('lit', 'czyt1'), ('part', "Psalm"), ('lit', 'psalm'), ('lit', 'czyt2'),
              ('lit', 'sekwencja'), ('part', "Alleluja"), ('lit', 'aklamacja'), ('lit', 'ewangelia'),
              ('part', "Ofiarowanie"), ('lit', 'dary'), ('lit', 'prefacja'), ('part', "Sanctus"), ('part', "Agnus Dei"),
              ('lit', 'ant_kom'), ('part', "Komunia"), ('part', "Uwielbienie"), ('lit', 'po_kom'),
              ('part', "Wyjście"), ('part', "Po mszy")]
PART_LABEL = {"Psalm": "Psalm responsoryjny – melodia", "Alleluja": "Aklamacja przed Ewangelią – melodia"}


def _ui(text):
    """Napis w języku interfejsu (dla plików z eksportu: etykiety „Refren”, „Zwrotka”)."""
    try:
        import modul_i18n
        return modul_i18n.tr(text) or text
    except Exception:
        return text


def _ui_t(template, **kw):
    """Wzorzec z miejscami {a}, {b}… w języku interfejsu, z podstawionymi wartościami."""
    try:
        import modul_i18n
        t = modul_i18n.tr_template(template) or template
    except Exception:
        t = template
    for k, v in kw.items():
        t = t.replace("{" + k + "}", str(v))
    return t


def song_blocks(song):
    """Bloki tekstu do eksportów (DOCX, TXT, HTML, śpiewnik PDF, pilot) – bez znaczników stylów; „//” dzieli wiersze."""
    return [(label, MS.plain_lines(lines)) for label, lines in _song_blocks(song)]


def _song_blocks(song):
    """Pieśń → [(etykieta, [wersy])]: refren, zwrotki, przypomnienia „(Refren)”.
    Pieśń z zestawu z tekstem dnia (antyfona, psalm, aklamacja) – tekst dnia zamiast zwykłego tekstu pieśni;
    fragment tekstowy zestawu – jego akapity; fragmenty przy pieśni – na końcu."""
    if song.get('_fragment'):
        return frag_blocks(song['_fragment'])
    dz = (song.get('_uwagi') or {}).get('dzien') or {}
    if has_day_text(dz):
        out = [(None, [day_heading(dz)])] + day_blocks(dz)
        for fr in song_text_extras(song):
            out += [(frag_label(fr) + ":", lines) for _, lines in frag_blocks(fr)]
        return out
    out = []
    cfg = song_cfg(song)
    ref = clean_refren_text(song.get('refren', ''))
    ref_lines = [l.strip() for l in ref.splitlines() if l.strip()]
    if ref_lines:
        out.append((_ui("Refren:"), ref_lines))
    verses = process_verses(song.get('zwrotki_raw', ''), auto_punctuate=False, reflow=False)
    for i, v in enumerate(verses):
        vl = v.split('\n')
        m = re.match(r'^(\d+)\.\s*(.*)$', vl[0])
        if m:
            label, vl[0] = _ui(f"Zwrotka {m.group(1)}:"), m.group(2)
        else:
            label = _ui(f"Zwrotka {i + 1}:") if len(verses) > 1 else None
        out.append((label, [l for l in vl if l.strip()]))
        if ref_lines and cfg.get('powtarzaj_refren') and i < len(verses) - 1:
            out.append((None, [_ui("(Refren)")]))
    for fr in song_text_extras(song):
        out += [(frag_label(fr) + ":", lines) for _, lines in frag_blocks(fr)]
    return out


def export_songbook_pdf(songs, path, title="Śpiewnik", scores_fn=None, font_pt=13, subtitle="", progress=None):
    """Śpiewnik PDF: spis treści, potem każda pieśń – tekst (refren, zwrotki) i jej nuty (PDF).
    songs – słowniki pieśni; scores_fn(song) → [(nazwa, bajty PDF)]. Zakładki PDF prowadzą do pieśni."""
    import io
    from pypdf import PdfReader, PdfWriter
    from PySide6.QtGui import QPageLayout
    from PySide6.QtCore import QBuffer, QIODevice

    def render(html):
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        pw = QPdfWriter(buf)
        pw.setPageSize(QPageSize(QPageSize.A4))
        pw.setPageMargins(QMarginsF(18, 16, 18, 16), QPageLayout.Millimeter)
        pw.setResolution(72)                    # 1 piksel = 1 punkt – rozmiar czcionki jak w punktach
        pw.setTitle(title)
        pw.setCreator(f"{APP_NAME} {VERSION}")
        doc = QTextDocument()
        f = QFont("DejaVu Sans")
        f.setPointSizeF(font_pt)
        doc.setDefaultFont(f)
        doc.setHtml(html)
        doc.setPageSize(QSizeF(pw.width(), pw.height()))     # własny podział na strony – bez numerów od 1
        doc.print_(pw)
        buf.close()
        return bytes(buf.data())

    esc = H.escape
    parts = []                                  # [(tytuł, [PdfReader…])]
    for n, song in enumerate(songs, 1):
        if progress and not progress(n - 1, len(songs), song.get('title', '')):
            return None
        meta = " · ".join(dict.fromkeys(x for x in (
            song.get('_czesc') if song.get('_czesc') not in (None, FREE_PART) else '',
            song.get('spiewnik', ''), song.get('kategoria', '')) if x))
        fr = song.get('_fragment')
        h = [f"<h2>{n}. {esc(frag_label(fr) if fr else song.get('title', ''))}</h2>"]
        if meta:
            h.append(f"<p style='color:#666'><i>{esc(meta)}</i></p>")
        for label, lines in song_blocks(song):
            body = "<br>".join(AK.lyric_line_html(l, esc, AK.QT_TITLE) for l in lines)
            if label == "Refren:":
                h.append(f"<p style='margin-left:18px'><b>Ref.</b><br><i>{body}</i></p>")
            else:
                h.append(f"<p>{('<b>' + esc(label) + '</b><br>') if label else ''}{body}</p>")
        text = PdfReader(io.BytesIO(render("".join(h))))
        readers = []
        for _, data in (scores_fn(song) if scores_fn and not fr else []):
            try:
                readers.append(PdfReader(io.BytesIO(data)))
            except Exception:
                pass
        # tekst dnia do melodii (antyfona, psalm, aklamacja) – zaraz po nutach; zwykła pieśń – tekst przed nutami
        after = bool(readers) and has_day_text((song.get('_uwagi') or {}).get('dzien'))
        readers = readers + [text] if after else [text] + readers
        parts.append((f"{n}. {frag_label(fr) if fr else song.get('title', '')}", readers))

    def toc(starts):
        rows = "".join(f"<tr><td>{esc(t)}</td><td align='right'>{p_}</td></tr>" for (t, _), p_ in zip(parts, starts))
        return render(f"<h1>{esc(title)}</h1>" + (f"<p><i>{esc(subtitle)}</i></p>" if subtitle else "") +
                      f"<table width='100%' cellpadding='3'>{rows}</table>"
                      f"<p style='color:#888;font-size:small'>{esc(APP_NAME)} – {esc(APP_MOTTO)}</p>")
    lens = [sum(len(r.pages) for r in rd) for _, rd in parts]
    toc_len = len(PdfReader(io.BytesIO(toc([999] * len(parts)))).pages)
    starts, p_ = [], toc_len + 1
    for L in lens:
        starts.append(p_)
        p_ += L
    wr = PdfWriter()
    wr.append(PdfReader(io.BytesIO(toc(starts))))
    for (t, readers), st in zip(parts, starts):
        for r in readers:
            wr.append(r)
        wr.add_outline_item(t, st - 1)
    wr.add_metadata({"/Title": title, "/Creator": f"{APP_NAME} {VERSION}"})
    with open(path, "wb") as f:
        wr.write(f)
    return path


def _with_audio(song):
    """Bloki pieśni + lista nagrań do nauki (jeśli powstały)."""
    out = [('p', lab, lines) for lab, lines in song_blocks(song)]
    if song.get('_nagrania'):
        out.append(('p', "Nagrania do nauki (folder „nagrania”):", list(song['_nagrania'])))
    return out


def mass_program(entries, liturgy=None, title="Msza święta", subtitle="", lit_mode='full'):
    """entries: [(część, pieśń)]; liturgy: wynik modul_liturgia.fetch*; lit_mode: 'full' | 'short' | 'none'.
    → [('h', poziom, tekst) | ('p', etykieta, [wersy])] w kolejności Mszy."""
    import modul_liturgia as ml
    by_part = {}
    for part, song in entries:
        by_part.setdefault(part, []).append(song)
    secs = (liturgy or {}).get('sekcje', {}) if lit_mode != 'none' else {}
    out = [('h', 0, title)]
    if subtitle:
        out.append(('p', None, [subtitle]))
    if all(p in (FREE_PART, None) for p, _ in entries):      # bez okazji albo jedna pieśń – zwykła lista
        if len(entries) == 1:
            song = entries[0][1]
            meta = [x for x in (song.get('kategoria', ''), song.get('uwagi', '')) if x]
            if meta:
                out.append(('p', None, [" • ".join(meta)]))
            out += _with_audio(song)
            return out
        out.append(('p', None, [f"Liczba utworów: {len(entries)}. Każdy utwór zaczyna się nagłówkiem drugiego poziomu "
                                "– klawisz H przechodzi do następnego."]))
        for k, (_, song) in enumerate(entries, 1):
            out.append(('h', 2, f"{k}. {frag_label(song['_fragment']) if song.get('_fragment') else song.get('title', '')}"))
            out += _with_audio(song)
        return out
    out.append(('p', None, ["Części Mszy są nagłówkami drugiego poziomu, pieśni i teksty liturgii – trzeciego. "
                            "Klawisz H przechodzi do następnego nagłówka."]))
    for kind, key in MASS_ORDER:
        if kind == 'part':
            songs = by_part.get(key, [])
            if not songs:
                continue
            out.append(('h', 2, PART_LABEL.get(key, key)))
            for song in songs:
                if song.get('_fragment'):
                    out.append(('h', 3, frag_label(song['_fragment'])))
                else:
                    out.append(('h', 3, ("Pieśń: " if key not in ORDINARY else "") + song.get('title', '')))
                out += _with_audio(song)
        else:
            s = secs.get(key)
            if not s:
                continue
            name = ml.SECTION_NAMES.get(key, key)
            out.append(('h', 2 if key in ('czyt1', 'czyt2', 'ewangelia', 'kolekta', 'dary', 'prefacja', 'po_kom', 'sekwencja')
                        else 3, name + (f" ({s['sigla']})" if s.get('sigla') else "")))
            lines = [l for l in s['tekst'].split("\n") if l.strip()]
            if lit_mode == 'short' and key in ('czyt1', 'czyt2', 'ewangelia', 'prefacja'):
                lines = lines[:2] + (["(…)"] if len(lines) > 2 else [])
            if key == 'psalm' and s.get('refren'):
                out.append(('p', "Refren:", [s['refren']]))
                lines = [l for l in lines if l.strip() != s['refren'].strip() and not l.lower().startswith('refren')]
            out.append(('p', None, lines))
    if liturgy and lit_mode != 'none' and secs:
        out.append(('p', None, [f"Teksty liturgiczne: {liturgy.get('url', '')} (Lekcjonarz i Mszał – Pallottinum)."]))
    return out


def export_program(program, path, fmt, font_pt=14):
    """Zapis mszalika: 'docx' (nagłówki, język polski), 'txt' (UTF-8, dla notatników brajlowskich), 'html'."""
    title = program[0][2] if program and program[0][0] == 'h' else "Msza"
    if fmt == 'txt':
        out = []
        for item in program:
            if item[0] == 'h':
                lvl, t = item[1], item[2]
                out += (["", t.upper(), ""] if lvl == 0 else ["", f"== {t} ==", ""] if lvl == 2 else ["", f"-- {t}", ""])
            else:
                lab, lines = item[1], item[2]
                if lab:
                    out.append(lab)
                out += lines
                out.append("")
        txt = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"
        with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
            f.write(txt)
        return
    if fmt == 'html':
        import html as H
        body, toc, n = [], [], 0
        for item in program:
            if item[0] == 'h':
                lvl, t = item[1], item[2]
                tag = 'h1' if lvl == 0 else f'h{lvl}'
                if lvl == 2:
                    n += 1
                    toc.append(f'<li><a href="#c{n}">{H.escape(t)}</a></li>')
                    body.append(f'<{tag} id="c{n}">{H.escape(t)}</{tag}>')
                else:
                    body.append(f'<{tag}>{H.escape(t)}</{tag}>')
            else:
                lab, lines = item[1], item[2]
                inner = "<br>\n".join(H.escape(l) for l in lines)
                body.append(f"<p>{'<strong>' + H.escape(lab) + '</strong><br>' if lab else ''}{inner}</p>")
        if toc:
            body.insert(1, '<nav aria-label="Części Mszy"><h2>Spis części</h2><ul>' + "".join(toc) + '</ul></nav>')
        page = (f'<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" '
                f'content="width=device-width, initial-scale=1"><title>{H.escape(title)}</title>'
                f'<style>body{{font-family:Arial,sans-serif;font-size:{font_pt + 4}px;line-height:1.5;max-width:46em;'
                f'margin:auto;padding:1em}}h2{{margin-top:2em}}</style></head><body><main>'
                + "\n".join(body) + "</main></body></html>")
        with open(path, 'w', encoding='utf-8') as f:
            f.write(page)
        return
    # DOCX
    from docx import Document
    from docx.shared import Pt
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    doc = Document()
    cp = doc.core_properties
    cp.title, cp.language, cp.author, cp.subject = title, 'pl-PL', APP_NAME, "Msza święta – teksty"
    for name in ('Normal', 'Title', 'Heading 1', 'Heading 2', 'Heading 3'):
        st = doc.styles[name]
        rpr = st.element.get_or_add_rPr()
        lang = rpr.find(qn('w:lang'))
        if lang is None:
            lang = OxmlElement('w:lang')
            rpr.append(lang)
        for a in ('w:val', 'w:eastAsia', 'w:bidi'):
            lang.set(qn(a), 'pl-PL')
        st.font.name = 'Arial'
        st.font.color.rgb = None
    doc.styles['Normal'].font.size = Pt(font_pt)
    doc.styles['Normal'].paragraph_format.space_after = Pt(font_pt * 0.8)
    doc.styles['Heading 2'].font.size = Pt(font_pt + 6)
    doc.styles['Heading 3'].font.size = Pt(font_pt + 3)
    doc.styles['Title'].font.size = Pt(font_pt + 10)
    for item in program:
        if item[0] == 'h':
            doc.add_heading(item[2], level=item[1])
        else:
            lab, lines = item[1], item[2]
            par = doc.add_paragraph()
            if lab:
                r = par.add_run(lab)
                r.bold = True
                par.add_run().add_break()
            for i, line in enumerate(lines):
                if i:
                    par.add_run().add_break()
                par.add_run(line)
    doc.save(path)


# =====================================================================
# 4. IMPORT: pliki i strony WWW
# =====================================================================

def _local(tag):
    return tag.rsplit('}', 1)[-1]


def read_docx(path):
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read('word/document.xml'))
    paras = []
    for p in root.iter():
        if _local(p.tag) != 'p':
            continue
        parts = []
        for el in p.iter():
            t = _local(el.tag)
            if t == 't':
                parts.append(el.text or '')
            elif t in ('br', 'cr'):
                parts.append('\n')
            elif t == 'tab':
                parts.append(' ')
        paras.append(''.join(parts))
    return '\n'.join(paras)


def read_odt(path):
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read('content.xml'))

    def walk(el):
        out = [el.text or '']
        for ch in el:
            t = _local(ch.tag)
            if t == 'line-break':
                out.append('\n')
            elif t == 'tab':
                out.append(' ')
            elif t == 's':
                out.append(' ' * int(ch.get('{urn:oasis:names:tc:opendocument:xmlns:text:1.0}c', '1')))
            else:
                out.append(walk(ch))
            out.append(ch.tail or '')
        return ''.join(out)

    return '\n'.join(walk(el) for el in root.iter() if _local(el.tag) in ('p', 'h'))


def read_pdf(path):
    try:
        from pypdf import PdfReader
        return '\n\n'.join((pg.extract_text() or '') for pg in PdfReader(path).pages)
    except ImportError:
        pass
    try:
        from PySide6.QtPdf import QPdfDocument
        d = QPdfDocument()
        d.load(path)
        return '\n\n'.join(d.getAllText(i).text() for i in range(d.pageCount()))
    except ImportError:
        raise RuntimeError("Import PDF wymaga pakietu pypdf:\n  pip install pypdf")


class _HTMLText(HTMLParser):
    BLOCK = {'p', 'div', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'pre', 'section', 'main',
             'article', 'blockquote', 'ul', 'ol', 'table', 'header', 'footer', 'nav', 'td', 'body', 'span'}
    SKIP = {'script', 'style', 'noscript', 'svg', 'head', 'template', 'iframe', 'nav', 'footer', 'button', 'form'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = [{'tag': '#root', 'parts': [], 'br': 0}]
        self.skip, self.title, self.h1, self._in = 0, "", "", None
        self.candidates = []            # (liczba <br>, tekst) – elementy z łamanymi wierszami

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag in ('title', 'h1'):
            self._in = tag
        if self.skip:
            return
        if tag == 'br':
            self.stack[-1]['parts'].append('\n')
            self.stack[-1]['br'] += 1
        elif tag in self.BLOCK:
            self.stack.append({'tag': tag, 'parts': [], 'br': 0})

    def handle_endtag(self, tag):
        if tag == self._in:
            self._in = None
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip or tag not in self.BLOCK or not any(e['tag'] == tag for e in self.stack[1:]):
            return
        while True:
            e = self.stack.pop()
            text = ''.join(e['parts'])
            if e['br'] >= 3 and e['tag'] != 'span':
                self.candidates.append((e['br'], _norm_html_text(text)))
            sep = '' if e['tag'] == 'span' else '\n'
            self.stack[-1]['parts'].append(sep + text + sep)
            if e['tag'] == tag:
                break

    def handle_data(self, data):
        if self._in == 'title':
            self.title += data
        elif self._in == 'h1' and not self.h1:
            self.h1 = data.strip()
        if not self.skip:
            self.stack[-1]['parts'].append(re.sub(r'[ \t\r\n]+', ' ', data))


def _norm_html_text(text):
    lines = [l.strip() for l in text.split('\n')]
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


_last_html_candidate = [None]


def html_to_text(html):
    p = _HTMLText()
    p.feed(html)
    while len(p.stack) > 1:
        p.handle_endtag(p.stack[-1]['tag'])
    text = _norm_html_text(''.join(p.stack[0]['parts']))
    title = (p.h1 or p.title).strip()
    title = re.split(r'\s+[|–—-]\s+', title)[0] if title else ""
    best = max(p.candidates, default=None, key=lambda c: c[0])
    _last_html_candidate[0] = best[1] if best else None
    return text, title


def best_lyrics_range(text):
    """Zgaduje fragment z tekstem pieśni: najdłuższy ciąg krótkich wersów. Zwraca (start, koniec) znaków."""
    cand = _last_html_candidate[0]
    if cand and cand in text:
        a = text.index(cand)
        return a, a + len(cand)
    lines = text.split('\n')
    pos, offs = 0, []
    for l in lines:
        offs.append(pos)
        pos += len(l) + 1
    best, best_score, start, score, blanks, last = (0, len(text)), 0, None, 0, 0, None
    for i, l in enumerate(lines + ['x' * 999]):
        words = len(l.split())
        if not l.strip():
            blanks += 1
            if blanks >= 3 and start is not None:
                if score > best_score:
                    best, best_score = (offs[start], offs[last] + len(lines[last])), score
                start, score = None, 0
            continue
        blanks = 0
        if len(l) <= 160 and words >= 1:
            if start is None:
                start = i
            last = i
            score += 1 if 2 <= words <= 25 else 0
        else:
            if start is not None and score > best_score:
                best, best_score = (offs[start], offs[last] + len(lines[last])), score
            start, score = None, 0
    return best


def fetch_url(url, timeout=20):
    if not re.match(r'^https?://', url):
        url = 'https://' + url
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (LiberCanticorum/0.15.1)'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        cs = r.headers.get_content_charset()
    if not cs:
        m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', raw[:4000], re.I)
        cs = m.group(1).decode() if m else 'utf-8'
    try:
        return raw.decode(cs, errors='replace')
    except LookupError:
        return raw.decode('utf-8', errors='replace')


def read_any(path):
    """Zwraca (tekst, podpowiedź_tytułu, czy_pierwsza_linia_to_tytuł)."""
    ext = os.path.splitext(path)[1].lower()
    import modul_slowa_z_nut as sn
    if ext in sn.SCORE_LYRICS_EXT:                      # słowa spod nut (MuseScore, MusicXML, MIDI)
        return sn.song_to_text(sn.lyrics_from_file(path)), "", True
    if ext == '.pdf':                                   # PDF z nutami → słowa spod pięciolinii
        try:
            song = sn.read_score_pdf(path)
        except Exception:
            song = None
        if song and (song['zwrotki'] or song['refren']):
            return sn.song_to_text(song), "", True
    if ext == '.docx':
        return read_docx(path), "", True
    if ext == '.odt':
        return read_odt(path), "", True
    if ext == '.pdf':
        return read_pdf(path), "", True
    if ext in ('.html', '.htm'):
        with open(path, 'rb') as f:
            raw = f.read()
        text, title = html_to_text(raw.decode('utf-8', errors='replace'))
        return text, title, False
    for enc in ('utf-8-sig', 'cp1250', 'latin-2'):
        try:
            with open(path, encoding=enc) as f:
                return f.read(), "", True
        except UnicodeDecodeError:
            continue
    raise RuntimeError("Nie rozpoznano kodowania pliku.")


# =====================================================================
# 5. BAZA PIEŚNI (SQLite)
# =====================================================================

def norm_tags(text):
    """'Adwent,  Komunia ;kanon' -> 'adwent, komunia, kanon' (bez duplikatów)."""
    out = []
    for t in re.split(r'[,;#\n]+', text or ''):
        t = re.sub(r'\s+', ' ', t).strip().lower()
        if t and t not in out:
            out.append(t)
    return ", ".join(out)


def title_key(t):
    """Tytuł do porównań: bez nawiasów („(Psalm 62)”), interpunkcji i ogonków."""
    return fold(re.sub(r"\(.*?\)|\[.*?\]", " ", t or ""))


def first_line_key(refren, zwrotki):
    """Pierwszy wiersz tekstu (1. zwrotki, a gdy jej brak – refrenu) do porównań."""
    for txt in (zwrotki, refren):
        for line in (txt or "").splitlines():
            line = re.sub(r"^\s*(\d{1,2}\.|ref(ren)?\.?:?|r\.:?)\s*", "", line, flags=re.I)
            if line.strip():
                return fold(line)[:60]
    return ""


def text_key(refren, zwrotki):
    t = re.sub(r"(?m)^\s*(\d{1,2}\.|ref(ren)?\.?:?)\s*", "", f"{refren or ''}\n{zwrotki or ''}", flags=re.I)
    return fold(t)


def text_similarity(a, b):
    import difflib
    if not a and not b:
        return 1.0
    return difflib.SequenceMatcher(None, a.split(), b.split(), autojunk=False).ratio()


def merge_song_fields(dst, src):
    """Uzupełnia pieśń dst danymi z src (bez tekstu): kategoria, tagi, uwagi, nagrania, źródło."""
    if not dst.get('kategoria') and src.get('kategoria'):
        dst['kategoria'] = src['kategoria']
    dst['tagi'] = norm_tags(", ".join(x for x in (dst.get('tagi', ''), src.get('tagi', '')) if x))
    notes = [n.strip() for n in (dst.get('uwagi') or '').split(" | ") if n.strip()]
    for n in (src.get('uwagi') or '').split(" | "):
        if n.strip() and n.strip() not in notes:
            notes.append(n.strip())
    dst['uwagi'] = " | ".join(notes)
    yt = [l for l in (dst.get('youtube') or '').splitlines() if l.strip()]
    have = {l.split("\t")[0] for l in yt}
    yt += [l for l in (src.get('youtube') or '').splitlines() if l.strip() and l.split("\t")[0] not in have]
    dst['youtube'] = "\n".join(yt)
    if not (dst.get('akordy') or '').strip() and (src.get('akordy') or '').strip():
        dst['akordy'] = src['akordy']
    if src.get('spiewnik') and src['spiewnik'] not in (dst.get('spiewnik') or ''):
        dst['spiewnik'] = "; ".join(x for x in (dst.get('spiewnik') or '', src['spiewnik']) if x)
    src_z = src.get('zrodlo') or ''
    if src_z and src_z not in (dst.get('zrodlo') or ''):
        dst['zrodlo'] = "; ".join(x for x in (dst.get('zrodlo') or '', src_z) if x)
    return dst


class SongDB:
    COLUMNS = {'kategoria': 'TEXT', 'youtube': 'TEXT', 'akordy': 'TEXT', 'spiewnik': 'TEXT'}

    def __init__(self, path):
        self.path = path
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.execute("""CREATE TABLE IF NOT EXISTS songs(
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, refren TEXT, zwrotki TEXT, uwagi TEXT,
            tagi TEXT, zrodlo TEXT, config TEXT, created TEXT, modified TEXT, search TEXT, search_title TEXT)""")
        have = {r['name'] for r in self.con.execute("PRAGMA table_info(songs)")}
        for col, typ in self.COLUMNS.items():          # migracja starszych baz
            if col not in have:
                self.con.execute(f"ALTER TABLE songs ADD COLUMN {col} {typ}")
        if 'spiewnik' not in have:                      # źródło (śpiewnik) – odgadnij z adresu / pliku importu
            for r in self.con.execute("SELECT id, zrodlo FROM songs WHERE COALESCE(zrodlo, '') <> ''").fetchall():
                g = guess_spiewnik(r['zrodlo'])
                if g:
                    self.con.execute("UPDATE songs SET spiewnik=? WHERE id=?", (g, r['id']))
        self.con.execute("""CREATE TABLE IF NOT EXISTS attachments(
            id INTEGER PRIMARY KEY, song_id INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
            name TEXT, kind TEXT, data BLOB, added TEXT)""")
        self.con.execute("""CREATE TABLE IF NOT EXISTS derived(
            att_id INTEGER PRIMARY KEY REFERENCES attachments(id) ON DELETE CASCADE, pdf BLOB, mid BLOB, made TEXT)""")
        if 'pos' not in {r['name'] for r in self.con.execute("PRAGMA table_info(derived)")}:
            self.con.execute("ALTER TABLE derived ADD COLUMN pos BLOB")     # pozycje nut (.spos) – kursor w nutach
        if 'xml' not in {r['name'] for r in self.con.execute("PRAGMA table_info(derived)")}:
            self.con.execute("ALTER TABLE derived ADD COLUMN xml BLOB")     # MusicXML z pliku MuseScore – na telefon
        # zapisane zestawy na Mszę (z danymi: dzień, godzina, miejsce, okres) i pobrana liturgia dnia
        self.con.execute("""CREATE TABLE IF NOT EXISTS zestawy(
            id INTEGER PRIMARY KEY, nazwa TEXT, data TEXT, dane TEXT, zmieniony TEXT)""")
        self.con.execute("""CREATE TABLE IF NOT EXISTS liturgia(
            data TEXT PRIMARY KEY, zrodlo TEXT, dane TEXT, pobrano TEXT)""")
        # inne wersje tekstu tej samej pieśni (z innego śpiewnika, inne tłumaczenie, dawny tekst)
        self.con.execute("""CREATE TABLE IF NOT EXISTS wersje(
            id INTEGER PRIMARY KEY, song_id INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
            nazwa TEXT, refren TEXT, zwrotki TEXT, uwagi TEXT, zrodlo TEXT, dodano TEXT)""")
        # pary pieśni oznaczone „to nie duplikaty”
        self.con.execute("CREATE TABLE IF NOT EXISTS nie_duplikaty(a INTEGER, b INTEGER, PRIMARY KEY(a, b))")
        # opis załącznika: wersja / aranżacja (np. „Melodia z akordami”, „Chór SATB”, „Śpiewnik oazowy 2026, s. 5”)
        if 'opis' not in {r['name'] for r in self.con.execute("PRAGMA table_info(attachments)")}:
            self.con.execute("ALTER TABLE attachments ADD COLUMN opis TEXT")
        self.con.commit()

    # ---- zestawy na Mszę
    def sets(self):
        return [dict(r) for r in self.con.execute("SELECT id, nazwa, data FROM zestawy ORDER BY data DESC, id DESC")]

    def get_set(self, zid):
        r = self.con.execute("SELECT * FROM zestawy WHERE id=?", (zid,)).fetchone()
        return dict(r, dane=json.loads(r['dane'] or '{}')) if r else None

    def save_set(self, zid, nazwa, data, dane):
        now = datetime.datetime.now().isoformat(timespec='seconds')
        js = json.dumps(dane, ensure_ascii=False)
        if zid:
            self.con.execute("UPDATE zestawy SET nazwa=?, data=?, dane=?, zmieniony=? WHERE id=?", (nazwa, data, js, now, zid))
        else:
            zid = self.con.execute("INSERT INTO zestawy(nazwa, data, dane, zmieniony) VALUES (?,?,?,?)",
                                   (nazwa, data, js, now)).lastrowid
        self.con.commit()
        return zid

    def delete_set(self, zid):
        self.con.execute("DELETE FROM zestawy WHERE id=?", (zid,))
        self.con.commit()

    # ---- liturgia dnia (pamięć podręczna – działa potem bez internetu)
    def get_liturgy(self, data):
        r = self.con.execute("SELECT dane FROM liturgia WHERE data=?", (data,)).fetchone()
        return json.loads(r['dane']) if r else None

    def set_liturgy(self, data, lit):
        self.con.execute("INSERT OR REPLACE INTO liturgia(data, zrodlo, dane, pobrano) VALUES (?,?,?,?)",
                         (data, lit.get('zrodlo', ''), json.dumps(lit, ensure_ascii=False),
                          datetime.datetime.now().isoformat(timespec='seconds')))
        self.con.commit()

    @staticmethod
    def _row(r):
        return {'id': r['id'], 'title': r['title'], 'refren': r['refren'] or '', 'zwrotki_raw': r['zwrotki'] or '',
                'uwagi': r['uwagi'] or '', 'tagi': r['tagi'] or '', 'zrodlo': r['zrodlo'] or '',
                'kategoria': r['kategoria'] or '', 'youtube': r['youtube'] or '',
                'akordy': (r['akordy'] if 'akordy' in r.keys() else '') or '',
                'spiewnik': (r['spiewnik'] if 'spiewnik' in r.keys() else '') or '',
                'config': json.loads(r['config'] or '{}')}

    def get(self, sid):
        r = self.con.execute("SELECT * FROM songs WHERE id=?", (sid,)).fetchone()
        return self._row(r) if r else None

    def save(self, song):
        now = datetime.datetime.now().isoformat(timespec='seconds')
        song['tagi'] = norm_tags(song.get('tagi', ''))
        extra = ""
        if song.get('id'):                               # wersje tekstu też są przeszukiwane
            extra = " ".join(f"{v['nazwa']} {v['refren']} {v['zwrotki']}" for v in self.versions(song['id']))
        search = fold(" ".join([song.get('title', ''), MS.unwrap(song.get('refren', '')).replace("//", " "),
                                MS.unwrap(song.get('zwrotki_raw', '')).replace("//", " "),
                                song.get('tagi', ''), song.get('uwagi', ''), song.get('kategoria', ''),
                                song.get('spiewnik', ''), extra]))
        vals = (song.get('title') or 'Bez tytułu', song.get('refren', ''), song.get('zwrotki_raw', ''),
                song.get('uwagi', ''), song.get('tagi', ''), song.get('zrodlo', ''),
                json.dumps(song.get('config', {}), ensure_ascii=False), now, search, fold(song.get('title', '')),
                song.get('kategoria', ''), song.get('youtube', ''), song.get('akordy', ''),
                (song.get('spiewnik') or guess_spiewnik(song.get('zrodlo', '')) if not song.get('id') else
                 song.get('spiewnik', '')).strip())
        if song.get('id'):
            self.con.execute("""UPDATE songs SET title=?, refren=?, zwrotki=?, uwagi=?, tagi=?, zrodlo=?, config=?,
                                modified=?, search=?, search_title=?, kategoria=?, youtube=?, akordy=?, spiewnik=?
                                WHERE id=?""", vals + (song['id'],))
        else:
            cur = self.con.execute("""INSERT INTO songs(title, refren, zwrotki, uwagi, tagi, zrodlo, config, modified,
                                      search, search_title, kategoria, youtube, akordy, spiewnik, created)
                                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", vals + (now,))
            song['spiewnik'] = vals[13]
            song['id'] = cur.lastrowid
        self.con.commit()
        return song['id']

    def set_youtube(self, sid, text):
        self.con.execute("UPDATE songs SET youtube=? WHERE id=?", (text, sid))
        self.con.commit()

    def delete(self, sid):
        self.con.execute("DELETE FROM derived WHERE att_id IN (SELECT id FROM attachments WHERE song_id=?)", (sid,))
        self.con.execute("DELETE FROM attachments WHERE song_id=?", (sid,))
        self.con.execute("DELETE FROM songs WHERE id=?", (sid,))
        self.con.commit()

    def search(self, query="", category=None, tag=None, source=None):
        words = fold(query).split()
        sql = "SELECT id, title, tagi, kategoria, refren, zwrotki, spiewnik FROM songs"
        cond, args = [], []
        if source is not None:
            cond.append("COALESCE(spiewnik, '') = ?")
            args.append(source)
        for w in words:
            cond.append("search LIKE ?")
            args.append(f"%{w}%")
        if category is not None:
            cond.append("COALESCE(kategoria, '') = ?")
            args.append(category)
        if cond:
            sql += " WHERE " + " AND ".join(cond)
        rows = self.con.execute(sql, args).fetchall()
        if tag:
            rows = [r for r in rows if tag in [t.strip() for t in (r['tagi'] or '').split(',')]]
        ft = fold(query)

        def rank(r):
            st = fold(r['title'])
            return (0 if ft and st.startswith(ft) else 1 if ft and all(w in st for w in words) else 2, st)

        return sorted(rows, key=rank)

    def sources(self):
        """[(źródło – śpiewnik, liczba)] – używane w bazie."""
        return [(r[0] or '', r[1]) for r in self.con.execute(
            "SELECT COALESCE(spiewnik, ''), COUNT(*) FROM songs GROUP BY COALESCE(spiewnik, '') ORDER BY 1")]

    def categories(self):
        """[(kategoria, liczba)] – używane w bazie."""
        return [(r[0] or '', r[1]) for r in self.con.execute(
            "SELECT COALESCE(kategoria, ''), COUNT(*) FROM songs GROUP BY COALESCE(kategoria, '') ORDER BY 1")]

    def tags(self):
        counts = {}
        for (t,) in self.con.execute("SELECT tagi FROM songs WHERE tagi <> ''"):
            for x in t.split(','):
                x = x.strip()
                if x:
                    counts[x] = counts.get(x, 0) + 1
        return sorted(counts.items())

    def find_by_title(self, title):
        r = self.con.execute("SELECT id FROM songs WHERE search_title=?", (fold(title),)).fetchone()
        return r['id'] if r else None

    def count(self):
        return self.con.execute("SELECT COUNT(*) FROM songs").fetchone()[0]

    # --- załączniki (nuty PDF, MuseScore, MusicXML, MIDI, nagrania) ---
    def add_attachment(self, sid, path):
        ext = os.path.splitext(path)[1].lower()
        with open(path, 'rb') as f:
            data = f.read()
        cur = self.con.execute("INSERT INTO attachments(song_id, name, kind, data, added) VALUES (?,?,?,?,?)",
                               (sid, os.path.basename(path), ATTACH_KINDS.get(ext, 'Plik'), data,
                                datetime.datetime.now().isoformat(timespec='seconds')))
        self.con.commit()
        return cur.lastrowid

    def add_attachment_bytes(self, sid, name, data, opis=""):
        ext = os.path.splitext(name)[1].lower()
        cur = self.con.execute("INSERT INTO attachments(song_id, name, kind, data, added, opis) VALUES (?,?,?,?,?,?)",
                               (sid, name, ATTACH_KINDS.get(ext, 'Plik'), data,
                                datetime.datetime.now().isoformat(timespec='seconds'), opis))
        self.con.commit()
        return cur.lastrowid

    def attachments(self, sid):
        return self.con.execute("SELECT id, name, kind, length(data) AS size, COALESCE(opis, '') AS opis "
                                "FROM attachments WHERE song_id=? ORDER BY kind, opis, name", (sid,)).fetchall()

    def set_attachment_desc(self, aid, opis):
        self.con.execute("UPDATE attachments SET opis=? WHERE id=?", (opis.strip(), aid))
        self.con.commit()

    def attachment(self, aid):
        return self.con.execute("SELECT * FROM attachments WHERE id=?", (aid,)).fetchone()

    def replace_attachment_data(self, aid, data):
        """Nowa treść załącznika (np. poprawiona melodia); pliki pochodne do przeliczenia."""
        self.con.execute("UPDATE attachments SET data=?, added=? WHERE id=?",
                         (data, datetime.datetime.now().isoformat(timespec='seconds'), aid))
        self.con.execute("DELETE FROM derived WHERE att_id=?", (aid,))
        self.con.commit()

    def get_derived(self, aid):
        return self.con.execute("SELECT pdf, mid, pos, xml FROM derived WHERE att_id=?", (aid,)).fetchone()

    def set_derived(self, aid, pdf, mid, pos=None):
        """PDF, MIDI i pozycje nut; zapisany wcześniej MusicXML zostaje (nie zależy od widoczności partii)."""
        self.con.execute("INSERT INTO derived(att_id, pdf, mid, pos, made) VALUES (?,?,?,?,?) "
                         "ON CONFLICT(att_id) DO UPDATE SET pdf=excluded.pdf, mid=excluded.mid, pos=excluded.pos, "
                         "made=excluded.made",
                         (aid, pdf, mid, pos, datetime.datetime.now().isoformat(timespec='seconds')))
        self.con.commit()

    def set_derived_xml(self, aid, xml):
        """MusicXML przeliczony z pliku MuseScore (nuty z akordami i zwrotkami w aplikacji na telefon)."""
        self.con.execute("INSERT INTO derived(att_id, xml, made) VALUES (?,?,?) "
                         "ON CONFLICT(att_id) DO UPDATE SET xml=excluded.xml",
                         (aid, xml, datetime.datetime.now().isoformat(timespec='seconds')))
        self.con.commit()

    def delete_attachment(self, aid):
        self.con.execute("DELETE FROM derived WHERE att_id=?", (aid,))
        self.con.execute("DELETE FROM attachments WHERE id=?", (aid,))
        self.con.commit()

    def attachment_counts(self):
        return dict(self.con.execute("SELECT song_id, COUNT(*) FROM attachments GROUP BY song_id").fetchall())

    # ---- cofanie zmian: kopia bazy przed każdą większą zmianą (import, łączenie, usuwanie)
    UNDO_KEEP = 8

    def undo_dir(self):
        d = os.path.join(os.path.dirname(os.path.abspath(self.path)), ".cofnij_" +
                         os.path.splitext(os.path.basename(self.path))[0])
        os.makedirs(d, exist_ok=True)
        return d

    def snapshot(self, label):
        """Kopia całej bazy (spójna – przez mechanizm kopii SQLite) z opisem operacji. Zwraca ścieżkę."""
        try:
            self.con.commit()
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            path = os.path.join(self.undo_dir(), f"{stamp}.db")
            dst = sqlite3.connect(path)
            with dst:
                self.con.backup(dst)
            dst.close()
            with open(path[:-3] + ".txt", "w", encoding="utf-8") as f:
                f.write(label)
            snaps = self.snapshots()
            for old in snaps[self.UNDO_KEEP:]:
                for ext in (".db", ".txt"):
                    try:
                        os.remove(old['path'][:-3] + ext)
                    except OSError:
                        pass
            return path
        except Exception:
            return None

    def snapshots(self):
        """[{'path', 'opis', 'kiedy'}] od najnowszej."""
        out = []
        try:
            d = self.undo_dir()
            for f in sorted(os.listdir(d), reverse=True):
                if f.endswith(".db"):
                    p = os.path.join(d, f)
                    try:
                        opis = open(p[:-3] + ".txt", encoding="utf-8").read().strip()
                    except OSError:
                        opis = "zmiana"
                    kiedy = datetime.datetime.fromtimestamp(os.path.getmtime(p))
                    out.append({'path': p, 'opis': opis, 'kiedy': kiedy})
        except OSError:
            pass
        return out

    def restore(self, path):
        """Przywraca bazę z kopii (stan sprzed operacji). Bieżący stan zapisuje jako kopię – można wrócić."""
        tmp = path + ".przywracanie"
        shutil.copyfile(path, tmp)                     # kopia nie zniknie przy porządkowaniu starych kopii
        self.snapshot("Stan przed cofnięciem (można do niego wrócić)")
        src = sqlite3.connect(tmp)
        try:
            src.backup(self.con)
        finally:
            src.close()
            try:
                os.remove(tmp)
            except OSError:
                pass
        self.con.commit()
        for ext in (".db", ".txt"):
            try:
                os.remove(path[:-3] + ext)
            except OSError:
                pass

    # ---- wersje tekstu
    def versions(self, sid):
        return [dict(r) for r in self.con.execute("SELECT * FROM wersje WHERE song_id=? ORDER BY id", (sid,))]

    def get_version(self, vid):
        r = self.con.execute("SELECT * FROM wersje WHERE id=?", (vid,)).fetchone()
        return dict(r) if r else None

    def add_version(self, sid, nazwa, refren, zwrotki, uwagi="", zrodlo=""):
        """Dodaje wersję tekstu – chyba że taka (prawie taka sama) już jest przy pieśni. Zwraca id albo None."""
        main = self.get(sid)
        new = text_key(refren, zwrotki)
        if main and text_similarity(text_key(main['refren'], main['zwrotki_raw']), new) >= 0.97:
            return None
        for v in self.versions(sid):
            if text_similarity(text_key(v['refren'], v['zwrotki']), new) >= 0.97:
                return None
        cur = self.con.execute("INSERT INTO wersje(song_id, nazwa, refren, zwrotki, uwagi, zrodlo, dodano) "
                               "VALUES (?,?,?,?,?,?,?)", (sid, nazwa or "Wersja", refren or "", zwrotki or "", uwagi or "",
                                                          zrodlo or "", datetime.datetime.now().isoformat(timespec='seconds')))
        self.con.commit()
        self._reindex(sid)
        return cur.lastrowid

    def _reindex(self, sid):
        s = self.get(sid)
        if s:
            r = self.con.execute("SELECT modified FROM songs WHERE id=?", (sid,)).fetchone()
            self.save(s)
            self.con.execute("UPDATE songs SET modified=? WHERE id=?", (r['modified'], sid))
            self.con.commit()

    def rename_version(self, vid, nazwa):
        self.con.execute("UPDATE wersje SET nazwa=? WHERE id=?", (nazwa, vid))
        self.con.commit()

    def delete_version(self, vid):
        v = self.get_version(vid)
        self.con.execute("DELETE FROM wersje WHERE id=?", (vid,))
        self.con.commit()
        if v:
            self._reindex(v['song_id'])

    def use_version(self, vid, main_name="Poprzedni tekst główny"):
        """Wersja staje się tekstem głównym, a dotychczasowy tekst główny – wersją (nic nie ginie)."""
        v = self.get_version(vid)
        song = self.get(v['song_id']) if v else None
        if not song:
            return None
        self.con.execute("UPDATE wersje SET nazwa=?, refren=?, zwrotki=?, zrodlo=? WHERE id=?",
                         (main_name, song['refren'], song['zwrotki_raw'], song['zrodlo'], vid))
        song['refren'], song['zwrotki_raw'] = v['refren'] or '', v['zwrotki'] or ''
        if v.get('zrodlo'):
            song['zrodlo'] = v['zrodlo']
        self.save(song)
        return song

    # ---- podobne pieśni i łączenie
    def find_similar(self, title, refren="", zwrotki="", limit=5, exclude=None):
        """[(id, tytuł, podobieństwo 0–1, powód)] – ta sama pieśń pod podobnym tytułem albo z tym samym początkiem tekstu."""
        import difflib
        ft = title_key(title)
        first = first_line_key(refren, zwrotki)
        out = []
        for r in self.con.execute("SELECT id, title, refren, zwrotki FROM songs"):
            if r['id'] == exclude:
                continue
            ot = title_key(r['title'])
            ts = 1.0 if ft and ft == ot else difflib.SequenceMatcher(None, ft, ot).ratio() if ft and ot else 0
            if ts < 0.75 and ft and ot and (ot.startswith(ft) or ft.startswith(ot)) and min(len(ft), len(ot)) >= 12:
                ts = 0.85                                   # „Pokój wam” ~ „Pokój wam (piosenka roku)”
            of = first_line_key(r['refren'], r['zwrotki'])
            fs = difflib.SequenceMatcher(None, first, of).ratio() if first and of and len(first) > 10 else 0
            # tytuł jednej = pierwszy wiersz drugiej (tytuły często są incipitami)
            xs = max(difflib.SequenceMatcher(None, ft, of[:len(ft) + 5]).ratio() if len(ft) >= 10 and of else 0,
                     difflib.SequenceMatcher(None, ot, first[:len(ot) + 5]).ratio() if len(ot) >= 10 and first else 0)
            score = max(ts, 0.95 * fs, 0.9 * xs)
            if score >= 0.78:
                why = "ten sam tytuł" if ts == 1 else "podobny tytuł" if score == ts else "ten sam początek tekstu"
                out.append((r['id'], r['title'], round(score, 2), why))
        out.sort(key=lambda x: -x[2])
        return out[:limit]

    def not_duplicates(self, ids):
        ids = sorted(set(ids))
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                self.con.execute("INSERT OR IGNORE INTO nie_duplikaty(a, b) VALUES (?, ?)", (a, b))
        self.con.commit()

    def duplicate_groups(self, progress=None):
        """Grupy prawdopodobnych duplikatów: [{'ids': [...], 'same': bool, 'why': str}].
        Kandydaci: ten sam tytuł (bez nawiasów, interpunkcji, ogonków), ten sam początek tekstu,
        tytuł jednej = pierwszy wiersz drugiej, bardzo podobny tytuł (literówki)."""
        import difflib
        rows = self.con.execute("SELECT id, title, refren, zwrotki FROM songs").fetchall()
        info = {}
        buckets = {}
        for r in rows:
            tk, fk = title_key(r['title']), first_line_key(r['refren'], r['zwrotki'])
            info[r['id']] = (tk, fk, text_key(r['refren'], r['zwrotki']))
            for key in (("t", tk), ("f", fk[:40]) if len(fk) >= 12 else None, ("x", tk) if len(tk) >= 10 else None,
                        ("p", tk[:10]) if len(tk) >= 6 else None):
                if key and key[1]:
                    buckets.setdefault(key, []).append(r['id'])
            if len(fk) >= 10:
                buckets.setdefault(("x", fk[:len(tk)] if len(tk) >= 10 else fk[:20]), []).append(r['id'])
        ignored = {(a, b) for a, b in self.con.execute("SELECT a, b FROM nie_duplikaty")}
        parent = {}

        def find(x):
            while parent.get(x, x) != x:
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
        why = {}
        seen = set()
        blist = [v for v in buckets.values() if 1 < len(v) <= 60]
        for k, ids in enumerate(blist):
            if progress and k % 50 == 0:
                progress(k, len(blist))
            for i, a in enumerate(ids):
                for b in ids[i + 1:]:
                    pair = (min(a, b), max(a, b))
                    if pair in seen or pair in ignored or a == b:
                        continue
                    seen.add(pair)
                    (ta, fa, xa), (tb, fb, xb) = info[a], info[b]
                    reason = ""
                    if ta and ta == tb:
                        reason = "ten sam tytuł"
                    elif fa and len(fa) >= 12 and difflib.SequenceMatcher(None, fa, fb).ratio() >= 0.9:
                        reason = "ten sam początek tekstu"
                    elif len(ta) >= 10 and fb and difflib.SequenceMatcher(None, ta, fb[:len(ta) + 3]).ratio() >= 0.9 \
                            or len(tb) >= 10 and fa and difflib.SequenceMatcher(None, tb, fa[:len(tb) + 3]).ratio() >= 0.9:
                        reason = "tytuł = początek tekstu drugiej"
                    elif len(ta) >= 6 and difflib.SequenceMatcher(None, ta, tb).ratio() >= 0.9:
                        reason = "bardzo podobny tytuł"
                    if reason:
                        union(a, b)
                        why.setdefault(pair, reason)
        groups = {}
        for a, b in why:
            groups.setdefault(find(a), set()).update((a, b))
        out = []
        for ids in groups.values():
            ids = sorted(ids)
            clusters = []                              # pieśni z tym samym tekstem w grupie
            for i in ids:
                t = info[i][2]
                for c in clusters:
                    if t and text_similarity(info[c[0]][2], t) >= 0.97:
                        c.append(i)
                        break
                else:
                    clusters.append([i])
            same_sets = [c for c in clusters if len(c) > 1]
            reasons = sorted({w for (a, b), w in why.items() if a in ids})
            out.append({'ids': ids, 'same': len(same_sets) == 1 and len(same_sets[0]) == len(ids),
                        'same_sets': same_sets, 'why': ", ".join(reasons)})
        out.sort(key=lambda g: (not g['same'], self.get(g['ids'][0])['title'].lower()))
        return out

    def merge_songs(self, src_id, dst_id, version_name=""):
        """Pieśń src_id dołączana do dst_id: jej tekst (gdy inny) zostaje wersją, załączniki, nagrania, tagi
        i uwagi przechodzą do dst_id, zestawy wskazują na dst_id; src_id znika."""
        a, b = self.get(src_id), self.get(dst_id)
        if not a or not b or src_id == dst_id:
            return None
        merge_song_fields(b, a)
        if a['refren'] or a['zwrotki_raw']:
            if not (b['refren'] or b['zwrotki_raw']):
                b['refren'], b['zwrotki_raw'] = a['refren'], a['zwrotki_raw']
            else:
                self.add_version(dst_id, version_name or a['title'] + (f" ({a['zrodlo']})" if a['zrodlo'] else ""),
                                 a['refren'], a['zwrotki_raw'], a['uwagi'], a['zrodlo'])
        self.save(b)
        self.con.execute("UPDATE attachments SET song_id=?, opis=COALESCE(NULLIF(opis, ''), ?) WHERE song_id=?",
                         (dst_id, a['title'] if fold(a['title']) != fold(b['title']) else "", src_id))
        self.con.execute("UPDATE wersje SET song_id=? WHERE song_id=?", (dst_id, src_id))
        self.dedupe_attachments(dst_id)
        for r in self.con.execute("SELECT id, dane FROM zestawy").fetchall():
            d = json.loads(r['dane'] or '{}')
            ch = False
            for part, ids in (d.get('czesci') or {}).items():
                for k, x in enumerate(ids):
                    if x == src_id:
                        ids[k] = dst_id
                        ch = True
            if ch:
                self.con.execute("UPDATE zestawy SET dane=? WHERE id=?", (json.dumps(d, ensure_ascii=False), r['id']))
        self.con.execute("DELETE FROM songs WHERE id=?", (src_id,))
        self.con.commit()
        return b

    def dedupe_attachments(self, sid):
        """Usuwa powtórzone pliki (identyczna zawartość) przy pieśni – zostaje pierwszy, z opisem z dowolnej kopii."""
        seen = {}
        for r in self.con.execute("SELECT id, data, COALESCE(opis, '') AS opis FROM attachments WHERE song_id=? ORDER BY id",
                                  (sid,)).fetchall():
            key = bytes(r['data'] or b"")
            if key in seen:
                keep = seen[key]
                if r['opis']:
                    self.con.execute("UPDATE attachments SET opis=COALESCE(NULLIF(opis, ''), ?) WHERE id=?", (r['opis'], keep))
                self.con.execute("DELETE FROM derived WHERE att_id=?", (r['id'],))
                self.con.execute("DELETE FROM attachments WHERE id=?", (r['id'],))
            else:
                seen[key] = r['id']

    def merge_import(self, dst_id, new, version_name=""):
        """Pieśń z importu dołączana do istniejącej: uzupełnia puste pola, łączy tagi, uwagi i nagrania,
        a inny tekst zapisuje jako wersję. Zwraca opis tego, co się stało."""
        b = self.get(dst_id)
        merge_song_fields(b, new)
        what = []
        if new.get('refren') or new.get('zwrotki_raw'):
            if not (b['refren'] or b['zwrotki_raw']):
                b['refren'], b['zwrotki_raw'] = new.get('refren', ''), new.get('zwrotki_raw', '')
                what.append("tekst")
            else:
                vid = self.add_version(dst_id, version_name or new.get('zrodlo') or new.get('title'),
                                       new.get('refren', ''), new.get('zwrotki_raw', ''), new.get('uwagi', ''),
                                       new.get('zrodlo', ''))
                what.append("nowa wersja tekstu" if vid else "tekst bez zmian")
        self.save(b)
        return b, what

    def merge_from(self, path, progress=None):
        """Dołącza pieśni z innej bazy (np. poprzedniej instalacji) razem z nutami i podglądami.
        Pieśni o tym samym tytule są pomijane. Obsługuje bazy z wersji 7.0 (bez nowszych kolumn i tabel)."""
        src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        src.row_factory = sqlite3.Row
        tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        cols = {r['name'] for r in src.execute("PRAGMA table_info(songs)")}
        have = {r[0] for r in self.con.execute("SELECT search_title FROM songs")}
        rows = src.execute("SELECT * FROM songs ORDER BY id").fetchall()
        added, skipped, n_att = [], [], 0

        def copy_attachments(old_id, new_id):
            n = 0
            if 'attachments' not in tables:
                return 0
            present = {(a['name'], a['size']) for a in self.attachments(new_id)}
            dcols = {c['name'] for c in src.execute("PRAGMA table_info(derived)")} if 'derived' in tables else set()
            for a in src.execute("SELECT * FROM attachments WHERE song_id=?", (old_id,)).fetchall():
                if (a['name'], len(a['data'] or b'')) in present:
                    continue
                cur = self.con.execute("INSERT INTO attachments(song_id, name, kind, data, added) VALUES (?,?,?,?,?)",
                                       (new_id, a['name'], a['kind'], a['data'], a['added']))
                n += 1
                if dcols:
                    d = src.execute("SELECT * FROM derived WHERE att_id=?", (a['id'],)).fetchone()
                    if d:
                        self.con.execute("INSERT OR REPLACE INTO derived(att_id, pdf, mid, pos, made) VALUES (?,?,?,?,?)",
                                         (cur.lastrowid, d['pdf'], d['mid'], d['pos'] if 'pos' in dcols else None, d['made']))
            return n

        for k, r in enumerate(rows):
            if progress:
                progress(k, len(rows))
            if fold(r['title']) in have:
                # ta pieśń już jest – dołącz tylko brakujące nuty/nagrania i uzupełnij puste pola
                sid = self.find_by_title(r['title'])
                skipped.append(r['title'])
                if sid:
                    cur = self.get(sid)
                    changed = False
                    for key, col in (('kategoria', 'kategoria'), ('tagi', 'tagi'), ('youtube', 'youtube'),
                                     ('akordy', 'akordy')):
                        if col in cols and not cur.get(key) and r[col]:
                            cur[key] = r[col]
                            changed = True
                    if changed:
                        self.save(cur)
                    n_att += copy_attachments(r['id'], sid)
                continue
            song = {'title': r['title'], 'refren': r['refren'] or '', 'zwrotki_raw': r['zwrotki'] or '',
                    'uwagi': r['uwagi'] or '', 'tagi': r['tagi'] or '', 'zrodlo': r['zrodlo'] or '',
                    'kategoria': (r['kategoria'] or '') if 'kategoria' in cols else '',
                    'youtube': (r['youtube'] or '') if 'youtube' in cols else '',
                    'akordy': (r['akordy'] or '') if 'akordy' in cols else '',
                    'config': json.loads(r['config'] or '{}')}
            new_id = self.save(song)
            have.add(fold(song['title']))
            added.append(song['title'])
            n_att += copy_attachments(r['id'], new_id)
        self.con.commit()
        src.close()
        return added, skipped, n_att


def song_from_json_v6(path):
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    if not isinstance(d, dict) or 'title' not in d:
        return None
    return {'title': d.get('title') or 'Bez tytułu', 'refren': d.get('refren', ''), 'zwrotki_raw': d.get('zwrotki_raw', ''),
            'uwagi': d.get('uwagi', ''), 'tagi': d.get('tagi', ''), 'zrodlo': os.path.basename(path),
            'kategoria': d.get('kategoria', ''),
            'config': dict(DEFAULT_CFG, **(d.get('config') or {}))}


def import_file_to_song(path):
    if path.lower().endswith('.json'):
        s = song_from_json_v6(path)
        if not s:
            raise RuntimeError("To nie jest plik pieśni z wersji 6.x")
        return s
    text, title_hint, first_is_title = read_any(path)
    if not first_is_title:
        a, b = best_lyrics_range(text)
        text = text[a:b]
    s = parse_song_text(text, first_is_title, title_hint)
    s['zrodlo'] = os.path.basename(path)
    return s


# =====================================================================
# 6. INTERFEJS
# =====================================================================

class SlideView(QWidget):
    """Podgląd slajdu (i płótno pokazu)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.slide, self.black, self.clean = None, False, False
        self.setMinimumSize(320, 180)

    def set_slide(self, s):
        self.slide = s
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        paint_slide(p, self.slide, QRectF(self.rect()), self.black, self.clean)
        p.end()


# ---------------------------------------------------------------- klawisze i mysz w czasie pokazu
SHOW_ACTIONS = [
    ('next', "Następny slajd", "Right, Down, Space, PgDown, Return, Enter, N"),
    ('prev', "Poprzedni slajd", "Left, Up, PgUp, Backspace, P"),
    ('next_song', "Następna pieśń (pokaz zestawu)", "Ctrl+Right, Ctrl+PgDown"),
    ('prev_song', "Poprzednia pieśń (pokaz zestawu)", "Ctrl+Left, Ctrl+PgUp"),
    ('first', "Pierwszy slajd", "Home"),
    ('last', "Ostatni slajd", "End"),
    ('black', "Czarny ekran – wł./wył.", "B, ., W"),
    ('clean', "Czyste tło bez tekstu – wł./wył.", "C"),
    ('end', "Zakończ pokaz", "Esc, Q"),
]
SHOW_MOUSE = {'left': 'next', 'right': 'prev', 'wheel': True, 'preview': True}


def show_keymap(settings):
    """{QKeySequence → akcja} z ustawień (klawisze_pokazu), z domyślnymi dla brakujących akcji."""
    try:
        saved = json.loads(settings.value("show_keys", "{}") or "{}")
    except Exception:
        saved = {}
    out = {}
    for key, _, default in SHOW_ACTIONS:
        for part in (saved.get(key, default) or "").split(","):
            seq = QKeySequence(part.strip())
            if not seq.isEmpty():
                out.setdefault(seq.toString(), key)
    return out


def show_mouse(settings):
    try:
        return dict(SHOW_MOUSE, **json.loads(settings.value("show_mouse", "{}") or "{}"))
    except Exception:
        return dict(SHOW_MOUSE)


def key_event_seq(e):
    mods = e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier | Qt.MetaModifier)
    k = e.key()
    if k in (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta):
        return ""
    try:
        return QKeySequence(QKeyCombination(mods, Qt.Key(k))).toString()   # bez KeypadModifier (strzałki w Windows)
    except Exception:
        return QKeySequence(k).toString()


class ShowKeysDialog(QDialog):
    """Ustawienia → Klawisze i mysz w pokazie: kilka klawiszy na akcję (np. pilot do prezentacji wysyła PgDown/PgUp)."""

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Klawisze i mysz w pokazie")
        lay = QVBoxLayout(self)
        info = QLabel("Klawisze działają w czasie pokazu w całym programie (także gdy rzutnik jest na drugim ekranie, "
                      "a pracujesz na laptopie) – oprócz pól do pisania. Kilka klawiszy oddziel przecinkami. "
                      "Pilot do prezentacji zwykle wysyła PgDown / PgUp, B i F5 / Esc.")
        info.setWordWrap(True)
        lay.addWidget(info)
        try:
            saved = json.loads(settings.value("show_keys", "{}") or "{}")
        except Exception:
            saved = {}
        g = QGridLayout()
        self.edits = {}
        for r, (key, label, default) in enumerate(SHOW_ACTIONS):
            e = QLineEdit(saved.get(key, default))
            e.setPlaceholderText(default)
            e.setMinimumWidth(260)
            rec = QPushButton("⌨ Naciśnij…")
            rec.setToolTip("Dopisz klawisz, naciskając go")
            rec.clicked.connect(lambda _=False, e=e: self._record(e))
            self.edits[key] = e
            g.addWidget(QLabel(label + ":"), r, 0)
            g.addWidget(e, r, 1)
            g.addWidget(rec, r, 2)
        lay.addLayout(g)
        m = show_mouse(settings)
        gm = QGroupBox("Mysz i gładzik")
        fm = QFormLayout(gm)
        opts = [("Następny slajd", 'next'), ("Poprzedni slajd", 'prev'), ("Nic", '')]
        self.left, self.right = QComboBox(), QComboBox()
        for cb, cur in ((self.left, m['left']), (self.right, m['right'])):
            for t, v in opts:
                cb.addItem(t, v)
            cb.setCurrentIndex(max(0, cb.findData(cur)))
        fm.addRow("Kliknięcie / stuknięcie w gładzik:", self.left)
        fm.addRow("Prawy przycisk (stuknięcie dwoma palcami):", self.right)
        self.wheel = QCheckBox("Kółko myszy / przewijanie dwoma palcami zmienia slajd")
        self.wheel.setChecked(bool(m['wheel']))
        fm.addRow(self.wheel)
        self.preview = QCheckBox("Kliknięcie w podgląd slajdu w oknie programu też przełącza pokaz")
        self.preview.setChecked(bool(m['preview']))
        fm.addRow(self.preview)
        lay.addWidget(gm)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.RestoreDefaults)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.RestoreDefaults).setText("Przywróć domyślne")
        bb.button(QDialogButtonBox.RestoreDefaults).clicked.connect(self._defaults)
        lay.addWidget(bb)

    def _record(self, edit):
        d = QDialog(self)
        d.setWindowTitle("Naciśnij klawisz")
        l = QVBoxLayout(d)
        l.addWidget(QLabel("Naciśnij klawisz (albo przycisk pilota do prezentacji)…"))
        got = {}

        def kp(e):
            seq = key_event_seq(e)
            if seq:
                got['k'] = seq
                d.accept()
        d.keyPressEvent = kp
        d.resize(360, 90)
        if d.exec() and got.get('k'):
            cur = [x.strip() for x in edit.text().split(",") if x.strip()]
            if got['k'] not in cur:
                edit.setText(", ".join(cur + [got['k']]))

    def _defaults(self):
        for key, _, default in SHOW_ACTIONS:
            self.edits[key].setText(default)
        self.left.setCurrentIndex(self.left.findData('next'))
        self.right.setCurrentIndex(self.right.findData('prev'))
        self.wheel.setChecked(True)
        self.preview.setChecked(True)

    def _save(self):
        self.settings.setValue("show_keys", json.dumps({k: e.text().strip() for k, e in self.edits.items()}))
        self.settings.setValue("show_mouse", json.dumps({'left': self.left.currentData(), 'right': self.right.currentData(),
                                                         'wheel': self.wheel.isChecked(),
                                                         'preview': self.preview.isChecked()}))
        self.accept()


class PresentWindow(SlideView):
    changed = Signal(int)
    closed = Signal()

    CACHE = 8                                   # tyle gotowych obrazów slajdów trzymamy w pamięci

    def __init__(self, deck, start=0, screen=None):
        super().__init__(None)
        self._frames = collections.OrderedDict()    # (slajd, czyste tło, rozmiar) -> QImage
        self._job = None                            # slajd rysowany zawczasu (krokami)
        self._queue = []
        self._pre = QTimer(self, interval=1, timeout=self._prefetch_step)
        self.setWindowTitle("Pokaz – " + APP_NAME)
        self.deck, self.i = deck, max(0, min(start, len(deck) - 1))
        self.setCursor(Qt.BlankCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        if screen is not None:
            self.setScreen(screen)
            self.move(screen.geometry().topLeft())
        self.show_index(self.i)

    def set_deck(self, deck):
        self.deck = deck
        self._drop_frames()
        self.show_index(min(self.i, len(deck) - 1))

    # ---- gotowe obrazy slajdów: rysowane raz, następne i poprzedni – zawczasu, po kawałku
    def _key(self, i, clean):
        return (i, bool(clean), self.width(), self.height(), round(self.devicePixelRatioF(), 2))

    def _drop_frames(self):
        self._frames.clear()
        self._queue = []
        self._abort_job()

    def _abort_job(self):
        if self._job:
            try:
                self._job['p'].end()
            except Exception:
                pass
        self._job = None

    def _new_job(self, i, clean):
        dpr = self.devicePixelRatioF()
        w, h = max(1, self.width()), max(1, self.height())
        img = QImage(int(w * dpr), int(h * dpr), QImage.Format_RGB32)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.black)
        p = QPainter(img)
        return {'key': self._key(i, clean), 'img': img, 'p': p,
                'gen': paint_slide_steps(p, self.deck[i], QRectF(0, 0, w, h), False, clean)}

    def _finish_job(self, job):
        for _ in job['gen']:
            pass
        job['p'].end()
        self._frames[job['key']] = job['img']
        while len(self._frames) > self.CACHE:
            self._frames.popitem(last=False)
        return job['img']

    def _frame(self, i, clean):
        key = self._key(i, clean)
        img = self._frames.get(key)
        if img is not None:
            self._frames.move_to_end(key)
            return img
        if self._job and self._job['key'] == key:          # ten slajd już się rysował zawczasu – dokończ
            job, self._job = self._job, None
            return self._finish_job(job)
        return self._finish_job(self._new_job(i, clean))

    def _schedule_prefetch(self):
        if not self.deck:
            return
        want = [j for j in (self.i + 1, self.i - 1, self.i + 2) if 0 <= j < len(self.deck)]
        self._queue = [j for j in want if self._key(j, self.clean) not in self._frames]
        if self._job and self._job['key'] not in [self._key(j, self.clean) for j in self._queue]:
            self._abort_job()
        if self._queue or self._job:
            QTimer.singleShot(60, self._pre.start)           # najpierw niech rzutnik pokaże bieżący slajd

    def _prefetch_step(self):
        """Jeden krok rysowania zawczasu (tło albo jedna warstwa tekstu) – zwykle kilka–kilkadziesiąt ms."""
        if not self._job:
            while self._queue and self._key(self._queue[0], self.clean) in self._frames:
                self._queue.pop(0)
            if not self._queue:
                self._pre.stop()
                return
            self._job = self._new_job(self._queue.pop(0), self.clean)
        try:
            next(self._job['gen'])
        except StopIteration:
            job, self._job = self._job, None
            job['p'].end()
            self._frames[job['key']] = job['img']
            while len(self._frames) > self.CACHE:
                self._frames.popitem(last=False)

    def paintEvent(self, e):
        p = QPainter(self)
        if self.black or self.slide is None or not self.deck or not (0 <= self.i < len(self.deck)) \
                or self.deck[self.i] is not self.slide:
            paint_slide(p, self.slide, QRectF(self.rect()), self.black, self.clean)
        else:
            p.drawImage(0, 0, self._frame(self.i, self.clean))
        p.end()
        self._schedule_prefetch()

    def resizeEvent(self, e):
        self._drop_frames()
        super().resizeEvent(e)

    def set_clean(self, on):
        self.clean = on
        self.update()

    def show_index(self, i, emit=True):
        if not self.deck:
            self.set_slide(None)
            return
        self.i = max(0, min(i, len(self.deck) - 1))
        self.set_slide(self.deck[self.i])
        if emit:
            self.changed.emit(self.i)

    keymap, mouse = {}, dict(SHOW_MOUSE)

    def do_action(self, a):
        """Akcja pokazu: next, prev, next_song, prev_song, first, last, black, clean, end."""
        if a == 'next':
            self.show_index(self.i + 1)
        elif a == 'prev':
            self.show_index(self.i - 1)
        elif a in ('next_song', 'prev_song') and self.deck:
            sid, j, step = self.deck[self.i].song_id, self.i, 1 if a == 'next_song' else -1
            if step < 0 and not sid:                       # na przerwie: do poprzedniej pieśni
                while j > 0 and not self.deck[j].song_id:
                    j -= 1
                sid = self.deck[j].song_id
            if step < 0:                                   # najpierw na początek bieżącej pieśni
                while j > 0 and self.deck[j - 1].song_id == sid:
                    j -= 1
                if j == self.i and j > 0:
                    j -= 1
                    while j > 0 and not self.deck[j].song_id:   # pomiń przerwę między pieśniami
                        j -= 1
                    sid = self.deck[j].song_id
                    while j > 0 and self.deck[j - 1].song_id == sid:
                        j -= 1
            else:
                while j < len(self.deck) - 1 and self.deck[j].song_id == sid:
                    j += 1
                while j < len(self.deck) - 1 and not self.deck[j].song_id:     # przerwa między pieśniami
                    j += 1
            self.show_index(j)
        elif a == 'first':
            self.show_index(0)
        elif a == 'last':
            self.show_index(len(self.deck) - 1)
        elif a == 'black':
            self.black = not self.black
            self.update()
            self.changed.emit(self.i)               # podglądy (Combo, pilot) pokazują czarny ekran
        elif a == 'clean':
            self.set_clean(not self.clean)
            self.changed.emit(self.i)
        elif a == 'end':
            self.close()
        else:
            return False
        return True

    def keyPressEvent(self, e):
        a = self.keymap.get(key_event_seq(e))
        if a:
            self.do_action(a)
        elif e.key() == Qt.Key_F5:
            self.close()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e):
        a = self.mouse.get('left' if e.button() == Qt.LeftButton else 'right')
        if a:
            self.do_action(a)

    def wheelEvent(self, e):
        if self.mouse.get('wheel') and abs(e.angleDelta().y()) >= 60:
            self.do_action('next' if e.angleDelta().y() < 0 else 'prev')

    def closeEvent(self, e):
        self._pre.stop()
        self._drop_frames()
        self.closed.emit()
        super().closeEvent(e)


class TagCompleter(QCompleter):
    """Podpowiedzi tagów dla listy rozdzielanej przecinkami."""

    def splitPath(self, path):
        return [path.split(',')[-1].strip()]

    def pathFromIndex(self, index):
        text = self.widget().text()
        head = text.rsplit(',', 1)[0] + ', ' if ',' in text else ''
        return head + index.data() + ', '


class MergeChoiceDialog(QDialog):
    """Ta sama pieśń jest już w bazie? Wybór: nowa pieśń albo dołączenie do istniejącej (z podglądem obu tekstów)."""

    def __init__(self, song, cands, db, parent=None, existing=False):
        super().__init__(parent)
        self.db, self.song, self.result_id = db, song, None
        self.setWindowTitle("Połącz z inną pieśnią" if existing else "Podobna pieśń jest już w bazie")
        self.resize(1000, 620)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            f"Z którą pieśnią połączyć „<b>{H.escape(song['title'])}</b>”? Tekst drugiej pieśni zostanie "
            "zachowany jako <i>wersja tekstu</i>, a nuty, nagrania, tagi i miejsca w zestawach przejdą do pieśni "
            "wynikowej." if existing else
            f"W bazie są pieśni podobne do „<b>{H.escape(song['title'])}</b>”. Możesz zapisać ją jako nową "
            "albo dołączyć do istniejącej – wtedy jej tekst (jeśli jest inny) będzie <i>wersją tekstu</i>, "
            "a plik nut – kolejną aranżacją tej pieśni."))
        lay.itemAt(0).widget().setWordWrap(True)
        top = QHBoxLayout()
        self.find = QLineEdit()
        self.find.setPlaceholderText("Szukaj innej pieśni w bazie…")
        self.find.textChanged.connect(self._search)
        top.addWidget(self.find)
        lay.addLayout(top)
        sp = QSplitter()
        self.lw = QListWidget()
        self._fill(cands)
        self.lw.currentRowChanged.connect(self._preview)
        sp.addWidget(self.lw)
        self.mine = QPlainTextEdit()
        self.mine.setReadOnly(True)
        self.mine.setPlainText(self._text(song, "Ta pieśń"))
        self.other = QPlainTextEdit()
        self.other.setReadOnly(True)
        sp.addWidget(self.mine)
        sp.addWidget(self.other)
        sp.setSizes([300, 350, 350])
        lay.addWidget(sp, 1)
        self.keep_this = QCheckBox("Tytuł i tekst tej pieśni mają zostać główne (druga stanie się wersją)")
        self.keep_this.setVisible(existing)
        lay.addWidget(self.keep_this)
        bb = QDialogButtonBox()
        self.b_merge = bb.addButton("Połącz z zaznaczoną" if existing else "Dołącz do zaznaczonej",
                                    QDialogButtonBox.AcceptRole)
        if not existing:
            b_new = bb.addButton("Zapisz jako nową pieśń", QDialogButtonBox.ActionRole)
            b_new.clicked.connect(lambda: self._done('new'))
        bb.addButton(QDialogButtonBox.Cancel)
        self.b_merge.clicked.connect(lambda: self._done(self.lw.currentItem().data(Qt.UserRole)
                                                        if self.lw.currentItem() else None))
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.lw.setCurrentRow(0)
        self._preview(0)

    @staticmethod
    def _text(s, head):
        t = f"{head}: {s['title']}\n\n"
        if s.get('refren'):
            t += "Ref.: " + s['refren'] + "\n\n"
        return t + (s.get('zwrotki_raw') or '')

    def _fill(self, cands):
        self.lw.clear()
        for sid, title, sc, why in cands:
            it = QListWidgetItem(f"{title}   ({int(sc * 100)}%, {why})")
            it.setData(Qt.UserRole, sid)
            self.lw.addItem(it)

    def _search(self, q):
        if len(q.strip()) < 2:
            return
        rows = [r for r in self.db.search(q) if r['id'] != self.song.get('id')][:30]
        self._fill([(r['id'], r['title'], 0, "wyszukane") for r in rows])
        self.lw.setCurrentRow(0)

    def _preview(self, row):
        it = self.lw.item(row) if row >= 0 else None
        self.b_merge.setEnabled(it is not None)
        b = self.db.get(it.data(Qt.UserRole)) if it else None
        if not b:
            self.other.setPlainText("")
            return
        t = self._text(b, "W bazie")
        vs = self.db.versions(b['id'])
        n = len(self.db.attachments(b['id']))
        t += f"\n\n[wersje tekstu: {len(vs)}, załączniki: {n}]"
        self.other.setPlainText(t)

    def _done(self, val):
        if val is None:
            return
        self.result_id = val
        self.accept()

    def choose(self):
        """'new', id pieśni w bazie albo None (anulowano)."""
        return self.result_id if self.exec() else None


def similar_categories(names):
    """Grupy podobnych kategorii: ta sama nazwa bez wielkości liter i ogonków, literówki, „Adwent” / „Adwentowe”."""
    import difflib
    def key(n):
        return re.sub(r"[^a-z0-9]", "", fold(n))
    names = [n for n in names if n]
    groups, used = [], set()
    for i, a in enumerate(names):
        if a in used:
            continue
        g = [a]
        for b in names[i + 1:]:
            if b in used:
                continue
            ka, kb = key(a), key(b)
            if not ka or not kb:
                continue
            short, long_ = sorted((ka, kb), key=len)
            cp = len(os.path.commonprefix([ka, kb]))
            if ka == kb or difflib.SequenceMatcher(None, ka, kb).ratio() >= 0.86 or \
                    (len(short) >= 5 and long_.startswith(short) and len(long_) - len(short) <= 4) or \
                    (cp >= 5 and len(ka) - cp <= 3 and len(kb) - cp <= 3):     # Maryjne / Maryjna
                g.append(b)
        if len(g) > 1:
            used.update(g)
            groups.append(g)
    return groups


class CategoryManagerDialog(QDialog):
    """Menedżer kategorii: zmiana nazwy, łączenie (także podobnych), usuwanie; podgląd pieśni w kategorii."""
    FIELD, LISTFN, EXTRA = 'kategoria', 'categories', 'extra_categories'
    T = {'title': "Menedżer kategorii", 'list': "Kategorie (Shift/Ctrl+klik – kilka):",
         'b_ren': ("✎ Zmień nazwę…", "Nowa nazwa kategorii (dla wszystkich jej pieśni)"),
         'b_merge': ("🔗 Połącz zaznaczone…", "Kilka kategorii w jedną (np. „Adwent” i „adwentowe”)"),
         'b_sim': ("🔍 Znajdź podobne", "Zaznacza grupy kategorii, które wyglądają na tę samą"),
         'b_new': ("✚ Nowa kategoria…", "Kategoria na liście wyboru – pieśni dodasz potem"),
         'b_del': ("🗑 Usuń kategorię", "Pieśni z tej kategorii zostaną bez kategorii"),
         'songs': "Pieśni w zaznaczonych kategoriach:", 'none': "(bez kategorii)",
         'count': "Kategorii: {a}.  Zmiany można cofnąć: Plik → Cofnij ostatnie zmiany.",
         'one': "Zaznacz jedną kategorię.", 'ren_q': "Nowa nazwa kategorii „{a}”:",
         'ren_snap': "Zmiana nazwy kategorii „{a}” na „{b}”", 'two': "Zaznacz co najmniej dwie kategorie (Shift/Ctrl+klik).",
         'merge_q': "Połączyć {a} kategorie w jedną.\nWybierz nazwę albo wpisz nową:",
         'merge_snap': "Połączenie kategorii {a} w „{b}”", 'merged': "Połączono – {a} pieśni ma teraz kategorię „{b}”.",
         'nosim': "Nie znalazłem podobnych kategorii.", 'new_q': "Nazwa nowej kategorii:",
         'del_q': "Usunąć kategorie: {a}?\n{b} pieśni zostanie bez kategorii (pieśni nie są usuwane).",
         'del_snap': "Usunięcie kategorii {a}"}

    def _items(self):
        return getattr(self.db, self.LISTFN)()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db, self.changed = db, False
        self.setWindowTitle(self.T['title'])
        self.resize(820, 560)
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        left.addWidget(QLabel(self.T['list']))
        self.list = QListWidget()
        self.list.setSelectionMode(QListWidget.ExtendedSelection)
        self.list.itemSelectionChanged.connect(self.show_songs)
        self.list.itemDoubleClicked.connect(lambda _: self.rename())
        left.addWidget(self.list, 1)
        self.info = QLabel()
        self.info.setWordWrap(True)
        left.addWidget(self.info)
        lay.addLayout(left, 1)
        right = QVBoxLayout()
        for key, fn in (('b_ren', self.rename), ('b_merge', self.merge), ('b_sim', self.find_similar),
                        ('b_new', self.new_cat), ('b_del', self.delete)):
            txt, tip = self.T[key]
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            right.addWidget(b)
        right.addWidget(QLabel(self.T['songs']))
        self.songs = QListWidget()
        right.addWidget(self.songs, 1)
        close = QPushButton("Zamknij")
        close.clicked.connect(self.accept)
        right.addWidget(close)
        lay.addLayout(right, 1)
        self._groups, self._gi = [], 0
        self.fill()

    def extra(self):
        try:
            return json.loads(QSettings("LiberCanticorum", "LiberCanticorum").value(self.EXTRA, "[]") or "[]")
        except ValueError:
            return []

    def fill(self, select=()):
        self.list.clear()
        used = dict(self._items())
        for c in self.extra():
            used.setdefault(c, 0)
        for name in sorted(used, key=lambda n: (n == "", fold(n))):
            it = QListWidgetItem(f"{name or self.T['none']}   ({used[name]})")
            it.setData(Qt.UserRole, name)
            self.list.addItem(it)
            if name in select:
                it.setSelected(True)
        self.info.setText(self.T['count'].format(a=len([n for n in used if n])))

    def selected(self):
        return [it.data(Qt.UserRole) for it in self.list.selectedItems()]

    def show_songs(self):
        self.songs.clear()
        cats = self.selected()
        if not cats:
            return
        for r in self.db.con.execute(f"SELECT title, COALESCE({self.FIELD}, '') AS k FROM songs ORDER BY title").fetchall():
            if r['k'] in cats:
                self.songs.addItem(r['title'] + (f"   [{r['k']}]" if len(cats) > 1 else ""))

    def _set(self, cats, new, label):
        ids = [r['id'] for r in self.db.con.execute(f"SELECT id, COALESCE({self.FIELD}, '') AS k FROM songs").fetchall()
               if r['k'] in cats]
        if ids:
            self.db.snapshot(label)
        for sid in ids:
            s = self.db.get(sid)
            s[self.FIELD] = new
            self.db.save(s)
        ex = [c for c in self.extra() if c not in cats]
        QSettings("LiberCanticorum", "LiberCanticorum").setValue(self.EXTRA, json.dumps(ex, ensure_ascii=False))
        self.changed = True
        self.fill(select=[new])
        return len(ids)

    def rename(self):
        cats = [c for c in self.selected() if c]
        if len(cats) != 1:
            QMessageBox.information(self, APP_NAME, self.T['one'])
            return
        new, ok = QInputDialog.getText(self, APP_NAME, self.T['ren_q'].format(a=cats[0]), text=cats[0])
        if ok and new.strip() and new.strip() != cats[0]:
            n = self._set(cats, new.strip(), self.T['ren_snap'].format(a=cats[0], b=new.strip()))
            self.info.setText(f"Zmieniono nazwę – {n} pieśni.")

    def merge(self):
        cats = self.selected()
        if len(cats) < 2:
            QMessageBox.information(self, APP_NAME, self.T['two'])
            return
        counts = dict(self._items())
        opts = sorted([c for c in cats if c], key=lambda c: -counts.get(c, 0)) or [""]
        new, ok = QInputDialog.getItem(self, APP_NAME, self.T['merge_q'].format(a=len(cats)), opts, 0, True)
        if ok and new.strip():
            n = self._set(cats, new.strip(), self.T['merge_snap'].format(a=', '.join(c or '(bez)' for c in cats), b=new.strip()))
            self.info.setText(self.T['merged'].format(a=n, b=new.strip()))
            self._gi = 0

    def find_similar(self):
        self._groups = similar_categories([n for n, _ in self._items()] + self.extra())
        if self._gi >= len(self._groups):
            self._gi = 0
        if not self._groups:
            self.info.setText(self.T['nosim'])
            return
        g = self._groups[self._gi]
        self._gi += 1
        self.list.clearSelection()
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) in g:
                self.list.item(i).setSelected(True)
                self.list.scrollToItem(self.list.item(i))
        self.info.setText(f"Podobne ({self._gi}/{len(self._groups)}): {', '.join(g)} – kliknij „🔗 Połącz zaznaczone…”, "
                          "albo „🔍 Znajdź podobne”, żeby przejść do następnej grupy.")

    def new_cat(self):
        new, ok = QInputDialog.getText(self, APP_NAME, self.T['new_q'])
        if ok and new.strip():
            ex = self.extra()
            if new.strip() not in ex:
                ex.append(new.strip())
            QSettings("LiberCanticorum", "LiberCanticorum").setValue(self.EXTRA, json.dumps(ex, ensure_ascii=False))
            self.changed = True
            self.fill(select=[new.strip()])

    def delete(self):
        cats = [c for c in self.selected() if c]
        if not cats:
            return
        n = sum(cnt for c, cnt in self._items() if c in cats)
        if QMessageBox.question(self, APP_NAME, self.T['del_q'].format(a=', '.join(cats), b=n)) != QMessageBox.Yes:
            return
        self._set(cats, "", self.T['del_snap'].format(a=', '.join(cats)))


class SourceManagerDialog(CategoryManagerDialog):
    """Menedżer źródeł (śpiewników): zmiana nazwy, łączenie podobnych („Siedlecki” / „Śpiewnik Siedleckiego”), usuwanie."""
    FIELD, LISTFN, EXTRA = 'spiewnik', 'sources', 'extra_sources'
    T = {'title': "Menedżer źródeł", 'list': "Źródła – śpiewniki, zbiory (Shift/Ctrl+klik – kilka):",
         'b_ren': ("✎ Zmień nazwę…", "Nowa nazwa źródła (dla wszystkich jego pieśni)"),
         'b_merge': ("🔗 Połącz zaznaczone…", "Kilka źródeł w jedno (np. „Siedlecki” i „Śpiewnik Siedleckiego”)"),
         'b_sim': ("🔍 Znajdź podobne", "Zaznacza grupy źródeł, które wyglądają na to samo"),
         'b_new': ("✚ Nowe źródło…", "Źródło na liście wyboru – pieśni dodasz potem"),
         'b_del': ("🗑 Usuń źródło", "Pieśni z tego źródła zostaną bez źródła"),
         'songs': "Pieśni z zaznaczonych źródeł:", 'none': "(bez źródła)",
         'count': "Źródeł: {a}.  Zmiany można cofnąć: Plik → Cofnij ostatnie zmiany.",
         'one': "Zaznacz jedno źródło.", 'ren_q': "Nowa nazwa źródła „{a}”:",
         'ren_snap': "Zmiana nazwy źródła „{a}” na „{b}”", 'two': "Zaznacz co najmniej dwa źródła (Shift/Ctrl+klik).",
         'merge_q': "Połączyć {a} źródła w jedno.\nWybierz nazwę albo wpisz nową:",
         'merge_snap': "Połączenie źródeł {a} w „{b}”", 'merged': "Połączono – {a} pieśni ma teraz źródło „{b}”.",
         'nosim': "Nie znalazłem podobnych źródeł.", 'new_q': "Nazwa nowego źródła (śpiewnika, zbioru):",
         'del_q': "Usunąć źródła: {a}?\n{b} pieśni zostanie bez źródła (pieśni nie są usuwane).",
         'del_snap': "Usunięcie źródeł {a}"}


class DuplicatesDialog(QDialog):
    """Szukanie i łączenie duplikatów w bazie."""

    def __init__(self, db, groups, parent=None):
        super().__init__(parent)
        self.db, self.groups, self.merged, self.parent_win = db, groups, 0, parent
        self.setWindowTitle("Duplikaty w bazie")
        self.resize(1150, 680)
        lay = QVBoxLayout(self)
        self.head = QLabel()
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        sp = QSplitter()
        self.glist = QListWidget()
        self.glist.currentRowChanged.connect(self.show_group)
        sp.addWidget(self.glist)
        mid = QWidget()
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(QLabel("Główna (zostaje):"))
        self.main = QComboBox()
        self.main.currentIndexChanged.connect(self._main_changed)
        row.addWidget(self.main, 1)
        ml.addLayout(row)
        ml.addWidget(QLabel("Połącz z główną (zaznacz):"))
        self.members = QListWidget()
        self.members.currentItemChanged.connect(self._preview)
        ml.addWidget(self.members, 1)
        sp.addWidget(mid)
        self.prev = QPlainTextEdit()
        self.prev.setReadOnly(True)
        sp.addWidget(self.prev)
        sp.setSizes([300, 420, 430])
        lay.addWidget(sp, 1)
        bb = QHBoxLayout()
        b = QPushButton("Połącz zaznaczone w główną")
        b.clicked.connect(self.merge_current)
        bb.addWidget(b)
        b = QPushButton("To nie są duplikaty")
        b.setToolTip("Program zapamięta, że te pieśni są różne, i nie będzie ich więcej proponował.")
        b.clicked.connect(self.ignore_current)
        bb.addWidget(b)
        bb.addStretch(1)
        self.b_auto = QPushButton()
        self.b_auto.clicked.connect(self.merge_identical)
        bb.addWidget(self.b_auto)
        b = QPushButton("Zamknij")
        b.clicked.connect(self.accept)
        bb.addWidget(b)
        lay.addLayout(bb)
        self.fill()

    def _score(self, sid):
        s = self.db.get(sid)
        return (len(self.db.attachments(sid)), len(self.db.versions(sid)), len((s['refren'] or '') + s['zwrotki_raw']),
                -sid)

    def fill(self):
        self.glist.blockSignals(True)
        self.glist.clear()
        for g in self.groups:
            first = self.db.get(g['ids'][0])
            n_s = sum(len(c) for c in g.get('same_sets', []))
            it = QListWidgetItem(f"{first['title'] if first else '?'}  —  {len(g['ids'])} pieśni" +
                                 ("  (ten sam tekst)" if g['same'] else f"  ({n_s} z tym samym tekstem)" if n_s else ""))
            it.setToolTip(g['why'])
            self.glist.addItem(it)
        self.glist.blockSignals(False)
        n_same = sum(1 for g in self.groups if g.get('same_sets'))
        self.head.setText(
            f"Znaleziono <b>{len(self.groups)}</b> grup podobnych pieśni"
            + (f", w tym {n_same} z tym samym tekstem" if n_same else "") + ". "
            "Wybierz pieśń główną i zaznacz te, które mają się z nią połączyć: inny tekst zostanie zachowany jako "
            "<i>wersja</i>, a nuty, nagrania, tagi i miejsca w zestawach przejdą do głównej. "
            "Przed łączeniem robię kopię bazy (Plik → Cofnij ostatnie zmiany)." if self.groups else
            "Nie znalazłem duplikatów. 🙂")
        self.b_auto.setText(f"Połącz automatycznie pieśni z tym samym tekstem ({n_same} grup)")
        self.b_auto.setEnabled(n_same > 0)
        if self.groups:
            self.glist.setCurrentRow(0)
        else:
            self.main.clear()
            self.members.clear()
            self.prev.clear()

    def show_group(self, row):
        if not (0 <= row < len(self.groups)):
            return
        ids = self.groups[row]['ids']
        best = max(ids, key=self._score)
        self.main.blockSignals(True)
        self.main.clear()
        for sid in ids:
            s = self.db.get(sid)
            if s:
                na, nv = len(self.db.attachments(sid)), len(self.db.versions(sid))
                self.main.addItem(f"{s['title']}" + (f"  [{s['kategoria']}]" if s.get('kategoria') else "") +
                                  (f"  · nuty/pliki: {na}" if na else "") + (f"  · wersje: {nv}" if nv else ""), sid)
        self.main.setCurrentIndex(max(0, self.main.findData(best)))
        self.main.blockSignals(False)
        self._main_changed()

    def _main_changed(self, *_):
        row = self.glist.currentRow()
        if not (0 <= row < len(self.groups)):
            return
        main = self.main.currentData()
        self.members.clear()
        for sid in self.groups[row]['ids']:
            if sid == main:
                continue
            s = self.db.get(sid)
            if not s:
                continue
            first = (s['zwrotki_raw'] or s['refren'] or '').strip().splitlines()
            it = QListWidgetItem(f"{s['title']}  —  {first[0][:50] if first else '(bez tekstu)'}")
            it.setData(Qt.UserRole, sid)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            self.members.addItem(it)
        self.members.setCurrentRow(0)
        self._preview()

    def _preview(self, *_):
        main = self.db.get(self.main.currentData()) if self.main.currentData() else None
        it = self.members.currentItem()
        other = self.db.get(it.data(Qt.UserRole)) if it else None
        t = ""
        for head, s in (("GŁÓWNA", main), ("DO POŁĄCZENIA", other)):
            if s:
                t += f"── {head}: {s['title']} ──\n"
                if s.get('refren'):
                    t += "Ref.: " + s['refren'] + "\n\n"
                t += (s.get('zwrotki_raw') or '') + "\n"
                if s.get('uwagi'):
                    t += f"[uwagi] {s['uwagi']}\n"
                t += "\n"
        self.prev.setPlainText(t)

    def _merge(self, main, others):
        for sid in others:
            if self.db.get(sid) and self.db.get(main):
                self.db.merge_songs(sid, main)
                self.merged += 1

    def merge_current(self):
        row = self.glist.currentRow()
        if not (0 <= row < len(self.groups)):
            return
        main = self.main.currentData()
        others = [self.members.item(i).data(Qt.UserRole) for i in range(self.members.count())
                  if self.members.item(i).checkState() == Qt.Checked]
        if not others:
            return
        self.db.snapshot(f"Łączenie duplikatów: „{self.db.get(main)['title']}”")
        self._merge(main, others)
        rest = [sid for sid in self.groups[row]['ids'] if sid != main and sid not in others]
        if rest:
            self.db.not_duplicates([main] + rest)
        self.groups.pop(row)
        self.fill()
        self.glist.setCurrentRow(min(row, len(self.groups) - 1))

    def ignore_current(self):
        row = self.glist.currentRow()
        if 0 <= row < len(self.groups):
            self.db.not_duplicates(self.groups[row]['ids'])
            self.groups.pop(row)
            self.fill()
            self.glist.setCurrentRow(min(row, len(self.groups) - 1))

    def merge_identical(self):
        same = [g for g in self.groups if g.get('same_sets')]
        if not same or QMessageBox.question(
                self, APP_NAME, f"Połączyć pieśni z tym samym tekstem ({len(same)} grup)? W każdej zostaje "
                "pieśń z największą liczbą nut i wersji; pieśni z innym tekstem zostają na liście do decyzji.") \
                != QMessageBox.Yes:
            return
        self.db.snapshot(f"Łączenie duplikatów z tym samym tekstem ({len(same)} grup)")
        rest = []
        for g in self.groups:
            for c in g.get('same_sets', []):
                main = max(c, key=self._score)
                self._merge(main, [x for x in c if x != main])
            left = [i for i in g['ids'] if self.db.get(i)]
            if len(left) > 1:
                rest.append({'ids': left, 'same': False, 'same_sets': [], 'why': g['why']})
        self.groups = rest
        self.fill()


class ImportDialog(QDialog):
    """Pokazuje pobrany tekst; użytkownik zaznacza fragment z pieśnią."""

    def __init__(self, text, title_hint="", first_is_title=True, preselect=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import tekstu")
        self.resize(760, 640)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Zaznacz fragment z tekstem pieśni (bez zaznaczenia – cały tekst). "
                             "Refren rozpoznawany po „Ref.”, zwrotki po numerach „1.”, „2.”…"))
        self.edit = QPlainTextEdit(text)
        self.edit.setLineWrapMode(QPlainTextEdit.NoWrap)
        lay.addWidget(self.edit, 1)
        form = QFormLayout()
        self.title = QLineEdit(title_hint)
        self.first = QCheckBox("Pierwsza linia fragmentu to tytuł (usuń ją z tekstu)")
        self.first.setChecked(first_is_title)
        form.addRow("Tytuł:", self.title)
        form.addRow("", self.first)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Wczytaj do edytora")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        if preselect:
            c = self.edit.textCursor()
            c.setPosition(preselect[0])
            c.setPosition(preselect[1], QTextCursor.KeepAnchor)
            self.edit.setTextCursor(c)
            self.edit.centerCursor()

    def result_song(self):
        sel = self.edit.textCursor().selectedText().replace(' ', '\n')
        text = sel if sel.strip() else self.edit.toPlainText()
        return parse_song_text(text, self.first.isChecked(), self.title.text().strip())


class ColorButton(QPushButton):
    changed = Signal()

    def __init__(self, color="#ffffff"):
        super().__init__()
        self.setFixedWidth(60)
        self.clicked.connect(self.pick)
        self.set_color(color)

    def set_color(self, c):
        self.color = QColor(c).name()
        self.setStyleSheet(f"background:{self.color}; border:1px solid #888; min-height:18px;")

    def pick(self):
        c = QColorDialog.getColor(QColor(self.color), self)
        if c.isValid():
            self.set_color(c.name())
            self.changed.emit()


# =====================================================================
# STYLE W TEKŚCIE: podświetlanie znaczników, pasek stylów, okno „Style tekstu”
# =====================================================================

def style_insert_name(key):
    """Nazwa wstawiana do tekstu: „tłumaczenie”, „kursywa”, „mój styl” (klucz bez polskich liter też działa)."""
    st = MS.style_props(key) or {}
    return (st.get('nazwa') or key).split(" (")[0].strip().lower() or key


class MarkHighlighter(QSyntaxHighlighter):
    """Znaczniki {styl: …} szare i małe, tekst w środku – w wyglądzie stylu; „//” – czerwone; nieznany styl – falką."""

    def highlightBlock(self, text):
        gray = QTextCharFormat()
        gray.setForeground(QColor("#9a8f7d"))
        for m in MS.MARK.finditer(text):
            st = MS.style_props(m.group(1))
            self.setFormat(m.start(), m.start(2) - m.start(), gray)
            self.setFormat(m.end() - 1, 1, gray)
            if not st:
                bad = QTextCharFormat()
                bad.setUnderlineStyle(QTextCharFormat.WaveUnderline)
                bad.setUnderlineColor(QColor("#c0392b"))
                bad.setToolTip(_ui("Nieznany styl – na slajdzie zwykły tekst"))
                self.setFormat(m.start(1), len(m.group(1)), bad)
                continue
            f = QTextCharFormat()
            if st.get('bold'):
                f.setFontWeight(QFont.Bold)
            if st.get('italic'):
                f.setFontItalic(True)
            if st.get('underline'):
                f.setFontUnderline(True)
            if st.get('color'):
                f.setForeground(QColor(MS.darken(st['color'])))
            if int(st.get('size') or 100) < 90:
                f.setBackground(QColor(0, 0, 0, 14))
            self.setFormat(m.start(2), len(m.group(2)), f)
        br = QTextCharFormat()
        br.setForeground(QColor("#c0392b"))
        br.setFontWeight(QFont.Bold)
        for m in re.finditer(r"//", text):
            self.setFormat(m.start(), 2, br)


class StyleBar(QWidget):
    """Pasek nad polami tekstu: zaznacz fragment i kliknij styl; „↵ //” – twarde łamanie wiersza."""

    def __init__(self, editors, on_settings=None, parent=None):
        super().__init__(parent)
        self.editors = list(editors)
        self.target = self.editors[0] if self.editors else None
        self.on_settings = on_settings
        import modul_widoki
        self.lay = modul_widoki.FlowLayout(self, spacing=3, stretch=False)   # wąska kolumna – przyciski w kilku wierszach
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.hl = [MarkHighlighter(ed.document()) for ed in self.editors]
        for ed in self.editors:
            ed.installEventFilter(self)
        self.refresh()

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.FocusIn and obj in self.editors:
            self.target = obj
        return False

    def refresh(self):
        """Przyciski według aktualnej listy stylów (po zmianie w oknie „Style tekstu”)."""
        while self.lay.count():
            it = self.lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        lab = QLabel(_ui("Styl:"))
        lab.setStyleSheet("color: #7a6a55;")
        self.lay.addWidget(lab)
        for key, st in MS.STYLES.items():
            b = QToolButton()
            b.setText({'b': "B", 'i': "I", 'u': "U"}.get(key, _ui(st.get('nazwa') or key).split(" (")[0]))
            f = b.font()
            if key == 'b':
                f.setBold(True)
            elif key == 'i':
                f.setItalic(True)
            elif key == 'u':
                f.setUnderline(True)
            b.setFont(f)
            b.setToolTip(_ui_t("Zaznacz tekst i kliknij – {a}", a="{" + style_insert_name(key) + ": …}"))
            b.clicked.connect(lambda _=False, k=key: self.apply(k))
            self.lay.addWidget(b)
        for txt, tip, fn in (("↵ //", _ui("Twarde łamanie wiersza – nowy wiersz na slajdzie także przy „łącz wersy”"),
                              self.hard_break),
                             ("✕", _ui("Usuń style z zaznaczenia (albo z bieżącego wiersza)"), self.clear)):
            b = QToolButton()
            b.setText(txt)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            self.lay.addWidget(b)
        if self.on_settings:
            b = QToolButton()
            b.setText(_ui("⚙ Style…"))
            b.setToolTip(_ui("Wygląd stylów na slajdach: pogrubienie, kursywa, czcionka, wielkość, kolor, osobny wiersz"))
            b.clicked.connect(self.on_settings)
            self.lay.addWidget(b)

    def _cursor(self):
        ed = self.target or (self.editors[0] if self.editors else None)
        return ed, (ed.textCursor() if ed else None)

    def apply(self, key):
        ed, c = self._cursor()
        if not ed:
            return
        name = style_insert_name(key)
        if c.hasSelection():
            sel = c.selectedText().replace("\u2029", "\n")
            c.insertText(MS.wrap(MS.unwrap(sel), name))
        else:
            c.insertText("{" + name + ": }")
            c.movePosition(QTextCursor.Left)
            ed.setTextCursor(c)
        ed.setFocus()

    def hard_break(self):
        ed, c = self._cursor()
        if not ed:
            return
        c.insertText(" // ")
        ed.setFocus()

    def clear(self):
        ed, c = self._cursor()
        if not ed:
            return
        if not c.hasSelection():
            c.select(QTextCursor.LineUnderCursor)
        c.insertText(MS.unwrap(c.selectedText().replace("\u2029", "\n")))
        ed.setFocus()


class StylesDialog(QDialog):
    """Okno „Style tekstu”: wygląd drobnych stylów (akcent, uwaga, podtytuł, tłumaczenie…) na slajdach i w PPTX."""

    TRI = (("jak reszta tekstu", None), ("tak", True), ("nie", False))

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        import copy
        self.setWindowTitle(_ui("Style tekstu na slajdach"))
        self.cfg = dict(cfg)
        self.work = copy.deepcopy(MS.STYLES)
        self.cur = None
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.lst = QListWidget()
        self.lst.currentRowChanged.connect(self._pick)
        left.addWidget(self.lst, 1)
        self.b_new = QPushButton(_ui("＋ Nowy styl…"))
        self.b_del = QPushButton(_ui("✕ Usuń styl"))
        self.b_reset = QPushButton(_ui("↺ Domyślny wygląd"))
        for b, fn in ((self.b_new, self._new), (self.b_del, self._delete), (self.b_reset, self._reset)):
            b.clicked.connect(fn)
            left.addWidget(b)
        lay.addLayout(left, 1)
        right = QVBoxLayout()
        form = QFormLayout()
        self.e_name = QLineEdit()
        self.e_mark = QLabel()
        self.e_mark.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.e_mark.setStyleSheet("color: #7a6a55;")
        self.c_bold, self.c_ital, self.c_und = QComboBox(), QComboBox(), QComboBox()
        for cb in (self.c_bold, self.c_ital, self.c_und):
            for lab, v in self.TRI:
                cb.addItem(_ui(lab), v)
        self.k_font = QCheckBox(_ui("inna czcionka:"))
        self.e_font = QFontComboBox()
        self.e_size = QSpinBox(minimum=30, maximum=200, singleStep=5, suffix=" %")
        self.k_col = QCheckBox(_ui("własny kolor:"))
        self.e_col = ColorButton("#ffd27a")
        self.k_line = QCheckBox(_ui("w osobnym wierszu (np. tłumaczenie, podtytuł)"))
        hf = QHBoxLayout()
        hf.addWidget(self.k_font)
        hf.addWidget(self.e_font, 1)
        hc = QHBoxLayout()
        hc.addWidget(self.k_col)
        hc.addWidget(self.e_col)
        hc.addStretch(1)
        form.addRow(_ui("Nazwa:"), self.e_name)
        form.addRow(_ui("W tekście:"), self.e_mark)
        form.addRow(_ui("Pogrubienie:"), self.c_bold)
        form.addRow(_ui("Kursywa (pochylenie):"), self.c_ital)
        form.addRow(_ui("Podkreślenie:"), self.c_und)
        form.addRow(_ui("Czcionka:"), hf)
        form.addRow(_ui("Wielkość:"), self.e_size)
        form.addRow(_ui("Kolor:"), hc)
        form.addRow("", self.k_line)
        right.addLayout(form)
        self.preview = QLabel()
        self.preview.setMinimumSize(560, 250)
        self.preview.setAlignment(Qt.AlignCenter)
        right.addWidget(self.preview, 1)
        hint = QLabel(_ui("Zapis w tekście pieśni: {nazwa: tekst} – np. {akcent: Alleluja}, {tłumaczenie: Glory to God}; "
                          "twarde łamanie wiersza: //. Style są wspólne dla wszystkich pieśni."))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #7a6a55;")
        right.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        right.addWidget(bb)
        lay.addLayout(right, 2)
        for w_ in (self.c_bold, self.c_ital, self.c_und):
            w_.currentIndexChanged.connect(self._store)
        self.e_name.textEdited.connect(self._store)
        self.k_font.toggled.connect(self._store)
        self.e_font.currentFontChanged.connect(self._store)
        self.e_size.valueChanged.connect(self._store)
        self.k_col.toggled.connect(self._store)
        self.e_col.changed.connect(self._store)
        self.k_line.toggled.connect(self._store)
        self._fill_list()
        self.lst.setCurrentRow(0)
        self.resize(960, 560)

    def _fill_list(self, select=None):
        self.lst.blockSignals(True)
        self.lst.clear()
        for k, st in self.work.items():
            it = QListWidgetItem(_ui(st.get('nazwa') or k))
            it.setData(Qt.UserRole, k)
            self.lst.addItem(it)
        self.lst.blockSignals(False)
        if select is not None:
            keys = list(self.work)
            self.lst.setCurrentRow(keys.index(select) if select in keys else 0)

    def _pick(self, row):
        if row < 0:
            return
        self.cur = self.lst.item(row).data(Qt.UserRole)
        st = self.work[self.cur]
        self._loading = True
        self.e_name.setText(st.get('nazwa') or self.cur)
        self.e_name.setEnabled(self.cur not in MS.BUILTIN)
        self.e_mark.setText("{" + (st.get('nazwa') or self.cur).split(" (")[0].lower() + ": …}")
        for cb, p in ((self.c_bold, 'bold'), (self.c_ital, 'italic'), (self.c_und, 'underline')):
            cb.setCurrentIndex([v for _, v in self.TRI].index(st.get(p)))
        self.k_font.setChecked(bool(st.get('font')))
        if st.get('font'):
            self.e_font.setCurrentFont(QFont(st['font']))
        self.e_size.setValue(int(st.get('size') or 100))
        self.k_col.setChecked(bool(st.get('color')))
        if st.get('color'):
            self.e_col.set_color(st['color'])
        self.k_line.setChecked(bool(st.get('line')))
        self.b_del.setEnabled(self.cur not in MS.BUILTIN)
        self.b_reset.setEnabled(self.cur in MS.BUILTIN)
        self._loading = False
        self._preview()

    def _store(self, *_):
        if getattr(self, '_loading', False) or not self.cur:
            return
        st = self.work[self.cur]
        if self.cur not in MS.BUILTIN and self.e_name.text().strip():
            st['nazwa'] = self.e_name.text().strip()
            self.lst.currentItem().setText(st['nazwa'])
        st['bold'], st['italic'], st['underline'] = (cb.currentData() for cb in (self.c_bold, self.c_ital, self.c_und))
        st['font'] = self.e_font.currentFont().family() if self.k_font.isChecked() else ''
        st['size'] = self.e_size.value()
        st['color'] = self.e_col.color if self.k_col.isChecked() else ''
        st['line'] = self.k_line.isChecked()
        self._preview()

    def _new(self):
        name, ok = QInputDialog.getText(self, APP_NAME, _ui("Nazwa nowego stylu (np. solista, wezwanie):"))
        k = MS.key_of(name)
        if not ok or not k:
            return
        if k in self.work:
            QMessageBox.information(self, APP_NAME, _ui("Styl o tej nazwie już jest."))
            return
        self.work[k] = dict(MS.PROPS, nazwa=name.strip(), italic=True)
        self._fill_list(select=k)

    def _delete(self):
        if self.cur and self.cur not in MS.BUILTIN:
            del self.work[self.cur]
            self._fill_list(select=next(iter(self.work)))

    def _reset(self):
        if self.cur in MS.BUILTIN:
            self.work[self.cur] = dict(MS.PROPS, **MS.DEFAULT_STYLES[self.cur])
            self._pick(self.lst.currentRow())

    def _preview(self):
        """Próbka na tle i w kolorach bieżącej pieśni: zwykły tekst, ten styl i twarde łamanie."""
        if not self.cur:
            return
        name = (self.work[self.cur].get('nazwa') or self.cur).split(" (")[0].lower()
        sample = _ui("Chwała na wysokości Bogu,") + " {" + name + ": " + _ui("przykład stylu") + "} " + \
            _ui("a na ziemi pokój // ludziom dobrej woli.")
        saved = dict(MS.STYLES)
        MS.STYLES.clear()
        MS.STYLES.update(self.work)
        try:
            W, H = 960, 300
            px = 46
            doc = make_doc([('verse', sample)], px, self.cfg, W - 60)
            pm = QPixmap(W, H)
            pm.fill(QColor(self.cfg.get('kolor_tla', '#000000')))
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.translate(30, max(0, (H - doc.size().height()) / 2))
            doc.drawContents(p)
            p.end()
        finally:
            MS.STYLES.clear()
            MS.STYLES.update(saved)
        self.preview.setPixmap(pm.scaled(self.preview.width(), self.preview.height(), Qt.KeepAspectRatio,
                                         Qt.SmoothTransformation))

    def result_styles(self):
        """Różnice względem wbudowanych – do zapisania w ustawieniach."""
        saved = dict(MS.STYLES)
        MS.STYLES.clear()
        MS.STYLES.update(self.work)
        try:
            return MS.user_styles()
        finally:
            MS.STYLES.clear()
            MS.STYLES.update(saved)


class MassPage(QWidget):
    """Prosty widok zestawu na Mszę: data, części Mszy z pieśniami, dodawanie / usuwanie, liturgia dnia, pokaz."""

    def __init__(self, mw):
        super().__init__()
        from PySide6.QtWidgets import QDateEdit, QScrollArea
        from PySide6.QtCore import QLocale
        self.QDateEdit, self.QScrollArea = QDateEdit, QScrollArea
        self.mw = mw
        self.setObjectName("massPage")
        # większe pismo – widok czytany z odległości (np. przy pulpicie, na tablecie)
        self.setStyleSheet("#massPage QLabel { font-size: 15pt; } #massPage QLabel#massPart { font-size: 16pt; font-weight: bold; }"
                           " #massPage QPushButton { font-size: 13pt; padding: 6px 12px; }"
                           " #massPage QDateEdit { font-size: 14pt; padding: 4px; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 8)
        top = QHBoxLayout()
        self.head = QLabel()
        f = self.head.font()
        f.setPointSize(f.pointSize() + 6)
        f.setBold(True)
        self.head.setFont(f)
        self.head.setStyleSheet("font-size: 22pt; font-weight: bold;")
        top.addWidget(self.head, 1)
        top.addWidget(QLabel("Dzień:"))
        self.date = self.QDateEdit()
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dddd, d MMMM yyyy")
        try:
            import modul_i18n
            self.date.setLocale(QLocale(modul_i18n.LANG) if modul_i18n.LANG != 'pl' else QLocale(QLocale.Polish, QLocale.Poland))
        except Exception:
            self.date.setLocale(QLocale(QLocale.Polish, QLocale.Poland))
        self.date.dateChanged.connect(self._date_changed)
        top.addWidget(self.date)
        lay.addLayout(top)
        self.day = QLabel()
        self.day.setWordWrap(True)
        self.day.setStyleSheet("color: #7a6a55;")
        lay.addWidget(self.day)
        sc = self.QScrollArea()
        sc.setWidgetResizable(True)
        self.inner = QWidget()
        self.grid = QGridLayout(self.inner)
        self.grid.setColumnStretch(2, 1)
        self.grid.setVerticalSpacing(10)
        self.grid.setHorizontalSpacing(18)
        sc.setWidget(self.inner)
        lay.addWidget(sc, 1)
        bar = __import__("modul_widoki").FlowLayout()                       # przyciski zawijają się, gdy okno jest wąskie
        for txt, fn, tip in (("📖 Liturgia dnia i propozycje", self._liturgy,
                              "Czytania i modlitwy z dnia Mszy oraz pasujące pieśni – jednym kliknięciem do zestawu"),
                             ("📱 Na telefon / tablet…", lambda: self.mw.export_html('set'),
                              "Zestaw w jednym pliku HTML na telefon i tablet (bez internetu): zestaw z uwagami, slajdy, "
                              "nuty, akordy i próba – głosy z nut z mikserem, tempem i frazami"),
                             ("📜 Psalm i aklamacja z dnia…", lambda: (self.mw.day_texts_to_set(), self.refresh()),
                              "Tekst psalmu responsoryjnego i aklamacji z dnia (z internetu albo wpisany) – do zestawu, "
                              "obok wybranej melodii"),
                             ("▶ Pokaż cały zestaw", lambda: self.mw.present_setlist(), "Pokaz slajdów wszystkich pieśni"),
                             ("📦 Materiały…", lambda: self.mw.export_package(), "Teksty, slajdy, nuty i nagrania do jednego folderu"),
                             ("👥 Paczka dla zespołu…", lambda: self.mw.export_team_package(),
                              "Jeden plik ZIP do wysłania scholi / chórowi: plan z tonacjami i uwagami, śpiewnik na telefon, "
                              "nuty PDF, oryginalne pliki i nagrania, paczka .lcpak"),
                             ("📱 Paczka na telefon…", lambda: self.mw.export_phone_package(),
                              "Zestaw z nutami, tekstem dnia, uwagami i nagraniami dla aplikacji Liber Canticorum na Androida"),
                             ("💾 Zapisz zestaw", lambda: self.mw.store_set(), "Zapisuje zestaw w bazie"),
                             ("✚ Nowy zestaw", lambda: (self.mw.new_set(), self.refresh()), "Pusty zestaw"),
                             ("📋 Plan występu", lambda: self.mw.open_plan(),
                              "Tabela: część, pieśń, tonacja, wykonawca, uwagi, na co zwrócić uwagę – do druku"),
                             ("✎ Części Mszy…", self.edit_parts, "Dodaj, usuń, przemianuj części; własne części; kolejność"),
                             ("⚙ Zaawansowany", lambda: self.mw._go_set_adv(), "Pełny zestaw: rodzaj, godzina, miejsce, "
                              "części stałe z jednej mszy, przeciąganie, zapisane zestawy")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            if txt.startswith("▶"):
                b.setObjectName("big")
            b.clicked.connect(fn)
            bar.addWidget(b)
        lay.addLayout(bar)

    def _date_changed(self, d):
        if self.mw.m_date.date() != d:
            self.mw.m_date.setDate(d)
        self._day_text()

    def _day_text(self):
        try:
            self.day.setText(f"{self.mw.m_okres.currentText()}" + (f"  ·  {self.mw._mass_day}" if getattr(self.mw, '_mass_day', '') else ""))
        except Exception:
            self.day.setText("")

    def refresh(self):
        mw = self.mw
        msza = mw.set_kind() == 'msza'
        self.head.setText("Zestaw na Mszę" if msza else (mw.m_name.text().strip() or "Zestaw utworów"))
        self.date.blockSignals(True)
        self.date.setDate(mw.m_date.date())
        self.date.blockSignals(False)
        self._day_text()
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        tree = mw.setlist
        names = [n for n, _ in tree.part_list()] + [n for n in tree.parts if n not in [x for x, _ in tree.part_list()]]
        for r, part in enumerate(names):
            it = tree.parts[part]
            multi = MASS_MULTI.get(part, True)
            head = QWidget()
            hl = QHBoxLayout(head)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(2)
            lab = QLabel(part)
            lab.setObjectName("massPart")
            if part in ORDINARY:
                lab.setStyleSheet("color: #aa2828;")
            hl.addWidget(lab)
            hl.addStretch(1)
            for txt, tip, fn in (("✎", f"Zmień nazwę części „{part}”", lambda _=False, p=part: self.rename_part(p)),
                                 ("🗑", f"Usuń część „{part}” z zestawu", lambda _=False, p=part: self.delete_part(p)),
                                 ("✚", f"Wstaw nową część po „{part}”", lambda _=False, p=part: self.insert_part(p))):
                b = QToolButton()
                b.setText(txt)
                b.setToolTip(tip)
                b.setAutoRaise(True)
                b.setFixedSize(34, 34)
                b.setStyleSheet("QToolButton { font-size: 15pt; }")
                b.clicked.connect(fn)
                hl.addWidget(b)
            hl.addSpacing(10)
            self.grid.addWidget(head, r, 0, Qt.AlignTop)
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(2)
            for j in range(it.childCount()):
                row = QHBoxLayout()
                notes = tree.notes(part, j)
                if it.child(j).data(0, Qt.UserRole) == TEXT_SID:      # fragment tekstowy
                    fr = notes.get('fragment') or {}
                    t = QLabel(frag_label(fr))
                    t.setStyleSheet("font-style: italic;")
                    t.setToolTip((fr.get('tekst') or '')[:800])
                    row.addWidget(t)
                    pv = QLabel((fr.get('tekst') or '').replace("\n", " ")[:90])
                    pv.setStyleSheet("color: #8a7a65; font-size: 11pt; font-style: italic;")
                    row.addWidget(pv, 1)
                    for txt, tip, fn in (("✎", _ui("Zmień fragment tekstowy"), lambda _=False, p=part, j=j: self.edit_texts(p, j)),
                                         ("✕", _ui("Usuń fragment z zestawu"), lambda _=False, p=part, j=j: self.remove(p, j))):
                        b = QPushButton(txt)
                        b.setFixedWidth(40)
                        b.setToolTip(tip)
                        b.clicked.connect(fn)
                        row.addWidget(b)
                    bl.addLayout(row)
                    continue
                t = QLabel(it.child(j).text(0) + ("  📜" if has_day_text(notes.get('dzien')) else ""))
                row.addWidget(t)
                sg = mw.db.get(it.child(j).data(0, Qt.UserRole)) or {}
                if sg.get('spiewnik'):
                    sl = QLabel(f"· {sg['spiewnik']}")
                    sl.setStyleSheet("color: #8a7a65; font-size: 11pt;")
                    sl.setToolTip("Źródło (śpiewnik)")
                    row.addWidget(sl)
                arrs = arrangements(mw.db, sg.get('id')) if sg.get('id') else []
                if len(arrs) > 1:                       # kilka nut / aranżacji – wybór od razu w wierszu
                    ac = QComboBox()
                    ac.setProperty("i18n_no", True)
                    ac.setToolTip("Aranżacja (które nuty) na tę Mszę – bez wyboru: preferowana aranżacja pieśni")
                    pref = preferred_arrangement(sg)
                    ac.addItem(_ui_t("aranżacja: preferowana ({a})", a=pref) if pref else _ui("aranżacja: pierwsze nuty"), "")
                    for stem, label, _ in arrs:
                        ac.addItem(stem, stem)
                    ac.setCurrentIndex(max(0, ac.findData(notes.get('aranzacja', ''))))
                    ac.setMaximumWidth(320)

                    def arr_set(_, ac=ac, p=part, j=j):
                        n = dict(tree.notes(p, j))
                        n['aranzacja'] = ac.currentData() or ""
                        tree.set_notes(p, j, n)
                        mw.save_set()
                    ac.activated.connect(arr_set)
                    row.addWidget(ac)
                nb = QPushButton("📝")
                nb.setFixedWidth(40)
                nb.setStyleSheet("font-size: 14pt;")
                nb.setToolTip("Uwagi: wykonawca, tonacja, uwagi, na co zwrócić uwagę")
                nb.clicked.connect(lambda _=False, p=part, j=j: self.edit_notes(p, j))
                row.addWidget(nb)
                tb = QPushButton("📜")
                tb.setFixedWidth(40)
                tb.setStyleSheet("font-size: 14pt;")
                tb.setToolTip(_ui("Teksty na ten występ: tekst dnia do tej melodii (antyfona, psalm, aklamacja) "
                                  "i fragmenty przy pieśni"))
                tb.clicked.connect(lambda _=False, p=part, j=j: self.edit_texts(p, j))
                row.addWidget(tb)
                ch = QPushButton("↺")
                ch.setFixedWidth(40)
                ch.setToolTip("Zmień tę pieśń na inną")
                ch.clicked.connect(lambda _=False, p=part, j=j: self.choose(p, replace=j))
                row.addWidget(ch)
                rm = QPushButton("✕")
                rm.setFixedWidth(40)
                rm.setToolTip("Usuń tę pieśń z zestawu")
                rm.clicked.connect(lambda _=False, p=part, j=j: self.remove(p, j))
                row.addWidget(rm)
                if j == it.childCount() - 1 and multi:
                    add = QPushButton("＋ Dodaj")
                    add.setToolTip("Dodaj kolejną pieśń do tej części")
                    add.clicked.connect(lambda _=False, p=part: self.choose(p))
                    row.addSpacing(12)
                    row.addWidget(add)
                if j == it.childCount() - 1:
                    at = QPushButton(_ui("＋ Tekst"))
                    at.setToolTip(_ui("Fragment tekstowy w tej części: tekst czytany, uwaga dla muzyków, ogłoszenie, "
                                      "tekst do nauki – osobno albo przy tej pieśni"))
                    at.clicked.connect(lambda _=False, p=part, j=j: self.add_text(p, j))
                    row.addWidget(at)
                row.addStretch(1)
                bl.addLayout(row)
                extra = []
                if has_day_text(notes.get('dzien')):
                    extra.append("📜 " + day_heading(notes['dzien']))
                extra += [frag_label(fr) for fr in notes.get('fragmenty') or []]
                if extra:
                    el = QLabel("   •   ".join(extra))
                    el.setWordWrap(True)
                    el.setStyleSheet("color: #5a6a2a; font-size: 11pt; margin-left: 14px;")
                    bl.addWidget(el)
                if notes_text(notes):
                    nl = QLabel(notes_text(notes, "   •   "))
                    nl.setObjectName("massNotes")
                    nl.setWordWrap(True)
                    nl.setMinimumWidth(640)
                    nl.setStyleSheet("color: #7a5a2a; font-size: 11pt; margin-left: 14px;")
                    nl.setToolTip(notes_text(notes))
                    bl.addWidget(nl)
            if it.childCount() == 0 or all(it.child(k).data(0, Qt.UserRole) == TEXT_SID for k in range(it.childCount())):
                row = QHBoxLayout()
                add = QPushButton("＋ Dodaj")
                add.setToolTip("Wybierz pieśń do tej części (wyszukiwanie po tytule i słowach)")
                add.clicked.connect(lambda _=False, p=part: self.choose(p))
                row.addWidget(add)
                if it.childCount() == 0:
                    at = QPushButton(_ui("＋ Tekst"))
                    at.setToolTip(_ui("Fragment tekstowy w tej części"))
                    at.clicked.connect(lambda _=False, p=part: self.add_text(p, None))
                    row.addWidget(at)
                row.addStretch(1)
                bl.addLayout(row)
            self.grid.addWidget(box, r, 1, Qt.AlignTop)
        if tree.kind == 'msza':
            add = QPushButton("✚ Dodaj część Mszy")
            add.setToolTip("Nowa część na końcu zestawu, np. „Do Maryi”, „Na zakończenie”")
            add.clicked.connect(lambda: self.insert_part(None))
            self.grid.addWidget(add, len(names), 0, Qt.AlignTop | Qt.AlignLeft)

    # --- części Mszy wprost z wykazu ---
    def insert_part(self, after):
        name, ok = QInputDialog.getText(self, "Nowa część Mszy", "Nazwa części (np. „Do Maryi”, „Na zakończenie”):")
        name = name.strip() if ok else ""
        if not name:
            return
        parts = list(MASS_PARTS)
        if name in [n for n, _ in parts]:
            QMessageBox.information(self, APP_NAME, f"Część „{name}” już jest w zestawie.")
            return
        k = [n for n, _ in parts].index(after) + 1 if after in [n for n, _ in parts] else len(parts)
        parts.insert(k, (name, True))
        self._store_parts(parts)

    def rename_part(self, part):
        name, ok = QInputDialog.getText(self, "Zmień nazwę części", f"Nowa nazwa części „{part}”:", text=part)
        name = name.strip() if ok else ""
        if not name or name == part:
            return
        if name in [n for n, _ in MASS_PARTS]:
            QMessageBox.information(self, APP_NAME, f"Część „{name}” już jest w zestawie.")
            return
        parts = [(name if n == part else n, m) for n, m in MASS_PARTS]
        if part not in [n for n, _ in MASS_PARTS]:
            parts.append((name, True))
        self._store_parts(parts, {part: name})

    def delete_part(self, part):
        it = self.mw.setlist.parts.get(part)
        n = it.childCount() if it else 0
        parts = [(x, m) for x, m in MASS_PARTS if x != part]
        if not parts:
            return
        msg = f"Usunąć część „{part}” z zestawu na Mszę?"
        if n:
            msg += f"\n\nJej pieśni ({n}) zostaną usunięte z zestawu (same pieśni zostają w bazie)."
        msg += "\n\nDomyślny układ można przywrócić w „✎ Części Mszy…”."
        if QMessageBox.question(self, APP_NAME, msg) != QMessageBox.Yes:
            return
        if it:
            it.takeChildren()
        self._store_parts(parts)

    def _store_parts(self, parts, renamed=None):
        mw = self.mw
        tree = mw.setlist
        if renamed and tree.kind == 'msza':                # pieśni idą za przemianowaną częścią
            for was, n in renamed.items():
                if was in tree.parts:
                    it = tree.parts.pop(was)
                    it.setData(0, Qt.UserRole + 1, n)
                    tree.parts[n] = it
        mw.settings.setValue("mass_parts", json.dumps(parts, ensure_ascii=False))
        apply_mass_parts(parts)
        if mw.set_kind() == 'msza':
            tree.rebuild_parts()
        mw.save_set()
        self.refresh()

    def edit_notes(self, part, j):
        mw = self.mw
        tree = mw.setlist
        it = tree.parts[part].child(j)
        notes = tree.notes(part, j)
        d = QDialog(self)
        d.setWindowTitle(f"Uwagi – {it.text(0)}")
        form = QFormLayout(d)
        form.addRow(QLabel(f"<b>{H.escape(part)}</b>: {H.escape(it.text(0))}"))
        sid = it.data(0, Qt.UserRole)
        arr = QComboBox()
        arr.setProperty("i18n_no", True)
        pref = preferred_arrangement(mw.db.get(sid)) if sid else ""
        arrs = arrangements(mw.db, sid) if sid else []
        arr.addItem(_ui_t("(preferowana: {a})", a=pref) if pref else (_ui("(pierwsze nuty)") if arrs else _ui("(brak nut)")), "")
        for stem, label, _ in arrs:
            arr.addItem(label, stem)
        arr.setCurrentIndex(max(0, arr.findData(notes.get('aranzacja', ''))))
        form.addRow("Aranżacja:", arr)
        used = []
        try:
            used = json.loads(mw.settings.value("wykonawcy", "[]") or "[]")
        except Exception:
            pass
        perf = QComboBox()
        perf.setEditable(True)
        perf.setProperty("i18n_no", True)
        perf.addItems([""] + [u for u in used if u])
        perf.setCurrentText(notes.get('wykonawca', ''))
        perf.lineEdit().setPlaceholderText("np. schola, organista, kantor, solistka…")
        key = QComboBox()
        key.setEditable(True)
        key.setProperty("i18n_no", True)
        key.addItems([""] + [f"{n}-dur" for n in ("C", "G", "D", "A", "E", "F", "B", "Es", "As")] +
                     [f"{n}-moll" for n in ("a", "e", "h", "d", "g", "c", "f", "fis")])
        key.setCurrentText(notes.get('tonacja', ''))
        key.lineEdit().setPlaceholderText("np. G-dur, o ton niżej, kapodaster 2")
        rem = QPlainTextEdit(notes.get('uwagi', ''))
        rem.setPlaceholderText("np. zwrotki 1, 3, 5; wejście po dzwonkach; organy solo przed")
        rem.setFixedHeight(80)
        att = QPlainTextEdit(notes.get('zwroc', ''))
        att.setPlaceholderText("np. nie przyspieszać w refrenie; wydłużona fermata; uważać na „Amen”")
        att.setFixedHeight(80)
        form.addRow("Wykonawca:", perf)
        form.addRow("Tonacja:", key)
        form.addRow("Uwagi:", rem)
        form.addRow("Na co zwrócić uwagę:", att)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        form.addRow(bb)
        d.resize(620, 420)
        if not d.exec():
            return
        new = {'aranzacja': arr.currentData() or "",
               'wykonawca': perf.currentText().strip(), 'tonacja': key.currentText().strip(),
               'uwagi': rem.toPlainText().strip(), 'zwroc': att.toPlainText().strip()}
        tree.set_notes(part, j, new)
        if new['wykonawca'] and new['wykonawca'] not in used:
            mw.settings.setValue("wykonawcy", json.dumps(([new['wykonawca']] + used)[:30], ensure_ascii=False))
        mw.save_set()
        self.refresh()

    def edit_texts(self, part, j):
        if self.mw.edit_set_item_texts(part, j, self):
            self.refresh()

    def add_text(self, part, j):
        """Fragment tekstowy w części part – za pozycją j (przy pieśni – do wyboru notatka przy niej)."""
        tree = self.mw.setlist
        song = j is not None and tree.parts[part].child(j) is not None and \
            tree.parts[part].child(j).data(0, Qt.UserRole) != TEXT_SID
        if self.mw.add_text_fragment(part, None if j is None else j + 1, song_target=(part, j) if song else None,
                                     parent=self):
            self.refresh()

    def remove(self, part, j):
        it = self.mw.setlist.parts[part]
        if 0 <= j < it.childCount():
            it.removeChild(it.child(j))
        self.mw.setlist._update_labels()
        self.mw.save_set()
        self.refresh()

    def edit_parts(self):
        """Własne części Mszy: dodawanie, usuwanie, zmiana nazwy i kolejności, „kilka pieśni”."""
        mw = self.mw
        d = QDialog(self)
        d.setWindowTitle("Części Mszy")
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel("Części zestawu na Mszę – kolejność, nazwy i własne części (np. „Do Maryi”, „Na zakończenie”).\n"
                             "Zaznaczone pole = w tej części może być kilka pieśni."))
        lst = QListWidget()
        f = lst.font()
        f.setPointSizeF(f.pointSizeF() * 1.4)
        lst.setFont(f)
        for n, m in MASS_PARTS:
            li = QListWidgetItem(n)
            li.setData(Qt.UserRole, n)
            li.setFlags(li.flags() | Qt.ItemIsEditable | Qt.ItemIsUserCheckable)
            li.setCheckState(Qt.Checked if m else Qt.Unchecked)
            lst.addItem(li)
        lay.addWidget(lst, 1)
        row = QHBoxLayout()

        def add():
            name, ok = QInputDialog.getText(d, "Nowa część", "Nazwa części (np. „Do Maryi”, „Na zakończenie”):")
            if ok and name.strip():
                li = QListWidgetItem(name.strip())
                li.setFlags(li.flags() | Qt.ItemIsEditable | Qt.ItemIsUserCheckable)
                li.setCheckState(Qt.Checked)
                k = lst.currentRow() + 1 if lst.currentRow() >= 0 else lst.count()
                lst.insertItem(k, li)
                lst.setCurrentRow(k)

        def move(dd):
            k = lst.currentRow()
            if k < 0 or not 0 <= k + dd < lst.count():
                return
            li = lst.takeItem(k)
            lst.insertItem(k + dd, li)
            lst.setCurrentRow(k + dd)

        def remove():
            k = lst.currentRow()
            if k >= 0:
                lst.takeItem(k)

        def defaults():
            lst.clear()
            for n, m in DEFAULT_MASS_PARTS:
                li = QListWidgetItem(n)
                li.setData(Qt.UserRole, n)
                li.setFlags(li.flags() | Qt.ItemIsEditable | Qt.ItemIsUserCheckable)
                li.setCheckState(Qt.Checked if m else Qt.Unchecked)
                lst.addItem(li)
        for txt, fn, tip in (("✚ Dodaj część…", add, "Nowa część po zaznaczonej"),
                             ("✎ Zmień nazwę", lambda: lst.currentItem() and lst.editItem(lst.currentItem()), "Też: dwuklik"),
                             ("↑", lambda: move(-1), "Wyżej"), ("↓", lambda: move(1), "Niżej"),
                             ("🗑 Usuń", remove, "Pieśni z usuniętej części przejdą do pierwszej części"),
                             ("Przywróć domyślne", defaults, "Standardowe części Mszy")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.resize(620, 560)
        if not d.exec():
            return
        parts, renamed = [], {}
        for k in range(lst.count()):
            n = lst.item(k).text().strip()
            if n and n not in [p for p, _ in parts]:
                parts.append((n, lst.item(k).checkState() == Qt.Checked))
                was = lst.item(k).data(Qt.UserRole)
                if was and was != n:
                    renamed[was] = n
        if not parts:
            return
        self._store_parts(parts, renamed)

    def clear_part(self, part):
        it = self.mw.setlist.parts[part]
        it.takeChildren()
        self.mw.setlist._update_labels()
        self.mw.save_set()
        self.refresh()

    def choose(self, part, replace=None):
        mw = self.mw
        d = QDialog(self)
        d.setWindowTitle(f"Pieśń – {part}")
        lay = QVBoxLayout(d)
        q = QLineEdit()
        q.setPlaceholderText("Szukaj: tytuł albo słowa pieśni…")
        qrow = QHBoxLayout()
        qrow.addWidget(q, 1)
        src = source_combo(mw.db, mw.settings.value("mass_src_filter", None))
        qrow.addWidget(src)
        lay.addLayout(qrow)
        lst = QListWidget()
        lay.addWidget(lst, 1)
        hint = QLabel()
        hint.setStyleSheet("color: gray;")
        lay.addWidget(hint)

        def fill():
            lst.clear()
            mw.settings.setValue("mass_src_filter", src.currentData())
            rows = mw.db.search(q.text(), source=src.currentData())
            # najpierw pieśni pasujące do tej części (tagi / tytuł), potem reszta
            guess = getattr(mw.setlist, 'guess', None)
            good = [r for r in rows if guess and guess(r['id']) == part] if not q.text().strip() else []
            for r in good + [r for r in rows if r not in good]:
                li = QListWidgetItem(("★ " if r in good else "") + r['title'] +
                                     (f"   · {r['spiewnik']}" if r['spiewnik'] else ""))
                li.setData(Qt.UserRole, r['id'])
                lst.addItem(li)
            hint.setText("★ – pasuje do tej części (tagi, tytuł). Dwuklik – wybierz." if good else "Dwuklik – wybierz.")
        q.textChanged.connect(fill)
        src.currentIndexChanged.connect(fill)
        fill()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lst.itemDoubleClicked.connect(lambda _: d.accept())
        lay.addWidget(bb)
        d.resize(520, 600)
        if d.exec() and lst.currentItem():
            sid = lst.currentItem().data(Qt.UserRole)
            song = mw.db.get(sid)
            if song:
                it = mw.setlist.parts[part]
                if replace is not None and 0 <= replace < it.childCount():
                    ch = it.child(replace)
                    ch.setText(0, song['title'])
                    ch.setData(0, Qt.UserRole, sid)
                    mw.setlist._update_labels()
                else:
                    mw.setlist.add_song(part, sid, song['title'])
                mw.save_set()
                self.refresh()

    def _liturgy(self):
        mw = self.mw
        if mw.set_kind() == 'msza':
            mw.open_liturgy()
        else:
            mw._go_liturgy()
        # po dodaniu pieśni z okna liturgii – odśwież (okno jest niemodalne)
        QTimer.singleShot(1500, self.refresh)


class ComboPage(QWidget):
    """Widok „Combo” dla muzyka przy komputerze: nuty albo tekst z akordami na całym ekranie, a z boku mały podgląd
    slajdów (bieżący i następny). W czasie pokazu podgląd idzie za rzutnikiem, a nuty / akordy za pieśnią na rzutniku."""

    MODES = (('nuty', "♪ Nuty"), ('akordy', "🎸 Tekst z akordami"), ('tekst', "Tekst"))

    def __init__(self, mw, wid):
        super().__init__()
        self.mw, self.sid, self.deck, self.i = mw, None, [], 0
        self.picker = wid.SongPicker(mw.db, mw.set_entries)
        self.picker.chosen.connect(self.show_song)
        # część główna: gotowe widoki Nut i Tekstów bez ich własnych list pieśni
        self.scores = wid.ScoresPage(mw.db, mw.set_entries, mw._attachment_pages, mw._v_play, mw._v_open,
                                     mw._v_search, mw._v_omr, mw._v_melody, minimal=True)   # Występ: tylko nuty
        self.texts = wid.TextsPage(mw.db, mw.set_entries, mw._go_slides, mw._go_edit, on_format=mw.format_text_dialog)
        for page in (self.scores, self.texts):
            page.picker.hide()
            page.layout().setContentsMargins(0, 0, 0, 0)
        self.texts.b_ch.hide()                      # akordy włącza się przyciskami trybu na górze
        self.texts.b_slides.hide()                  # Występ – tylko granie: bez edycji
        self.texts.b_edit.hide()
        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(6, 0, 6, 0)
        bar = __import__("modul_widoki").FlowLayout(stretch=False)   # wąskie okno – przyciski w drugim wierszu
        self.title = QLabel()
        self.title.setStyleSheet("font-size: 17pt; font-weight: bold;")
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # długi tytuł nie poszerza okna
        self.title.setMinimumWidth(120)
        ml.addWidget(self.title)
        self.lpref = QComboBox()                     # które nuty domyślnie: 1L (organista), 2L, 4L (schola)
        for txt, key in (("Nuty: wybrana aranżacja", ''), ("Nuty 1L – organista", '1L'), ("Nuty 2L", '2L'),
                         ("Nuty 4L – schola", '4L')):
            self.lpref.addItem(txt, key)
        self.lpref.setToolTip("Które nuty pokazywać domyślnie, gdy pieśń ma kilka: według nazwy pliku "
                              "(…_1L, …_2L, …_4L – liczba pięciolinii); bez dopasowania – wybrana / preferowana aranżacja")
        self.lpref.setCurrentIndex(max(0, self.lpref.findData(mw.settings.value("wystep_nuty", "", type=str))))
        self.lpref.currentIndexChanged.connect(lambda *_: (mw.settings.setValue("wystep_nuty", self.lpref.currentData()),
                                                           self._pick_score()))
        bar.addWidget(self.lpref)
        self.mode_btn = {}
        for key, txt in self.MODES:
            b = QPushButton(txt)
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.clicked.connect(lambda _=False, k=key: self.set_mode(k, user=True))
            bar.addWidget(b)
            self.mode_btn[key] = b
        import modul_proba as _mp
        self.start_notes = _mp.StartNotes(self._sn_source, _mp.play_buffer, compact=True, settings=mw.settings,
                                          before_sound=lambda: setattr(self, '_sn_convert', True))
        self.start_notes.setToolTip("Pierwszy dźwięk głosów S A T B (z ostatnią transpozycją z „Próby”)")
        bar.addWidget(self.start_notes)
        b = QPushButton("✎")
        b.setToolTip("Dane występu: data, godzina, okazja, miejsce, kto prowadzi, uwagi")
        b.setAccessibleName("Dane występu")
        b.clicked.connect(lambda: self.mw.edit_current_event())
        bar.addWidget(b)
        b = QPushButton("📄 PDF")
        b.setToolTip("Eksportuj zestaw w PDF: plan występu i nuty (według wyboru 1L / 2L / 4L), także teksty")
        b.clicked.connect(lambda: self.mw.export_set_pdf('wystep'))
        bar.addWidget(b)
        ml.addLayout(bar)
        self.stack = QTabWidget()
        self.stack.tabBar().hide()
        self.stack.setDocumentMode(True)
        self.stack.addTab(self.scores, "nuty")
        self.stack.addTab(self.texts, "tekst")
        ml.addWidget(self.stack, 1)
        # panel podglądu slajdów
        side = QWidget()
        side.setMinimumWidth(260)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(6, 0, 0, 0)
        self.state = QLabel()
        self.state.setWordWrap(True)
        self.state.setStyleSheet("font-weight: bold;")
        sl.addWidget(self.state)
        self.cur = SlideView()
        self.cur.setMinimumSize(240, 135)
        self.cur.setMaximumHeight(200)
        sl.addWidget(self.cur, 3)
        nav = QHBoxLayout()
        for txt, d, tip in (("◀", -1, "Poprzedni slajd"), ("▶", 1, "Następny slajd")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, d=d: self.step(d))
            nav.addWidget(b)
        sl.addLayout(nav)
        nl = QLabel("Następny:")
        nl.setStyleSheet("color: #7a6a55;")
        sl.addWidget(nl)
        self.nxt = SlideView()
        self.nxt.setMinimumSize(160, 90)
        self.nxt.setMaximumHeight(120)
        sl.addWidget(self.nxt, 2)
        self.thumbs = QListWidget()
        self.thumbs.setIconSize(QSize(112, 63))
        self.thumbs.currentRowChanged.connect(self._thumb)
        self.thumbs.setMaximumHeight(110)
        sl.addWidget(self.thumbs, 1)
        self.b_show = QPushButton("▶ Pokaż na ekranie")
        self.b_show.setObjectName("big")
        self.b_show.setToolTip("Pokaz tej pieśni od bieżącego slajdu (rzutnik / drugi ekran)")
        self.b_show.clicked.connect(self.show_toggle)
        sl.addWidget(self.b_show)
        b = QPushButton("▶ Pokaz całego zestawu")
        b.clicked.connect(lambda: self.mw.present_setlist())
        sl.addWidget(b)
        row = QHBoxLayout()
        for txt, fn, tip in (("■ Czarny", lambda: self._act('black'), "Czarny ekran na rzutniku (B)"),
                             ("○ Tło", lambda: self._act('clean'), "Samo tło bez tekstu (C)")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        sl.addLayout(row)
        self.follow = QCheckBox("Nuty idą za pieśnią na rzutniku")
        self.follow.setToolTip("W pokazie zestawu nuty / akordy same przechodzą do pieśni, która jest na rzutniku")
        self.follow.setChecked(mw.settings.value("combo_follow", True, type=bool))
        self.follow.toggled.connect(lambda on: mw.settings.setValue("combo_follow", on))
        sl.addWidget(self.follow)
        self.track_box = self._build_tracking()
        self.track_box.setVisible(mw.settings.value("eksperymenty", False, type=bool))   # funkcja eksperymentalna
        sl.addWidget(self.track_box)
        side_scroll = QScrollArea()                 # panel boczny przewija się na niskich ekranach
        side_scroll.setWidget(side)
        side_scroll.setWidgetResizable(True)
        side_scroll.setFrameShape(QFrame.NoFrame)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sp = QSplitter()
        sp.addWidget(self.picker)
        sp.addWidget(main)
        sp.addWidget(side_scroll)
        sp.setSizes([260, 900, 360])
        sp.setStretchFactor(1, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 6)
        lay.addWidget(sp)
        self.mode = mw.settings.value("combo_mode", "", type=str)    # "" = samo: nuty, gdy są, inaczej akordy

    # --- śledzenie gry / śpiewu (eksperymentalne): tempo z mikrofonu → pozycja w tekście → slajd z wyprzedzeniem
    def _build_tracking(self):
        mw = self.mw
        box = QGroupBox("🎹 Śledzenie gry (eksperymentalne)")
        box.setToolTip("Program słucha organów / śpiewu przez mikrofon, liczy tempo (sylaby na minutę) i przesuwa "
                       "podświetlenie w tekście. Pauza między zwrotkami wyrównuje pozycję. Nic nie jest nagrywane.")
        g = QVBoxLayout(box)
        g.setSpacing(3)
        row = QHBoxLayout()
        self.listen = QCheckBox("🎤 Słuchaj")
        self.listen.toggled.connect(self._listen_toggled)
        row.addWidget(self.listen)
        self.dev = QComboBox()
        self.dev.setToolTip("Mikrofon albo wejście liniowe (np. z miksera)")
        self.dev.setProperty("i18n_no", True)
        row.addWidget(self.dev, 1)
        g.addLayout(row)
        self.level = QProgressBar()
        self.level.setRange(0, 50)
        self.level.setTextVisible(False)
        self.level.setFixedHeight(8)
        g.addWidget(self.level)
        row = QHBoxLayout()
        self.tempo_lbl = QLabel("♩ –")
        row.addWidget(self.tempo_lbl, 1)
        b = QPushButton("👆 Stuknij tempo")
        b.setToolTip("Stukaj w rytm sylab (co najmniej 3 razy) – ustawia tempo, gdy mikrofon go nie łapie")
        b.clicked.connect(self._tap)
        row.addWidget(b)
        g.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Wyprzedzenie:"))
        self.lead = QSpinBox()
        self.lead.setRange(0, 10)
        self.lead.setSuffix(" syl.")
        self.lead.setToolTip("Ile sylab przed końcem tekstu na slajdzie pokazać następny slajd")
        self.lead.setValue(mw.settings.value("sledz_lead", 3, type=int))
        self.lead.valueChanged.connect(lambda v: (mw.settings.setValue("sledz_lead", v),
                                                  self.fol and setattr(self.fol, 'lead', float(v))))
        row.addWidget(self.lead)
        row.addStretch(1)
        g.addLayout(row)
        self.auto = QCheckBox("Sam przełączaj slajdy")
        self.auto.setToolTip("Wyłączone: program tylko podpowiada (➡ teraz następny slajd). Włączone: przełącza sam – "
                             "klawisze, pilot i gładzik dalej mają pierwszeństwo")
        self.auto.setChecked(mw.settings.value("sledz_auto", False, type=bool))
        self.auto.toggled.connect(lambda on: mw.settings.setValue("sledz_auto", on))
        g.addWidget(self.auto)
        row = QHBoxLayout()
        self.words_chk = QCheckBox("🗣 Słuchaj też słów")
        self.words_chk.setToolTip("Rozpoznawanie słów (bez internetu): poprawia miejsce w tekście, gdy liczenie sylab się "
                                  "pomyli, i wraca do refrenu przy repetycji. Za pierwszym razem program pobiera model "
                                  "języka (ok. 50 MB)")
        self.words_chk.toggled.connect(self._words_toggled)
        row.addWidget(self.words_chk)
        self.b_find = QPushButton("🔎 Rozpoznaj pieśń")
        self.b_find.setCheckable(True)
        self.b_find.setToolTip("Program słucha i szuka w bazie pieśni po śpiewanych słowach; "
                               "trafioną pieśń otwiera sam (gdy nie trwa pokaz) albo kliknij ją na liście")
        self.b_find.toggled.connect(self._find_toggled)
        row.addWidget(self.b_find)
        g.addLayout(row)
        self.heard_lbl = QLabel()
        self.heard_lbl.setWordWrap(True)
        self.heard_lbl.setStyleSheet("color: #7a6a55; font-style: italic;")
        g.addWidget(self.heard_lbl)
        self.found = QListWidget()
        self.found.setMaximumHeight(80)
        self.found.itemDoubleClicked.connect(lambda it: self._open_found(it.data(Qt.UserRole)))
        self.found.itemClicked.connect(lambda it: self._open_found(it.data(Qt.UserRole)))
        self.found.hide()
        g.addWidget(self.found)
        self.heard, self.widx, self.spotter, self._spot_n = [], None, None, 0
        self.lyric = QLabel()
        self.lyric.setWordWrap(True)
        self.lyric.setTextFormat(Qt.RichText)
        self.lyric.setMinimumHeight(70)
        self.lyric.setStyleSheet("font-size: 12pt;")
        g.addWidget(self.lyric)
        self.fol, self.lis, self._own_move = None, None, False
        self.ttimer = QTimer(self)
        self.ttimer.setInterval(50)
        self.ttimer.timeout.connect(self._track_tick)
        return box

    def _fill_devices(self):
        import modul_sledzenie as ms
        cur = self.mw.settings.value("sledz_device", None)
        self.dev.blockSignals(True)
        self.dev.clear()
        self.dev.addItem(_ui("domyślny mikrofon"), None)
        for i, name in ms.input_devices():
            self.dev.addItem(name, i)
        k = self.dev.findData(int(cur)) if cur not in (None, "") else 0
        self.dev.setCurrentIndex(max(0, k))
        self.dev.blockSignals(False)

    def _new_follower(self):
        import modul_sledzenie as ms
        spm = self.fol.tempo.spm if self.fol else self.mw.settings.value("sledz_spm", 72.0, type=float)
        self.fol = ms.Follower(self.deck, self.i, spm=spm, lead=float(self.lead.value()))
        self.widx = ms.WordIndex(self.fol.tl)
        self.heard = []                             # słowa z poprzedniej pieśni / wyszukiwania nie liczą się
        if getattr(self.lis, "words", None) and not self.b_find.isChecked():
            self.lis.words.set_words(self._grammar())

    def _listen_toggled(self, on):
        import modul_sledzenie as ms
        if on:
            if not self.dev.count():
                self._fill_devices()
            dev = self.dev.currentData()
            self.mw.settings.setValue("sledz_device", "" if dev is None else dev)
            self.lis = ms.Listener(dev)
            try:
                self.lis.start()
            except Exception as e:
                self.lis = None
                self.listen.blockSignals(True)
                self.listen.setChecked(False)
                self.listen.blockSignals(False)
                QMessageBox.warning(self, APP_NAME, _ui("Nie udało się włączyć mikrofonu:") + f"\n{e}")
                return
            self._new_follower()
            self.ttimer.start()
        else:
            self.ttimer.stop()
            if self.words_chk.isChecked():
                self.words_chk.setChecked(False)
            if self.lis:
                self.lis.stop()
            self.lis = None
            if self.fol:
                self.mw.settings.setValue("sledz_spm", round(self.fol.tempo.spm, 1))
            self.level.setValue(0)
            self.lyric.setText("")
            self.nxt.setStyleSheet("")

    def _tap(self):
        if not self.fol:
            self._new_follower()
        self.fol.tempo.tap()
        self.tempo_lbl.setText(_ui_t("♩ ≈ {a} sylab/min", a=round(self.fol.tempo.spm)))

    def _track_tick(self):
        if not (self.lis and self.fol):
            return
        if self.fol.tl.slides and len(self.fol.tl) != len(self.deck):
            self._new_follower()
        moved = None
        for t, db, onset, noise in self.lis.read():
            for ev in self.fol.update(t, db, onset, noise):
                if ev[0] == 'advance':
                    moved = ev[1]
            self.level.setValue(int(max(0, min(50, db - noise))))
        jump = self._words_tick()
        if jump is not None:
            moved = jump
        self.tempo_lbl.setText(_ui_t("♩ ≈ {a} sylab/min", a=round(self.fol.tempo.spm)) +
                               {"czeka": "  ·  " + _ui("czekam na grę"), "pauza": "  ·  " + _ui("pauza")}.get(self.fol.state, ""))
        if moved is not None:
            if self.auto.isChecked():
                self._own_move = True
                pr = getattr(self.mw, 'present', None)
                if pr is not None:
                    pr.show_index(moved)
                else:
                    self.show_slide(moved)
                self._own_move = False
                self.nxt.setStyleSheet("")
            else:
                self.nxt.setStyleSheet("border: 4px solid #B03030;")   # podpowiedź: teraz następny slajd
        self._render_lyric()

    def _render_lyric(self):
        fo = self.fol
        if not fo or not (0 <= fo.slide < len(fo.tl)):
            return
        words = fo.tl.slides[fo.slide]['words']
        k = fo.word()
        out = []
        for j, (w, _, _) in enumerate(words):
            ww = H.escape(w)
            out.append(f"<b style='color:#B03030;font-size:13pt'>{ww}</b>" if j == k else
                       f"<span style='color:#999'>{ww}</span>" if j < k else ww)
        hint = ("<br><b style='color:#B03030'>➡ " + H.escape(_ui("teraz następny slajd")) + "</b>"
                if fo.shown != self.i and not self.auto.isChecked() else "")
        self.lyric.setText(" ".join(out) + hint)

    # --- słowa
    def _ensure_words(self):
        """Moduł Vosk i model języka – za pierwszym razem instalacja / pobranie, za zgodą."""
        import importlib
        import subprocess
        from PySide6.QtWidgets import QProgressDialog
        import modul_sledzenie as ms
        if not ms.have_vosk():
            if QMessageBox.question(self, APP_NAME, _ui("Rozpoznawanie słów potrzebuje modułu Vosk (ok. 10 MB, działa bez "
                                    "internetu). Zainstalować go teraz?")) != QMessageBox.Yes:
                return False
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "vosk"],
                                   capture_output=True, text=True, timeout=600)
            finally:
                QApplication.restoreOverrideCursor()
            importlib.invalidate_caches()
            if r.returncode != 0 or not ms.have_vosk():
                QMessageBox.warning(self, APP_NAME, _ui("Instalacja się nie udała:") + "\n" + (r.stderr or r.stdout)[-1200:])
                return False
        if not ms.have_model('pl'):
            name, url, mb = ms.MODELS['pl']
            if QMessageBox.question(self, APP_NAME, _ui_t("Program pobierze polski model rozpoznawania mowy (ok. {a} MB) "
                                    "z alphacephei.com – raz, potem działa bez internetu. Pobrać?", a=mb)) != QMessageBox.Yes:
                return False
            pd = QProgressDialog(_ui("Pobieram model rozpoznawania mowy…"), _ui("Przerwij"), 0, 100, self)
            pd.setMinimumDuration(0)

            def prog(got, total):
                pd.setValue(int(100 * got / total) if total else 0)
                QApplication.processEvents()
                return not pd.wasCanceled()
            try:
                ms.download_model('pl', prog)
            except Exception as e:
                pd.close()
                QMessageBox.warning(self, APP_NAME, _ui("Nie udało się pobrać modelu:") + f"\n{e}")
                return False
            pd.close()
        return True

    def _grammar(self):
        """Słowa bieżącej pieśni (pisownia z tekstu, małe litery) – zawężony słownik rozpoznawania."""
        import modul_sledzenie as ms
        if not self.fol:
            return None
        self.widx = ms.WordIndex(self.fol.tl)
        return sorted({w.lower() for sl in self.fol.tl.slides for w, _, _ in sl['words']})

    def _words_toggled(self, on):
        import modul_sledzenie as ms
        if on and not self.listen.isChecked():
            self.listen.setChecked(True)
            if not self.listen.isChecked():
                self.words_chk.setChecked(False)
                return
        if on:
            if not self._ensure_words():
                self.words_chk.blockSignals(True)
                self.words_chk.setChecked(False)
                self.words_chk.blockSignals(False)
                return
            try:
                ws = ms.WordStream('pl')
            except Exception as e:
                QMessageBox.warning(self, APP_NAME, _ui("Nie udało się uruchomić rozpoznawania słów:") + f"\n{e}")
                self.words_chk.setChecked(False)
                return
            ws.set_words(None if self.b_find.isChecked() else self._grammar())
            self.lis.words = ws
            self.heard = []
        else:
            if getattr(self.lis, "words", None):
                self.lis.words.stop()
                self.lis.words = None
            self.heard_lbl.setText("")
            if self.b_find.isChecked():
                self.b_find.setChecked(False)

    def _find_toggled(self, on):
        self.found.setVisible(on)
        self.found.clear()
        if on and not self.words_chk.isChecked():
            self.words_chk.setChecked(True)
            if not self.words_chk.isChecked():
                self.b_find.setChecked(False)
                return
        if on and self.spotter is None:
            import modul_sledzenie as ms
            db = self.mw.db
            self.spotter = ms.SongSpotter([(r['id'], r['title'], f"{r['refren']} {r['zwrotki']}") for r in
                                           db.con.execute("SELECT id, title, refren, zwrotki FROM songs")])
        self.heard = []
        if getattr(self.lis, "words", None):
            self.lis.words.set_words(None if on else self._grammar())

    def _open_found(self, sid):
        if not sid:
            return
        self.b_find.setChecked(False)
        self.picker.select(sid)
        self.show_song(sid)

    def _words_tick(self):
        """Rozpoznane słowa → wyszukiwanie pieśni albo korekta miejsca w tekście (także repetycja refrenu)."""
        ws = getattr(self.lis, "words", None)
        if ws is None:
            return None
        new, partial = ws.read()
        self.heard = (self.heard + new)[-40:]
        tail = self.heard + partial
        self.heard_lbl.setText("🗣 " + " ".join(tail[-10:]) if tail else "")
        if self.b_find.isChecked():
            if len(self.heard) != self._spot_n and len(self.heard) >= 3:
                self._spot_n = len(self.heard)
                res = self.spotter.search(self.heard[-14:], 3)
                self.found.clear()
                for score, sid, title in res:
                    it = QListWidgetItem(f"{title}   ({score:.0f})")
                    it.setData(Qt.UserRole, sid)
                    self.found.addItem(it)
                if res and res[0][0] >= 12 and (len(res) < 2 or res[0][0] >= 1.6 * res[1][0]) \
                        and not self._presenting() and res[0][1] != self.sid:
                    self._open_found(res[0][1])          # pewne trafienie – otwórz i śledź
            return None
        if not new and not partial or not self.widx or not self.fol:
            return None
        cur = self.widx.flat_index(self.fol.slide, self.fol.pos)
        hit = self.widx.locate(tail[-7:], cur)
        if not hit:
            return None
        j, _ = hit
        slide, end, _ = self.widx.tok[j]
        if slide != self.fol.slide or abs(end - self.fol.pos) > 3:
            return self.fol.resync(slide, end)
        return None

    def _manual_slide(self, i):
        """Slajd zmieniony ręcznie (klawisz, pilot, miniatura) – śledzenie zaczyna od tego slajdu."""
        if self.fol and not self._own_move and i != self.fol.shown:
            self.fol.jump(i)
        if self.fol and i == self.fol.shown:
            self.nxt.setStyleSheet("")

    # --- pieśń
    def refresh(self):
        self.picker.refresh()
        if self.sid is None and self.picker.list.count():
            self.picker.list.setCurrentRow(0)
        if hasattr(self, 'dev') and not self.dev.count():
            self._fill_devices()
        self._sync_present()

    def show_song(self, sid, keep_slide=False):
        s = self.mw.db.get(sid) if sid else None
        if not s:
            return
        same = sid == self.sid
        self.sid = sid
        self.mw._set_cur(sid)
        self.title.setText(s['title'])
        self.scores.show_song(sid)
        self._pick_score()
        self.texts.show_song(sid)
        self.start_notes.refresh()
        has_sc = self.scores.files.count() > 0
        has_ch = bool((s.get('akordy') or '').strip())
        self.mode_btn['nuty'].setEnabled(has_sc)
        self.mode_btn['akordy'].setEnabled(has_ch)
        want = self.mode or ('nuty' if has_sc else 'akordy' if has_ch else 'tekst')
        if want == 'nuty' and not has_sc or want == 'akordy' and not has_ch:
            want = 'akordy' if has_ch else 'tekst' if not has_sc else 'nuty'
        self.set_mode(want)
        if not self._presenting():
            self.deck = build_song_deck(s)[0]
            self._fill_thumbs()
            self.show_slide(self.i if same and keep_slide else 0)
            if getattr(self, 'lis', None):
                self._new_follower()

    def _sn_source(self):
        """Głosy do „pierwszego dźwięku” w Występie – z nut pokazanej pieśni (MIDI z MuseScore albo plik MIDI)."""
        import modul_nuty as mn
        import modul_proba as mp
        convert, self._sn_convert = getattr(self, '_sn_convert', False), False
        sid = self.sid
        if not sid:
            return [], 0, 0.0, 'wb:aa', None
        db = self.mw.db
        cand = [self.scores.aid()] if self.scores.aid() else []
        cand += [a['id'] for a in db.attachments(sid) if a['name'].lower().endswith(SCORE_EXT)]
        cand += [a['id'] for a in db.attachments(sid) if a['name'].lower().endswith(('.mid', '.midi', '.kar'))]
        voices = []
        cache = self.__dict__.setdefault('_sn_cache', {})
        for aid in cand:
            if aid in cache:
                voices = cache[aid]
                break
            a = db.attachment(aid)
            if not a:
                continue
            low = a['name'].lower()
            mid = None
            if low.endswith(('.mid', '.midi', '.kar')):
                mid = bytes(a['data'])
            elif low.endswith(SCORE_EXT):
                d = db.get_derived(aid)
                if d and d['mid']:
                    mid = bytes(d['mid'])
                elif convert:
                    QApplication.setOverrideCursor(Qt.WaitCursor)
                    try:
                        mid = self.mw._derived_now(aid, a['name'], a['data'])[1]
                    except Exception:
                        mid = None
                    finally:
                        QApplication.restoreOverrideCursor()
            if not mid:
                continue
            try:
                raw, _ = mn.load_midi(mid)
                voices = mp.apply_saved_names(mn.prepare_voices(raw, split=True), mid, self.mw.settings)
            except Exception:
                voices = []
            cache[aid] = voices
            if voices:
                break
        tr = self.mw.settings.value(f"proba_transp/{sid}", 0, type=int)
        return voices, tr, 0.0, 'wb:aa', None

    def _pick_score(self):
        """Nuty do pokazania: według ustawienia 1L / 2L / 4L (nazwa pliku), inaczej aranżacja z zestawu / preferowana."""
        if not self.sid or not self.scores.files.count():
            return
        want = self.lpref.currentData() if hasattr(self, 'lpref') else ''
        idx = -1
        if want:
            rx = re.compile(r"(?<![0-9])" + want[0] + r"\s*l(?![a-ząćęłńóśźż])", re.I)
            for k in range(self.scores.files.count()):
                row = self.mw.db.attachment(self.scores.files.itemData(k))
                if row and rx.search(os.path.splitext(row['name'])[0]):
                    idx = k
                    break
        if idx < 0:
            entries = self.mw.set_items()                # z fragmentami – numer pozycji w części jak w drzewie
            kk = next((n for n, (_, x) in enumerate(entries) if x == self.sid), None)
            notes = {}
            if kk is not None:
                part = entries[kk][0]
                notes = self.mw.setlist.notes(part, sum(1 for p_, _ in entries[:kk] if p_ == part))
            arr = self.mw.song_arrangement(self.sid, notes)[0]
            aid = self.mw.arrangement_attachment(self.sid, arr) if arr else None
            idx = self.scores.files.findData(aid) if aid else -1
        if idx >= 0 and idx != self.scores.files.currentIndex():
            self.scores.files.setCurrentIndex(idx)

    def set_experimental(self, on):
        """Ustawienia → Funkcje eksperymentalne: pokazuje albo chowa śledzenie gry i słów (schowane = wyłączone)."""
        if not on and getattr(self, 'listen', None) is not None and self.listen.isChecked():
            self.listen.setChecked(False)
        self.track_box.setVisible(on)

    def set_mode(self, key, user=False):
        if user:
            self.mode = key
            self.mw.settings.setValue("combo_mode", key)
        self.mode_btn[key].setChecked(True)
        if key == 'nuty':
            self.stack.setCurrentWidget(self.scores)
        else:
            self.stack.setCurrentWidget(self.texts)
            self.texts.b_ch.setChecked(key == 'akordy')
            self.texts.render()

    # --- slajdy
    def _presenting(self):
        return getattr(self.mw, 'present', None) is not None

    def _fill_thumbs(self):
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        for k, sl in enumerate(self.deck):
            lab = f"{k + 1}" + (f"  {sl.title}" if self._presenting() and sl.title and
                                (k == 0 or self.deck[k - 1].song_id != sl.song_id) else "")
            self.thumbs.addItem(QListWidgetItem(QIcon(slide_pixmap(sl, 112)), lab))
        self.thumbs.blockSignals(False)

    def show_slide(self, i):
        if not self.deck:
            self.cur.set_slide(None)
            self.nxt.set_slide(None)
            self.state.setText(_ui("Ta pieśń nie ma tekstu."))
            return
        self.i = max(0, min(i, len(self.deck) - 1))
        self.cur.set_slide(self.deck[self.i])
        self.nxt.set_slide(self.deck[self.i + 1] if self.i + 1 < len(self.deck) else None)
        self.thumbs.blockSignals(True)
        self.thumbs.setCurrentRow(self.i)
        self.thumbs.blockSignals(False)
        pr = getattr(self.mw, 'present', None)
        if pr is not None:
            self.cur.black, self.cur.clean = pr.black, pr.clean      # podgląd pokazuje to, co widać na rzutniku
            self.state.setText(_ui_t("● Na rzutniku: slajd {a} / {b}", a=self.i + 1, b=len(self.deck)))
            self.state.setStyleSheet("font-weight: bold; color: #B03030;")
        else:
            self.state.setText(_ui_t("Podgląd slajdów (pokaz wyłączony): {a} / {b}", a=self.i + 1, b=len(self.deck)))
            self.state.setStyleSheet("font-weight: bold; color: #7a6a55;")
        self.b_show.setText(_ui("■ Zakończ pokaz") if pr is not None else _ui("▶ Pokaż na ekranie"))

    def _thumb(self, row):
        pr = getattr(self.mw, 'present', None)
        if pr is not None:
            pr.show_index(row)
        else:
            self.show_slide(row)
            self._manual_slide(row)

    def step(self, d):
        pr = getattr(self.mw, 'present', None)
        if pr is not None:
            pr.do_action('next' if d > 0 else 'prev')
        else:
            self.show_slide(self.i + d)
            self._manual_slide(self.i)

    def _act(self, a):
        pr = getattr(self.mw, 'present', None)
        if pr is not None:
            pr.do_action(a)
            self.show_slide(pr.i)

    def show_toggle(self):
        pr = getattr(self.mw, 'present', None)
        if pr is not None:
            pr.close()
            return
        if self.deck:
            self.mw._open_present(self.deck, self.i, False)
            self._sync_present()

    # --- pokaz: podgląd za rzutnikiem
    def showEvent(self, e):
        super().showEvent(e)
        if getattr(self, '_stale', False) and getattr(self.mw, 'present', None):
            QTimer.singleShot(0, self.mw._combo_sync)

    def _sync_present(self):
        pr = getattr(self.mw, 'present', None)
        if pr is None:
            return
        if self.deck is not pr.deck:
            self.deck = pr.deck
            self._fill_thumbs()
        self.on_present(pr.i)

    def on_present(self, i):
        pr = getattr(self.mw, 'present', None)
        if pr is None:
            return
        if self.deck is not pr.deck:
            self.deck = pr.deck
            self._fill_thumbs()
            if getattr(self, 'lis', None):
                self.i = i
                self._new_follower()
        self.show_slide(i)
        if hasattr(self, 'fol'):
            self._manual_slide(i)
        sid = self.deck[i].song_id if 0 <= i < len(self.deck) else None
        if sid and sid != self.sid and self.follow.isChecked():
            self.show_song(sid)
            self.picker.select(sid)

    def on_present_closed(self):
        s = self.mw.db.get(self.sid) if self.sid else None
        self.deck = build_song_deck(s)[0] if s else []
        self._fill_thumbs()
        self.show_slide(0)
        if getattr(self, 'lis', None):
            self._new_follower()


class RehearsalPage(QWidget):
    """Widok „Próba”: nuty (z kursorem) albo tekst z akordami, a z boku duży odtwarzacz głosów z nut MuseScore /
    MusicXML / MIDI: mikser z ustawieniami, tempo, transpozycja, chór „aa”, metronom, fragment A–B,
    widmo barwy i intonacja z mikrofonu, nagranie fragmentu."""

    MODES = (('nuty', "♪ Nuty"), ('akordy', "🎸 Tekst z akordami"))

    def __init__(self, mw, wid):
        super().__init__()
        import modul_proba
        self.mw, self.sid, self.follow, self._src = mw, None, None, None
        self.picker = wid.SongPicker(mw.db, mw.set_entries)
        self.picker.chosen.connect(self.show_song)
        self.scores = wid.ScoresPage(mw.db, mw.set_entries, mw._attachment_pages, lambda sid, aid: self.load_sound(),
                                     mw._v_open, mw._v_search, mw._v_omr, mw._v_melody, on_edit=mw.edit_score)
        self.texts = wid.TextsPage(mw.db, mw.set_entries, mw._go_slides, mw._go_edit, on_format=mw.format_text_dialog)
        for page in (self.scores, self.texts):
            page.picker.hide()
            page.layout().setContentsMargins(0, 0, 0, 0)
        self.texts.b_ch.hide()
        self.scores.b_play.setText("🎧 Do odtwarzacza")
        self.scores.b_play.setToolTip("Głosy z tego pliku do odtwarzacza próby (obok)")
        self.scores.files.currentIndexChanged.connect(lambda *_: QTimer.singleShot(0, self.load_sound))
        for b in self.scores.findChildren(QPushButton):     # w „Próbie” mniej przycisków nad nutami – więcej miejsca na panel
            if b.text() in ("Otwórz w MuseScore", "🎼 Edytor melodii"):
                b.hide()
        self.scores.empty.hide()
        self.score_box = self.scores.scroll.parentWidget().layout()
        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(6, 0, 6, 0)
        bar = QHBoxLayout()
        self.title = QLabel()
        self.title.setStyleSheet("font-size: 17pt; font-weight: bold;")
        bar.addWidget(self.title, 1)
        self.arr_lbl = QLabel()
        self.arr_lbl.setStyleSheet("color: #7a6a55;")
        bar.addWidget(self.arr_lbl)
        self.cursor_chk = QCheckBox("Kursor w nutach")
        self.cursor_chk.setToolTip("Nuty przewijają się za odtwarzaniem; kliknij nutę, by tam przeskoczyć "
                                   "(pliki MuseScore / MusicXML)")
        self.cursor_chk.setChecked(mw.settings.value("proba_cursor", True, type=bool))
        self.cursor_chk.toggled.connect(lambda on: (mw.settings.setValue("proba_cursor", on), self._show_follow()))
        bar.addWidget(self.cursor_chk)
        self.mode_btn = {}
        for key, txt in self.MODES:
            b = QPushButton(txt)
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.clicked.connect(lambda _=False, k=key: self.set_mode(k))
            bar.addWidget(b)
            self.mode_btn[key] = b
        b = QPushButton("📄 PDF")
        b.setToolTip("Eksportuj zestaw w PDF: plan występu, teksty pieśni i nuty")
        b.clicked.connect(lambda: self.mw.export_set_pdf('proba'))
        bar.addWidget(b)
        ml.addLayout(bar)
        self.stack = QTabWidget()
        self.stack.tabBar().hide()
        self.stack.setDocumentMode(True)
        self.stack.addTab(self.scores, "nuty")
        self.stack.addTab(self.texts, "tekst")
        ml.addWidget(self.stack, 1)
        self.panel = modul_proba.RehearsalPanel(mw.settings, on_save_to_song=self._save_to_song)
        self.panel.position.connect(self._pos)
        sec = modul_proba.Section("📝 Uwagi w zestawie", "uwagi", True, mw.settings)   # te same pola co w „Zestawie”
        nl = QVBoxLayout(sec.body)
        self.notes_info = QLabel()
        self.notes_info.setWordWrap(True)
        self.notes_info.setStyleSheet("color: #7a6a55;")
        nl.addWidget(self.notes_info)
        self.b_add_set = QPushButton("＋ Dodaj tę pieśń do zestawu")
        self.b_add_set.clicked.connect(self._add_to_set)
        nl.addWidget(self.b_add_set)
        self.notes_form = NotesForm(mw, compact=True)
        self.notes_form.on_saved = self._apply_arrangement
        nl.addWidget(self.notes_form)
        pl = self.panel.layout()
        pl.insertWidget(pl.count() - 1, sec)
        self.panel.transpose.valueChanged.connect(self._transp_changed)
        view = self.panel.view                      # widmo barwy: szeroki pas pod nutami (dłuższa historia)
        view.setParent(None)
        view.setMinimumHeight(200)
        view.setMaximumHeight(300)
        view.setToolTip("Widmo głosu z mikrofonu. Zielone linie: nuta z partytury (Twój głos) i jej harmoniczne; "
                                   "kropki: Twój głos (zielone – czysto, żółte – do 50 ct, czerwone – dalej). Na dole: widmo "
                                   "chwilowe, F1/F2 – formanty (samogłoska), pomarańczowy pas – formant śpiewaczy.")
        ml.addWidget(view)
        view.hide()
        self.panel.mic_changed.connect(view.setVisible)
        side = QScrollArea()
        side.setWidget(self.panel)
        side.setWidgetResizable(True)
        side.setFrameShape(QFrame.NoFrame)
        side.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)   # przy dużym powiększeniu na wąskim ekranie
        side.setMinimumWidth(400)
        sp = QSplitter()
        self.split, self.side = sp, side
        sp.addWidget(self.picker)
        sp.addWidget(main)
        sp.addWidget(side)
        sp.setSizes([230, 760, 500])
        self.panel.zoom_changed.connect(self._panel_zoom)
        sp.setStretchFactor(1, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 6)
        lay.addWidget(sp)
        sc = QShortcut(QKeySequence(Qt.Key_Space), self)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        sc.activated.connect(self.panel.toggle)

    def refresh(self):
        self.picker.refresh()
        if self.sid is None and self.picker.list.count():
            self.picker.list.setCurrentRow(0)
        if self.sid:
            self.update_notes()

    def show_song(self, sid):
        s = self.mw.db.get(sid) if sid else None
        if not s:
            return
        self.sid = sid
        self.mw._set_cur(sid)
        self.title.setText(s['title'])
        self.scores.show_song(sid)
        self._apply_arrangement()
        self.texts.show_song(sid)
        has_ch = bool((s.get('akordy') or '').strip())
        self.mode_btn['akordy'].setEnabled(has_ch)
        self.set_mode('nuty' if self.scores.files.count() or not has_ch else 'akordy')
        tp = self.panel.transpose                  # ostatnia transpozycja tej pieśni (trafia też do planu występu)
        tp.blockSignals(True)
        tp.setValue(self.mw.settings.value(f"proba_transp/{sid}", 0, type=int))
        tp.blockSignals(False)
        self.panel._update_labels()
        self.load_sound()
        self.update_notes()

    def _set_notes(self):
        entries = self.mw.set_items()
        k = next((i for i, (_, sid) in enumerate(entries) if sid == self.sid), None)
        if k is None:
            return {}
        part = entries[k][0]
        return self.mw.setlist.notes(part, sum(1 for p, _ in entries[:k] if p == part))

    def _apply_arrangement(self):
        """Nuty aranżacji wybranej w zestawie (albo preferowanej) – od razu w widoku i w odtwarzaczu."""
        stem, label, how = self.mw.song_arrangement(self.sid, self._set_notes())
        self.arr_lbl.setText(_ui_t("Aranżacja: {a}", a=stem) + (f" ({_ui('z zestawu')})" if how == 'zestaw' else
                                                                 f" ({_ui('preferowana')})") if stem else "")
        if not stem:
            return
        aid = self.mw.arrangement_attachment(self.sid, stem)
        i = self.scores.files.findData(aid) if aid else -1
        if i >= 0 and i != self.scores.files.currentIndex():
            self.scores.files.setCurrentIndex(i)

    def update_notes(self):
        """Pola uwag: pieśń z zestawu (pierwsze wystąpienie) albo informacja, że jej tam nie ma."""
        if not self.sid:
            return
        entries = self.mw.set_items()
        k = next((i for i, (_, sid) in enumerate(entries) if sid == self.sid), None)
        if k is None:
            self.notes_form.set_target(None, self.sid)
            self.notes_form.head.setText("")
            self.notes_info.setText(_ui("Tej pieśni nie ma w bieżącym zestawie – uwagi (wykonawca, tonacja…) wpisuje się "
                                        "do pieśni w zestawie."))
            self.notes_info.show()
            self.b_add_set.show()
            return
        part = entries[k][0]
        j = sum(1 for p, _ in entries[:k] if p == part)
        self.notes_info.hide()
        self.b_add_set.hide()
        self.notes_form.set_target((part, j), self.sid)
        self.notes_form.head.setText(_ui_t("Pieśń nr {n} w zestawie", n=sum(1 for _, x in entries[:k] if x != TEXT_SID) + 1) +
                                     (f" – {_ui(part)}" if part != FREE_PART else ""))

    def _add_to_set(self):
        mw = self.mw
        sg = mw.db.get(self.sid) if self.sid else None
        if not sg:
            return
        part = FREE_PART if mw.set_kind() != 'msza' else (guess_mass_part(sg) or "Przed mszą")
        mw.setlist.add_song(part, self.sid, sg['title'])
        mw.setlist._update_labels()
        mw.save_set()
        self.update_notes()

    def _transp_changed(self, k):
        if self.sid:
            self.mw.settings.setValue(f"proba_transp/{self.sid}", k)
            self.notes_form.refresh_auto()

    def set_mode(self, key):
        self.mode_btn[key].setChecked(True)
        if key == 'nuty':
            self.stack.setCurrentWidget(self.scores)
        else:
            self.stack.setCurrentWidget(self.texts)
            self.texts.b_ch.setChecked(True)
            self.texts.render()

    def _playable(self):
        """Plik z głosami: zaznaczony w „Nuty”, a gdy to obraz (PDF, skan) – pierwszy plik nut albo MIDI pieśni."""
        db = self.mw.db
        cand = []
        if self.scores.aid():
            cand.append(self.scores.aid())
        cand += [a['id'] for a in db.attachments(self.sid) if a['name'].lower().endswith(SCORE_EXT)]
        cand += [a['id'] for a in db.attachments(self.sid) if a['name'].lower().endswith(('.mid', '.midi', '.kar'))]
        for aid in cand:
            a = db.attachment(aid)
            if a and a['name'].lower().endswith(SCORE_EXT + ('.mid', '.midi', '.kar')):
                return a
        return None

    def load_sound(self):
        if not self.sid:
            return
        a = self._playable()
        if not a:
            self._drop_follow()
            self.panel.clear(_ui("Ta pieśń nie ma nut MuseScore, MusicXML ani MIDI – nie ma z czego zagrać głosów. "
                                 "Dodaj plik nut (np. z MuseScore) albo wpisz melodię w edytorze."))
            return
        name, low = a['name'], a['name'].lower()
        pdf = pos = None
        if low.endswith(SCORE_EXT):
            pdf, mid, pos = self.mw._derived_now(a['id'], name, a['data'])
            if not mid:
                self._drop_follow()
                self.panel.clear(_ui("MuseScore nie przeliczył nut do MIDI – sprawdź: Ustawienia → Test MuseScore."))
                return
        else:
            mid = bytes(a['data'])
        key = (a['id'], len(mid))
        title = f"{self.title.text()} – {name}"
        self.panel.set_source(bytes(mid), title, key)
        fkey = key + (a['id'] == self.scores.aid(),)
        if fkey != self._src:
            self._make_follow(pdf, pos, bytes(mid), a['id'] == self.scores.aid())
            self._src = fkey

    def _panel_zoom(self, scale):
        """Większy panel – więcej miejsca dla niego (kosztem nut), żeby nic nie wystawało poza okno."""
        self.panel.adjustSize()
        need = self.panel.minimumSizeHint().width() + self.side.verticalScrollBar().sizeHint().width() + 8
        a, b, c = self.split.sizes()                # bez sztywnej minimalnej szerokości – okno nie może urosnąć
        if c < need:
            d = min(need - c, max(0, b - 300))
            self.split.setSizes([a, b - d, c + d])

    def _drop_follow(self):
        if self.follow is not None:
            self.follow.setParent(None)
            self.follow.deleteLater()
            self.follow = None
        self._src = None
        self.scores.scroll.show()

    def _make_follow(self, pdf, pos, mid, same_file):
        import modul_nuty as mn
        self._drop_follow()
        if not (pdf and pos and same_file):
            return
        try:
            self.follow = mn.ScoreFollow(pdf, pos, mn.midi_timing(mid))
        except Exception as e:
            print("Próba: nuty z kursorem niedostępne:", e)
            self.follow = None
            return
        self.follow.zoom = float(self.mw.settings.value("score_zoom", 0.75))
        self.follow.seek.connect(self.panel.seek_score_ms)
        if getattr(self.mw, 'sketch', None) is not None:     # szkic na nutach także w widoku z kursorem
            self.follow.set_sketch(self.mw.sketch, self.scores.sketch_key)
        self.score_box.insertWidget(self.score_box.indexOf(self.scores.scroll), self.follow, 1)
        self._show_follow()

    def _show_follow(self):
        on = self.follow is not None and self.cursor_chk.isChecked()
        if self.follow is not None:
            self.follow.setVisible(on)
        self.scores.scroll.setVisible(not on)

    def _pos(self, ms):
        if self.follow is not None and self.follow.isVisible():
            self.follow.set_time(ms)

    def _save_to_song(self, name, data):
        if not self.sid:
            return
        self.mw.db.add_attachment_bytes(self.sid, name, data, opis=_ui("Nagranie z próby"))
        self.mw.statusBar().showMessage(_ui_t("Nagranie dodane do materiałów pieśni: {a}", a=name), 8000)
        if self.mw.song and self.mw.song.get('id') == self.sid:
            try:
                self.mw.refresh_media()
            except Exception:
                pass

    def leave(self):
        self.panel.stop()
        if self.panel.b_mic.isChecked():
            self.panel.b_mic.setChecked(False)


class NotesForm(QWidget):
    """Uwagi do pieśni w zestawie (wykonawca, tonacja, uwagi, na co zwrócić uwagę) – pola na stałe w oknie,
    zapisywane od razu. Tonacja: gdy pusta, podpowiedź z nut (z ostatnią transpozycją z „Próby”)."""

    def __init__(self, mw, compact=False):
        super().__init__()
        self.mw, self.target, self._loading = mw, None, False
        lay = QFormLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.head = QLabel()
        self.head.setWordWrap(True)
        self.head.setStyleSheet("font-weight: bold;")
        lay.addRow(self.head)
        self.arr = QComboBox()
        self.arr.setProperty("i18n_no", True)
        self.arr.setToolTip("Które nuty (aranżacja) na tę okazję – bez wyboru: preferowana aranżacja pieśni")
        self.arr.currentIndexChanged.connect(lambda *_: None if self._loading else (self.refresh_auto(), self.timer.start()))
        self.perf = QComboBox()
        self.perf.setEditable(True)
        self.perf.setProperty("i18n_no", True)
        self.perf.lineEdit().setPlaceholderText("np. schola, organista, kantor, solistka…")
        krow = QHBoxLayout()
        self.key = QComboBox()
        self.key.setEditable(True)
        self.key.setProperty("i18n_no", True)
        self.key.addItems([""] + [f"{n}-dur" for n in ("C", "G", "D", "A", "E", "F", "B", "Es", "As")] +
                          [f"{n}-moll" for n in ("a", "e", "h", "d", "g", "c", "f", "fis")])
        krow.addWidget(self.key, 1)
        self.b_auto = QPushButton("↧ z nut")
        self.b_auto.setToolTip("Wpisz tonację z nut (z ostatnią transpozycją z zakładki „Próba”)")
        self.b_auto.clicked.connect(self._use_auto)
        krow.addWidget(self.b_auto)
        self.rem = QPlainTextEdit()
        self.rem.setPlaceholderText("np. zwrotki 1, 3, 5; wejście po dzwonkach; organy solo przed")
        self.att = QPlainTextEdit()
        self.att.setPlaceholderText("np. nie przyspieszać w refrenie; wydłużona fermata; uważać na „Amen”")
        for w in (self.rem, self.att):
            w.setFixedHeight(56 if compact else 80)
        lay.addRow("Aranżacja:", self.arr)
        lay.addRow("Wykonawca:", self.perf)
        lay.addRow("Tonacja:", krow)
        lay.addRow("Uwagi:", self.rem)
        lay.addRow("Na co zwrócić uwagę:", self.att)
        self.timer = QTimer(self, singleShot=True, interval=700, timeout=self._save)
        for sig in (self.perf.currentTextChanged, self.key.currentTextChanged, self.rem.textChanged, self.att.textChanged):
            sig.connect(lambda *_: None if self._loading else self.timer.start())
        self.on_saved = None
        self.set_target(None)

    def set_target(self, target, sid=None):
        """target – (część, numer w części) pieśni w zestawie albo None."""
        if self.timer.isActive():
            self.timer.stop()
            self._save()
        self.target, self.sid = target, sid
        on = target is not None
        for w in (self.arr, self.perf, self.key, self.b_auto, self.rem, self.att):
            w.setEnabled(on)
        self._loading = True
        notes = self.mw.setlist.notes(*target) if on else {}
        self.arr.clear()
        pref = preferred_arrangement(self.mw.db.get(sid)) if sid else ""
        arrs = arrangements(self.mw.db, sid) if sid else []
        self.arr.addItem(_ui_t("(preferowana: {a})", a=pref) if pref else
                         (_ui("(pierwsze nuty)") if arrs else _ui("(brak nut)")), "")
        for stem, label, _ in arrs:
            self.arr.addItem(label, stem)
        self.arr.setCurrentIndex(max(0, self.arr.findData(notes.get('aranzacja', ''))))
        used = []
        try:
            used = json.loads(self.mw.settings.value("wykonawcy", "[]") or "[]")
        except Exception:
            pass
        self.perf.clear()
        self.perf.addItems([""] + [u for u in used if u])
        self.perf.setCurrentText(notes.get('wykonawca', ''))
        self.key.setCurrentText(notes.get('tonacja', ''))
        self.rem.setPlainText(notes.get('uwagi', ''))
        self.att.setPlainText(notes.get('zwroc', ''))
        self._loading = False
        self.refresh_auto()

    def refresh_auto(self):
        auto = self.mw.song_key(self.sid, self.arr.currentData() or None)[0] if self.sid else ""
        self.key.lineEdit().setPlaceholderText(_ui_t("z nut: {a}", a=auto) if auto else _ui("np. G-dur, o ton niżej, kapodaster 2"))
        self.b_auto.setEnabled(bool(auto) and self.target is not None)

    def _use_auto(self):
        auto = self.mw.song_key(self.sid, self.arr.currentData() or None)[0] if self.sid else ""
        if auto:
            self.key.setCurrentText(auto)

    def _save(self):
        if self.target is None:
            return
        part, j = self.target
        tree = self.mw.setlist
        if part not in tree.parts or j >= tree.parts[part].childCount():
            return
        new = {'aranzacja': self.arr.currentData() or "",
               'wykonawca': self.perf.currentText().strip(), 'tonacja': self.key.currentText().strip(),
               'uwagi': self.rem.toPlainText().strip(), 'zwroc': self.att.toPlainText().strip()}
        if new == {**{k: '' for k in new}, **tree.notes(part, j)}:
            return
        tree.set_notes(part, j, new)
        used = []
        try:
            used = json.loads(self.mw.settings.value("wykonawcy", "[]") or "[]")
        except Exception:
            pass
        if new['wykonawca'] and new['wykonawca'] not in used:
            self.mw.settings.setValue("wykonawcy", json.dumps(([new['wykonawca']] + used)[:30], ensure_ascii=False))
        self.mw.save_set()
        if self.on_saved:
            self.on_saved()


class EventsPage(QWidget):
    """Występy: kalendarz i tabela zapisanych zestawów (Msze, koncerty, próby) – otwieranie, nowy, duplikat, usuwanie,
    pokaz, plan występu, na telefon."""

    def __init__(self, mw):
        super().__init__()
        self.mw = mw
        from PySide6.QtWidgets import QCalendarWidget, QTableWidget, QTableWidgetItem, QHeaderView
        self._TI = QTableWidgetItem
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 6)
        left = QVBoxLayout()
        self.cal = QCalendarWidget()
        self.cal.setGridVisible(True)
        self.cal.setFirstDayOfWeek(Qt.Monday)
        self.cal.clicked.connect(lambda *_: self.refresh(day=True))
        self.cal.currentPageChanged.connect(lambda *_: self.refresh())
        left.addWidget(self.cal)
        self.flt = QComboBox()
        for txt, key in (("Nadchodzące", 'next'), ("Ten miesiąc (kalendarz)", 'month'), ("Wybrany dzień", 'day'),
                         ("Wszystkie", 'all'), ("Minione", 'past')):
            self.flt.addItem(txt, key)
        self.flt.currentIndexChanged.connect(lambda *_: self.refresh())
        left.addWidget(self.flt)
        for txt, fn, tip in (("✚ Nowy występ w wybranym dniu", self.new_event, "Pusty zestaw z datą z kalendarza"),
                             ("⛪ Nowa Msza w wybranym dniu", lambda: self.new_event(msza=True), "Zestaw na Mszę z datą z kalendarza")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            left.addWidget(b)
        left.addStretch(1)
        lay.addLayout(left)
        right = QVBoxLayout()
        h = QLabel("📅 Kalendarz występów")
        h.setStyleSheet("font-size: 20pt; font-weight: bold;")
        right.addWidget(h)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["", "Data", "Godz.", "Występ", "Rodzaj", "Miejsce", "Pieśni"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setStyleSheet("QTableWidget { font-size: 12pt; }")
        self.table.itemDoubleClicked.connect(lambda *_: self.open_event())
        right.addWidget(self.table, 1)
        bar = __import__("modul_widoki").FlowLayout()
        for txt, fn, tip in (("📂 Otwórz i edytuj", self.open_event, "Otwiera występ w zakładce Zestaw; pieśni – też w Tekstach, "
                              "Slajdach, Nutach, Combo i Próbie"),
                             ("▶ Pokaz", lambda: self.open_event(then='show'), "Otwiera i od razu pokazuje slajdy"),
                             ("🎤 Próba", lambda: self.open_event(then='rehearsal'), "Otwiera i przechodzi do Próby"),
                             ("📋 Plan", lambda: self.open_event(then='plan'), "Plan występu"),
                             ("📱 Na telefon", lambda: self.open_event(then='phone'), "Zestaw na telefon / tablet"),
                             ("✎ Dane występu", lambda: self._sel() and self.edit_event(self._sel()),
                              "Data, godzina, okazja, miejsce, rodzaj, kto prowadzi, uwagi"),
                             ("⧉ Duplikuj", self.duplicate, "Kopia występu (np. na kolejną niedzielę)"),
                             ("✕ Usuń", self.delete, "Usuwa występ z bazy (pieśni zostają)")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            if txt.startswith("📂"):
                b.setObjectName("big")
            bar.addWidget(b)
        right.addLayout(bar)
        lay.addLayout(right, 1)

    def _events(self):
        out = []
        for z in self.mw.db.sets():
            full = self.mw.db.get_set(z['id']) or {}
            d = full.get('dane') or {}
            meta = d.get('meta') or {}
            n = sum(len(v) for v in (d.get('czesci') or {}).values()) if isinstance(d.get('czesci'), dict) else 0
            out.append({'id': z['id'], 'nazwa': z['nazwa'] or '', 'data': z['data'] or '', 'godz': meta.get('godzina', ''),
                        'opis': meta.get('opis', ''), 'prowadzi': meta.get('prowadzi', ''), 'okazja': meta.get('nazwa', ''),
                        'rodzaj': meta.get('rodzaj') or ('inny' if (z['nazwa'] or '').startswith("♪") else 'msza'),
                        'miejsce': meta.get('miejsce', ''), 'n': n})
        return out

    def refresh(self, day=False):
        from PySide6.QtGui import QTextCharFormat
        if day:
            self.flt.blockSignals(True)
            self.flt.setCurrentIndex(self.flt.findData('day'))
            self.flt.blockSignals(False)
        ev = self._events()
        fmt = QTextCharFormat()                           # dni z występami – pogrubione i podkreślone w kalendarzu
        self.cal.setDateTextFormat(QDate(), QTextCharFormat())
        fmt.setFontWeight(QFont.Bold)
        fmt.setFontUnderline(True)
        fmt.setForeground(QColor("#7A2E3A"))
        for e in ev:
            try:
                self.cal.setDateTextFormat(QDate.fromString(e['data'], "yyyy-MM-dd"), fmt)
            except Exception:
                pass
        today = datetime.date.today().isoformat()
        sel = self.cal.selectedDate().toString("yyyy-MM-dd")
        y, m = self.cal.yearShown(), self.cal.monthShown()
        f = self.flt.currentData()
        if f == 'next':
            ev = sorted([e for e in ev if e['data'] >= today], key=lambda e: (e['data'], e['godz']))
        elif f == 'past':
            ev = [e for e in ev if e['data'] < today]
        elif f == 'day':
            ev = [e for e in ev if e['data'] == sel]
        elif f == 'month':
            ev = sorted([e for e in ev if e['data'][:7] == f"{y:04d}-{m:02d}"], key=lambda e: (e['data'], e['godz']))
        cur = getattr(self.mw, 'current_set_id', None)
        self.table.setRowCount(len(ev))
        for r, e in enumerate(ev):
            try:
                d = datetime.date.fromisoformat(e['data'])
                dtxt = f"{['pon.', 'wt.', 'śr.', 'czw.', 'pt.', 'sob.', 'niedz.'][d.weekday()]} {d.day}.{d.month:02d}.{d.year}"
            except ValueError:
                dtxt = e['data']
            if e['rodzaj'] == 'msza':                     # „Występ”: okazja zamiast powtórzonej daty i miejsca
                what = _ui("Msza święta") + (f" – {e['okazja']}" if e['okazja'] else "")
            else:
                what = e['okazja'] or e['nazwa'].replace("♪ ", "").split(" – ")[0]
            if e.get('opis') or e.get('prowadzi'):
                what += "   📝"
            cells = [dtxt, e['godz'], what, _ui("Msza") if e['rodzaj'] == 'msza' else _ui("zestaw"),
                     e['miejsce'], str(e['n'])]
            b = QToolButton()
            b.setText("✎")
            b.setAutoRaise(True)
            b.setToolTip(_ui("Edytuj dane występu: data, godzina, okazja, miejsce, rodzaj, uwagi"))
            b.setAccessibleName(_ui("Edytuj dane występu"))
            b.clicked.connect(lambda _=False, zid=e['id']: self.edit_event(zid))
            self.table.setCellWidget(r, 0, b)
            it0 = self._TI("")
            it0.setData(Qt.UserRole, e['id'])
            self.table.setItem(r, 0, it0)
            tip = "\n".join(x for x in (e.get('prowadzi') and _ui("Prowadzi") + ": " + e['prowadzi'], e.get('opis')) if x)
            for c, t in enumerate(cells, 1):
                it = self._TI(t)
                it.setData(Qt.UserRole, e['id'])
                if tip:
                    it.setToolTip(tip)
                if e['id'] == cur:
                    fnt = it.font()
                    fnt.setBold(True)
                    it.setFont(fnt)
                self.table.setItem(r, c, it)
        from PySide6.QtWidgets import QHeaderView
        hh = self.table.horizontalHeader()
        for c in range(self.table.columnCount()):
            hh.setSectionResizeMode(c, QHeaderView.Stretch if c == 3 else QHeaderView.ResizeToContents)

    def edit_event(self, zid):
        """Wszystkie dane występu w jednym oknie: rodzaj, okazja / nazwa, data, godzina, miejsce, okres i dzień
        liturgiczny, kto prowadzi, uwagi. Zapis od razu do bazy (i do otwartego zestawu, jeśli to ten)."""
        from PySide6.QtWidgets import QDateEdit, QTimeEdit, QPlainTextEdit
        from PySide6.QtCore import QTime
        import modul_liturgia
        mw = self.mw
        z = mw.db.get_set(zid)
        if not z:
            return
        dane = z['dane'] or {}
        meta = dict(dane.get('meta') or {})
        meta.setdefault('rodzaj', 'inny' if (z['nazwa'] or '').startswith("♪") else 'msza')
        meta.setdefault('data', z['data'] or datetime.date.today().isoformat())
        d = QDialog(self)
        d.setWindowTitle(_ui("Dane występu"))
        f = QFormLayout(d)
        kind = QComboBox()
        kind.addItem(_ui("Msza"), 'msza')
        kind.addItem(_ui("Bez okazji (koncert, próba, nabożeństwo)"), 'inny')
        kind.setCurrentIndex(max(0, kind.findData(meta['rodzaj'])))
        f.addRow(_ui("Rodzaj:"), kind)
        name = QLineEdit(meta.get('nazwa', ''))
        f.addRow(_ui("Okazja / nazwa:"), name)
        date = QDateEdit(QDate.fromString(meta['data'], "yyyy-MM-dd"))
        date.setCalendarPopup(True)
        date.setDisplayFormat("ddd d.MM.yyyy")
        date.setLocale(mw.m_date.locale())
        f.addRow(_ui("Data:"), date)
        tm = QTimeEdit(QTime.fromString(meta.get('godzina') or "10:00", "HH:mm"))
        tm.setDisplayFormat("HH:mm")
        f.addRow(_ui("Godzina:"), tm)
        place = QComboBox()
        place.setEditable(True)
        place.setInsertPolicy(QComboBox.NoInsert)
        place.addItems(mw.known_places())
        place.setCurrentText(meta.get('miejsce', '').strip().rstrip(',;'))
        place.lineEdit().setPlaceholderText(_ui("miejsce (kościół, kaplica)"))
        prow = QHBoxLayout()
        prow.addWidget(place, 1)
        bpl = QPushButton(_ui("✎ Miejsca…"))
        bpl.setToolTip(_ui("Lista miejsc: dodaj, zmień nazwę (także w zapisanych występach), usuń"))

        def places():
            cur = place.currentText().strip().rstrip(',;')
            if mw.edit_places(d):
                place.clear()
                place.addItems(mw.known_places())
                place.setCurrentText(mw.places_renamed.get(cur, cur))
        bpl.clicked.connect(places)
        prow.addWidget(bpl)
        f.addRow(_ui("Miejsce:"), prow)
        okres = QComboBox()
        okres.setEditable(True)
        okres.addItems(modul_liturgia.OKRESY)
        okres.setCurrentText(meta.get('okres', ''))
        f.addRow(_ui("Okres liturgiczny:"), okres)
        day = QLineEdit(meta.get('dzien', ''))
        day.setPlaceholderText(_ui("np. II Niedziela Adwentu"))
        f.addRow(_ui("Dzień liturgiczny:"), day)
        lead = QLineEdit(meta.get('prowadzi', ''))
        lead.setPlaceholderText(_ui("kto prowadzi, organista, kantor…"))
        f.addRow(_ui("Prowadzi:"), lead)
        note = QPlainTextEdit(meta.get('opis', ''))
        note.setPlaceholderText(_ui("uwagi do występu: zbiórka, strój, próba przed Mszą…"))
        note.setMaximumHeight(110)
        f.addRow(_ui("Uwagi:"), note)

        def kind_ch():
            m_ = kind.currentData() == 'msza'
            name.setPlaceholderText(_ui("okazja, np. odpust, ślub, rocznica (nieobowiązkowo)") if m_
                                    else _ui("nazwa, np. Koncert kolęd, Próba chóru"))
            for w_ in (okres, day):
                w_.setEnabled(m_)

        def date_ch():                                    # nowa data – okres liturgiczny z daty
            try:
                okres.setCurrentText(modul_liturgia.okres_liturgiczny(date.date().toPython())['okres'])
            except Exception:
                pass
        kind.currentIndexChanged.connect(kind_ch)
        date.dateChanged.connect(lambda *_: date_ch())
        kind_ch()
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        f.addRow(bb)
        d.resize(560, d.sizeHint().height())
        if not d.exec():
            return
        old_date = meta.get('data')
        meta.update({'rodzaj': kind.currentData(), 'nazwa': name.text().strip(),
                     'data': date.date().toString("yyyy-MM-dd"), 'godzina': tm.time().toString("HH:mm"),
                     'miejsce': place.currentText().strip().rstrip(',;'), 'okres': okres.currentText().strip(),
                     'dzien': day.text().strip(), 'prowadzi': lead.text().strip(), 'opis': note.toPlainText().strip()})
        if meta['data'] != old_date and not day.isModified():
            meta['dzien'] = ''                            # inny dzień – dzień liturgiczny z liturgii tej daty
        title = mw.mass_title(meta=meta).replace("Msza święta – ", "")
        if meta['rodzaj'] != 'msza':
            title = "♪ " + title
        mw.remember_place(meta['miejsce'])
        dane['meta'] = meta
        mw.db.save_set(zid, title, meta['data'], dane)
        if getattr(mw, 'current_set_id', None) == zid:     # otwarty zestaw – te same dane w formularzu
            mw._apply_meta(meta)
            if meta['dzien']:
                mw._mass_day = meta['dzien']
            mw.setlist.set_kind(meta['rodzaj'])
            mw._store_quiet()
        mw.refresh_set_combo()
        self.refresh()
        mw.statusBar().showMessage(_ui_t("Zapisano dane występu: {a}", a=title.replace("♪ ", "")), 6000)

    def _sel(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def open_event(self, then=None):
        zid = self._sel()
        if not zid:
            QMessageBox.information(self, APP_NAME, _ui("Zaznacz występ w tabeli."))
            return
        mw = self.mw
        mw.set_combo.setCurrentIndex(max(0, mw.set_combo.findData(zid)))
        mw.load_saved_set()
        mw.open_set_everywhere()
        if then == 'show':
            mw.present_setlist()
        elif then == 'rehearsal':
            mw.views.setCurrentIndex(mw.V_REHEARSAL)
        elif then == 'plan':
            mw.open_plan()
        elif then == 'phone':
            mw.export_html('set')
        else:
            mw.views.setCurrentIndex(mw.V_SET)

    def new_event(self, msza=False):
        mw = self.mw
        d = self.cal.selectedDate()
        if mw.set_items() and QMessageBox.question(self, APP_NAME, _ui("Zacząć nowy występ? Bieżący zestaw zostaje w bazie, "
                                                                        "jeśli był zapisany.")) != QMessageBox.Yes:
            return
        mw.current_set_id = None
        mw.setlist.reset_parts()
        mw.m_kind.setCurrentIndex(max(0, mw.m_kind.findData('msza' if msza else 'inny')))
        mw.m_date.setDate(d)
        if not msza:
            mw.m_name.setText(_ui("Nowy występ"))
        mw.store_set()
        mw.open_set_everywhere()
        if msza:
            mw.open_mass_tab()
        else:
            mw.views.setCurrentIndex(mw.V_SET)

    def duplicate(self):
        zid = self._sel()
        z = self.mw.db.get_set(zid) if zid else None
        if not z:
            return
        d = self.cal.selectedDate().toString("yyyy-MM-dd")
        dane = z['dane']
        dane.setdefault('meta', {})['data'] = d
        nid = self.mw.db.save_set(None, (z['nazwa'] or '') + " " + _ui("(kopia)"), d, dane)
        self.mw.refresh_set_combo()
        self.refresh()
        self.mw.statusBar().showMessage(_ui_t("Kopia występu na dzień {a} (zmień datę w kalendarzu przed kopiowaniem).", a=d), 6000)

    def delete(self):
        zid = self._sel()
        if not zid:
            return
        if QMessageBox.question(self, APP_NAME, _ui("Usunąć ten występ z bazy? Pieśni zostają.")) != QMessageBox.Yes:
            return
        self.mw.db.delete_set(zid)
        if getattr(self.mw, 'current_set_id', None) == zid:
            self.mw.current_set_id = None
        self.mw.refresh_set_combo()
        self.refresh()


class SetTable(QTreeWidget):
    """Zestaw jako tabela: Nr | Część Mszy | Pieśń | Śpiewnik | Aranżacja | Tonacja | Wykonawca | Uwagi.
    Kolumna „Część Mszy” – dwuklik albo F2: wybór z listy albo własna nazwa. Bez Mszy – przeciąganie wierszy."""
    reordered = Signal()
    part_edited = Signal(int, str)                  # wiersz, nowa część
    C_NR, C_PART, C_TITLE, C_BOOK, C_ARR, C_KEY, C_PERF, C_NOTES = range(8)
    HEAD = ["Nr", "Część Mszy", "Pieśń", "Śpiewnik", "Aranżacja", "Tonacja", "Wykonawca", "Uwagi"]

    def __init__(self):
        super().__init__()
        from PySide6.QtWidgets import QHeaderView, QStyledItemDelegate
        self.setColumnCount(len(self.HEAD))
        self.setHeaderLabels(self.HEAD)
        self.setRootIsDecorated(False)
        self.setIndentation(0)
        self.setAlternatingRowColors(True)
        self.setUniformRowHeights(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.invisibleRootItem().setFlags(Qt.ItemIsEnabled | Qt.ItemIsDropEnabled)
        self.setDefaultDropAction(Qt.MoveAction)
        h = self.header()
        h.setStretchLastSection(False)
        for c in range(len(self.HEAD)):
            h.setSectionResizeMode(c, QHeaderView.Stretch if c in (self.C_TITLE, self.C_NOTES) else
                                   QHeaderView.ResizeToContents)
        table = self

        class PartDelegate(QStyledItemDelegate):
            def createEditor(self, parent, opt, idx):
                if idx.column() != table.C_PART:
                    return None
                c = QComboBox(parent)
                c.setEditable(True)
                c.setProperty("i18n_no", True)
                c.addItems([n for n, _ in MASS_PARTS])
                c.lineEdit().setPlaceholderText("własna część…")
                return c

            def setEditorData(self, ed, idx):
                ed.setCurrentText(idx.data() or "")
                ed.lineEdit().selectAll()

            def setModelData(self, ed, model, idx):
                name = ed.currentText().strip()
                if name and name != (idx.data() or ""):
                    QTimer.singleShot(0, lambda r=idx.row(), n=name: table.part_edited.emit(r, n))

        self._deleg = PartDelegate(self)
        self.setItemDelegateForColumn(self.C_PART, self._deleg)

    def dropEvent(self, e):
        super().dropEvent(e)
        root = self.invisibleRootItem()             # gdyby Qt zagnieździło wiersz w wierszu – wyjmij go
        for i in range(root.childCount()):
            it = root.child(i)
            while it.childCount():
                root.insertChild(i + 1, it.takeChild(0))
        QTimer.singleShot(0, self.reordered.emit)

    def count(self):
        return self.topLevelItemCount()

    def row_item(self, r):
        return self.topLevelItem(r) if 0 <= r < self.count() else None

    def currentRow(self):
        it = self.currentItem()
        return self.indexOfTopLevelItem(it) if it is not None else -1

    def setCurrentRow(self, r):
        it = self.row_item(r)
        if it is not None:
            self.setCurrentItem(it)
            self.scrollToItem(it)


class SetPage(QWidget):
    """Prosty widok zestawu: po prostu ciąg pieśni (próba, koncert, nabożeństwo, Msza). Szczegóły – w widoku
    zaawansowanym („⚙ Widok zaawansowany”): rodzaj, data, godzina, miejsce, części Mszy, zapisane zestawy."""

    def __init__(self, mw):
        super().__init__()
        self.mw = mw
        self.setObjectName("setPage")
        self.setStyleSheet("#setPage QTreeWidget { font-size: 15pt; } #setPage QTreeWidget::item { padding: 4px 6px; "
                           "border-right: 1px solid rgba(128,128,128,45); border-bottom: 1px solid rgba(128,128,128,45); }"
                           " #setPage QTreeWidget::item:selected { background: palette(highlight); color: palette(highlighted-text); }"
                           " #setPage QHeaderView::section { font-size: 11pt; font-weight: bold; padding: 4px 6px; } #setPage QPushButton { font-size: 13pt; padding: 6px 12px; }"
                           " #setPage QLineEdit, #setPage QComboBox { font-size: 14pt; padding: 3px; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 8)
        sel = QHBoxLayout()                          # wybór występu – na samej górze
        lw = QLabel("📅 Występ:")
        lw.setStyleSheet("font-size: 15pt; font-weight: bold;")
        sel.addWidget(lw)
        self.saved = QComboBox()
        self.saved.setMinimumWidth(260)
        self.saved.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.saved.setMinimumContentsLength(12)
        self.saved.setStyleSheet("font-size: 15pt; font-weight: bold;")
        self.saved.setToolTip("Występy (zestawy) zapisane w bazie – wybierz, żeby otworzyć; pieśni otworzą się też "
                              "w Tekstach, Slajdach, Nutach, Combo i Próbie")
        self.saved.activated.connect(self._load_saved)
        sel.addWidget(self.saved, 1)
        for txt, fn, tip in (("✎ Dane występu", lambda: self.mw.edit_current_event(),
                              "Data, godzina, okazja, miejsce, rodzaj, kto prowadzi, uwagi"),
                             ("📅 Kalendarz", lambda: self.mw.views.setCurrentIndex(self.mw.V_EVENTS),
                              "Kalendarz i tabela występów"),
                             ("⛪ Msza", lambda: self.mw.open_mass_tab(), "Widok Mszy: części, liturgia dnia, psalm")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            sel.addWidget(b)
        lay.addLayout(sel)
        top = QHBoxLayout()
        self.head = QLabel()
        self.head.setStyleSheet("font-size: 22pt; font-weight: bold;")
        top.addWidget(self.head)
        self.name = QLineEdit()
        self.name.setPlaceholderText("nazwa zestawu, np. Koncert kolęd, Próba scholi")
        self.name.editingFinished.connect(self._name_changed)
        top.addWidget(self.name, 1)
        lay.addLayout(top)
        irow = QHBoxLayout()
        self.when = QLabel()                        # Msza: dzień, godzina, miejsce
        self.when.setStyleSheet("color: #7a6a55; font-weight: bold;")
        irow.addWidget(self.when)
        self.info = QLabel()
        self.info.setStyleSheet("color: #7a6a55;")
        irow.addWidget(self.info, 1)
        lay.addLayout(irow)
        body = QHBoxLayout()
        self.lst = SetTable()
        self.lst.itemDoubleClicked.connect(self._open)
        self.lst.reordered.connect(self._dragged)
        self.lst.part_edited.connect(self.set_part)
        self.lst.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lst.customContextMenuRequested.connect(self._menu)
        body.addWidget(self.lst, 1)
        side = QVBoxLayout()
        for txt, fn, tip in (("＋ Dodaj pieśni…", self.add, "Wyszukaj i dodaj pieśni na koniec zestawu"),
                             ("▲ Wyżej", lambda: self.move(-1), "Przesuń zaznaczoną pieśń wyżej (Ctrl+↑)"),
                             ("▼ Niżej", lambda: self.move(1), "Przesuń zaznaczoną pieśń niżej (Ctrl+↓)"),
                             ("↺ Zmień…", self.replace, "Zamień zaznaczoną pieśń na inną"),
                             ("📝 Uwagi…", self.notes, "Wykonawca, tonacja, uwagi, na co zwrócić uwagę"),
                             ("📜 Teksty…", self.texts, "Tekst dnia do melodii zaznaczonej pieśni (antyfona, psalm, "
                              "aklamacja) i fragmenty przy pieśni; przy fragmencie tekstowym – jego treść"),
                             ("＋ Tekst…", self.add_text, "Fragment tekstowy za zaznaczoną pozycją: tekst czytany, uwaga "
                              "dla muzyków, ogłoszenie na slajd, tekst do nauki"),
                             ("✕ Usuń", self.remove, "Usuń zaznaczoną pieśń z zestawu (pieśń zostaje w bazie)")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            side.addWidget(b)
        side.addSpacing(10)
        self.part_box = QWidget()                   # Msza: część Mszy zaznaczonej pieśni – z listy albo własna
        pr = QHBoxLayout(self.part_box)
        pr.setContentsMargins(0, 0, 0, 0)
        pr.addWidget(QLabel("Część Mszy:"))
        self.part = QComboBox()
        self.part.setEditable(True)
        self.part.setProperty("i18n_no", True)
        self.part.setInsertPolicy(QComboBox.NoInsert)
        self.part.setToolTip("Wybierz część z listy albo wpisz własną (np. „Do Maryi”) i naciśnij Enter")
        self.part.activated.connect(lambda *_: self._part_chosen())
        self.part.lineEdit().returnPressed.connect(self._part_chosen)
        pr.addWidget(self.part, 1)
        b = QPushButton("✎ Części Mszy…")
        b.setToolTip("Dodaj, usuń, przemianuj części Mszy; ich kolejność; które przyjmują kilka pieśni")
        b.clicked.connect(self.edit_parts)
        pr.addWidget(b)
        side.addWidget(self.part_box)
        side.addSpacing(6)
        self.form = NotesForm(self.mw)
        self.form.setMinimumWidth(340)
        self.form.on_saved = self._notes_saved
        side.addWidget(self.form)
        side.addStretch(1)
        body.addLayout(side)
        lay.addLayout(body, 1)
        self.lst.currentItemChanged.connect(lambda *_: self._row_changed(self.lst.currentRow()))
        bar = __import__("modul_widoki").FlowLayout()
        for txt, fn, tip in (("▶ Pokaż cały zestaw", lambda: self.mw.present_setlist(), "Pokaz slajdów wszystkich pieśni po kolei"),
                             ("📱 Pilot zestawu", lambda: self.mw.open_pilot('zestaw'),
                              "Kod QR dla telefonu prowadzącego: steruje pokazem tego zestawu na rzutniku "
                              "(start, slajdy, czarny ekran, wybór pieśni z zestawu)"),
                             ("🎼 Nuty na telefon", lambda: self.mw.open_pilot('nuty'),
                              "Osobny kod QR dla muzyków: tekst, akordy i nuty pieśni z zestawu – tylko do czytania, "
                              "bez sterowania pokazem"),
                             ("💾 Zapisz zestaw", self.store, "Zapisuje zestaw w bazie (można go potem wczytać)"),
                             ("✚ Nowy zestaw", self.new, "Pusty zestaw – zwykły ciąg pieśni"),
                             ("📦 Materiały…", lambda: self.mw.export_package(), "Teksty, slajdy, nuty i nagrania do jednego folderu"),
                             ("👥 Paczka dla zespołu…", lambda: self.mw.export_team_package(),
                              "Jeden plik ZIP do wysłania scholi / chórowi: plan z tonacjami i uwagami, śpiewnik na telefon, "
                              "nuty PDF, oryginalne pliki i nagrania, paczka .lcpak"),
                             ("📱 Paczka na telefon…", lambda: self.mw.export_phone_package(),
                              "Zestaw z nutami, tekstem dnia, uwagami i nagraniami dla aplikacji Liber Canticorum na Androida"),
                             ("📱 Na telefon / tablet…", lambda: self.mw.export_html('set'),
                              "Zestaw w jednym pliku HTML na telefon i tablet (bez internetu): zestaw z uwagami, slajdy, "
                              "nuty, akordy i próba – głosy z nut z mikserem, tempem i frazami"),
                             ("📖 Psalm i aklamacja z dnia…", lambda: (self.mw.day_texts_to_set(), self.refresh()),
                              "Tekst psalmu responsoryjnego i aklamacji z dnia (z internetu albo wpisany) – jako pieśni do zestawu"),
                             ("📋 Plan występu", lambda: self.mw.open_plan(), "Tabela do druku: pieśń, tonacja, wykonawca, uwagi"),
                             ("📄 PDF…", lambda: self.mw.export_set_pdf('zestaw'),
                              "Eksportuj zestaw w PDF: plan występu, teksty pieśni i nuty – w jednym pliku"),
                             ("⚙ Widok zaawansowany", self.advanced,
                              "Wszystkie szczegóły zestawu: rodzaj (Msza / bez okazji), data, godzina, miejsce, części Mszy, "
                              "części stałe z jednej mszy, zapisane zestawy")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            if txt.startswith("▶"):
                b.setObjectName("big")
            b.clicked.connect(fn)
            bar.addWidget(b)
        lay.addLayout(bar)
        for key, fn in (("Ctrl+Up", lambda: self.move(-1)), ("Ctrl+Down", lambda: self.move(1)), ("Delete", self.remove)):
            sc = QShortcut(QKeySequence(key), self.lst)
            sc.setContext(Qt.WidgetShortcut)
            sc.activated.connect(fn)

    # --- stan zestawu (drzewo w widoku zaawansowanym jest jedynym źródłem prawdy)
    def _items(self):
        return self.mw.setlist._dump()             # [(część, id, tytuł, uwagi)] w kolejności zestawu

    def _rebuild(self, items, keep=None):
        tree = self.mw.setlist
        tree.reset_parts()
        for part, sid, title, notes in items:
            tree.add_song(part, sid, title, notes)
        tree._update_labels()
        self.mw.save_set()
        self.refresh(keep)

    def refresh(self, select=None):
        mw = self.mw
        msza = mw.set_kind() == 'msza'
        self.head.setText(_ui("Zestaw na Mszę" if msza else "Zestaw pieśni"))
        self.name.setVisible(not msza)
        if not self.name.hasFocus():
            self.name.setText(mw.m_name.text())
        self.when.setText(mw.mass_title() if msza else "")
        self.when.setVisible(msza)
        self.info.setText(_ui("Pieśni w kolejności części Mszy. Część Mszy zmienisz dwuklikiem w kolumnie albo w polu po prawej – z listy lub własną." if msza else
                              "Zwykły ciąg pieśni – przeciągnij, żeby zmienić kolejność; dwuklik – slajdy pieśni."))
        self.lst.setDragDropMode(QAbstractItemView.NoDragDrop if msza else QAbstractItemView.InternalMove)
        self.lst.setColumnHidden(SetTable.C_PART, not msza)
        self.part_box.setVisible(msza)
        cur = self.lst.currentRow() if select is None else select
        self.lst.blockSignals(True)
        self.lst.clear()
        for k, (part, sid, title, notes) in enumerate(self._items()):
            it = QTreeWidgetItem()
            self._fill_row(it, k, part, sid, title, notes)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | (Qt.ItemIsEditable if msza else Qt.ItemIsDragEnabled))
            self.lst.addTopLevelItem(it)
        if not self.lst.count():
            it = QTreeWidgetItem(["", "", _ui("Zestaw jest pusty – „＋ Dodaj pieśni…”.")])
            it.setFlags(Qt.NoItemFlags)
            self.lst.addTopLevelItem(it)
        self.lst.blockSignals(False)
        if self._items():
            self.lst.setCurrentRow(max(0, min(cur, self.lst.count() - 1)))
        self._row_changed(self.lst.currentRow())
        self.saved.blockSignals(True)
        self.saved.clear()
        self.saved.addItem(_ui("(niezapisany)"), None)
        for z in mw.db.sets():
            self.saved.addItem(z['nazwa'] or z['data'], z['id'])
        self.saved.setCurrentIndex(max(0, self.saved.findData(getattr(mw, 'current_set_id', None))))
        self.saved.blockSignals(False)

    def _fill_row(self, it, k, part, sid, title, notes):
        mw = self.mw
        notes = notes or {}
        it.setData(0, Qt.UserRole + 5, k)                 # numer pozycji – kolejność po przeciągnięciu
        if sid == TEXT_SID:                               # fragment tekstowy
            fr = notes.get('fragment') or {}
            txt = (fr.get('tekst') or '').replace("\n", " ")
            for c, v in enumerate(["·", part, frag_label(fr), "", "", "", "", txt[:160] + ("…" if len(txt) > 160 else "")]):
                it.setText(c, v)
            it.setData(0, Qt.UserRole, sid)
            f = it.font(SetTable.C_TITLE)
            f.setItalic(True)
            for c in range(SetTable.C_NOTES + 1):
                it.setFont(c, f)
                it.setForeground(c, self.palette().placeholderText().color() if c != SetTable.C_TITLE else
                                 self.palette().text().color())
            it.setToolTip(SetTable.C_TITLE, (fr.get('tekst') or '')[:800])
            it.setToolTip(SetTable.C_NOTES, (fr.get('tekst') or '')[:800])
            return
        sg = mw.db.get(sid) or {}
        if has_day_text(notes.get('dzien')) or notes.get('fragmenty'):
            title = title + "  📜" if has_day_text(notes.get('dzien')) else title
            title = title + "".join("  " + frag_kind(fr)[2] for fr in notes.get('fragmenty') or [])
        arr = notes.get('aranzacja') or ""
        if not arr and sid:
            pref = preferred_arrangement(sg)
            arr = f"({pref})" if pref else ""
        key = notes.get('tonacja') or ""
        if not key and sid:
            try:
                auto = mw.song_key(sid, notes.get('aranzacja') or None)[0]
            except Exception:
                auto = ""
            key = f"({auto})" if auto else ""
        rem = " · ".join(x for x in (notes.get('uwagi', ''), notes.get('zwroc', '')) if x).replace("\n", " ")
        if has_day_text(notes.get('dzien')):
            rem = " · ".join(x for x in ("📜 " + day_heading(notes['dzien']), rem) if x)
        n_song = sum(1 for e in self._items()[:k] if e[1] != TEXT_SID) + 1
        vals = [f"{n_song}.", part, title, sg.get('spiewnik') or "", arr, key, notes.get('wykonawca', ''), rem]
        for c, v in enumerate(vals):
            it.setText(c, v)
        it.setData(0, Qt.UserRole, sid)
        for c in (SetTable.C_ARR, SetTable.C_KEY):
            if it.text(c).startswith("("):
                it.setForeground(c, self.palette().placeholderText().color())
                it.setToolTip(c, _ui("w nawiasie – z nut / preferowana aranżacja (nie wpisane w zestawie)"))
        tip = notes_text(notes) if notes else ""
        if has_day_text(notes.get('dzien')):
            tip = "\n".join(x for x in (tip, "📜 " + day_heading(notes['dzien']),
                                         (notes['dzien'].get('refren') or '')) if x)
        for fr in notes.get('fragmenty') or []:
            tip = "\n".join(x for x in (tip, frag_label(fr)) if x)
        it.setToolTip(SetTable.C_TITLE, tip)
        it.setToolTip(SetTable.C_NOTES, tip)
        it.setToolTip(SetTable.C_PART, _ui("Dwuklik – zmień część Mszy (z listy albo własna)"))

    def _row(self):
        r = self.lst.currentRow()
        return r if 0 <= r < len(self._items()) else None

    def _target(self, r):
        items = self._items()
        part = items[r][0]
        return (part, sum(1 for e in items[:r] if e[0] == part)), items[r][1]

    def _row_changed(self, r):
        if r is None or not 0 <= r < len(self._items()):
            self.part.setEnabled(False)
            self.form.set_target(None)
            self.form.head.setText(_ui("Uwagi – zaznacz pieśń w zestawie"))
            return
        target, sid = self._target(r)
        if sid == TEXT_SID:                               # fragment tekstowy – bez pól wykonawcy i tonacji
            self.part.setEnabled(self.mw.set_kind() == 'msza')
            self.form.set_target(None)
            self.form.head.setText(_ui("Fragment tekstowy – „📜 Teksty…” albo dwuklik, żeby zmienić treść"))
            return
        self.part.setEnabled(True)
        self.part.blockSignals(True)
        self.part.clear()
        self.part.addItems([n for n, _ in MASS_PARTS])
        self.part.setCurrentText(target[0])
        self.part.blockSignals(False)
        self.form.set_target(target, sid)
        self.form.head.setText(_ui_t("Uwagi: {a}", a=self._items()[r][2]))

    def _notes_saved(self):
        r = self._row()
        if r is None:
            return
        part, sid, title, notes = self._items()[r]
        it = self.lst.row_item(r)
        if it is not None:
            self._fill_row(it, r, part, sid, title, notes)

    # --- część Mszy
    def _part_chosen(self):
        r = self._row()
        if r is not None:
            self.set_part(r, self.part.currentText())

    def set_part(self, r, name):
        """Przenieś pieśń z wiersza r do części name; nowa nazwa → nowa część Mszy (za obecną częścią)."""
        name = (name or "").strip()
        items = self._items()
        if not name or not 0 <= r < len(items) or self.mw.set_kind() != 'msza' or items[r][0] == name:
            return
        if name not in [n for n, _ in MASS_PARTS]:
            parts = list(MASS_PARTS)
            names = [n for n, _ in parts]
            k = names.index(items[r][0]) + 1 if items[r][0] in names else len(parts)
            parts.insert(k, (name, True))
            self.mw.v_mass._store_parts(parts)
            items = self._items()
        moved = (name,) + tuple(items[r][1:])
        if not MASS_MULTI.get(name, True) and any(e[0] == name for e in items):
            old = next(e for e in items if e[0] == name)
            if QMessageBox.question(self, APP_NAME, _ui_t("Część „{a}” przyjmuje jedną pieśń. Zastąpić „{b}”?",
                                                          a=name, b=old[2])) != QMessageBox.Yes:
                self.refresh(r)
                return
        rest = items[:r] + items[r + 1:]
        self._rebuild(rest + [moved])
        new = self._items()
        self.refresh(next((k for k, e in enumerate(new) if e[0] == name and e[1] == moved[1]), r))

    def edit_parts(self):
        self.mw.v_mass.edit_parts()
        self.refresh()

    # --- działania
    def _name_changed(self):
        if self.mw.m_name.text() != self.name.text():
            self.mw.m_name.setText(self.name.text())
            self.mw.save_set()

    def _pick(self, title, multi=True):
        """Okno wyszukiwania pieśni → [id…] (Ctrl/Shift – kilka naraz)."""
        mw = self.mw
        d = QDialog(self)
        d.setWindowTitle(title)
        lay = QVBoxLayout(d)
        q = QLineEdit()
        q.setPlaceholderText("Szukaj: tytuł albo słowa pieśni…")
        row = QHBoxLayout()
        row.addWidget(q, 1)
        src = source_combo(mw.db, mw.settings.value("mass_src_filter", None))
        row.addWidget(src)
        lay.addLayout(row)
        lst = QListWidget()
        lst.setSelectionMode(QAbstractItemView.ExtendedSelection if multi else QAbstractItemView.SingleSelection)
        lay.addWidget(lst, 1)
        hint = QLabel("Ctrl+klik / Shift+klik – kilka pieśni naraz. Dwuklik – dodaj jedną." if multi else "Dwuklik – wybierz.")
        hint.setStyleSheet("color: gray;")
        lay.addWidget(hint)

        def fill():
            lst.clear()
            mw.settings.setValue("mass_src_filter", src.currentData())
            for r in mw.db.search(q.text(), source=src.currentData()):
                li = QListWidgetItem(r['title'] + (f"   · {r['spiewnik']}" if r['spiewnik'] else ""))
                li.setData(Qt.UserRole, r['id'])
                lst.addItem(li)
        q.textChanged.connect(fill)
        src.currentIndexChanged.connect(fill)
        fill()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Dodaj" if multi else "Wybierz")
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lst.itemDoubleClicked.connect(lambda _: d.accept())
        lay.addWidget(bb)
        d.resize(560, 640)
        if not d.exec():
            return []
        return [i.data(Qt.UserRole) for i in lst.selectedItems()] or ([lst.currentItem().data(Qt.UserRole)]
                                                                       if lst.currentItem() else [])

    def add(self):
        mw = self.mw
        ids = self._pick("Dodaj pieśni do zestawu")
        if not ids:
            return
        items = self._items()
        for sid in ids:
            sg = mw.db.get(sid)
            if sg:
                part = FREE_PART if mw.set_kind() != 'msza' else (guess_mass_part(sg) or "Przed mszą")
                mw.setlist.add_song(part, sid, sg['title'])
        mw.setlist._update_labels()
        mw.save_set()
        new = self._items()
        self.refresh(next((k for k, e in enumerate(new) if e[1] == ids[-1] and e not in items), len(new) - 1))

    def move(self, d):
        r = self._row()
        items = self._items()
        if r is None or not 0 <= r + d < len(items):
            return
        a, b = items[r], items[r + d]
        if a[0] == b[0]:
            items[r], items[r + d] = b, a
        else:                                       # Msza: na granicy części pieśń przechodzi do sąsiedniej części
            items[r] = (b[0],) + a[1:]
            if MASS_MULTI.get(b[0], True) is False:
                return
            r -= d
        self._rebuild(items, r + d)

    def _dragged(self, *_):
        if self.mw.set_kind() == 'msza':
            self.refresh()
            return
        items = self._items()
        order = []
        for i in range(self.lst.count()):                 # numer pozycji zapisany w wierszu (UserRole + 5)
            k = self.lst.row_item(i).data(0, Qt.UserRole + 5)
            if isinstance(k, int) and 0 <= k < len(items):
                order.append(items[k])
        if len(order) != len(items):
            self.refresh()
            return
        self._rebuild(order, self.lst.currentRow())

    def remove(self):
        r = self._row()
        if r is None:
            return
        items = self._items()
        del items[r]
        self._rebuild(items, min(r, len(items) - 1))

    def replace(self):
        r = self._row()
        if r is None:
            return
        if self._items()[r][1] == TEXT_SID:
            self.texts()
            return
        ids = self._pick("Zamień na inną pieśń", multi=False)
        sg = self.mw.db.get(ids[0]) if ids else None
        if not sg:
            return
        items = self._items()
        part, _, _, notes = items[r]
        items[r] = (part, sg['id'], sg['title'], notes)
        self._rebuild(items, r)

    def texts(self):
        """Tekst dnia i fragmenty przy zaznaczonej pieśni albo treść zaznaczonego fragmentu."""
        r = self._row()
        if r is None:
            QMessageBox.information(self, APP_NAME, _ui("Zaznacz pozycję w zestawie."))
            return
        (part, j), _ = self._target(r)
        if self.mw.edit_set_item_texts(part, j, self):
            self.refresh(r)

    def add_text(self):
        """Fragment tekstowy za zaznaczoną pozycją (albo na końcu zestawu); przy pieśni – do wyboru notatka przy niej."""
        r = self._row()
        mw = self.mw
        n_before = len(self._items())
        if r is None:
            part = FREE_PART if mw.set_kind() != 'msza' else "Przed mszą"
            ok = mw.add_text_fragment(part, None, parent=self)
            sel = len(self._items()) - 1
        else:
            (part, j), sid = self._target(r)
            ok = mw.add_text_fragment(part, j + 1, song_target=(part, j) if sid != TEXT_SID else None, parent=self)
            sel = r + 1 if len(self._items()) > n_before else r     # osobna pozycja – zaznacz ją
        if ok:
            self.refresh(sel)

    def notes(self):
        r = self._row()
        if r is None:
            return
        if self._items()[r][1] == TEXT_SID:
            self.texts()
            return
        part = self._items()[r][0]
        j = sum(1 for e in self._items()[:r] if e[0] == part)
        self.mw.v_mass.edit_notes(part, j)
        self.refresh(r)

    def _open(self, it, col=-1):
        if it is None or (col == SetTable.C_PART and self.mw.set_kind() == 'msza'):
            return                                  # dwuklik w kolumnie „Część Mszy” – edycja części
        sid = it.data(0, Qt.UserRole)
        if sid == TEXT_SID:
            self.texts()
        elif sid:
            self.mw._go_slides(sid)

    def _menu(self, pos):
        if self._row() is None:
            return
        m = QMenu(self)
        is_text = self._items()[self._row()][1] == TEXT_SID
        if is_text:
            m.addAction(_ui("✎ Zmień fragment tekstowy…"), self.texts)
        else:
            m.addAction("🖥 Slajdy tej pieśni", lambda: self._open(self.lst.currentItem()))
            m.addAction("✎ Edytuj pieśń", lambda: self.mw._go_edit(self.lst.currentItem().data(0, Qt.UserRole)))
            m.addAction(_ui("📜 Teksty na ten występ…"), self.texts)
        m.addAction(_ui("＋ Fragment tekstowy za tą pozycją…"), self.add_text)
        if self.mw.set_kind() == 'msza':
            pm = m.addMenu("⛪ Część Mszy")
            r = self._row()
            for n, _ in MASS_PARTS:
                a = pm.addAction(n, lambda n=n, r=r: self.set_part(r, n))
                a.setCheckable(True)
                a.setChecked(n == self._items()[r][0])
            pm.addSeparator()
            pm.addAction("✎ Własna część…", lambda: self.lst.editItem(self.lst.currentItem(), SetTable.C_PART))
            pm.addAction("✎ Części Mszy…", self.edit_parts)
        m.addSeparator()
        m.addAction("▲ Wyżej", lambda: self.move(-1))
        m.addAction("▼ Niżej", lambda: self.move(1))
        m.addAction("↺ Zmień na inną…", self.replace)
        m.addAction("📝 Uwagi…", self.notes)
        m.addAction("✕ Usuń z zestawu", self.remove)
        m.exec(self.lst.mapToGlobal(pos))

    def store(self):
        self._name_changed()
        self.mw.store_set()
        self.refresh()

    def new(self):
        mw = self.mw
        before = mw.set_items()
        mw.new_set()
        if before and mw.set_items():             # „Nie” w pytaniu o nowy zestaw
            return
        if mw.set_kind() != 'inny':                 # nowy zestaw z tej zakładki – zwykły ciąg pieśni
            mw.m_kind.setCurrentIndex(max(0, mw.m_kind.findData('inny')))
            mw._kind_changed()
        mw.m_name.setText("")
        mw.save_set()
        self.refresh()
        self.name.setFocus()

    def _load_saved(self, *_):
        mw = self.mw
        zid = self.saved.currentData()
        if not zid:
            return
        mw.set_combo.setCurrentIndex(max(0, mw.set_combo.findData(zid)))
        mw.load_saved_set()
        mw.open_set_everywhere()
        self.refresh(0)

    def advanced(self):
        self._name_changed()
        self.mw._go_set_adv()


class MassSetTree(QTreeWidget):
    """Zestaw na Mszę: części (stałe nagłówki) i pieśni pod nimi. Pieśni przeciąga się między częściami;
    część stała (np. Kyrie) przyjmuje jedną pozycję – nowa zastępuje poprzednią."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setIndentation(14)
        self.invisibleRootItem().setFlags(Qt.ItemIsEnabled)          # pieśń nie może wylądować poza częścią
        self.kind = 'msza'
        self._build()

    def part_list(self):
        return MASS_PARTS if self.kind == 'msza' else [(FREE_PART, True)]

    def set_kind(self, kind):
        """'msza' – części Mszy; 'inny' – zwykła lista utworów. Pieśni przechodzą do nowego układu."""
        if kind == self.kind:
            return
        old = self._dump()
        self.kind = kind
        self.clear()
        self._build()
        for part, sid, title, notes in old:
            if sid == TEXT_SID:
                target = FREE_PART if kind != 'msza' else (part if part in self.parts else "Przed mszą")
            else:
                target = FREE_PART if kind != 'msza' else (getattr(self, 'guess', lambda s: None)(sid) or "Przed mszą")
            self.add_song(target, sid, title, notes)

    def _dump(self):
        return [(p, it.child(k).data(0, Qt.UserRole), it.child(k).text(0), it.child(k).data(0, Qt.UserRole + 2))
                for p, it in self.parts.items() for k in range(it.childCount())]

    def notes(self, part, j):
        """Uwagi do pieśni w zestawie: wykonawca, tonacja, uwagi, na co zwrócić uwagę."""
        it = self.parts[part].child(j)
        return dict(it.data(0, Qt.UserRole + 2) or {})

    def set_notes(self, part, j, notes):
        """Uwagi pozycji j części. Tekst dnia, fragmenty przy pieśni i treść fragmentu (NOTE_EXTRA) zostają,
        gdy notes ich nie podaje – okna wykonawcy / tonacji ich nie znają; usuwa je dopiero pusta wartość."""
        it = self.parts[part].child(j)
        old = dict(it.data(0, Qt.UserRole + 2) or {})
        notes = dict(notes or {})
        for k in NOTE_EXTRA:
            if k not in notes and old.get(k):
                notes[k] = old[k]
        notes = {k: v for k, v in notes.items() if v}
        it.setData(0, Qt.UserRole + 2, notes or None)
        tip = notes_text(notes)
        if has_day_text(notes.get('dzien')):
            tip = (tip + "\n" if tip else "") + "📜 " + day_heading(notes['dzien'])
        for fr in notes.get('fragmenty') or []:
            tip = (tip + "\n" if tip else "") + frag_label(fr)
        if it.data(0, Qt.UserRole) == TEXT_SID:
            fr = notes.get('fragment') or {}
            it.setText(0, frag_label(fr))
            tip = (fr.get('tekst') or '')[:600]
        it.setToolTip(0, tip)

    def all_notes(self, with_text=False):
        """{część: [uwagi…]} – równolegle do listy pieśni części (with_text – także fragmentów tekstowych)."""
        out = {}
        for name, it in self.parts.items():
            kids = [it.child(j) for j in range(it.childCount())]
            kids = [k for k in kids if with_text or k.data(0, Qt.UserRole) != TEXT_SID]
            if kids:
                out[name] = [dict(k.data(0, Qt.UserRole + 2) or {}) for k in kids]
        return out

    def _title(self, part, j):
        return self.parts[part].child(j).text(0)

    def _build(self):
        self.parts = {}
        for name, multi in self.part_list():
            it = QTreeWidgetItem([name])
            it.setData(0, Qt.UserRole + 1, name)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDropEnabled)
            f = it.font(0)
            f.setBold(True)
            it.setFont(0, f)
            if name in ORDINARY:
                it.setForeground(0, QColor(170, 40, 40))
                it.setToolTip(0, "Część stała – jedna pozycja; wszystkie części stałe najlepiej z jednej mszy.")
            elif not multi:
                it.setToolTip(0, "Melodia psalmu responsoryjnego – jedna pozycja." if name == "Psalm" else
                              "Melodia aklamacji przed Ewangelią – jedna pozycja.")
                it.setText(0, name)
            else:
                it.setToolTip(0, "Można dodać kilka pieśni." if name != FREE_PART else
                              "Utwory w kolejności wykonania – przeciągaj, aby zmienić kolejność.")
            self.addTopLevelItem(it)
            self.parts[name] = it
        self._update_labels()
        self.expandAll()

    def rebuild_parts(self):
        """Po zmianie listy części: ten sam zestaw w nowym układzie (pieśni z usuniętych części – do pierwszej)."""
        old = self._dump()
        self.clear()
        self._build()
        names = [n for n, _ in self.part_list()]
        for part, sid, title, notes in old:
            self.add_song(part if part in names else names[0], sid, title, notes)

    def reset_parts(self):
        for it in self.parts.values():
            it.takeChildren()
        self._update_labels()

    def current_part(self):
        it = self.currentItem()
        if it is None or not it.isSelected():
            return None
        return (it.parent() or it).data(0, Qt.UserRole + 1)

    def add_song(self, part, sid, title, notes=None):
        if part not in self.parts:                         # część spoza bieżącej listy (np. ze starego zestawu)
            MASS_MULTI.setdefault(part, True)
            it = QTreeWidgetItem([part])
            it.setData(0, Qt.UserRole + 1, part)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDropEnabled)
            f = it.font(0)
            f.setBold(True)
            it.setFont(0, f)
            self.addTopLevelItem(it)
            self.parts[part] = it
        p = self.parts[part]
        if not MASS_MULTI[part] and sid != TEXT_SID:      # część z jedną pieśnią – fragmenty tekstowe zostają
            for k in reversed(range(p.childCount())):
                if p.child(k).data(0, Qt.UserRole) != TEXT_SID:
                    p.removeChild(p.child(k))
        ch = QTreeWidgetItem([title])
        ch.setData(0, Qt.UserRole, sid)
        ch.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
        if sid == TEXT_SID:
            f = ch.font(0)
            f.setItalic(True)
            ch.setFont(0, f)
        p.addChild(ch)
        if notes:
            self.set_notes(part, p.childCount() - 1, notes)
        p.setExpanded(True)
        self._update_labels()
        return ch

    def remove_selected(self):
        for it in self.selectedItems():
            if it.parent() is not None:
                it.parent().removeChild(it)
        self._update_labels()

    def entries(self, with_text=False):
        """[(część, id pieśni)] w kolejności zestawu; with_text – także fragmenty tekstowe (id = TEXT_SID)."""
        return [(name, it.child(j).data(0, Qt.UserRole))
                for name, it in self.parts.items() for j in range(it.childCount())
                if with_text or it.child(j).data(0, Qt.UserRole) != TEXT_SID]

    def insert_text(self, part, index, fragment):
        """Fragment tekstowy w części part na pozycji index (None – na końcu)."""
        ch = self.add_song(part, TEXT_SID, frag_label(fragment), {'fragment': fragment})
        p = self.parts[part]
        if index is not None and 0 <= index < p.childCount() - 1:
            p.removeChild(ch)
            p.insertChild(index, ch)
            self.set_notes(part, index, {'fragment': fragment})
        self._update_labels()
        return ch

    def _update_labels(self):
        for name, it in self.parts.items():
            n = sum(1 for j in range(it.childCount()) if it.child(j).data(0, Qt.UserRole) != TEXT_SID)
            label = {"Psalm": "Psalm – melodia i tekst", "Alleluja": "Alleluja – melodia i tekst"}.get(name, name)
            it.setText(0, label if n == 0 or not MASS_MULTI[name] else f"{label}  ({n})")
            it.setForeground(0, QColor(170, 40, 40) if name in ORDINARY else
                             self.palette().text().color() if n else self.palette().placeholderText().color())

    def dropEvent(self, e):
        target = self.itemAt(e.position().toPoint())
        part = (target.parent() or target) if target is not None else None
        before = set(map(id, (part.child(j) for j in range(part.childCount())))) if part else set()
        super().dropEvent(e)
        songs_in = [part.child(j) for j in range(part.childCount())] if part is not None else []
        songs_in = [k for k in songs_in if k.data(0, Qt.UserRole) != TEXT_SID]
        if part is not None and not MASS_MULTI[part.data(0, Qt.UserRole + 1)] and len(songs_in) > 1:
            kids = songs_in
            new = [k for k in kids if id(k) not in before] or kids[-1:]
            for k in kids:
                if k is not new[0]:
                    part.removeChild(k)
        # gdyby Qt mimo wszystko zagnieździło pieśń w pieśni – przenieś ją do części
        for it in self.parts.values():
            for j in range(it.childCount()):
                ch = it.child(j)
                while ch.childCount():
                    it.insertChild(j + 1, ch.takeChild(0))
        self.expandAll()
        self._update_labels()
        self.changed.emit()


ATT_SHORT = {'add': "＋ Dodaj pliki", 'bulk': "📎 Hurtem", 'view': "👁 Podgląd", 'open': "↗ Otwórz", 'save': "⤓ Zapisz jako",
             'midi': "🎧 Głosy (MIDI)", 'del': "✕ Usuń", 'search': "🔎 Szukaj nut", 'lyrics': "Słowa z nut",
             'omr': "Rozpoznaj skan", 'melody': "🎼 Edytor melodii", 'desc': "Opis / aranżacja", 'merge': "Połącz pieśni",
             'move': "➜ Jako nowa pieśń"}


def scroll_wrap(w, horizontal=True):
    """Widżet w obszarze przewijania – na małym ekranie da się przewinąć zamiast ściskać."""
    sa = QScrollArea()
    sa.setWidget(w)
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    if not horizontal:
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return sa


class Fold(QWidget):
    """Część okna z nagłówkiem: kliknięcie zwija / rozwija (stan zapamiętany), zawartość się przewija."""

    def __init__(self, title, content, key, settings, default_open=True, scroll=True):
        super().__init__()
        self.qs, self.key = settings, key
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.head = QToolButton()
        self.head.setText(title)
        self.head.setCheckable(True)
        self.head.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.head.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.head.setStyleSheet("QToolButton { font-weight: bold; text-align: left; border: none; "
                                "border-bottom: 1px solid #c9b896; padding: 3px; }")
        self.head.setToolTip("Kliknij, żeby zwinąć albo rozwinąć")
        lay.addWidget(self.head)
        self.body = scroll_wrap(content, horizontal=False) if scroll else content
        lay.addWidget(self.body, 1)
        on = settings.value(f"fold/{key}", default_open, type=bool) if settings is not None else default_open
        self.head.toggled.connect(self._set)
        self.head.setChecked(on)
        self._set(on)

    def _set(self, on):
        self.body.setVisible(on)
        self.head.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self.setMaximumHeight(16777215 if on else self.head.sizeHint().height() + 2)
        if self.qs is not None:
            self.qs.setValue(f"fold/{self.key}", on)


class PagesView(QScrollArea):
    """Strony nut (JPEG/PNG) jedna pod drugą, dopasowane do szerokości – podgląd obok edytora."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setStyleSheet("QScrollArea { background: #6a6a6a; }")
        self.inner = QWidget()
        self.lay = QVBoxLayout(self.inner)
        self.lay.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setWidget(self.inner)
        self.pix = []
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet("color: white; padding: 6px;")

    def set_pages(self, pages, msg=""):
        while self.lay.count():
            it = self.lay.takeAt(0)
            if it.widget() and it.widget() is not self.msg:
                it.widget().deleteLater()
        self.pix = []
        self.msg = QLabel(msg)
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet("color: white; padding: 6px;")
        self.msg.setVisible(bool(msg))
        self.lay.addWidget(self.msg)
        for data in pages:
            pm = QPixmap()
            pm.loadFromData(data)
            if pm.isNull():
                continue
            lab = QLabel()
            lab.setAlignment(Qt.AlignCenter)
            self.pix.append((pm, lab))
            self.lay.addWidget(lab)
        self._fit()
        self.verticalScrollBar().setValue(0)

    def _fit(self):
        w = max(100, self.viewport().width() - 24)
        for pm, lab in self.pix:
            lab.setPixmap(pm.scaledToWidth(w, Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()


def make_foldable(gb, key, settings):
    """Ramka (QGroupBox) zwijana kliknięciem w jej tytuł (pole wyboru przy tytule = rozwinięta)."""
    if gb.isCheckable():
        return
    gb.setCheckable(True)
    gb.setToolTip((gb.toolTip() + "\n" if gb.toolTip() else "") + "Odznacz pole przy tytule, żeby zwinąć tę część")

    def apply(on):
        for ch in gb.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
            ch.setVisible(on)
        gb.setMaximumHeight(16777215 if on else gb.fontMetrics().height() + 14)
        settings.setValue(f"fold/{key}", on)
    on = settings.value(f"fold/{key}", True, type=bool)
    gb.setChecked(on)
    gb.toggled.connect(apply)
    gb.toggled.connect(lambda _: gb.setEnabled(True))
    apply(on)
    for ch in gb.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
        ch.setEnabled(True)


class MainWindow(QMainWindow):
    _conv_done = Signal(int, bytes, bytes, bytes)          # konwersja MuseScore zakończona (z wątku w tle)
    _mpdf_done = Signal(object, object)                     # Music PDF gotowy: (bajty albo None, błąd albo None)
    _mpdf_step = Signal(str)
    ALL = "— wszystkie —"
    NONE_CAT = "(bez kategorii)"

    def __init__(self, db_path):
        super().__init__()
        self.settings = QSettings("LiberCanticorum", "LiberCanticorum")
        MS.set_styles(self.settings.value("style_tekstu", "") or "")      # style w tekście (akcent, tłumaczenie…)
        self.db = SongDB(db_path)
        self.song = None
        self.dirty = False
        self.loading = False
        self.deck = []
        self.present = None
        self.present_set = False
        self.yt_player = None
        self.midi_dialogs = []
        self.pilot = None
        self.pilot_set = False                      # pilot zestawu: przed pokazem telefon widzi slajdy zestawu
        self._pilot_set_deck = (None, [])
        self._pilot_ver = None
        self.pilot_timer = QTimer(self, interval=300, timeout=self.pilot_publish)
        self._thumb_job = None                      # miniatury dla pilota rysowane po kilka, bez zatrzymywania pokazu
        self._pilot_set_cache = (None, None, None, None)  # dane zestawu dla pilota (liczone tylko po zmianie zestawu)
        self._pilot_song_cache = (0, None, [])      # bieżąca pieśń dla pilota (do zmiany pieśni)
        self.combo_timer = QTimer(self, singleShot=True, interval=250, timeout=self._combo_sync)
        self.thumb_timer = QTimer(self, interval=10, timeout=self._pilot_thumb_step)
        self._conv_done.connect(self._on_conv_done)
        self._mpdf_done.connect(self._on_music_pdf)
        self._mpdf_step.connect(lambda t: self.statusBar().showMessage(_ui("Music PDF: ") + t))
        self.setAcceptDrops(True)
        self.rebuild_timer = QTimer(self, singleShot=True, interval=250, timeout=self.rebuild_deck)
        self._build_ui()
        self._build_actions()
        self.refresh_filters()
        self.refresh_list()
        self.restore_set()
        self.new_song(ask=False)
        self.resize(1440, 900)
        v = self.settings.value("view6", -1, type=int)
        v5 = self.settings.value("view5", -1, type=int)
        if v < 0 and v5 >= 0:                       # zapis z 0.44–0.52: inna kolejność zakładek, bez „Występów”
            v = {0: 0, 1: 1, 2: 2, 3: 3, 4: 6, 5: 7, 6: 5, 7: 8, 8: 9}.get(v5, 0)
        v4 = self.settings.value("view4", -1, type=int)
        if v < 0 and v4 >= 0:                       # zapis z 0.40–0.43
            v = {0: 0, 1: 1, 2: 2, 3: 3, 4: 6, 5: 5, 6: 8, 7: 9}.get(v4, 0)
        if v < 0 and False:                                   # zapis ze starszych wersji: bez „Combo” (0.40) / bez „Zestawu”
            v3 = self.settings.value("view3", -1, type=int)
            if v3 >= 0:
                v = v3 + 2 if v3 >= self.V_COMBO else v3
            else:
                v = self.settings.value("view2", self.V_START, type=int)
                v = v + 3 if v >= self.V_COMBO else v
        if v == self.V_MASS and not self.views.isTabVisible(self.V_MASS):
            v = self.V_SET
        self.views.setCurrentIndex(v if 0 <= v < self.views.count() else self.V_START)
        self._view_changed(self.views.currentIndex())
        if self.settings.value("dostepny_start", False, type=bool):    # osoba niewidoma: od razu tryb dostępny
            QTimer.singleShot(400, self.open_accessible)

    # ================= budowa interfejsu =================
    def _build_ui(self):
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(4, 4, 4, 4)
        self.search = QLineEdit(placeholderText="Szukaj: tytuł, słowa, tagi…  (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh_list)
        ll.addWidget(self.search)
        fl = QGridLayout()
        self.f_cat, self.f_tag, self.f_src = QComboBox(), QComboBox(), QComboBox()
        self.f_src.setProperty("i18n_no", True)
        for w in (self.f_cat, self.f_tag, self.f_src):
            w.currentIndexChanged.connect(self.refresh_list)
            w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            w.setMinimumContentsLength(10)
        fl.addWidget(QLabel("Kategoria:"), 0, 0)
        fl.addWidget(self.f_cat, 0, 1)
        fl.addWidget(QLabel("Tag:"), 1, 0)
        fl.addWidget(self.f_tag, 1, 1)
        fl.addWidget(QLabel("Źródło:"), 2, 0)
        fl.addWidget(self.f_src, 2, 1)
        ll.addLayout(fl)
        self.results = QTreeWidget()
        self.results.setHeaderHidden(True)
        self.results.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.results.itemActivated.connect(self._on_result)
        self.results.itemClicked.connect(self._on_result)
        self.results.setContextMenuPolicy(Qt.CustomContextMenu)
        self.results.customContextMenuRequested.connect(self._results_menu)
        ll.addWidget(self.results, 2)
        self.count_lbl = QLabel()
        ll.addWidget(self.count_lbl)
        b_add = QPushButton("↓ Do zestawu")
        b_add.setToolTip("Dodaje zaznaczone pieśni do części zaznaczonej w zestawie\n"
                         "(bez zaznaczenia – do części rozpoznanej z tagów, np. „komunia”).")
        b_add.clicked.connect(self.add_to_set)
        ll.addWidget(b_add)
        gb = QWidget()                             # zestaw – osobna, zwijana część lewej kolumny
        gb.setToolTip("Zestaw – przeciągaj pieśni, aby zmienić kolejność lub część Mszy")
        gl = QVBoxLayout(gb)
        gl.setContentsMargins(4, 4, 4, 4)
        zh = QHBoxLayout()
        zh.addWidget(QLabel("Zestaw:"))
        self.set_combo = QComboBox()
        self.set_combo.setToolTip("Zapisane zestawy (najnowsze u góry). Wybierz, aby wczytać.")
        self.set_combo.activated.connect(self.load_saved_set)
        zh.addWidget(self.set_combo, 1)
        for txt, tip, fn in (("💾", "Zapisz zestaw w bazie", self.store_set), ("✚", "Nowy zestaw", self.new_set),
                             ("🗑", "Usuń zapisany zestaw", self.delete_saved_set)):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.setFixedWidth(34)
            b.clicked.connect(fn)
            zh.addWidget(b)
        gl.addLayout(zh)
        kh = QHBoxLayout()
        self.m_kind = QComboBox()
        self.m_kind.addItem("Msza", 'msza')
        self.m_kind.addItem("Bez okazji", 'inny')
        self.m_kind.setToolTip("Rodzaj zestawu: Msza (z jej częściami) albo bez okazji –\nzwykła lista utworów na koncert, próbę, nabożeństwo.")
        self.m_kind.activated.connect(self._kind_changed)
        kh.addWidget(self.m_kind)
        self.m_name = QLineEdit()
        self.m_name.setPlaceholderText("nazwa, np. Koncert kolęd, Próba chóru")
        self.m_name.textEdited.connect(self.save_set)
        kh.addWidget(self.m_name, 1)
        gl.addLayout(kh)
        dh = QHBoxLayout()
        from PySide6.QtWidgets import QDateEdit, QTimeEdit
        from PySide6.QtCore import QDate, QTime
        from PySide6.QtCore import QLocale
        self.m_date = QDateEdit(QDate.currentDate())
        self.m_date.setLocale(QLocale(QLocale.Polish, QLocale.Poland) if __import__('modul_i18n').LANG == 'pl' else QLocale())
        self.m_date.setCalendarPopup(True)
        self.m_date.setDisplayFormat("ddd d.MM.yyyy")
        self.m_time = QTimeEdit(QTime(10, 0))
        self.m_time.setDisplayFormat("HH:mm")
        self.m_place = QLineEdit()
        self.m_place.setPlaceholderText("miejsce (kościół, kaplica)")
        QTimer.singleShot(0, lambda: self.m_place.setCompleter(QCompleter(self.known_places(), self.m_place)))
        dh.addWidget(self.m_date)
        dh.addWidget(self.m_time)
        dh.addWidget(self.m_place, 1)
        gl.addLayout(dh)
        oh = QHBoxLayout()
        self.mass_only = []                       # widoczne tylko dla Mszy
        self.m_okres = QComboBox()
        self.m_okres.setEditable(True)
        import modul_liturgia
        self.m_okres.addItems(modul_liturgia.OKRESY)
        self.m_okres.setToolTip("Okres liturgiczny – ustawia się sam z daty; można zmienić.")
        oh.addWidget(self.m_okres, 1)
        b_lit = QPushButton("📖 Liturgia dnia i propozycje…")
        b_lit.setToolTip("Pobiera czytania, antyfony i modlitwy z dnia\ni szuka w bazie pieśni, które do nich nawiązują.")
        b_lit.clicked.connect(self.open_liturgy)
        oh.addWidget(b_lit)
        self.mass_only += [self.m_okres, b_lit]
        gl.addLayout(oh)
        self.m_day = QLabel("")
        self.m_day.setWordWrap(True)
        self.m_day.setStyleSheet("color: gray;")
        gl.addWidget(self.m_day)
        self.mass_only.append(self.m_day)
        self.m_date.dateChanged.connect(self._mass_date_changed)
        for w_ in (self.m_time, ):
            w_.timeChanged.connect(self.save_set)
        self.m_place.textEdited.connect(self.save_set)
        self.m_place.editingFinished.connect(lambda: self.remember_place(self.m_place.text()))
        self.m_okres.currentTextChanged.connect(self.save_set)
        mh = QHBoxLayout()
        lab_cs = QLabel("Części stałe:")
        mh.addWidget(lab_cs)
        self.mass_only.append(lab_cs)
        self.mass_combo = QComboBox()
        self.mass_combo.setToolTip("Kyrie, Gloria, Sanctus i Agnus Dei z jednej mszy (jeden motyw).\n"
                                   "Lista z tagów pieśni oznaczonych jako części stałe, np. tag „Msza o Aniołach”.")
        self.mass_combo.activated.connect(self.fill_ordinary)
        mh.addWidget(self.mass_combo, 1)
        self.mass_only.append(self.mass_combo)
        gl.addLayout(mh)
        self.setlist = MassSetTree()
        self.setlist.guess = lambda sid: guess_mass_part(self.db.get(sid) or {})
        self.setlist.setMinimumHeight(220)
        self.setlist.changed.connect(self.save_set)
        self.setlist.itemDoubleClicked.connect(
            lambda it, _c: it.data(0, Qt.UserRole) and self.open_song(it.data(0, Qt.UserRole)))
        gl.addWidget(self.setlist)
        g = QGridLayout()
        buttons = [("Usuń", self.remove_from_set), ("Wyczyść", self.clear_set), ("▶ Pokaz", self.present_setlist),
                   ("PDF", lambda: self.export_set('pdf')), ("PPTX", lambda: self.export_set('pptx')),
                   ("DOCX", lambda: self.export_set('docx')), ("HTML (telefon)", lambda: self.export_html('set')),
                   ("📦 Materiały…", self.export_package), ("♿ Dla niewidomych…", self.export_blind),
                   ("📝 Uwagi…", self._notes_selected), ("📋 Plan występu", self.open_plan)]
        for i, (txt, fn) in enumerate(buttons):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            g.addWidget(b, i // 3, i % 3)
            if i == 7:
                b.setToolTip("Wszystko do jednego folderu: teksty (DOCX/TXT/HTML), slajdy, nuty PDF\n"
                             "i nagrania do nauki MP3 (całość i wybrane głosy).")
            if i == 8:
                b.setToolTip("Mszalik z pieśniami dla czytnika ekranu i monitora brajlowskiego:\n"
                             "DOCX, TXT lub HTML, z czytaniami i modlitwami z dnia w kolejności Mszy, plus nagrania głosów.")
            if i >= 7:
                f = b.font()
                f.setBold(True)
                b.setFont(f)
        self.sep_chk = QCheckBox("Czarny slajd między pieśniami")
        self.sep_chk.setChecked(self.settings.value("separator", True, type=bool))
        self.sep_chk.toggled.connect(lambda v: self.settings.setValue("separator", v))
        gl.addLayout(g)
        gl.addWidget(self.sep_chk)
        lsp = QSplitter(Qt.Vertical)               # lewa kolumna: pieśni / zestaw – przesuwane i zwijane
        lsp.addWidget(Fold("🔎 Pieśni w bazie", left, "adv_piesni", self.settings))
        lsp.addWidget(Fold("🎶 Zestaw – przeciągaj pieśni, aby zmienić kolejność lub część Mszy", gb, "adv_zestaw",
                           self.settings))
        lsp.setSizes([420, 480])
        left = lsp
        self._splits = {'adv_left': lsp}

        # ---- środek: zakładki edytora
        self.tabs = QTabWidget()
        self.tabs.addTab(scroll_wrap(self._build_text_tab()), "Tekst")       # każda zakładka przewija się
        self.tabs.addTab(scroll_wrap(self._build_cfg_tab()), "Wygląd slajdów")
        self.tabs.addTab(scroll_wrap(self._build_chords_tab()), "Akordy")
        self.tabs.addTab(scroll_wrap(self._build_media_tab()), "Nuty, wersje i nagrania")
        for k, gbx in enumerate(self.tabs.findChildren(QGroupBox)):      # ramki w zakładkach – zwijane
            make_foldable(gbx, f"adv_gb_{k}_{fold(gbx.title())[:30]}", self.settings)

        # ---- prawa: podgląd + miniatury
        right = QSplitter(Qt.Vertical)             # prawa kolumna: podgląd / miniatury – przesuwane
        self._splits['adv_right'] = right
        self.view = SlideView()
        self.side_tabs = QTabWidget()               # podgląd: slajd albo nuty klikniętego pliku
        self.side_tabs.setDocumentMode(True)
        self.side_tabs.addTab(self.view, "Slajd")
        self.score_view = PagesView()
        self.side_tabs.addTab(self.score_view, "Nuty")
        self._prev_cache = {}
        right.addWidget(self.side_tabs)
        tw = QWidget()
        rl = QVBoxLayout(tw)
        rl.setContentsMargins(4, 4, 4, 4)
        self.info = QLabel()
        self.info.setWordWrap(True)
        rl.addWidget(self.info)
        self.thumbs = QListWidget()
        self.thumbs.setViewMode(QListWidget.IconMode)
        self.thumbs.setIconSize(QSize(200, 113))
        self.thumbs.setResizeMode(QListWidget.Adjust)
        self.thumbs.setMovement(QListWidget.Static)
        self.thumbs.setSpacing(4)
        self.thumbs.currentRowChanged.connect(self.on_thumb)
        rl.addWidget(self.thumbs, 2)
        right.addWidget(tw)
        right.setSizes([500, 300])

        sp = QSplitter()
        sp.addWidget(left)
        sp.addWidget(self.tabs)
        sp.addWidget(right)
        sp.setSizes([320, 520, 600])
        for w_ in (left, self.tabs, right):
            w_.setMinimumWidth(120)
        self._splits['adv_main'] = sp
        for key, spl in self._splits.items():       # położenie przegródek – zapamiętane
            spl.setChildrenCollapsible(True)
            st = self.settings.value(f"split/{key}")
            if st is not None:
                try:
                    spl.restoreState(st)
                except Exception:
                    pass
            spl.splitterMoved.connect(lambda *_, k=key, spl=spl: self.settings.setValue(f"split/{k}", spl.saveState()))
        self.advanced = sp
        self._build_views()
        # stopka na każdej zakładce: licencja (kliknięcie – „O programie i licencja”)
        try:
            from modul_i18n import tr as _t
        except Exception:
            _t = lambda x: x
        lic = QLabel(f"<a href='about' style='color:#7a6a55; text-decoration:none'>{APP_NAME} {VERSION} ({_t('wersja ' + VERSION_LINE)}) · "
                     + _t("wolne oprogramowanie – licencja GNU GPL 3.0") + " · " + _t("ikona CC BY-SA 4.0") + " · "
                     + _t("ikony Font Awesome CC BY 4.0") + " · " + _t("teksty i nuty – prawa ich autorów")
                     + "</a> · <a href='copy' style='color:#7A2E3A'>" + _t("prawa autorskie i dobre źródła") + "</a>")
        lic.setToolTip("O programie i licencja · prawa autorskie do pieśni")
        lic.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # przy wąskim oknie – ucięta, nie poszerza okna
        lic.setMinimumWidth(0)
        lic.linkActivated.connect(lambda k: self.copyright_info() if k == 'copy' else self.about())
        self.statusBar().addPermanentWidget(lic)
        # listy, których tekst program odczytuje jako wartość (wygląd slajdów, okres) – nie tłumaczyć
        for c in list(getattr(self, 'w', {}).values()) + [getattr(self, 'm_okres', None)]:
            if isinstance(c, QComboBox):
                c.setProperty("i18n_no", True)
        if 'kolor_lit' in getattr(self, 'w', {}):
            self.w['kolor_lit'].setProperty("i18n_no", False)       # wartość w danych – napisy można tłumaczyć

    def _build_text_tab(self):
        w = QWidget()
        ml = QVBoxLayout(w)
        form = QFormLayout()
        self.e_title = QLineEdit()
        self.e_cat = QComboBox()
        self.e_cat.setEditable(True)
        self.e_cat.setInsertPolicy(QComboBox.NoInsert)
        self.e_cat.lineEdit().setPlaceholderText("wybierz lub wpisz nową")
        self.e_tags = QLineEdit(placeholderText="po przecinku, np. komunia, kanon, schola")
        self.tag_model = QStringListModel()
        comp = TagCompleter(self.tag_model, self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        self.e_tags.setCompleter(comp)
        self.e_notes = QLineEdit(placeholderText="autor, uwagi (nie trafia na slajdy)")
        self.e_src = QComboBox()
        self.e_src.setEditable(True)
        self.e_src.setInsertPolicy(QComboBox.NoInsert)
        self.e_src.setProperty("i18n_no", True)
        self.e_src.lineEdit().setPlaceholderText("śpiewnik / zbiór, np. Siedlecki, Niepojęta Trójco – wybierz lub wpisz")
        self.e_src.setToolTip("Źródło tekstu (śpiewnik, zbiór, wydawca) – do filtrowania listy i propozycji z liturgii")
        form.addRow("Tytuł:", self.e_title)
        form.addRow("Kategoria:", self.e_cat)
        form.addRow("Źródło:", self.e_src)
        form.addRow("Tagi:", self.e_tags)
        form.addRow("Uwagi:", self.e_notes)
        ml.addLayout(form)
        self.e_ref = QPlainTextEdit()
        self.e_ref.setMaximumHeight(110)
        self.e_verses = QPlainTextEdit()
        self.style_bar = StyleBar([self.e_ref, self.e_verses], self.styles_dialog)
        ml.addWidget(self.style_bar)
        ml.addWidget(QLabel("Refren:"))
        ml.addWidget(self.e_ref)
        ml.addWidget(QLabel("Zwrotki (numerowane „1.”, „2.” lub oddzielone pustą linią):"))
        ml.addWidget(self.e_verses, 1)
        for x in (self.e_title, self.e_tags, self.e_notes):
            x.textChanged.connect(self.on_edit)
        self.e_cat.currentTextChanged.connect(self.on_edit)
        self.e_src.currentTextChanged.connect(self.on_edit)
        for x in (self.e_ref, self.e_verses):
            x.textChanged.connect(self.on_edit)
        return w

    def _build_cfg_tab(self):
        box = QWidget()
        g = QGridLayout(box)
        self.w = {}

        def chk(key, label, r, c, span=1):
            x = QCheckBox(label)
            x.toggled.connect(self.on_edit)
            self.w[key] = x
            g.addWidget(x, r, c, 1, span)

        self.w['format'] = QComboBox()
        self.w['format'].addItems(['16:9', '4:3'])
        self.w['format'].currentIndexChanged.connect(self.on_edit)
        self.w['zwrotek_na_slajd'] = QSpinBox(minimum=1, maximum=10)
        self.w['zwrotek_na_slajd'].valueChanged.connect(self.on_edit)
        self.w['font'] = QFontComboBox()
        self.w['font'].currentFontChanged.connect(self.on_edit)
        self.w['font_scale'] = QDoubleSpinBox(minimum=0.3, maximum=2.0, singleStep=0.05, decimals=2)
        self.w['font_scale'].valueChanged.connect(self.on_edit)
        self.w['font_size'] = QSpinBox(minimum=10, maximum=200, suffix=" pt")
        self.w['font_size'].valueChanged.connect(self.on_edit)
        self.w['max_font'] = QSpinBox(minimum=20, maximum=200, suffix=" pt")
        self.w['max_font'].valueChanged.connect(self.on_edit)
        self.w['przyciemnienie'] = QSpinBox(minimum=0, maximum=90, suffix=" %")
        self.w['przyciemnienie'].valueChanged.connect(self.on_edit)
        self.w['przyciemnienie'].setToolTip("Ciemne tło – przyciemnia, jasne – rozjaśnia ozdobniki")
        for key in ('margines_x', 'margines_y'):
            self.w[key] = QSpinBox(minimum=0, maximum=35, suffix=" %")
            self.w[key].valueChanged.connect(self.on_edit)
        for key in ('kolor_tekstu', 'kolor_refrenu', 'kolor_tla'):
            self.w[key] = ColorButton()
            self.w[key].changed.connect(self.on_edit)
        self.w['kolor_lit'] = QComboBox()
        for key_, lab_ in LIT_NAMES:
            self.w['kolor_lit'].addItem(lab_, key_)
        self.w['kolor_lit'].setToolTip("Ramka w kolorze liturgicznym (bez obrazu tła – także ciemne tło w tym kolorze). "
                                       "„Kolor okresu” – z daty zestawu: fiolet, biel, zieleń, róż w Gaudete i Laetare, "
                                       "czerwień w Niedzielę Palmową, Wielki Piątek i Zesłanie Ducha Świętego.")
        self.w['kolor_lit'].currentIndexChanged.connect(self._lit_changed)
        self.bg_combo = QComboBox()
        self.bg_combo.setIconSize(QSize(64, 36))
        self.fill_bg_combo()
        self.bg_combo.currentIndexChanged.connect(self.on_bg_combo)

        r = 0                                               # najczęściej zmieniane – na górze
        g.addWidget(QLabel("<b>Zwrotek na slajd:</b>"), r, 0)
        g.addWidget(self.w['zwrotek_na_slajd'], r, 1)
        g.addWidget(QLabel("<b>Obraz tła:</b>"), r, 2)
        g.addWidget(self.bg_combo, r, 3)
        r += 1
        g.addWidget(QLabel("Format:"), r, 0)
        g.addWidget(self.w['format'], r, 1)
        hl3 = QHBoxLayout()
        hl3.addWidget(QLabel("Wyciszenie tła:"))
        hl3.addWidget(self.w['przyciemnienie'])
        hl3.addStretch()
        g.addLayout(hl3, r, 2, 1, 2)
        r += 1
        chk('wersaliki', "WERSALIKI – tekst slajdów wielkimi literami", r, 0)
        chk('tytuly_czesci', "Tytuły części [w nawiasie] małą czcionką nad słowami", r, 1, 3)
        self.w['tytuly_czesci'].setToolTip("Np. „[Kondakion wstępny] O, Waleczna…” – w tekście pieśni tytuł w nawiasie "
                                           "kwadratowym przy słowie, od którego część się zaczyna")
        r += 1
        chk('refren_osobno', "Refren na osobnym slajdzie", r, 0)
        chk('powtarzaj_refren', "Powtarzaj refren", r, 1)
        chk('refren_na_koncu', "Refren także na końcu", r, 2)
        chk('numeruj', "Numeruj zwrotki", r, 3)
        r += 1
        chk('auto_interpunkcja', "Auto-interpunkcja", r, 0)
        chk('reflow', "Łącz wersy (reflow)", r, 1)
        chk('auto_size', "Auto-rozmiar czcionki", r, 2)
        chk('jednolity_rozmiar', "Jeden rozmiar w pieśni", r, 3)
        r += 1
        g.addWidget(QLabel("Czcionka:"), r, 0)
        g.addWidget(self.w['font'], r, 1)
        g.addWidget(QLabel("Skala / maks.:"), r, 2)
        hl = QHBoxLayout()
        hl.addWidget(self.w['font_scale'])
        hl.addWidget(self.w['max_font'])
        g.addLayout(hl, r, 3)
        r += 1
        g.addWidget(QLabel("Stały rozmiar:"), r, 0)
        g.addWidget(self.w['font_size'], r, 1)
        hl2 = QHBoxLayout()
        for key, lab in (('kolor_tekstu', "Tekst"), ('kolor_refrenu', "Refren"), ('kolor_tla', "Tło")):
            hl2.addWidget(QLabel(lab))
            hl2.addWidget(self.w[key])
        hl2.addStretch()
        g.addLayout(hl2, r, 2, 1, 2)
        r += 1
        g.addWidget(QLabel("<b>Kolor liturgiczny:</b>"), r, 0)
        g.addWidget(self.w['kolor_lit'], r, 1)
        r += 1
        chk('cien', "Cień / poświata pod tekstem", r, 0)
        g.addWidget(QLabel("Marginesy (bok / góra-dół):"), r, 2)
        hl4 = QHBoxLayout()
        hl4.addWidget(self.w['margines_x'])
        hl4.addWidget(self.w['margines_y'])
        g.addLayout(hl4, r, 3)
        r += 1
        b_st = QPushButton(_ui("🎨 Style w tekście…"))
        b_st.setToolTip(_ui("Akcent, uwaga, podtytuł, tłumaczenie, pogrubienie, kursywa… – wygląd fragmentów oznaczonych "
                            "w tekście {styl: …}; twarde łamanie wiersza: //"))
        b_st.clicked.connect(self.styles_dialog)
        g.addWidget(b_st, r, 0, 1, 2)
        r += 1
        self.bg_hint = QLabel("Wybór tła ustawia zalecane kolory tekstu i marginesy (można je potem zmienić).")
        self.bg_hint.setStyleSheet("color: gray;")
        g.addWidget(self.bg_hint, r, 0, 1, 4)
        r += 1
        b = QPushButton("Ustaw jako domyślne dla nowych pieśni")
        b.clicked.connect(self.save_default_cfg)
        g.addWidget(b, r, 0, 1, 2)
        b2 = QPushButton("Zastosuj do wszystkich pieśni w bazie…")
        b2.setToolTip("Ten wygląd slajdów (format, czcionka, kolory, tło, marginesy, układ) dostaną wszystkie\n"
                      "pieśni w bazie i nowe pieśni. Można to cofnąć: Plik → Cofnij ostatnie zmiany.")
        b2.clicked.connect(self.apply_cfg_to_all)
        g.addWidget(b2, r, 2, 1, 2)
        g.setRowStretch(r + 1, 1)
        return box

    def _build_chords_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        info = QLabel("Akordy w zapisie ChordPro: <b>[a]Chwalcie [E]Pana</b> – akord przed sylabą, nad którą się go gra. "
                      "Akordy z boku wiersza po znaku <b>‖</b>: „Pozdrawiam Cię, Matko ‖ D e / A D”. "
                      "Można też wkleić tekst z wierszami akordów nad słowami – „Zamień akordy nad tekstem” ustawi je "
                      "nad właściwymi sylabami. Slajdy pokazują sam tekst; akordy są w widoku dla gitarzystów.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.e_chords = QPlainTextEdit()
        f = QFont("DejaVu Sans Mono")
        f.setStyleHint(QFont.Monospace)
        self.e_chords.setFont(f)
        self.e_chords.setPlaceholderText("[G]Chrystus Pan, Boży Syn, Zb[a]awca nasz, zgodził się\n"
                                         "[G]wziąć mój grzech, za mnie umrzeć c[C]hciał.")
        self.e_chords.textChanged.connect(self.on_edit)
        lay.addWidget(self.e_chords, 1)
        row = QHBoxLayout()
        for txt, fn in (("🎸 Widok dla gitarzystów…", self.show_chords),
                        ("Zamień akordy nad tekstem na ChordPro", self.chords_from_lines),
                        ("Wstaw tekst pieśni (bez akordów)", self.chords_from_text),
                        ("Transponuj ±…", self.chords_transpose)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        return w

    def show_chords(self, songs=None):
        import modul_akordy as ak
        if songs is None or isinstance(songs, bool):
            songs = [self.editor_song()]
        dlg = ak.ChordView(songs, self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.show()
        self._chord_view = dlg

    def show_set_chords(self):
        songs = [self.db.get(sid) for _, sid in self.set_entries()]
        songs = [s for s in songs if s]
        if not songs:
            QMessageBox.information(self, APP_NAME, "Zestaw jest pusty.")
            return
        self.show_chords(songs)

    def chords_from_lines(self):
        import modul_akordy as ak
        t = self.e_chords.toPlainText()
        new = ak.chord_lines_to_chordpro(t)
        if new == t:
            self.statusBar().showMessage("Nie znalazłem wierszy z samymi akordami nad tekstem.", 5000)
            return
        self.e_chords.setPlainText(new)

    def chords_from_text(self):
        s = self.editor_song()
        if self.e_chords.toPlainText().strip() and QMessageBox.question(
                self, APP_NAME, "Zastąpić obecne akordy samym tekstem pieśni?") != QMessageBox.Yes:
            return
        import modul_akordy as ak
        self.e_chords.setPlainText(ak.song_chordpro(dict(s, akordy="")))

    def chords_transpose(self):
        import modul_akordy as ak
        k, ok = QInputDialog.getInt(self, APP_NAME, "Transponuj akordy o półtony (np. 2 = o całą nutę w górę, −3 = w dół):",
                                    2, -11, 11)
        if ok and k:
            self.e_chords.setPlainText(ak.transpose_text(self.e_chords.toPlainText(), k))

    def _build_media_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        gb = QGroupBox("Nuty i pliki (PDF, MuseScore, MusicXML, MIDI, nagrania)")
        gl = QVBoxLayout(gb)
        arow = QHBoxLayout()
        arow.addWidget(QLabel("Preferowana aranżacja:"))
        self.pref_arr = QComboBox()
        self.pref_arr.setProperty("i18n_no", True)
        self.pref_arr.setToolTip("Nuty, których program używa domyślnie dla tej pieśni (zestaw, Msza, Próba, plan dla "
                                 "muzyków). W zestawie można wybrać inną aranżację dla danej okazji.\n"
                                 "Aranżacja = pliki o tej samej nazwie (np. X.mscz, X.pdf, X.mp3).")
        self.pref_arr.activated.connect(self._pref_arr_changed)
        arow.addWidget(self.pref_arr, 1)
        gl.addLayout(arow)
        self.att_list = QListWidget()
        self.att_list.itemDoubleClicked.connect(lambda it: self.preview_attachment())
        self.att_list.currentItemChanged.connect(self._att_buttons)
        self.att_list.itemClicked.connect(self._side_preview)
        self.att_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.att_list.customContextMenuRequested.connect(self._att_menu)
        self.att_list.currentItemChanged.connect(lambda *_: QTimer.singleShot(0, self._side_preview))
        gl.addWidget(self.att_list)
        g = QGridLayout()
        self.b_att = {}
        for i, (key, txt, fn) in enumerate([
                ('add', "Dodaj pliki… (lub przeciągnij tutaj)", self.add_attachments),
                ('bulk', "📎 Hurtem do wielu pieśni…", lambda: self.bulk_materials()), ('view', "👁 Podgląd nut", self.preview_attachment),
                ('open', "Otwórz w programie (MuseScore…)", self.open_attachment), ('save', "Zapisz jako…", self.save_attachment),
                ('midi', "MIDI – odtwarzanie głosów…", self.play_midi), ('del', "Usuń", self.delete_attachment),
                ('search', "Szukaj nut w MuseScore…", self.search_scores),
                ('lyrics', "Słowa z tych nut → do tekstu pieśni…", self.lyrics_from_attachment),
                ('omr', "Rozpoznaj nuty z tego skanu (Audiveris)…", self.omr_attachment),
                ('melody', "🎼 Edytor melodii (nowa / ta melodia)…", lambda: self.melody_editor(self._sel_aid())),
                ('desc', "Wersja / aranżacja (opis)…", self.describe_attachment),
                ('merge', "Połącz z inną pieśnią…", self.merge_song_dialog),
                ('move', "Te nuty to inna pieśń – zapisz jako nową pieśń…",
                 lambda: self.att_list.currentItem() and self._move_arrangement(
                     os.path.splitext(self.att_list.currentItem().data(Qt.UserRole + 2) or '')[0], True))]):
            b = QToolButton()                      # małe prostokątne przyciski – więcej miejsca na listę
            b.setText(_ui(ATT_SHORT.get(key, txt)))
            b.setToolTip(txt)
            b.setToolButtonStyle(Qt.ToolButtonTextOnly)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setStyleSheet("QToolButton { padding: 1px 4px; font-size: 9pt; }")
            b.clicked.connect(fn)
            self.b_att[key] = b
            g.addWidget(b, i // 4, i % 4)
        g.setSpacing(2)
        gl.addLayout(g)
        lay.addWidget(gb, 1)

        gv = QGroupBox("Wersje tekstu (z innych śpiewników, inne tłumaczenia, dawny tekst)")
        vl = QVBoxLayout(gv)
        self.ver_list = QListWidget()
        self.ver_list.itemDoubleClicked.connect(lambda it: self.show_version())
        self.ver_list.currentItemChanged.connect(self._ver_buttons)
        vl.addWidget(self.ver_list)
        g3 = QGridLayout()
        self.b_ver = {}
        for i, (key, txt, fn) in enumerate([
                ('view', "👁 Pokaż i porównaj", self.show_version), ('use', "Ustaw jako tekst główny", self.use_version),
                ('add', "Zapisz bieżący tekst jako wersję…", self.store_text_as_version),
                ('ren', "Zmień nazwę…", self.rename_version), ('del', "Usuń wersję", self.delete_version)]):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            self.b_ver[key] = b
            g3.addWidget(b, i // 3, i % 3)
        vl.addLayout(g3)
        lay.addWidget(gv, 1)

        gy = QGroupBox("Nagrania z YouTube")
        yl = QVBoxLayout(gy)
        self.yt_list = QListWidget()
        self.yt_list.itemDoubleClicked.connect(lambda it: self.play_youtube_selected('video'))
        yl.addWidget(self.yt_list)
        g2 = QGridLayout()
        for i, (txt, fn) in enumerate([("Szukaj na YouTube…", self.youtube_search),
                                       ("Dodaj link…", self.youtube_add_link),
                                       ("▶ Wideo", lambda: self.play_youtube_selected('video')),
                                       ("♪ Tylko dźwięk + czyste tło", lambda: self.play_youtube_selected('audio')),
                                       ("Otwórz w przeglądarce", lambda: self.play_youtube_selected('browser')),
                                       ("Usuń", self.youtube_remove)]):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            g2.addWidget(b, i // 2, i % 2)
        yl.addLayout(g2)
        lay.addWidget(gy, 1)
        self.media_hint = QLabel()
        self.media_hint.setWordWrap(True)
        lay.addWidget(self.media_hint)
        return w

    # ---- widoki proste (zakładki u dołu): Start, Teksty, Slajdy, Nuty, Zaawansowane
    V_START, V_TEXTS, V_SLIDES, V_SCORES, V_EVENTS, V_SET, V_COMBO, V_REHEARSAL, V_MASS, V_ADV = range(10)
    # domyślna kolejność zakładek na dole (numery stron powyżej się nie zmieniają; użytkownik może przestawiać)
    DEFAULT_TAB_ORDER = (V_START, V_TEXTS, V_SLIDES, V_SCORES, V_EVENTS, V_SET, V_REHEARSAL, V_COMBO, V_MASS, V_ADV)

    def _build_views(self):
        import modul_widoki as mw
        self.views = mw.PastelTabs()                 # zakładki na dole – delikatne pastele
        self.views.setObjectName("views")
        self.views.setTabPosition(QTabWidget.South)
        self.views.setDocumentMode(True)
        tiles = [
            ("📖", "Teksty pieśni", "Przeglądaj i czytaj słowa – duże litery, wyszukiwanie po tytule i słowach.",
             lambda: self.views.setCurrentIndex(self.V_TEXTS)),
            ("🖥", "Slajdy i pokaz", "Wybierz pieśń i pokaż ją na rzutniku jednym przyciskiem.",
             lambda: self.views.setCurrentIndex(self.V_SLIDES)),
            ("🎼", "Nuty", "Zobacz nuty pieśni i posłuchaj melodii; poszukaj nut w MuseScore.",
             lambda: self.views.setCurrentIndex(self.V_SCORES)),
            ("🎤", "Próba: głosy z nut", "Każdy głos osobno z nut MuseScore / MusicXML: mikser, tempo, transpozycja, "
             "metronom, chór „aa”; barwa i intonacja z mikrofonu, nagranie fragmentu.",
             lambda: self.views.setCurrentIndex(self.V_REHEARSAL)),
            ("🎼", "Występ: nuty i slajdy", "Nuty albo tekst z akordami na całym ekranie, obok mały podgląd slajdów – "
             "dla muzyka, który prowadzi też rzutnik.", lambda: self.views.setCurrentIndex(self.V_COMBO)),
            ("📅", "Kalendarz", "Kalendarz i tabela występów: Msze, koncerty, próby – otwórz, edytuj, zaplanuj nowy.",
             lambda: self.views.setCurrentIndex(self.V_EVENTS)),
            ("🎶", "Zestaw pieśni", "Ciąg pieśni na próbę, koncert, nabożeństwo – ułóż kolejność i pokaż go jednym przyciskiem.",
             lambda: self.views.setCurrentIndex(self.V_SET)),
            ("⛪", "Zestaw na Mszę", "Zaplanuj pieśni na Mszę: części, liturgia dnia, eksport i pokaz.",
             self._go_set),
            ("🎧", "Eksport materiałów do nauki pieśni",
             "Śpiewnik PDF i na telefon, nuty, nagrania MP3 głosów, wersja dla niewidomych.", self.learn_export),
            ("🎵", "Edytor melodii", "Wpisz nuty, słowa i akordy jak w MuseScore; posłuchaj (chór i organy) i zapisz w pieśni.",
             self._go_melody),
            ("📖", "Liturgia z dnia", "Czytania, psalm i modlitwy z dzisiejszej Mszy oraz pasujące pieśni z Twojej bazy.",
             self._go_liturgy),
            ("🧹", "Porządki w bazie", "Duplikaty, kategorie, cofanie ostatnich zmian.", self.tidy_dialog),
            ("📥", "Importuj śpiewnik lub plik",
             "PDF, DOCX, TXT, PowerPoint, nuty MuseScore – także całe śpiewniki i foldery z prezentacjami.",
             self.import_start),
            ("🎸", "Akordy", "Tekst z akordami dla gitarzystów, z transpozycją.", self._go_chords),
            ("📱", "Pilot w telefonie", "Przełączaj slajdy z telefonu albo tabletu.", self.open_pilot),
            ("♿", "Tryb dostępny (dla niewidomych)", "Sterowanie klawiaturą z czytnikiem ekranu i brajlem: tekst pieśni, "
             "głosy z nut fraza po frazie, dźwięk początkowy, tempo, transpozycja (Ctrl+Alt+D).", self.open_accessible),
            ("⚙", "Zaawansowane", "Pełny edytor: wygląd slajdów, załączniki, wersje, eksport, ustawienia.",
             lambda: self.views.setCurrentIndex(self.V_ADV)),
        ]
        if __import__('modul_i18n').LANG == 'la':          # po łacinie (dla tradycjonalistów) – bez kafla gitary :-)
            tiles = [t for t in tiles if t[1] != "Akordy"]
        basic = ["Teksty pieśni", "Slajdy i pokaz", "Nuty", "Kalendarz", "Zestaw pieśni", "Próba: głosy z nut",
                 "Występ: nuty i slajdy", "Zaawansowane"]
        if self.settings.value("zakladka_msza", False, type=bool):
            basic.append("Zestaw na Mszę")
        self.home = mw.HomePage(tiles, basic=basic, settings=self.settings, support=[(ic, t, a.get('krotko') or d,    # na kafelku krótko, w okienku pełny opis
                                                 (lambda u=u, t=t, d=d, a=a: self._open_support(t, u, d, a)))
                                                for ic, t, d, u, a in SUPPORT])
        self._add_lang_button()
        self.v_texts = mw.TextsPage(self.db, self.set_entries, self._go_slides, self._go_edit,
                                    on_format=self.format_text_dialog)
        self.v_slides = mw.SlidesPage(self.db, self.set_entries, build_song_deck, SlideView, slide_pixmap,
                                      lambda deck, i: self._open_present(deck, i, True), self.present_setlist)
        self.v_mass = MassPage(self)
        self.v_set = SetPage(self)
        self.v_scores = mw.ScoresPage(self.db, self.set_entries, self._attachment_pages, self._v_play,
                                      self._v_open, self._v_search, self._v_omr, self._v_melody, on_edit=self.edit_score)
        self.v_combo = ComboPage(self, mw)
        self.v_rehearsal = RehearsalPage(self, mw)
        self.v_events = EventsPage(self)
        import modul_szkic                                 # szkice na nutach – wspólne dla Nut, Próby i Występu
        self.sketch = modul_szkic.SketchStore(self.db)
        for sp_ in (self.v_scores, self.v_rehearsal.scores, self.v_combo.scores):
            sp_.set_sketch_store(self.sketch)
            sp_.on_sketch_to_score = self.sketch_to_score
        pages = {self.V_START: (self.home, "Start"), self.V_TEXTS: (self.v_texts, "Teksty"),
                 self.V_SLIDES: (self.v_slides, "Slajdy"), self.V_SCORES: (self.v_scores, "Nuty"),
                 self.V_EVENTS: (self.v_events, "Kalendarz"), self.V_SET: (self.v_set, "Zestaw"),
                 self.V_REHEARSAL: (self.v_rehearsal, "Próba"), self.V_COMBO: (self.v_combo, "Występ"),
                 self.V_MASS: (self.v_mass, "Msza"), self.V_ADV: (self.advanced, "Zaawansowane")}
        for pid in self.DEFAULT_TAB_ORDER:                # numery stron stałe, kolejność zakładek – dowolna
            self.views.addPage(pid, *pages[pid])
        self.views.default_order = list(self.DEFAULT_TAB_ORDER)
        try:
            raw = self.settings.value("kolejnosc_zakladek", "") or ""
            raw = raw if isinstance(raw, (list, tuple)) else str(raw).split(",")     # QSettings potrafi oddać listę
            saved = [int(x) for x in raw if str(x).strip()]
        except ValueError:
            saved = []
        if sorted(saved) == sorted(self.DEFAULT_TAB_ORDER):
            self.views.apply_order(saved)
        self._tile_of_page = {self.V_TEXTS: "Teksty pieśni", self.V_SLIDES: "Slajdy i pokaz", self.V_SCORES: "Nuty",
                              self.V_EVENTS: "Kalendarz", self.V_SET: "Zestaw pieśni", self.V_REHEARSAL: "Próba: głosy z nut",
                              self.V_COMBO: "Występ: nuty i slajdy", self.V_MASS: "Zestaw na Mszę", self.V_ADV: "Zaawansowane"}
        self.views.orderChanged.connect(self._tabs_reordered)
        self._tabs_reordered(self.views.order(), save=False)
        self.views.setTabVisible(self.V_MASS, self.settings.value("zakladka_msza", False, type=bool))
        self.views.setCornerWidget(mw.Monogram(26), Qt.BottomRightCorner)
        self.cur_sid, self._prev_view = None, None
        for page in (self.v_texts, self.v_slides, self.v_scores, self.v_combo, self.v_rehearsal):
            page.picker.chosen.connect(self._set_cur)
            page.picker.bulk.connect(self._picker_bulk)
        self.views.pageChanged.connect(self._view_changed)
        self.setCentralWidget(self.views)
        self.setWindowIcon(app_icon())

    def _set_cur(self, sid):
        self.cur_sid = sid

    def _tabs_reordered(self, order, save=True):
        """Zakładki przestawione (przeciąganie / strzałki) – zapamiętaj i ułóż tak samo kafle widoku podstawowego."""
        if save:
            self.settings.setValue("kolejnosc_zakladek", ",".join(str(p) for p in order))
        self.home.set_basic_order([self._tile_of_page[p] for p in order if p in self._tile_of_page])

    def _view_changed(self, i):
        if hasattr(self, 'toolbar'):
            self.toolbar.setVisible(i == self.V_ADV)
        self.settings.setValue("view6", i)
        if self._prev_view == self.V_MASS and i != self.V_MASS and not self.settings.value("zakladka_msza", False, type=bool):
            self.views.setTabVisible(self.V_MASS, False)   # Msza otwarta z „Zestawu” – po wyjściu znów schowana
        if self._prev_view == self.V_REHEARSAL and i != self.V_REHEARSAL:
            self.v_rehearsal.leave()                  # poza zakładką „Próba” nic nie gra i mikrofon jest wyłączony
        if self._prev_view == self.V_ADV and self.song and self.song.get('id'):
            self.cur_sid = self.song['id']                # pieśń z edytora idzie do pozostałych zakładek
        self._prev_view = i
        if i == self.V_START:
            self.home.set_info(f"Śpiewnik, slajdy i nuty dla scholi i chóru  ·  w bazie: {self.db.count()} pieśni")
        elif i in (self.V_COMBO, self.V_REHEARSAL) and not self._combo_open(self.views.widget(i)):
            pass
        elif i in (self.V_TEXTS, self.V_SLIDES, self.V_SCORES, self.V_COMBO, self.V_REHEARSAL):
            page = self.views.widget(i)
            sid = self.cur_sid if self.cur_sid and self.db.get(self.cur_sid) else page.sid
            page.sid = sid
            page.refresh()
            if sid:
                if not page.picker.select(sid):           # odfiltrowana – pokaż ją mimo filtrów
                    page.picker.reset_filters()
                    page.picker.select(sid)
                page.show_song(sid)
        elif i == self.V_MASS:
            self.v_mass.refresh()
        elif i == self.V_SET:
            self.v_set.refresh()
        elif i == self.V_EVENTS:
            self.v_events.refresh()
        elif i == self.V_ADV and self.cur_sid and (not self.song or self.song.get('id') != self.cur_sid):
            if self.db.get(self.cur_sid):
                self.open_song(self.cur_sid)

    def _combo_open(self, page):
        """Combo i Próba: jest zestaw / występ – lista pokazuje jego pieśni, otwarta jest bieżąca pieśń zestawu (albo
        pierwsza); nie ma zestawu – lista wszystkich pieśni do wyboru, bez otwierania pieśni. False = nic nie otwieraj."""
        ids = self.set_ids()
        page.picker.mode.blockSignals(True)
        page.picker.mode.setCurrentIndex(1 if ids else 0)
        page.picker.mode.blockSignals(False)
        page.picker.refresh()
        if ids:
            sid = self.cur_sid if self.cur_sid in ids else ids[0]
            self.cur_sid = sid
            page.sid = sid
            page.picker.select(sid)
            page.show_song(sid)
            return False
        if page.sid is None and not (self.cur_sid and self.db.get(self.cur_sid)):
            page.picker.list.clearSelection()
            page.picker.q.setFocus()
            self.statusBar().showMessage(_ui("Wybierz pieśń z listy po lewej (albo występ w zakładce Kalendarz)."), 6000)
            return False
        return True

    def open_mass_tab(self):
        """Zakładka „Msza” – na stałe (Ustawienia) albo na chwilę z „Zestawu”."""
        self.views.setTabVisible(self.V_MASS, True)
        self.views.setCurrentIndex(self.V_MASS)

    def set_mass_tab(self, on):
        self.settings.setValue("zakladka_msza", on)
        self.views.setTabVisible(self.V_MASS, on or self.views.currentIndex() == self.V_MASS)

    def open_set_everywhere(self):
        """Po wyborze występu / zestawu: listy pieśni w Tekstach, Slajdach, Nutach, Combo i Próbie pokazują zestaw,
        a bieżąca pieśń to pierwsza z zestawu."""
        ids = self.set_ids()
        for page in (self.v_texts, self.v_slides, self.v_scores, self.v_combo, self.v_rehearsal):
            try:
                page.picker.mode.setCurrentIndex(1 if ids else 0)
                page.picker.refresh()
            except Exception:
                pass
        if ids:
            self.cur_sid = ids[0]

    def _show_in(self, view, sid):
        self.cur_sid = sid
        page = self.views.widget(view)
        page.sid = sid
        self.views.setCurrentIndex(view)
        page.picker.q.clear()
        page.picker.refresh()
        page.picker.select(sid)
        page.show_song(sid)

    def _go_slides(self, sid):
        self._show_in(self.V_SLIDES, sid)

    def _go_edit(self, sid):
        self.cur_sid = sid
        self.views.setCurrentIndex(self.V_ADV)
        self.open_song(sid)
        self.tabs.setCurrentIndex(0)

    def _go_set(self):
        self.open_mass_tab()

    def _go_set_adv(self):
        self.views.setCurrentIndex(self.V_ADV)
        self.setlist.setFocus()

    def _go_new(self):
        self.views.setCurrentIndex(self.V_ADV)
        self.new_song()
        self.tabs.setCurrentIndex(0)
        self.e_title.setFocus()

    def _go_chords(self):
        page = self.v_texts
        self.views.setCurrentIndex(self.V_TEXTS)
        page.b_ch.setChecked(True)

    def sketch_to_score(self, sid, aid):
        """Szkic → nuty MuseScore: propozycje, potwierdzenie, nowy plik .mscz obok oryginału."""
        import modul_szkic_nuty as SN
        row = self.db.attachment(aid) if aid else None
        if not row:
            return
        name, data = row['name'], bytes(row['data'])
        sk = (self.sketch._load(sid) or {}).get(name) or {}
        if not any(sk.values()):
            QMessageBox.information(self, APP_NAME, _ui("Na tych nutach nie ma jeszcze szkicu."))
            return
        low = name.lower()
        if not low.endswith(('.mscz', '.mscx', '.musicxml', '.mxl', '.xml')):
            QMessageBox.information(self, APP_NAME, _ui("Do nut można przenieść szkic tylko z plików MuseScore / MusicXML. "
                                                        "Na PDF i skanach szkic zostaje szkicem."))
            return
        exe = self.musescore()
        if not exe:
            self.musescore_failed(_ui("przeniesienie szkicu do nut"))
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage(_ui("MuseScore odczytuje układ nut…"))
        QApplication.processEvents()
        try:
            src_name, src_data = name, data
            if not low.endswith(('.mscz', '.mscx')):            # MusicXML → .mscz (MuseScore)
                import modul_nuty, tempfile as _tf
                with _tf.TemporaryDirectory() as tmp:
                    a_ = os.path.join(tmp, "nuty" + os.path.splitext(name)[1])
                    b_ = os.path.join(tmp, "nuty.mscz")
                    open(a_, 'wb').write(data)
                    modul_nuty.run_musescore(exe, ['-o', b_, a_], folder=tmp, expect=b_)
                    src_data = open(b_, 'rb').read() if os.path.exists(b_) else None
                src_name = os.path.splitext(name)[0] + ".mscz"
                if not src_data:
                    raise RuntimeError(_ui("MuseScore nie zamienił MusicXML na .mscz"))
            score = SN.Score(SN.read_mscx(src_name, src_data))
            spos, svgs = SN.export_layout(exe, src_name, src_data)
            if not spos or not svgs:
                raise RuntimeError(_ui("MuseScore nie podał układu stron (.spos / SVG)"))
            layout = SN.Layout(spos, svgs, len(score.staves))
            props = SN.proposals(score, layout, sk)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, _ui_t("Nie udało się odczytać nut: {a}", a=e))
            return
        finally:
            self.statusBar().clearMessage()
        QApplication.restoreOverrideCursor()
        if not [p for p in props if p.get('kind')]:
            QMessageBox.information(self, APP_NAME, _ui("W szkicu nie ma znaków, które da się wpisać do nut "
                                                        "(rysunki odręczne zostają w szkicu)."))
            return
        melody = None                                       # melodia z wbudowanego edytora – znaki do jej nut
        if low.endswith(('.musicxml', '.xml')) and b'name="liber-canticorum"' in data:
            try:
                import modul_edytor
                melody = modul_edytor.Melody.from_musicxml(data)
                for p_ in props:                                # znaki tylko do melodii (pierwsza pięciolinia)
                    if p_.get('kind'):
                        p_['staff'] = 0
            except Exception:
                melody = None
        warn = "" if len(layout.segs) == len(score.onsets) else \
            _ui("Uwaga: układ stron i nuty nie zgadzają się dokładnie – sprawdź miejsca szczególnie uważnie.")
        ok, open_ms = SN.confirm_dialog(self, score, props, SN.staff_names(score), title=warn,
                                        open_label=_ui("Otwórz nową melodię w edytorze melodii") if melody else None)
        if not ok:
            return
        if melody is not None:
            return self._sketch_to_melody(sid, name, melody, props, sk, open_ms)
        n, problems = SN.apply(score, props)
        if not n:
            QMessageBox.information(self, APP_NAME, _ui("Nic nie zostało dopisane.") +
                                    ("\n\n" + "\n".join(problems) if problems else ""))
            return
        new = SN.write_mscz(src_name, src_data, score.to_bytes())
        stem = os.path.splitext(name)[0]
        new_name = f"{stem} (ze szkicu).mscz"
        names = {a['name'] for a in self.db.attachments(sid)}
        k = 2
        while new_name in names:
            new_name = f"{stem} (ze szkicu {k}).mscz"
            k += 1
        new_aid = self.db.add_attachment_bytes(sid, new_name, new, opis=_ui("nuty ze szkicu"))
        left = {pg: [it for it in items if not any(p.get('on') and p.get('kind') and p['src'] is it for p in props)]
                for pg, items in sk.items()}
        for pg, items in left.items():                     # w nowych nutach – tylko to, czego nie przeniesiono
            if items:
                self.sketch._set(sid, new_name, int(pg), items)
        self.pilot_invalidate()
        for sp_ in (self.v_scores, self.v_rehearsal.scores):
            if sp_.sid == sid:
                sp_._shown = None
                sp_.show_song(sid)
                i = sp_.files.findData(new_aid)
                if i >= 0:
                    sp_.files.setCurrentIndex(i)
        msg = _ui_t("Zapisano „{a}”: dopisano {b} znaków do nut.", a=new_name, b=n)
        if problems:
            msg += "\n\n" + _ui("Pominięte:") + "\n" + "\n".join(problems)
        QMessageBox.information(self, APP_NAME, msg)
        if open_ms:
            self.edit_score(sid, new_aid)

    def _sketch_to_melody(self, sid, name, melody, props, sk, open_editor):
        """Znaki ze szkicu → zdarzenia melodii wbudowanego edytora (nowy plik „… (ze szkicu).musicxml”)."""
        import modul_szkic_nuty as SN
        n, problems = SN.apply_melody(melody, props)
        if not n:
            QMessageBox.information(self, APP_NAME, _ui("Nic nie zostało dopisane.") +
                                    ("\n\n" + "\n".join(problems) if problems else ""))
            return
        stem = os.path.splitext(name)[0]
        new_name = f"{stem} (ze szkicu).musicxml"
        names = {a['name'] for a in self.db.attachments(sid)}
        k = 2
        while new_name in names:
            new_name = f"{stem} (ze szkicu {k}).musicxml"
            k += 1
        new_aid = self.db.add_attachment_bytes(sid, new_name, melody.musicxml(), opis=_ui("melodia ze szkicu"))
        left = {pg: [it for it in items if not any(p.get('on') and p.get('kind') and p['src'] is it for p in props)]
                for pg, items in sk.items()}
        for pg, items in left.items():
            if items:
                self.sketch._set(sid, new_name, int(pg), items)
        self.pilot_invalidate()
        for sp_ in (self.v_scores, self.v_rehearsal.scores):
            if sp_.sid == sid:
                sp_._shown = None
                sp_.show_song(sid)
                i = sp_.files.findData(new_aid)
                if i >= 0:
                    sp_.files.setCurrentIndex(i)
        msg = _ui_t("Zapisano „{a}”: dopisano {b} znaków do melodii.", a=new_name, b=n)
        if problems:
            msg += "\n\n" + _ui("Pominięte:") + "\n" + "\n".join(problems)
        QMessageBox.information(self, APP_NAME, msg)
        if open_editor:
            self.edit_score(sid, new_aid)

    def edit_score(self, sid, aid):
        """„✎ Edytuj nuty”: prosta melodia (MusicXML z jedną partią) – wbudowany edytor melodii; inne nuty – MuseScore
        (albo program systemowy), a po zapisaniu – z powrotem do bazy."""
        row = self.db.attachment(aid)
        if not row:
            return
        low = row['name'].lower()
        if low.endswith(('.musicxml', '.xml')):
            txt = bytes(row['data']).decode('utf-8', 'replace')
            if len(re.findall(r"<score-part\b", txt)) <= 1 or 'name="liber-canticorum"' in txt:
                try:
                    import modul_edytor as me
                    me.Melody.from_musicxml(bytes(row['data']))
                    if self._ensure_open(sid, aid):
                        self.melody_editor(aid)
                    return
                except Exception:
                    pass                                   # edytor nie da rady – MuseScore
        if low.endswith(('.pdf', '.png', '.jpg', '.jpeg')):
            if QMessageBox.question(self, APP_NAME, _ui("To skan / PDF – nut nie da się w nim edytować. Rozpoznać nuty ze skanu "
                                                        "(Audiveris), żeby powstał plik do edycji?")) == QMessageBox.Yes:
                self._v_omr(sid)
            return
        if self._ensure_open(sid, aid):
            self.open_attachment()

    def _ensure_open(self, sid, aid=None):
        """Pieśń z widoku prostego → otwarta w edytorze (i zaznaczony załącznik)."""
        if not self.song or self.song.get('id') != sid:
            if not self.maybe_save():
                return False
            s = self.db.get(sid)
            if not s:
                return False
            self.load_into_editor(s)
        self.refresh_media()
        if aid:
            for i in range(self.att_list.count()):
                if self.att_list.item(i).data(Qt.UserRole) == aid:
                    self.att_list.setCurrentRow(i)
        return True

    def _v_play(self, sid, aid):
        if self._ensure_open(sid, aid):
            self.play_midi()

    def _v_open(self, sid, aid):
        if self._ensure_open(sid, aid):
            self.open_attachment()

    def _v_search(self, sid):
        if self._ensure_open(sid):
            self.search_scores()

    def _go_melody(self):
        """Kafel „Edytor melodii”: melodia bieżącej pieśni albo nowa pieśń z melodią."""
        sid = self.cur_sid if self.cur_sid and self.db.get(self.cur_sid) else None
        if sid:
            s = self.db.get(sid)
            box = QMessageBox(QMessageBox.Question, APP_NAME, f"Edytor melodii – dla której pieśni?", parent=self)
            b_cur = box.addButton(f"„{s['title']}”", QMessageBox.AcceptRole)
            b_new = box.addButton("Nowa pieśń", QMessageBox.ActionRole)
            box.addButton("Anuluj", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() not in (b_cur, b_new):
                return
            if box.clickedButton() is b_new:
                sid = None
        if sid is None:
            title, ok = QInputDialog.getText(self, APP_NAME, "Tytuł nowej pieśni (słowa można dopisać później):")
            if not ok or not title.strip():
                return
            sid = self.db.save({'title': title.strip(), 'refren': '', 'zwrotki_raw': '', 'config': self.default_cfg()})
            self.refresh_list()
            self.cur_sid = sid
        aid = None
        for a in self.db.attachments(sid):                     # ostatnio zapisana melodia z edytora
            if a['name'].lower().endswith('.musicxml') and a['opis'].startswith("Melodia"):
                aid = a['id']
        self.views.setCurrentIndex(self.V_SCORES)
        self.v_scores.picker.reset_filters()
        self.v_scores.picker.select(sid)
        self._v_melody(sid, aid)

    def _v_melody(self, sid, aid=None):
        if self._ensure_open(sid, aid):
            self.melody_editor(aid)
            self.v_scores._shown = None
            self.v_scores.show_song(sid)

    def _sel_aid(self):
        it = self.att_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def melody_editor(self, aid=None):
        """Prosty edytor melodii: nowa melodia albo dalsza edycja zapisanego pliku MusicXML."""
        import modul_edytor as me
        if not self.ensure_saved("Aby zapisać melodię w pieśni"):
            return
        sid, title = self.song['id'], self.song.get('title', '')
        mel, edit_aid = None, None
        row = self.db.attachment(aid) if aid else None
        if row and row['name'].lower().endswith(('.musicxml', '.xml')):
            try:
                mel, edit_aid = me.Melody.from_musicxml(bytes(row['data'])), aid
            except Exception as e:
                QMessageBox.warning(self, APP_NAME, f"Nie udało się odczytać melodii z tego pliku:\n{e}\nOtwieram nową melodię.")
        state = {'aid': edit_aid}

        def save(m):
            base = re.sub(r'[\\/:*?"<>|]+', "_", m.title or title or "melodia").strip() or "melodia"
            xml, mid = m.musicxml(), m.midi()
            if state['aid']:
                xname = self.db.attachment(state['aid'])['name']
                self.db.replace_attachment_data(state['aid'], xml)
            else:
                xname = base + " (melodia).musicxml"
                state['aid'] = self.db.add_attachment_bytes(sid, xname, xml, "Melodia – edytor")
            mname = os.path.splitext(xname)[0] + ".mid"
            old = [a for a in self.db.attachments(sid) if a['name'] == mname]
            if old:
                self.db.replace_attachment_data(old[0]['id'], mid)
            else:
                self.db.add_attachment_bytes(sid, mname, mid, "Melodia – edytor")
            self.convert_in_background(state['aid'])
            self.pilot_invalidate()
            self.refresh_media()
            self.refresh_list()
            return f"Zapisano w pieśni „{title}”: {xname} i {mname}"

        def chords(text):
            cur = self.e_chords.toPlainText().strip()
            if cur and QMessageBox.question(self, APP_NAME, "Pieśń ma już akordy. Zastąpić je słowami z akordami z edytora melodii?") != QMessageBox.Yes:
                return
            self.e_chords.setPlainText(text)
            self.statusBar().showMessage("Akordy wstawione – zapisz pieśń (Ctrl+S).", 6000)

        dlg = me.MelodyEditor(self, mel, title, on_save=save, on_chords=chords)
        dlg.exec()

    def _v_omr(self, sid):
        if self._ensure_open(sid):
            self.omr_from_file()
            self.v_scores.show_song(sid)

    def _attachment_pages(self, sid, aid):
        """Strony nut do podglądu: ([jpeg…], opis, czy da się odtworzyć)."""
        import modul_nuty
        a = self.db.attachment(aid)
        if not a:
            return [], "", False
        name, data, low = a['name'], a['data'], a['name'].lower()
        if low.endswith('.pdf'):
            return modul_nuty.pdf_pages_to_jpeg(data, width=1600, quality=85), "", False
        if low.endswith(('.png', '.jpg', '.jpeg')):
            return [data], "", False
        if low.endswith(SCORE_EXT):
            pdf, midi, pos = self._derived_now(a['id'], name, data)
            if pdf:
                return modul_nuty.pdf_pages_to_jpeg(pdf, width=1600, quality=85), "", True
            thumb = modul_nuty.mscz_thumbnail(data)
            return ([thumb] if thumb else []), ("Pokazuję miniaturę 1. strony – pełny podgląd wymaga MuseScore "
                                               "(Zaawansowane → Ustawienia → Ścieżka do MuseScore)."), True
        if low.endswith(('.mid', '.midi', '.kar')):
            return [], "Plik MIDI – kliknij „Posłuchaj”.", True
        return [], "", False

    TB_SHORT = {"Nowa pieśń": "Nowa", "Zapisz w bazie": "Zapisz", "Eksport do PDF…": "PDF", "Eksport do PPTX…": "PPTX",
                "Eksport do DOCX…": "DOCX", "♿ Eksport dla niewidomych (DOCX, TXT, HTML, MP3)…": "Niewidomi", "Importuj z pliku (DOCX, ODT, PDF, TXT, HTML)…": "Import",
                "Importuj ze strony WWW…": "Z WWW", "Szukaj w śpiewnikach internetowych i nut w MuseScore…": "Szukaj w sieci", "Pokaz od początku": "Pokaz", "📱 Pilot w telefonie / tablecie…": "Pilot"}

    def _build_actions(self):
        import ikony
        tb = QToolBar("Główne")
        tb.setMovable(False)
        tb.setIconSize(QSize(22, 22))
        self.toolbar = tb
        self.addToolBar(tb)
        m_file = self.menuBar().addMenu("&Plik")
        m_song = self.menuBar().addMenu("P&ieśń")
        m_show = self.menuBar().addMenu("P&okaz")
        m_set = self.menuBar().addMenu("&Ustawienia")
        m_help = self.menuBar().addMenu("Pomo&c")

        def act(menu, text, fn, key=None, on_tb=False):
            name, clean = ikony.icon_for_label(text)
            a = QAction(clean or text, self)
            if name:
                ikony.set_icon(a, name)
            a.setIconText(self.TB_SHORT.get(text, clean))
            a.setToolTip(clean + (f"  ({key})" if key else ""))
            a.triggered.connect(fn)
            if key:
                a.setShortcut(QKeySequence(key))
            menu.addAction(a)
            if on_tb:
                tb.addAction(a)
            return a

        act(m_song, "Nowa pieśń", lambda: self.new_song(), "Ctrl+N", True)
        act(m_song, "Zapisz w bazie", self.save_song, "Ctrl+S", True)
        act(m_song, "Duplikuj", self.duplicate_song)
        act(m_song, "Usuń z bazy", self.delete_song)
        act(m_song, "✂ Rozdziel na kilka pieśni (np. zbiór refrenów psalmów)…", self.split_song)
        act(m_song, "Szukaj nut w MuseScore (po tytule)…", self.search_scores, "Ctrl+M")
        act(m_song, "Rozpoznaj nuty ze skanu / zdjęcia (Audiveris)…", self.omr_from_file)
        act(m_song, "🎼 Edytor melodii (nuty, słowa, akordy)…", lambda: self.melody_editor(), "Ctrl+Shift+N")
        act(m_song, "🎸 Akordy – widok dla gitarzystów…", self.show_chords, "Ctrl+G")
        act(m_song, "🎸 Akordy całego zestawu…", self.show_set_chords)
        act(m_song, "Połącz z inną pieśnią (ta sama pieśń, inna wersja)…", self.merge_song_dialog)
        act(m_song, "Kategoria dla zaznaczonych pieśni…", self.bulk_category)
        act(m_song, "Tagi dla zaznaczonych pieśni (dodaj / usuń)…", self.bulk_tags)
        act(m_song, "📚 Źródło (śpiewnik) dla zaznaczonych pieśni…", self.bulk_source)
        act(m_song, "Zapisz bieżący tekst jako wersję…", self.store_text_as_version)
        m_song.addSeparator()
        act(m_song, "Eksport do PDF…", lambda: self.export_current('pdf'), "Ctrl+E", True)
        act(m_song, "Eksport do PPTX…", lambda: self.export_current('pptx'), "Ctrl+Shift+E", True)
        act(m_song, "Eksport do DOCX…", lambda: self.export_current('docx'), "Ctrl+D", True)
        act(m_song, "📦 Eksport materiałów (teksty, nuty PDF, nagrania MP3)…", self.export_song_package, "Ctrl+Shift+M")
        act(m_song, "♿ Eksport dla niewidomych (DOCX, TXT, HTML, MP3)…", self.export_song_blind, "Ctrl+Shift+D", True)
        tb.addSeparator()
        act(m_file, "Importuj z pliku (DOCX, ODT, PDF, TXT, HTML)…", self.import_files, "Ctrl+I", True)
        act(m_file, "Importuj folder z prezentacjami (PowerPoint, Impress)…", self.import_presentation_folder)
        act(m_file, "Importuj słowa z nut (MuseScore, MusicXML, PDF z nutami, MIDI)…", self.import_from_scores)
        act(m_file, "Importuj ze strony WWW…", self.import_url, "Ctrl+U", True)
        act(m_file, "Szukaj w śpiewnikach internetowych i nut w MuseScore…", self.search_online, "Ctrl+Shift+F", True)
        act(m_file, "Importuj pliki JSON z wersji 6.x…", self.import_json_v6)
        act(m_file, "Importuj z poprzedniej instalacji (baza, nuty, ustawienia)…", self.import_previous)
        m_file.addSeparator()
        act(m_file, "📦 Eksport pieśni do paczki dla innej instancji Liber Canticorum…", lambda: self.export_lcpak())
        act(m_file, "📦 Import paczki pieśni (z innej instancji Liber Canticorum)…", lambda: self.import_lcpak())
        act(m_file, "📎 Materiały do wielu pieśni naraz (nuty, nagrania, filmy – folder)…", lambda: self.bulk_materials())
        act(m_file, "👥 Paczka dla zespołu (ZIP z zestawu)…", lambda: self.export_team_package())
        act(m_file, "📱 Paczka na telefon (aplikacja na Androida)…", lambda: self.export_phone_package())
        act(m_file, "📱 Cała baza na telefon (aplikacja na Androida)…", lambda: self.export_phone_database())
        m_file.addSeparator()
        act(m_file, "↶ Cofnij ostatnie zmiany w bazie (import, łączenie, usuwanie)…", self.undo_db_dialog, "Ctrl+Shift+Z")
        act(m_file, "Znajdź i połącz duplikaty pieśni…", self.find_duplicates)
        act(m_file, "🏷 Menedżer kategorii (zmiana nazw, łączenie, usuwanie)…", self.category_manager)
        act(m_file, "📚 Menedżer źródeł – śpiewników (zmiana nazw, łączenie, usuwanie)…", self.source_manager)
        m_file.addSeparator()
        act(m_file, "Eksport śpiewnika offline HTML (telefon, tablet)…", lambda: self.export_html(None), "Ctrl+H")
        m_file.addSeparator()
        act(m_file, "Otwórz / utwórz inną bazę…", self.choose_db)
        act(m_file, "Zakończ", self.close, "Ctrl+Q")
        tb.addSeparator()
        act(m_show, "Pokaz od początku", lambda: self.start_present(0), "F5", True)
        act(m_show, "Pokaz od bieżącego slajdu", lambda: self.start_present(self.thumbs.currentRow()), "Shift+F5")
        act(m_show, "Pokaz zestawu", self.present_setlist, "Ctrl+F5")
        act(m_show, "Czyste tło na rzutniku (bez tekstu) – wł./wył.", self.toggle_clean, "Ctrl+Shift+C")
        act(m_show, "📱 Pilot w telefonie / tablecie…", self.open_pilot, "Ctrl+P", True)
        act(m_show, "⌨ Klawisze i mysz w pokazie…", lambda: ShowKeysDialog(self.settings, self).exec())
        m_show.addSeparator()
        m_lit = m_show.addMenu("⛪ Kolor liturgiczny na slajdach")
        from PySide6.QtGui import QActionGroup
        lit_grp = QActionGroup(self)
        cur = self.settings.value("slajdy_lit2", "auto")
        LIT_OVERRIDE[0] = None if cur == "__piesn__" else cur
        for key_, lab_ in [("__piesn__", "jak w ustawieniach pieśni")] + LIT_NAMES:
            a = QAction(lab_, self, checkable=True)
            a.setChecked(key_ == cur)
            lit_grp.addAction(a)
            m_lit.addAction(a)
            a.triggered.connect(lambda _=False, k=key_: self.set_slides_lit(k))
        m_lit.addSeparator()
        lvl_grp = QActionGroup(self)
        LIT_LEVEL[0] = self.settings.value("slajdy_lit_poziom", "akcent")
        for key_, lab_ in LIT_LEVELS:
            a = QAction(_ui_t("Jak mocno: {a}", a=_ui(lab_)), self, checkable=True)
            a.setChecked(key_ == LIT_LEVEL[0])
            lvl_grp.addAction(a)
            m_lit.addAction(a)
            a.triggered.connect(lambda _=False, k=key_: self.set_slides_lit_level(k))
        self.screen_menu = m_show.addMenu("Ekran pokazu")
        self.screen_menu.aboutToShow.connect(self.fill_screen_menu)
        act(m_set, "♿ Tryb dostępny dla osób niewidomych (klawiatura, czytnik ekranu, brajl)…", self.open_accessible,
            "Ctrl+Alt+D")
        act(m_set, "⌨ Klawisze i mysz w pokazie (strzałki, pilot, gładzik)…",
            lambda: ShowKeysDialog(self.settings, self).exec())
        m_set.addSeparator()
        act(m_set, "Ścieżka do MuseScore (AppImage, .exe…) – podgląd plików .mscz…", self.set_musescore_path)
        act(m_set, "Ścieżka do Audiveris (rozpoznawanie nut ze skanu)…", self.set_audiveris_path)
        m_uil = m_set.addMenu("⛪ Kolory liturgiczne w programie")
        from PySide6.QtGui import QActionGroup as _QAG
        g_uil = _QAG(self)
        for key_, lab_ in (('akcent', "kreski i delikatne obramowania (domyślnie)"), ('pelny', "pełne kolory okresu (cała skórka)"),
                           ('off', "wyłączone")):
            a = QAction(lab_, self, checkable=True)
            a.setChecked(key_ == self.settings.value("ui_lit", "akcent"))
            g_uil.addAction(a)
            m_uil.addAction(a)
            a.triggered.connect(lambda _=False, k=key_: self.set_ui_lit(k))
        import modul_widoki as _mwk
        _mwk.PASTEL_TABS[0] = self.settings.value("pastelowe_zakladki", False, type=bool)
        a_ai = QAction("Nuty poprawione w MuseScore wczytuj do bazy bez pytania", self, checkable=True)
        a_ai.setChecked(self.settings.value("edycja_auto_import", False, type=bool))
        a_ai.toggled.connect(lambda on: self.settings.setValue("edycja_auto_import", on))
        m_set.addAction(a_ai)
        a_ms = QAction("Zakładka „Msza” na dole (bez niej – przycisk „⛪ Msza” w Zestawie)", self, checkable=True)
        a_ms.setChecked(self.settings.value("zakladka_msza", False, type=bool))
        a_ms.toggled.connect(self.set_mass_tab)
        m_set.addAction(a_ms)
        a_pt = QAction("Pastelowe kolory zakładek na dole", self, checkable=True)
        a_pt.setChecked(_mwk.PASTEL_TABS[0])
        a_pt.toggled.connect(lambda on: (self.settings.setValue("pastelowe_zakladki", on),
                                         _mwk.PASTEL_TABS.__setitem__(0, on), self.views.tabBar().update()))
        m_skin = m_set.addMenu("🎨 Skórka i kolory")
        m_set.addAction(a_pt)
        cur_skin = self.settings.value("skorka", "") or ('pergamin' if self.settings.value("pergamin", True, type=bool)
                                                         else 'system')
        from PySide6.QtGui import QActionGroup
        grp = QActionGroup(self)
        grp.setExclusive(True)
        import modul_widoki as _mw
        for key, label in _mw.theme_names():
            a = QAction(label, self, checkable=True)
            a.setChecked(key == cur_skin)
            a.setData(key)
            grp.addAction(a)
            m_skin.addAction(a)
            a.triggered.connect(lambda _=False, k=key: self.set_skin(k))
        act(m_set, "Test MuseScore (próbna konwersja z raportem)…", self.test_musescore)
        m_set.addSeparator()
        a_exp = QAction("🧪 Funkcje eksperymentalne: śledzenie gry i słów w Combo", self, checkable=True)
        a_exp.setToolTip("Program słucha mikrofonu i sam przesuwa slajdy – wciąż w dopracowaniu")
        a_exp.setChecked(self.settings.value("eksperymenty", False, type=bool))
        a_exp.toggled.connect(lambda on: (self.settings.setValue("eksperymenty", on),
                                          hasattr(self, 'v_combo') and self.v_combo.set_experimental(on)))
        m_set.addAction(a_exp)
        m_lang = m_set.addMenu("🌐 Język / Language")
        try:
            import modul_i18n
            cur = self.settings.value("language", "") or modul_i18n.LANG
            for code, name in modul_i18n.available():
                a = QAction(name, self, checkable=True)
                a.setChecked(code == cur)
                a.triggered.connect(lambda _=False, c=code: self.set_language(c))
                m_lang.addAction(a)
        except Exception:
            pass
        m_tb = m_set.addMenu("Pasek narzędzi")
        m_tb.setIcon(ikony.fa_icon("sliders") if os.path.exists(os.path.join(ikony.ICON_DIR, "sliders.svg")) else QIcon())
        from PySide6.QtGui import QActionGroup
        grp = QActionGroup(self)
        for key, label, style in (("under", "Ikony z podpisem", Qt.ToolButtonTextUnderIcon),
                                  ("beside", "Ikony z napisem obok", Qt.ToolButtonTextBesideIcon),
                                  ("icon", "Same ikony", Qt.ToolButtonIconOnly)):
            a = m_tb.addAction(label)
            a.setCheckable(True)
            a.setActionGroup(grp)
            a.setChecked(self.settings.value("toolbar_style", "under") == key)
            a.triggered.connect(lambda _=False, k=key, st=style: (self.settings.setValue("toolbar_style", k),
                                                                     self.toolbar.setToolButtonStyle(st)))
        m_ic = m_set.addMenu("Ikony")
        m_ic.setIcon(ikony.fa_icon("palette"))
        for title, items, key in (("Styl", ikony.STYLES, "icon_style"),
                                  ("Kolory", [(k, n) for k, n, _ in ikony.THEMES], "icon_theme")):
            m_ic.addSeparator()
            hdr = m_ic.addAction(title)
            hdr.setEnabled(False)
            g = QActionGroup(self)
            cur = self.settings.value(key, items[0][0])
            for k, n in items:
                a = m_ic.addAction(n)
                a.setCheckable(True)
                a.setActionGroup(g)
                a.setChecked(cur == k)
                a.triggered.connect(lambda _=False, kk=key, v=k: self.set_icon_theme(kk, v))
        tb.setToolButtonStyle({"under": Qt.ToolButtonTextUnderIcon, "beside": Qt.ToolButtonTextBesideIcon,
                               "icon": Qt.ToolButtonIconOnly}.get(self.settings.value("toolbar_style", "under"),
                                                                   Qt.ToolButtonTextUnderIcon))
        act(m_help, "Skróty w pokazie", lambda: QMessageBox.information(self, APP_NAME, (
            "→ / spacja / PgDn – dalej\n← / PgUp – wstecz\nHome / End – początek / koniec\n"
            "B – czarny ekran\nC – czyste tło (bez tekstu)\nEsc – koniec pokazu\n\n"
            "Pilot w telefonie: Pokaz → Pilot w telefonie (Ctrl+P), zeskanuj kod QR.")))
        act(m_help, "🌐 Strona programu na GitHubie (pobieranie, nowe wersje)", lambda: QDesktopServices.openUrl(QUrl(GITHUB_URL)))
        act(m_help, "🐞 Zgłoś błąd albo pomysł…", lambda: QDesktopServices.openUrl(QUrl(GITHUB_URL + "/issues")))
        act(m_help, "🩺 Diagnostyka zawieszeń (zapis do pliku) – wł./wył.…", self.toggle_diagnostics)
        act(m_help, "O programie i licencja", self.about)
        act(m_help, "© Prawa autorskie do pieśni, dobre źródła, dokumenty Kościoła…", self.copyright_info)
        act(m_help, "🌍 Udostępnij swoje melodie i aranżacje na MuseScore.com…",
            lambda: __import__('modul_edytor').share_musescore(self))
        ikony.apply_icons(self)
        self.search_icon = self.search.addAction(ikony.fa_icon("magnifying-glass"), QLineEdit.LeadingPosition)
        self.search_icon.setProperty("fa_name", "magnifying-glass")
        self._decor_icons()
        sc = QAction(self)
        sc.setShortcut(QKeySequence("Ctrl+F"))
        sc.triggered.connect(lambda: (self.search.setFocus(), self.search.selectAll()))
        self.addAction(sc)
        self.statusBar().showMessage(f"Baza: {self.db.path}")

    def _decor_icons(self):
        import ikony
        self.screen_menu.setIcon(ikony.fa_icon("display"))
        for i, name in enumerate(("align-left", "palette", "music")):
            self.tabs.setTabIcon(i, ikony.fa_icon(name))

    def set_icon_theme(self, key, value):
        """Zmiana stylu lub kolorów ikon – od razu w całym oknie."""
        import ikony
        self.settings.setValue(key, value)
        self.settings.sync()
        ikony.refresh_icons(self)
        self._decor_icons()
        for d in list(self.midi_dialogs) + [getattr(self, 'score_dlg', None)]:
            if d is not None:
                ikony.refresh_icons(d)

    def about(self):
        QMessageBox.about(self, APP_NAME, (
            f"<h2 style='margin:0'>{APP_NAME}</h2><i>{APP_MOTTO}</i> &nbsp; – &nbsp; wersja {VERSION} – {_ui('wersja ' + VERSION_LINE)}<br><br>"
            "<i>Liber canticorum</i> – po łacinie „księga pieśni”; <i>liber</i> to księga, "
            "a zarazem echo <i>libre</i> – wolny, jak wolne oprogramowanie.<br><br>"
            "Program do przygotowywania i wyświetlania slajdów z tekstami pieśni, nut i nagrań.<br><br>"
            "Licencja: <b>GNU GPL w wersji 3 lub późniejszej</b> – możesz używać, kopiować, zmieniać "
            "i rozpowszechniać program, także zmieniony, pod warunkiem udostępnienia kodu źródłowego "
            "na tej samej licencji. Program jest dostarczany bez żadnej gwarancji.<br>"
            "Obrazy teł z folderu <i>tla</i>: CC0 (domena publiczna).<br>"
            "Ikony: <a href='https://fontawesome.com'>Font Awesome Free</a> (Fonticons, Inc.), licencja CC BY 4.0.<br>"
            "Ikona programu: inicjał C z pierwszej strony Kancjonału staniąteckiego A z 1586 r. "
            "(<i>Cancional pyosnek rozmaitich a naboznych</i>; Opactwo Mniszek Benedyktynek w Staniątkach), fot. Mkonik80, "
            "<a href='https://commons.wikimedia.org/wiki/File:Staniatki-kanc-A-001.jpg'>Wikimedia Commons</a>, "
            "CC BY-SA 4.0; ikona: CC BY-SA 4.0.<br><br>"
            "Teksty pieśni, nuty i nagrania dodaje użytkownik – za prawa do nich odpowiada on sam.<br><br>"
            f"🌐 <a href='{GITHUB_URL}'>{GITHUB_URL.replace('https://', '')}</a> · "
            f"<a href='{GITHUB_URL}/issues'>zgłoś błąd albo pomysł</a>"))

    # ================= lista / wyszukiwanie / filtry =================
    def refresh_filters(self):
        if hasattr(self, 'mass_combo'):
            self.refresh_mass_combo()
        cur_c, cur_t, cur_s = self.f_cat.currentText(), self.f_tag.currentText(), self.f_src.currentText()
        cats, tags, srcs = self.db.categories(), self.db.tags(), self.db.sources()
        for combo, items, cur in ((self.f_cat, cats, cur_c), (self.f_tag, tags, cur_t), (self.f_src, srcs, cur_s)):
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(__import__("modul_i18n").tr(self.ALL), None)
            for name, n in items:
                combo.addItem(f"{name or __import__('modul_i18n').tr('(bez źródła)' if combo is self.f_src else self.NONE_CAT)} ({n})", name)
            idx = combo.findText(cur, Qt.MatchStartsWith) if cur and cur != self.ALL else 0
            combo.setCurrentIndex(max(0, idx))
            combo.blockSignals(False)
        used = [c for c, _ in cats if c]
        try:
            used += json.loads(self.settings.value("extra_categories", "[]") or "[]")   # nowe z menedżera kategorii
        except ValueError:
            pass
        cur = self.e_cat.currentText()
        self.e_cat.blockSignals(True)
        self.e_cat.clear()
        self.e_cat.addItem("")
        self.e_cat.addItems(sorted(set(DEFAULT_CATEGORIES) | set(used), key=lambda x: (x not in DEFAULT_CATEGORIES, DEFAULT_CATEGORIES.index(x) if x in DEFAULT_CATEGORIES else 0, x)))
        self.e_cat.setCurrentText(cur)
        self.e_cat.blockSignals(False)
        self.tag_model.setStringList(sorted(set(DEFAULT_TAGS) | {t for t, _ in tags}))
        cur = self.e_src.currentText()
        self.e_src.blockSignals(True)
        self.e_src.clear()
        self.e_src.addItems([""] + sorted({x for x, _ in srcs if x} | {n for _, n in SPIEWNIKI_ADRESY}))
        self.e_src.setCurrentText(cur)
        self.e_src.blockSignals(False)

    def refresh_list(self):
        self.results.clear()
        q = self.search.text()
        cat = self.f_cat.currentData()
        tag = self.f_tag.currentData()
        rows = self.db.search(q, cat, tag, self.f_src.currentData())
        att = self.db.attachment_counts()
        words = fold(q).split()
        groups = {}
        order = {c: i for i, c in enumerate(DEFAULT_CATEGORIES)}
        for r in rows:
            groups.setdefault(r['kategoria'] or '', []).append(r)
        for cat_name in sorted(groups, key=lambda c: (c == '', order.get(c, 99), c)):
            top = QTreeWidgetItem([f"{cat_name or self.NONE_CAT}  ({len(groups[cat_name])})"])
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            top.setFlags(Qt.ItemIsEnabled)
            self.results.addTopLevelItem(top)
            for r in groups[cat_name]:
                text = r['title'] + ("  ♪" if att.get(r['id']) else "")
                body = (r['refren'] or '') + "\n" + (r['zwrotki'] or '')
                if words and not all(w in fold(r['title']) for w in words):
                    for line in body.splitlines():
                        if words[0] in fold(line):
                            text += f"  —  …{line.strip()[:45]}…"
                            break
                if r['spiewnik']:
                    text += f"  · {r['spiewnik']}"
                it = QTreeWidgetItem([text])
                it.setData(0, Qt.UserRole, r['id'])
                it.setToolTip(0, (f"Źródło: {r['spiewnik']}\n" if r['spiewnik'] else "") +
                              (f"Tagi: {r['tagi']}\n\n" if r['tagi'] else "") + body.strip()[:400])
                top.addChild(it)
            top.setExpanded(True)
        self.count_lbl.setText(f"{len(rows)} z {self.db.count()} pieśni")

    def _on_result(self, item, col=0):
        sid = item.data(0, Qt.UserRole)
        if sid:
            self.open_song(sid)

    def _results_menu(self, pos):
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        n = len(self.selected_result_ids())
        m.addAction(f"Kategoria dla zaznaczonych ({n})…", self.bulk_category)
        m.addAction(f"Tagi dla zaznaczonych ({n})…", self.bulk_tags)
        m.addAction(f"Źródło dla zaznaczonych ({n})…", self.bulk_source)
        m.addAction("↓ Do zestawu", self.add_to_set)
        m.addAction(f"📦 Eksport zaznaczonych ({n}) do paczki…", lambda: self.export_lcpak(self.selected_result_ids()))
        m.addSeparator()
        m.addAction("Znajdź i połącz duplikaty…", self.find_duplicates)
        m.exec(self.results.viewport().mapToGlobal(pos))

    def selected_result_ids(self):
        return [it.data(0, Qt.UserRole) for it in self.results.selectedItems() if it.data(0, Qt.UserRole)]

    # ================= edycja =================
    def cfg_from_widgets(self):
        c = {}
        for k, w in self.w.items():
            if isinstance(w, QCheckBox):
                c[k] = w.isChecked()
            elif isinstance(w, QFontComboBox):
                fam = w.currentFont().family()          # zachowaj żądaną nazwę (np. Arial), gdy Qt podstawił zamiennik
                req = getattr(self, '_font_req', None)
                c[k] = req if req and fam == self._font_resolved else fam
            elif isinstance(w, QComboBox):
                c[k] = (w.currentData() or '') if k == 'kolor_lit' else w.currentText()
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                c[k] = w.value()
            elif isinstance(w, ColorButton):
                c[k] = w.color
        c['tlo'] = self.bg_combo.currentData() or ''
        return c

    def load_into_editor(self, song):
        self._pending_attach = None
        self.loading = True
        self.song = song
        self.e_title.setText(song.get('title', ''))
        self.e_cat.setCurrentText(song.get('kategoria', ''))
        self.e_src.setCurrentText(song.get('spiewnik', ''))
        self.e_tags.setText(song.get('tagi', ''))
        self.e_notes.setText(song.get('uwagi', ''))
        self.e_ref.setPlainText(song.get('refren', ''))
        self.e_verses.setPlainText(song.get('zwrotki_raw', ''))
        self.e_chords.setPlainText(song.get('akordy', ''))
        cfg = song_cfg(song)
        for k, w in self.w.items():
            v = cfg[k]
            if isinstance(w, QCheckBox):
                w.setChecked(bool(v))
            elif isinstance(w, QFontComboBox):
                w.setCurrentFont(QFont(v))
                self._font_req, self._font_resolved = v, w.currentFont().family()
            elif isinstance(w, QComboBox) and k == 'kolor_lit':
                w.setCurrentIndex(max(0, w.findData(v or '')))
            elif isinstance(w, QComboBox):
                w.setCurrentText(str(v))
            elif isinstance(w, QSpinBox):
                w.setValue(int(v))
            elif isinstance(w, QDoubleSpinBox):
                w.setValue(float(v))
            elif isinstance(w, ColorButton):
                w.set_color(v)
        self.select_bg(cfg.get('tlo', ''))
        self.loading = False
        self.set_dirty(False)
        self.rebuild_deck()
        self.thumbs.setCurrentRow(0)
        self.refresh_media()

    def editor_song(self):
        s = dict(self.song or {})
        s.update({'title': self.e_title.text().strip() or "Bez tytułu", 'tagi': norm_tags(self.e_tags.text()),
                  'kategoria': self.e_cat.currentText().strip(), 'uwagi': self.e_notes.text().strip(),
                  'spiewnik': self.e_src.currentText().strip(),
                  'refren': self.e_ref.toPlainText().strip(), 'zwrotki_raw': self.e_verses.toPlainText().strip(),
                  'akordy': self.e_chords.toPlainText().rstrip(),
                  'config': dict({k: v for k, v in ((self.song or {}).get('config') or {}).items()
                                  if k in SONG_EXTRA_CFG}, **self.cfg_from_widgets())})
        if s.get('id') and getattr(self, 'sketch', None) is not None:   # szkice na nutach – aktualne, nie z edytora
            sk = self.sketch._load(s['id'])
            if sk:
                s['config']['szkice'] = sk
        return s

    def on_edit(self, *_):
        if self.loading:
            return
        self.set_dirty(True)
        self.rebuild_timer.start()

    def set_dirty(self, d):
        self.dirty = d
        t = (self.song or {}).get('title') or "(nowa)"
        self.setWindowTitle(f"{'● ' if d else ''}{t} – {APP_NAME} {VERSION}"
                            + ("" if VERSION_LINE == "stabilna" else f" ({_ui('wersja rozwojowa')})"))

    def maybe_save(self):
        if not self.dirty:
            return True
        r = QMessageBox.question(self, APP_NAME, "Zapisać zmiany w bieżącej pieśni?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save_song()
        return r == QMessageBox.Discard

    def default_cfg(self):
        try:
            return dict(DEFAULT_CFG, **json.loads(self.settings.value("default_cfg", "{}")))
        except Exception:
            return dict(DEFAULT_CFG)

    def save_default_cfg(self):
        self.settings.setValue("default_cfg", json.dumps(self.cfg_from_widgets()))
        self.settings.sync()                             # od razu na dysk – nie dopiero przy zamykaniu
        self.statusBar().showMessage("Zapisano ustawienia domyślne dla nowych pieśni.", 4000)

    SONG_OWN_CFG = ('numeruj',)                          # zależy od pieśni, nie od wyglądu

    def apply_cfg_to_all(self):
        n = self.db.count()
        if QMessageBox.question(self, APP_NAME, f"Zastosować bieżący wygląd slajdów do wszystkich {n} pieśni w bazie?\n"
                                "(Numerowanie zwrotek każda pieśń zachowuje swoje.)\n"
                                "Można to cofnąć: Plik → Cofnij ostatnie zmiany w bazie.") != QMessageBox.Yes:
            return
        cfg = self.cfg_from_widgets()
        self.db.snapshot("Wygląd slajdów dla wszystkich pieśni")
        k = 0
        for r in self.db.con.execute("SELECT id, config FROM songs").fetchall():
            old = json.loads(r['config'] or '{}')
            new = dict(old, **{key: v for key, v in cfg.items() if key not in self.SONG_OWN_CFG})
            if new != old:
                self.db.con.execute("UPDATE songs SET config=? WHERE id=?", (json.dumps(new, ensure_ascii=False), r['id']))
                k += 1
        self.db.con.commit()
        self.settings.setValue("default_cfg", json.dumps(cfg))
        self.settings.sync()
        if self.song and self.song.get('id'):
            self.song['config'] = dict(self.song.get('config', {}), **{key: v for key, v in cfg.items()
                                                                       if key not in self.SONG_OWN_CFG})
        self.pilot_invalidate()
        self.statusBar().showMessage(f"Zmieniono wygląd {k} pieśni; nowe pieśni też dostaną ten wygląd.", 8000)

    def new_song(self, ask=True, song=None):
        if ask and not self.maybe_save():
            return
        song = song or {'title': '', 'refren': '', 'zwrotki_raw': '', 'config': self.default_cfg()}
        self.load_into_editor(song)
        if song.get('zwrotki_raw') or song.get('refren'):
            self.set_dirty(True)
        self.e_title.setFocus()

    # ---- style w tekście (0.65.1)
    def styles_dialog(self, *_, parent=None):
        """Okno „Style tekstu”; po OK – zapis w ustawieniach i odświeżenie slajdów."""
        d = StylesDialog(self.editor_song().get('config') or self.default_cfg(), parent or self)
        d.cfg = dict(DEFAULT_CFG, **d.cfg)
        if not d.exec():
            return False
        js = d.result_styles()
        self.settings.setValue("style_tekstu", json.dumps(js, ensure_ascii=False))
        MS.set_styles(js)
        self.styles_changed()
        return True

    def styles_changed(self):
        for bar in self.findChildren(StyleBar):
            bar.refresh()
            for h in bar.hl:
                h.rehighlight()
        self._pilot_set_deck = (None, [])
        self.rebuild_timer.start()
        self.pilot_invalidate()

    def format_text_dialog(self, sid, after=None):
        """Szybkie formatowanie tekstu pieśni (z widoku Teksty): style, twarde łamania, podgląd slajdów, zapis."""
        if self.song and self.song.get('id') == sid and self.dirty and not self.maybe_save():
            return False
        song = self.db.get(sid)
        if not song:
            return False
        d = QDialog(self)
        d.setWindowTitle(_ui_t("Style w tekście – {a}", a=song['title']))
        lay = QHBoxLayout(d)
        left = QVBoxLayout()
        e_ref = QPlainTextEdit(song.get('refren', ''))
        e_ref.setMaximumHeight(120)
        e_ver = QPlainTextEdit(song.get('zwrotki_raw', ''))
        bar = StyleBar([e_ref, e_ver], lambda: self.styles_dialog(parent=d) and refresh_preview())
        hint = QLabel(_ui("Zaznacz fragment i kliknij styl. „↵ //” wstawia twarde łamanie wiersza. "
                          "Na slajdach widać style, w eksportach tekstowych – sam tekst."))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #7a6a55;")
        left.addWidget(hint)
        left.addWidget(bar)
        left.addWidget(QLabel(_ui("Refren:")))
        left.addWidget(e_ref)
        left.addWidget(QLabel(_ui("Zwrotki:")))
        left.addWidget(e_ver, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        left.addWidget(bb)
        lay.addLayout(left, 3)
        prev = QListWidget()
        prev.setViewMode(QListWidget.IconMode)
        prev.setIconSize(QSize(320, 180))
        prev.setResizeMode(QListWidget.Adjust)
        prev.setMovement(QListWidget.Static)
        prev.setMinimumWidth(360)
        lay.addWidget(prev, 2)
        timer = QTimer(d, singleShot=True, interval=350)

        def refresh_preview():
            prev.clear()
            deck, _ = build_song_deck(dict(song, refren=e_ref.toPlainText(), zwrotki_raw=e_ver.toPlainText()))
            for sl in deck[:12]:
                prev.addItem(QListWidgetItem(QIcon(slide_pixmap(sl, 320)), ""))
        timer.timeout.connect(refresh_preview)
        e_ref.textChanged.connect(timer.start)
        e_ver.textChanged.connect(timer.start)
        refresh_preview()
        d.resize(1280, 760)
        if not d.exec():
            return False
        if (e_ref.toPlainText(), e_ver.toPlainText()) == (song.get('refren', ''), song.get('zwrotki_raw', '')):
            return False
        song['refren'], song['zwrotki_raw'] = e_ref.toPlainText(), e_ver.toPlainText()
        self.db.save(song)
        if self.song and self.song.get('id') == sid:          # ta pieśń jest w edytorze – wczytaj na nowo
            self.load_into_editor(self.db.get(sid))
        self.pilot_invalidate()
        if after:
            after()
        self.statusBar().showMessage(_ui_t("Zapisano: {a}", a=song['title']), 4000)
        return True

    def open_song(self, sid):
        if self.song and self.song.get('id') == sid:
            return
        if not self.maybe_save():
            return
        s = self.db.get(sid)
        if s:
            self.load_into_editor(s)

    def save_song(self):
        s = self.editor_song()
        if not s.get('id'):
            cands = self.db.find_similar(s['title'], s.get('refren', ''), s.get('zwrotki_raw', ''))
            if cands:
                choice = MergeChoiceDialog(s, cands, self.db, self).choose()
                if choice is None:
                    return False
                if choice != 'new':
                    return self._save_into_existing(s, choice)
        self.db.save(s)
        self.song = s
        pend, self._pending_attach = getattr(self, '_pending_attach', None), None
        if pend and s.get('id') and os.path.isfile(pend):
            self.convert_in_background(self.db.add_attachment(s['id'], pend))
        self.loading = True
        self.e_tags.setText(s['tagi'])
        self.loading = False
        self.set_dirty(False)
        self.refresh_filters()
        self.refresh_list()
        self.refresh_media()
        self.pilot_invalidate()
        self.statusBar().showMessage(f"Zapisano: {s['title']}", 4000)
        return True

    def _save_into_existing(self, s, target):
        """Nowa (zaimportowana / wpisana) pieśń dołączona do istniejącej: inny tekst jako wersja, plik nut jako aranżacja."""
        self.db.snapshot(f"Dołączenie „{s['title']}” do „{self.db.get(target)['title']}”")
        label = s.get('zrodlo') or "Wersja " + datetime.date.today().isoformat()
        song, what = self.db.merge_import(target, s, version_name=label)
        pend, self._pending_attach = getattr(self, '_pending_attach', None), None
        if pend and os.path.isfile(pend):
            aid = self.db.add_attachment(target, pend)
            self.db.set_attachment_desc(aid, label)
            self.convert_in_background(aid)
            what.append("nuty")
        self.dirty = False
        self.load_into_editor(self.db.get(target))
        self.refresh_filters()
        self.refresh_list()
        self.refresh_media()
        self.pilot_invalidate()
        self.statusBar().showMessage(f"Dołączono do „{song['title']}”: {', '.join(what) or 'uwagi i tagi'}.", 8000)
        return True

    def merge_song_dialog(self):
        """Bieżąca pieśń jest tą samą pieśnią co inna w bazie – połącz (tekst jako wersja, nuty, nagrania, zestawy)."""
        if not self.ensure_saved("Aby połączyć pieśni"):
            return
        s = self.song
        cands = self.db.find_similar(s['title'], s['refren'], s['zwrotki_raw'], limit=8, exclude=s['id'])
        dlg = MergeChoiceDialog(s, cands, self.db, self, existing=True)
        target = dlg.choose()
        if target in (None, 'new'):
            return
        b = self.db.get(target)
        keep_this = dlg.keep_this.isChecked()
        src, dst = (target, s['id']) if keep_this else (s['id'], target)
        self.db.snapshot(f"Połączenie „{s['title']}” z „{b['title']}”")
        res = self.db.merge_songs(src, dst)
        self.dirty = False
        self.load_into_editor(self.db.get(dst))
        self.refresh_filters()
        self.refresh_list()
        self.refresh_media()
        self.restore_set()
        self.pilot_invalidate()
        if res:
            self.statusBar().showMessage(f"Połączono w „{res['title']}”. Wersje tekstu i nuty – zakładka „Nuty i wersje”.", 8000)

    def find_duplicates(self):
        if self.dirty and not self.maybe_save():
            return
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog("Szukam duplikatów…", None, 0, 100, self)
        pd.setWindowTitle(APP_NAME)
        pd.setMinimumDuration(300)

        def prog(i, n):
            pd.setValue(int(100 * i / max(n, 1)))
            QApplication.processEvents()
        try:
            groups = self.db.duplicate_groups(prog)
        finally:
            pd.close()
        dlg = DuplicatesDialog(self.db, groups, self)
        dlg.exec()
        if dlg.merged:
            sid = (self.song or {}).get('id')
            self.dirty = False
            if sid and self.db.get(sid):
                self.load_into_editor(self.db.get(sid))
            else:
                self.new_song(ask=False)
            self.refresh_filters()
            self.refresh_list()
            self.restore_set()
            self.pilot_invalidate()
            self.statusBar().showMessage(f"Połączono {dlg.merged} duplikatów. Można to cofnąć: Plik → Cofnij ostatnie zmiany.",
                                         10000)

    def _bulk_ids(self):
        ids = self.selected_result_ids()
        if not ids:
            QMessageBox.information(self, APP_NAME, "Zaznacz pieśni na liście w zakładce „Zaawansowane” "
                                    "(Ctrl+klik – pojedyncze, Shift+klik – zakres, Ctrl+A – wszystkie widoczne).")
            self.views.setCurrentIndex(self.V_ADV)
            self.results.setFocus()
        return ids

    def _picker_bulk(self, action, ids):
        """Działania na pieśniach zaznaczonych w prostych widokach (Teksty, Slajdy, Nuty)."""
        if action == 'merge':
            self.merge_ids(ids)
        elif action == 'category':
            self.bulk_category(ids)
        elif action == 'tags':
            self.bulk_tags(ids)
        elif action == 'source':
            self.bulk_source(ids)
        elif action == 'duplicates':
            self.find_duplicates()
        elif action == 'categories':
            self.category_manager()
        elif action == 'sources':
            self.source_manager()
        elif action == 'lcpak':
            self.export_lcpak(ids)
            return
        self._refresh_pickers()

    # ================= paczka pieśni (.lcpak) – przeniesienie pieśni z materiałami do innej instancji =================
    def export_lcpak(self, ids=None):
        import modul_paczka as pk
        if self.dirty and not self.maybe_save():
            return
        if not ids:                                     # zaznaczone na liście bieżącego widoku albo bieżąca pieśń
            page = self.views.currentWidget()
            ids = page.picker.selected_ids() if hasattr(page, 'picker') else []
            if not ids and self.views.currentWidget() is self.advanced:
                ids = self.selected_result_ids()
            if not ids:
                cur = self.cur_sid or (self.song or {}).get('id')
                ids = [cur] if cur else []
        res = pk.export_dialog(self.db, ids, self)
        if not res:
            return
        ids, opt = res
        if opt.pop('with_sets', False):
            opt['sets'] = self.saved_sets_for_package(ids) or None
        name = self.db.get(ids[0])['title'] if len(ids) == 1 else f"Pieśni ({len(ids)})"
        last = self.settings.value("lcpak_dir", os.path.expanduser("~"))
        path, _ = QFileDialog.getSaveFileName(self, "Zapisz paczkę pieśni",
                                              os.path.join(last, sanitize_name(name) + pk.EXT), pk.FILTER)
        if not path:
            return
        if not path.lower().endswith(pk.EXT):
            path += pk.EXT
        self.settings.setValue("lcpak_dir", os.path.dirname(path))
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog("Zapisuję paczkę…", None, 0, len(ids), self)
        pd.setMinimumDuration(300)
        try:
            st = pk.export_package(self.db, ids, path, VERSION, progress=lambda k, n: (pd.setValue(k),
                                                                                      QApplication.processEvents()),
                                   **opt)
        except Exception as e:
            pd.close()
            QMessageBox.critical(self, APP_NAME, f"Nie udało się zapisać paczki:\n{e}")
            return
        pd.close()
        QMessageBox.information(self, APP_NAME, f"Zapisano paczkę:\n{path}\n\nPieśni: {st['piesni']}, plików: "
                                f"{st['pliki']} ({pk._human(st['bajty'])}).\n\nNa drugim komputerze: Plik → "
                                "„📦 Import paczki pieśni…” albo przeciągnij plik na okno programu.")

    def export_phone_package(self, path=None):
        """Paczka na telefon (.lcpak): zestaw w kolejności występu z uwagami, tekstem dnia i fragmentami tekstowymi
        oraz pieśni z nutami (PDF, MuseScore z podglądem PDF), MIDI i nagraniami – bez filmów. Dla aplikacji
        Liber Canticorum na Androida; program na komputerze też ją wczyta (same pieśni)."""
        import modul_paczka as pk
        if self.dirty and not self.maybe_save():
            return
        ids = list(dict.fromkeys(sid for _, sid in self.set_entries()))
        if not ids:
            QMessageBox.information(self, APP_NAME, _ui("Zestaw jest pusty – najpierw dodaj pieśni."))
            return
        title = self.mass_title()
        zestaw = set_for_package(title, self.m_date.date().toString("yyyy-MM-dd"), self.mass_meta(),
                                 self._set_parts(), self.setlist.all_notes(True))
        if not zestaw:
            QMessageBox.information(self, APP_NAME, _ui("Zestaw jest pusty – najpierw dodaj pieśni."))
            return
        if not path:
            last = self.settings.value("lcpak_dir", os.path.expanduser("~"))
            path, _ = QFileDialog.getSaveFileName(self, _ui("Zapisz paczkę na telefon"),
                                                  os.path.join(last, sanitize_name(title + " – telefon") + pk.EXT),
                                                  pk.FILTER)
            if not path:
                return
            if not path.lower().endswith(pk.EXT):
                path += pk.EXT
            self.settings.setValue("lcpak_dir", os.path.dirname(path))
        self.prepare_phone_scores(ids)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            st = pk.export_package(self.db, ids, path, VERSION, versions=False,
                                   att_filter=lambda sid, a: os.path.splitext(a['name'])[1].lower() not in PHONE_SKIP_EXT,
                                   sets=[zestaw], styles=MS.user_styles(), kind='wystep',
                                   liturgy=self.liturgy_for_package([zestaw.get('data')]))
        except Exception as e:
            QMessageBox.critical(self, APP_NAME, _ui_t("Nie udało się zapisać paczki: {a}", a=e))
            return
        finally:
            QApplication.restoreOverrideCursor()
        QMessageBox.information(self, APP_NAME, _ui_t(
            "Zapisano paczkę na telefon:\n{a}\n\nPieśni: {b}, plików: {c} ({d}).\n\nWyślij ją zespołowi (mail, "
            "komunikator, Dysk Google) i otwórz w aplikacji Liber Canticorum na Androidzie: „Otwórz w…”.",
            a=path, b=st['piesni'], c=st['pliki'], d=pk._human(st['bajty'])))
        return path

    def saved_sets_for_package(self, ids=None):
        """Zapisane występy do paczki (z datą, godziną, miejscem); ids – tylko występy z którąś z tych pieśni."""
        want = set(ids) if ids is not None else None
        sets = []
        for z in self.db.sets():
            d = (self.db.get_set(z['id']) or {}).get('dane') or {}
            if want is not None and not any(sid in want for l_ in (d.get('czesci') or {}).values() for sid in l_):
                continue
            s_ = set_for_package(z['nazwa'], z['data'], d.get('meta'), d.get('czesci'), d.get('uwagi'))
            if s_:
                sets.append(s_)
        return sets

    def import_sets(self, pkg, mapa):
        """Występy z paczki → zapisane występy (bez powtórzeń: ta sama nazwa i data). Zwraca liczbę dodanych."""
        have = {((z['nazwa'] or '').strip(), z['data'] or '') for z in self.db.sets()}
        n = 0
        for z in pkg.zestawy:
            r = set_from_package(z, mapa)
            if not r or (r[0].strip(), r[1]) in have:
                continue
            self.db.save_set(None, r[0], r[1], r[2])
            have.add((r[0].strip(), r[1]))
            n += 1
        return n

    def liturgy_for_package(self, extra_dates=()):
        """Zapisane teksty liturgii (tydzień wstecz … dwa miesiące naprzód oraz daty występów) do paczki na telefon."""
        today = datetime.date.today()
        want = {(today + datetime.timedelta(days=k)).isoformat() for k in range(-7, 61)} | {d for d in extra_dates if d}
        out = {}
        for d in sorted(want):
            lit = self.db.get_liturgy(d)
            if not lit or not lit.get('sekcje'):
                continue
            out[d] = {'meta': lit.get('meta') or {}, 'zrodlo': lit.get('zrodlo') or '',
                      'sekcje': {k: {f: v.get(f, '') for f in ('naglowek', 'sigla', 'tekst', 'refren', 'werset') if v.get(f)}
                                 for k, v in (lit.get('sekcje') or {}).items() if isinstance(v, dict)}}
        return out

    def prepare_phone_scores(self, ids):
        """Pliki MuseScore (.mscz, .mscx) w pieśniach: MusicXML (nuty z akordami i zwrotkami w telefonie), PDF i MIDI
        przez MuseScore – raz, potem z bazy. Bez MuseScore: paczka powstaje bez nich (plik MuseScore jest w niej)."""
        todo = []
        for sid in ids:
            for a in self.db.attachments(sid):
                if not a['name'].lower().endswith(('.mscz', '.mscx')):
                    continue
                d = self.db.get_derived(a['id'])
                need = [out for out, col in (('musicxml', 'xml'), ('pdf', 'pdf'), ('mid', 'mid')) if not (d and d[col])]
                if need:
                    todo.append((a['id'], need))
        if not todo:
            return 0
        exe = self.musescore()
        if not exe:
            self.statusBar().showMessage(_ui("Brak MuseScore – pliki MuseScore trafią do paczki bez MusicXML i PDF "
                                             "(Ustawienia → MuseScore)."), 10000)
            return 0
        import modul_nuty
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog(_ui("MuseScore przygotowuje nuty na telefon (MusicXML, PDF, MIDI)…"), _ui("Pomiń"),
                             0, len(todo), self)
        pd.setWindowModality(Qt.WindowModal)
        pd.setMinimumDuration(300)
        done = 0
        for i, (aid, need) in enumerate(todo):
            if pd.wasCanceled():
                break
            pd.setValue(i)
            QApplication.processEvents()
            row = self.db.attachment(aid)
            if not row:
                continue
            res = modul_nuty.convert_score(exe, row['name'], bytes(row['data'] or b''), outs=tuple(need))
            if res.get('musicxml'):
                self.db.set_derived_xml(aid, res['musicxml'])
            if res.get('pdf') or res.get('mid'):
                d = self.db.get_derived(aid)
                self.db.set_derived(aid, res.get('pdf') or (d['pdf'] if d else None),
                                    res.get('mid') or (d['mid'] if d else None), d['pos'] if d else None)
            done += 1
        pd.close()
        return done

    def export_phone_database(self, path=None):
        """Cała baza na telefon (.lcpak): wszystkie pieśni z nutami, MIDI i nagraniami (bez filmów) oraz wszystkie
        zapisane występy – „ta sama baza, inny interfejs” w aplikacji na Androida (organista: każda pieśń pod ręką).
        W telefonie nowa paczka bazy zastępuje poprzednią."""
        import modul_paczka as pk
        if self.dirty and not self.maybe_save():
            return
        ids = [r['id'] for r in self.db.search("")]
        if not ids:
            QMessageBox.information(self, APP_NAME, _ui("Baza jest pusta."))
            return
        sets = self.saved_sets_for_package()
        if not path:
            last = self.settings.value("lcpak_dir", os.path.expanduser("~"))
            name = f"{APP_NAME} – baza na telefon {datetime.date.today().isoformat()}"
            path, _ = QFileDialog.getSaveFileName(self, _ui("Zapisz całą bazę na telefon"),
                                                  os.path.join(last, sanitize_name(name) + pk.EXT), pk.FILTER)
            if not path:
                return
            if not path.lower().endswith(pk.EXT):
                path += pk.EXT
            self.settings.setValue("lcpak_dir", os.path.dirname(path))
        self.prepare_phone_scores(ids)
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog(_ui("Zapisuję bazę na telefon…"), None, 0, len(ids), self)
        pd.setMinimumDuration(300)
        try:
            st = pk.export_package(self.db, ids, path, VERSION, versions=False,
                                   att_filter=lambda sid, a: os.path.splitext(a['name'])[1].lower() not in PHONE_SKIP_EXT,
                                   sets=sets, styles=MS.user_styles(), kind='baza',
                                   liturgy=self.liturgy_for_package([z.get('data') for z in sets]),
                                   progress=lambda k, n: (pd.setValue(k), QApplication.processEvents()))
        except Exception as e:
            pd.close()
            QMessageBox.critical(self, APP_NAME, _ui_t("Nie udało się zapisać paczki: {a}", a=e))
            return
        pd.close()
        QMessageBox.information(self, APP_NAME, _ui_t(
            "Zapisano całą bazę na telefon:\n{a}\n\nPieśni: {b}, występów: {e}, plików: {c} ({d}).\n\nPrzenieś plik "
            "na telefon (Dysk Google, kabel USB) i otwórz w aplikacji Liber Canticorum: „Otwórz w…”. Nowa paczka "
            "bazy zastąpi w telefonie poprzednią.", a=path, b=st['piesni'], e=len(sets), c=st['pliki'],
            d=pk._human(st['bajty'])))
        return path

    def import_lcpak(self, path=None):
        import modul_paczka as pk
        import modul_przeglad as mpz
        if self.dirty and not self.maybe_save():
            return
        if not path:
            last = self.settings.value("lcpak_dir", os.path.expanduser("~"))
            path, _ = QFileDialog.getOpenFileName(self, "Paczka pieśni", last, pk.FILTER + ";;Wszystkie pliki (*)")
            if not path:
                return
        try:
            pkg = pk.Package(path)
        except pk.PackageError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        try:
            n, n_att, size = pkg.summary()
            if not n:
                QMessageBox.information(self, APP_NAME, "Paczka jest pusta.")
                return
            # okno przeglądu: dla pieśni, które już są w bazie, domyślnie „Dołącz” (tekst jako wersja, dodane brakujące pliki)
            view = [dict({k: v for k, v in s.items() if k not in ('_att', '_wersje', '_tlo', 'youtube')},
                         _materialy=[f"{x['nazwa']} ({pk._human(x['ref']['rozmiar'])})" for x in s['_att']] +
                         [f"wersja tekstu: {v['nazwa']}" for v in s['_wersje']]) for s in pkg.songs]
            coll = {'piesni': view, 'naglowek': f"Paczka pieśni: {n} pieśni, {n_att} plików ({pk._human(size)})"
                                                f"{' – ' + pkg.program if pkg.program else ''}. "
                                                "Przy „Dołącz” do pieśni z bazy trafiają też brakujące nuty, nagrania "
                                                "i wersje tekstu; nic nie zostanie nadpisane"}
            try:
                extra = json.loads(self.settings.value("extra_categories", "[]") or "[]")
            except ValueError:
                extra = []
            cats = sorted({c for c, _ in self.db.categories() if c} | set(DEFAULT_CATEGORIES) | set(extra))
            srcs = sorted({s for s, _ in self.db.sources() if s}, key=fold)
            dlg = mpz.ReviewDialog(coll, lambda sg: self.db.find_similar(sg['title'], sg.get('refren', ''),
                                                                         sg.get('zwrotki_raw', '')),
                                   cats, os.path.basename(path), self, get_fn=self.db.get, sources=srcs)
            if not dlg.exec():
                return
            chosen = dlg.chosen()
            if not chosen:
                return
            self.db.snapshot(f"Import paczki pieśni: {os.path.basename(path)}")
            from PySide6.QtWidgets import QProgressDialog
            pd = QProgressDialog("Importuję paczkę…", "Przerwij", 0, len(chosen), self)
            pd.setMinimumDuration(300)

            def prog(k, total):
                pd.setValue(k)
                QApplication.processEvents()
                return not pd.wasCanceled()

            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                rep = pk.apply_package(self.db, pkg, chosen, self.default_cfg(),
                                       os.path.join(os.path.dirname(os.path.abspath(self.db.path)), "tla_z_paczek"),
                                       progress=prog)
            finally:
                QApplication.restoreOverrideCursor()
                pd.close()
            n_sets = 0
            if pkg.zestawy and rep.get('mapa') and QMessageBox.question(self, APP_NAME, _ui_t(
                    "Paczka ma też występy: {a}. Dodać je do zapisanych występów (Kalendarz)?\n\n"
                    "Występy o tej samej nazwie i dacie, które już są w bazie, zostaną pominięte.",
                    a=len(pkg.zestawy))) == QMessageBox.Yes:
                n_sets = self.import_sets(pkg, rep['mapa'])
        finally:
            pkg.close()
        self.pilot_invalidate()
        self.refresh_filters()
        self.refresh_list()
        self._refresh_pickers()
        msg = (f"Nowe pieśni: {len(rep['nowe'])}.\nDołączone do istniejących: {len(rep['dolaczone'])}.\n"
               f"Dodane pliki (nuty, nagrania…): {rep['pliki']}.\nDodane wersje tekstu: {rep['wersje']}.")
        if rep['dolaczone']:
            msg += "\n\nDołączone:\n  " + "\n  ".join(rep['dolaczone'][:12]) + ("\n  …" if len(rep['dolaczone']) > 12 else "")
        if rep['bledy']:
            msg += "\n\nBłędy:\n  " + "\n  ".join(rep['bledy'][:12])
        if rep['pominiete']:
            msg += ("\n\nPominięte pliki (rodzaj, którego program nie przyjmuje z paczek – np. programy, skrypty):\n  "
                    + "\n  ".join(rep['pominiete'][:12]))
        if n_sets:
            msg += _ui_t("\n\nDodane występy: {a} (Kalendarz).", a=n_sets)
        msg += "\n\nPrzed importem zapisano kopię bazy (Plik → Cofnij ostatnie zmiany w bazie)."
        QMessageBox.information(self, "Import paczki pieśni", msg)

    def _open_support(self, title, url, desc="", acc=None):
        """Kafel „Wesprzyj”: okno z opisem, numerem konta (do skopiowania) i stroną WWW."""
        url = support_url(title, url)
        import modul_i18n
        title, desc = modul_i18n.tr(title), modul_i18n.tr(desc)
        d = QDialog(self)
        d.setWindowTitle(title)
        lay = QVBoxLayout(d)
        if acc and acc.get('baner'):
            pm = QPixmap(os.path.join(APP_DIR, acc['baner']))
            if not pm.isNull():
                b = QLabel()
                b.setPixmap(pm.scaledToWidth(620, Qt.SmoothTransformation))
                b.setAlignment(Qt.AlignCenter)
                lay.addWidget(b)
        h = QLabel(f"<h2>{H.escape(title)}</h2><p>{H.escape(desc)}</p>")
        h.setWordWrap(True)
        lay.addWidget(h)
        if acc and acc.get('szukaj_parafii'):
            if modul_i18n.LANG != 'pl':                      # za granicą: najbliższa parafia MB z Guadalupe
                from urllib.parse import quote
                q = modul_i18n.tr("parafia Matki Bożej z Guadalupe")
                bf = QPushButton("🔎 Znajdź najbliższą parafię Matki Bożej z Guadalupe")
                f_ = bf.font()
                f_.setPointSizeF(f_.pointSizeF() * 1.2)
                f_.setBold(True)
                bf.setFont(f_)
                bf.clicked.connect(lambda: QDesktopServices.openUrl(
                    QUrl("https://www.google.com/maps/search/" + quote(q))))
                lay.addWidget(bf)
        if acc and acc.get('zaangazuj'):
            z = QLabel(f"<b>{modul_i18n.tr('Jak się włączyć?')}</b><br>{H.escape(modul_i18n.tr(acc['zaangazuj']))}")
            z.setWordWrap(True)
            lay.addWidget(z)
        if acc and acc.get('konta'):
            lay.addWidget(QLabel(f"<b>{modul_i18n.tr('Odbiorca:')}</b> {H.escape(acc['odbiorca'])}", wordWrap=True))
            for bank, nr in acc['konta']:
                row = QHBoxLayout()
                lab = QLabel(f"<b>{H.escape(bank)}:</b><br><span style='font-size:15pt; font-family:monospace'>{nr}</span>")
                lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
                row.addWidget(lab, 1)
                b = QPushButton("📋 Kopiuj numer")
                b.clicked.connect(lambda _=False, nr=nr: (QGuiApplication.clipboard().setText(nr.replace(" ", "")),
                                                           self.statusBar().showMessage("Skopiowano numer konta.", 4000)))
                row.addWidget(b)
                lay.addLayout(row)
            if acc.get('tytul'):
                lay.addWidget(QLabel(f"<b>{modul_i18n.tr('Tytuł przelewu (propozycja):')}</b> {H.escape(acc['tytul'])}", wordWrap=True))
            if acc.get('inne'):
                lay.addWidget(QLabel(H.escape(acc['inne']), wordWrap=True))
            src = QLabel(f"<span style='color:gray'>Dane ze strony {H.escape(acc.get('zrodlo', ''))} – przed przelewem "
                         "sprawdź je na stronie odbiorcy.</span>", wordWrap=True)
            lay.addWidget(src)
        row = QHBoxLayout()
        if url:
            b = QPushButton("🌐 Otwórz stronę")
            b.setObjectName("big")
            b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
            row.addWidget(b)
        else:
            row.addWidget(QLabel("Strona jest w przygotowaniu – zajrzyj wkrótce."))
        row.addStretch(1)
        c = QPushButton("Zamknij")
        c.clicked.connect(d.accept)
        row.addWidget(c)
        lay.addLayout(row)
        d.setMinimumWidth(640 if acc and acc.get('baner') else 560)
        d.exec()

    def copyright_info(self):
        d = QDialog(self)
        d.setWindowTitle("Prawa autorskie do pieśni i dobre źródła")
        lay = QVBoxLayout(d)
        tb = QTextBrowser()
        tb.setOpenExternalLinks(True)
        tb.setHtml(__import__('modul_i18n').tr(COPYRIGHT_HTML.strip()))
        lay.addWidget(tb)
        b = QPushButton("Zamknij")
        b.clicked.connect(d.accept)
        lay.addWidget(b, 0, Qt.AlignRight)
        d.resize(760, 720)
        d.exec()

    def _add_lang_button(self):
        """Przycisk języka na ekranie Start: 🌐 + kod języka, menu z dostępnymi językami."""
        from PySide6.QtWidgets import QToolButton, QMenu
        try:
            import modul_i18n
        except Exception:
            return
        cur = self.settings.value("language", "") or modul_i18n.LANG
        b = QToolButton()
        b.setText(f"🌐 {cur.upper()}")
        b.setToolTip("Język / Language / Langue / Idioma")
        b.setPopupMode(QToolButton.InstantPopup)
        b.setStyleSheet("QToolButton { font-size: 14pt; padding: 6px 12px; border: 1px solid #D9C49A; border-radius: 8px; }"
                        " QToolButton::menu-indicator { image: none; }")
        m = QMenu(b)
        for code, name in modul_i18n.available():
            a = m.addAction(("✓ " if code == cur else "    ") + name)
            a.triggered.connect(lambda _=False, c=code: self.set_language(c))
        b.setMenu(m)
        self.home.add_corner(b)
        self.home.add_link("🌐 Strona internetowa: " + GITHUB_URL.replace("https://", ""), GITHUB_URL)
        self.lang_button = b

    def set_language(self, code):
        self.settings.setValue("language", code)
        self.settings.sync()
        if getattr(self, 'lang_button', None) is not None:
            self.lang_button.setText(f"🌐 {code.upper()}")
        import modul_i18n
        msg = {'pl': "Język zmieni się po ponownym uruchomieniu programu.",
               'en': "The language will change after restarting the program.",
               'fr': "La langue changera après le redémarrage du programme.",
               'es': "El idioma cambiará después de reiniciar el programa."}.get(code, "Restart the program to change the language.")
        QMessageBox.information(self, APP_NAME, msg)

    def tidy_dialog(self):
        """Kafel „Porządki w bazie”: duże przyciski do najczęstszych porządków."""
        d = QDialog(self)
        d.setWindowTitle("Porządki w bazie")
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel(f"<b>W bazie: {self.db.count()} pieśni.</b> Każdą zmianę można cofnąć."))
        for txt, tip, fn in (
                ("🔗  Znajdź i połącz duplikaty pieśni", "Te same pieśni zapisane kilka razy – połącz w jedną "
                 "(teksty jako wersje, nuty, nagrania, zestawy)", self.find_duplicates),
                ("🏷  Menedżer kategorii", "Zmiana nazw, łączenie podobnych („Adwent” / „adwentowe”), nowe, usuwanie",
                 self.category_manager),
                ("📚  Menedżer źródeł (śpiewników)", "Zmiana nazw, łączenie podobnych („Siedlecki” / „Śpiewnik Siedleckiego”), "
                 "nowe, usuwanie; źródło dla wielu pieśni – zaznacz je na liście i „📚 Źródło…”", self.source_manager),
                ("↶  Cofnij ostatnie zmiany w bazie", "Import, łączenie, kategorie, usuwanie – powrót do stanu sprzed zmiany",
                 self.undo_db_dialog)):
            b = QPushButton(txt)
            b.setObjectName("big")
            b.setToolTip(tip)
            b.setMinimumHeight(44)
            b.clicked.connect(lambda _=False, fn=fn: (d.accept(), fn()))
            lay.addWidget(b)
            hint = QLabel(tip)
            hint.setWordWrap(True)
            hint.setStyleSheet("color: gray;")
            lay.addWidget(hint)
            lay.addSpacing(10)
        tip = QLabel("Kilka pieśni naraz: na liście w Tekstach, Slajdach albo Nutach zaznacz je <b>Shift+klik</b> "
                     "(zakres) lub <b>Ctrl+klik</b> – pod listą pojawią się „Połącz”, „Kategoria…” i „Tagi…”.")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        bb = QPushButton("Zamknij")
        bb.clicked.connect(d.reject)
        lay.addWidget(bb)
        d.setMinimumWidth(560)
        d.adjustSize()
        d.exec()
        self._refresh_pickers()

    def source_manager(self):
        self.category_manager(SourceManagerDialog)

    def category_manager(self, cls=None):
        if self.dirty and not self.maybe_save():
            return
        dlg = (cls if isinstance(cls, type) else CategoryManagerDialog)(self.db, self)
        dlg.exec()
        if dlg.changed:
            sid = (self.song or {}).get('id')
            if sid and self.db.get(sid):
                self.dirty = False
                self.load_into_editor(self.db.get(sid))
            self.refresh_filters()
            self.refresh_list()
            self._refresh_pickers()
            self.pilot_invalidate()

    def _refresh_pickers(self):
        for page in (self.v_texts, self.v_slides, self.v_scores):
            page.picker.fill_categories()
            page.picker.refresh()

    def merge_ids(self, ids):
        """Kilka zaznaczonych pieśni to ta sama pieśń: wybierz główną, reszta do niej dołącza."""
        ids = [i for i in ids if self.db.get(i)]
        if len(ids) < 2:
            return
        if self.dirty and not self.maybe_save():
            return
        songs = [self.db.get(i) for i in ids]
        labels = []
        for s in songs:
            first = next((l.strip() for l in (s['refren'] + "\n" + s['zwrotki_raw']).splitlines() if l.strip()), "")
            n_att = len(self.db.attachments(s['id']))
            labels.append(f"{s['title']}   – {first[:40]}" + (f"   [nuty/pliki: {n_att}]" if n_att else ""))
        choice, ok = QInputDialog.getItem(
            self, "Połącz pieśni",
            f"Połączyć {len(ids)} pieśni w jedną? Wybierz pieśń GŁÓWNĄ (zostanie jej tytuł i tekst).\n"
            "Teksty pozostałych zostaną zapisane jako wersje, a nuty, nagrania, tagi, uwagi i zestawy przejdą do głównej.\n"
            "Można to cofnąć: Plik → Cofnij ostatnie zmiany.", labels, 0, False)
        if not ok:
            return
        dst = ids[labels.index(choice)]
        self.db.snapshot(f"Połączenie {len(ids)} pieśni w „{self.db.get(dst)['title']}”")
        for sid in ids:
            if sid != dst:
                self.db.merge_songs(sid, dst)
        if self.song and self.song.get('id') in ids:
            self.dirty = False
            self.load_into_editor(self.db.get(dst))
        self.cur_sid = dst
        self.refresh_filters()
        self.refresh_list()
        self.restore_set()
        self.pilot_invalidate()
        self._refresh_pickers()
        for page in (self.v_texts, self.v_slides, self.v_scores):
            if page.picker.select(dst):
                page.show_song(dst)
        self.statusBar().showMessage(f"Połączono {len(ids)} pieśni w „{self.db.get(dst)['title']}”. "
                                     "Można cofnąć: Plik → Cofnij ostatnie zmiany.", 8000)

    def bulk_category(self, ids=None):
        ids = ids if isinstance(ids, list) and ids else self._bulk_ids()
        if not ids:
            return
        if self.dirty and not self.maybe_save():
            return
        try:
            extra = json.loads(self.settings.value("extra_categories", "[]") or "[]")
        except ValueError:
            extra = []
        cats = sorted({c for c, _ in self.db.categories() if c} | set(DEFAULT_CATEGORIES) | set(extra))
        cat, ok = QInputDialog.getItem(self, APP_NAME, f"Kategoria dla {len(ids)} zaznaczonych pieśni\n"
                                       "(wybierz albo wpisz nową; „(bez kategorii)” usuwa kategorię):",
                                       ["(bez kategorii)"] + cats, 1 if cats else 0, True)
        if not ok:
            return
        cat = "" if cat.strip() in ("", "(bez kategorii)") else cat.strip()
        self.db.snapshot(f"Kategoria „{cat or 'brak'}” dla {len(ids)} pieśni")
        for sid in ids:
            s = self.db.get(sid)
            if s and (s.get('kategoria') or '') != cat:
                s['kategoria'] = cat
                self.db.save(s)
        self._after_bulk(f"Ustawiono kategorię „{cat or '(bez kategorii)'}” dla {len(ids)} pieśni.")

    def bulk_source(self, ids=None):
        ids = ids if isinstance(ids, list) and ids else self._bulk_ids()
        if not ids:
            return
        if self.dirty and not self.maybe_save():
            return
        srcs = sorted({x for x, _ in self.db.sources() if x} | {n for _, n in SPIEWNIKI_ADRESY})
        src, ok = QInputDialog.getItem(self, APP_NAME, f"Źródło (śpiewnik, zbiór) dla {len(ids)} zaznaczonych pieśni\n"
                                       "(wybierz albo wpisz; „(bez źródła)” usuwa):", ["(bez źródła)"] + srcs, 0, True)
        if not ok:
            return
        src = "" if src.strip() in ("", "(bez źródła)") else src.strip()
        self.db.snapshot(f"Źródło „{src or 'brak'}” dla {len(ids)} pieśni")
        for sid in ids:
            s_ = self.db.get(sid)
            if s_ and (s_.get('spiewnik') or '') != src:
                s_['spiewnik'] = src
                self.db.save(s_)
        self._after_bulk(f"Ustawiono źródło „{src or '(bez źródła)'}” dla {len(ids)} pieśni.")

    def bulk_tags(self, ids=None):
        ids = ids if isinstance(ids, list) and ids else self._bulk_ids()
        if not ids:
            return
        if self.dirty and not self.maybe_save():
            return
        txt, ok = QInputDialog.getText(self, APP_NAME, f"Tagi dla {len(ids)} zaznaczonych pieśni, po przecinku.\n"
                                       "Minus przed tagiem usuwa go, np.: komunia, adwent, -kolęda")
        if not ok or not txt.strip():
            return
        add = [t.strip() for t in txt.split(",") if t.strip() and not t.strip().startswith("-")]
        rem = {fold(t.strip()[1:].strip()) for t in txt.split(",") if t.strip().startswith("-")}
        self.db.snapshot(f"Tagi dla {len(ids)} pieśni: {txt.strip()}")
        for sid in ids:
            s = self.db.get(sid)
            if not s:
                continue
            cur = [t.strip() for t in (s.get('tagi') or '').split(",") if t.strip() and fold(t.strip()) not in rem]
            s['tagi'] = norm_tags(", ".join(cur + add))
            self.db.save(s)
        self._after_bulk(f"Zmieniono tagi {len(ids)} pieśni.")

    def _after_bulk(self, msg):
        sel = set(self.selected_result_ids())
        sid = (self.song or {}).get('id')
        if sid and sid in sel and self.db.get(sid):
            self.dirty = False
            self.load_into_editor(self.db.get(sid))
        self.refresh_filters()
        self.refresh_list()
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        it = QTreeWidgetItemIterator(self.results)
        while it.value():                                  # zaznaczenie zostaje – można od razu dodać tagi
            if it.value().data(0, Qt.UserRole) in sel:
                it.value().setSelected(True)
            it += 1
        self.pilot_invalidate()
        self.statusBar().showMessage(msg + " Można cofnąć: Plik → Cofnij ostatnie zmiany.", 8000)

    def store_text_as_version(self):
        if not self.ensure_saved("Aby zapisać wersję"):
            return
        name, ok = QInputDialog.getText(self, APP_NAME, "Nazwa wersji (np. „Śpiewnik siedlecki”, „tekst dawny”):",
                                        text="Wersja " + datetime.date.today().isoformat())
        if not ok:
            return
        s = self.editor_song()
        vid = self.db.add_version(s['id'], name.strip() or "Wersja", s['refren'], s['zwrotki_raw'], "", s.get('zrodlo', ''))
        self.refresh_media()
        self.statusBar().showMessage("Zapisano wersję tekstu." if vid else "Taka wersja już jest.", 5000)

    def undo_db_dialog(self):
        snaps = self.db.snapshots()
        if not snaps:
            QMessageBox.information(self, APP_NAME, "Nie ma zapisanych zmian do cofnięcia.\n"
                                    "Kopia bazy powstaje przed każdym importem, łączeniem i usunięciem pieśni.")
            return
        d = QDialog(self)
        d.setWindowTitle("Cofnij ostatnie zmiany w bazie")
        d.resize(620, 360)
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel("Wybierz zmianę – baza wróci do stanu <b>sprzed</b> niej (cofnięte zostaną też "
                             "wszystkie późniejsze zmiany).<br>Bieżący stan zostanie zachowany jako kopia, "
                             "więc cofnięcie też da się cofnąć."))
        lw = QListWidget()
        for sn in snaps:
            it = QListWidgetItem(f"{sn['kiedy']:%d.%m %H:%M:%S}   {sn['opis']}")
            it.setData(Qt.UserRole, sn['path'])
            lw.addItem(it)
        lw.setCurrentRow(0)
        lay.addWidget(lw, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Cofnij do stanu sprzed tej zmiany")
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lw.itemDoubleClicked.connect(lambda *_: d.accept())
        lay.addWidget(bb)
        if not d.exec() or not lw.currentItem():
            return
        if self.dirty and not self.maybe_save():
            return
        try:
            self.db.restore(lw.currentItem().data(Qt.UserRole))
        except Exception as e:
            QMessageBox.critical(self, APP_NAME, f"Nie udało się przywrócić bazy:\n{e}")
            return
        sid = (self.song or {}).get('id')
        self.dirty = False
        cur = self.db.get(sid) if sid else None
        if cur:
            self.load_into_editor(cur)
        else:
            self.new_song(ask=False)
        self.refresh_filters()
        self.refresh_list()
        self.refresh_media()
        self.restore_set()
        self.refresh_set_combo()
        self.pilot_invalidate()
        self.statusBar().showMessage("Przywrócono bazę sprzed wybranej zmiany.", 8000)

    def ensure_saved(self, why):
        if self.song and self.song.get('id') and not self.dirty:
            return True
        if self.song and self.song.get('id'):
            return self.save_song()
        if QMessageBox.question(self, APP_NAME, f"{why} – najpierw trzeba zapisać pieśń w bazie. Zapisać teraz?") == QMessageBox.Yes:
            return self.save_song()
        return False

    def duplicate_song(self):
        s = self.editor_song()
        s.pop('id', None)
        s['title'] += " (kopia)"
        self.new_song(song=s)

    def delete_song(self):
        if not self.song or not self.song.get('id'):
            return
        if QMessageBox.question(self, APP_NAME, f"Usunąć z bazy pieśń „{self.song['title']}” razem z jej załącznikami?\n"
                                "Można to cofnąć: Plik → Cofnij ostatnie zmiany w bazie.") != QMessageBox.Yes:
            return
        self.db.snapshot(f"Usunięcie pieśni „{self.song['title']}”")
        self.db.delete(self.song['id'])
        self.pilot_invalidate()
        self.dirty = False
        self.refresh_filters()
        self.refresh_list()
        self.restore_set()
        self.new_song(ask=False)

    def split_song(self):
        """Pieśń z bazy, która jest naprawdę kilkoma (np. zbiór refrenów psalmów zapisany ciurkiem) → osobne pieśni.
        Pierwsza część zostaje w tej pieśni (z załącznikami), kolejne stają się nowymi pieśniami."""
        import modul_prezentacje as mp
        import modul_przeglad as mpz
        if not self.song or not self.song.get('id'):
            return
        if self.dirty and not self.maybe_save():
            return
        src = self.db.get(self.song['id'])
        dlg = mpz.SplitDialog(src, self)
        coll = bool(mp.RE_COLL_NAME.match(mp._fold(src['title'])))
        if coll:                                    # „Psalm”, „Aklamacje” – zbiór: domyślnie każdy fragment osobno
            dlg._set_all(True)
            dlg.tree.blockSignals(True)
            for i, (_, lines) in enumerate(dlg.units):   # tytuły z tekstu refrenu / aklamacji
                guess = mp.collection_songs([lines], hint=src['title'])
                if guess:
                    dlg.tree.topLevelItem(i).setText(1, guess[0]['title'])
            dlg.tree.blockSignals(False)
        if not dlg.exec():
            return
        parts = dlg.parts()
        if len(parts) < 2:
            return
        self.db.snapshot(f"Rozdzielenie pieśni „{src['title']}” na {len(parts)}")
        made = []
        for k, (title, units) in enumerate(parts):
            if coll and len(units) == 1:
                ns = mp.collection_songs([units[0][1]], src.get('kategoria', ''), hint=src['title'])
                ns = ns[0] if ns else {'title': title, 'refren': "\n".join(units[0][1]), 'zwrotki_raw': ""}
                if title and title not in (src['title'], mpz._first_line(units[0][1])):   # tytuł poprawiony w oknie
                    ns['title'] = title
            else:
                ns = {'title': title, 'refren': next(("\n".join(u[1]) for u in units if u[0] == 'ref'), ""),
                      'zwrotki_raw': "\n\n".join("\n".join(u[1]) for u in units if u[0] != 'ref')}
            song = dict(src) if k == 0 else {f: src.get(f, '') for f in ('kategoria', 'zrodlo', 'spiewnik', 'tagi')}
            song.update({f: ns.get(f, '') for f in ('title', 'refren', 'zwrotki_raw')})
            song['kategoria'] = ns.get('kategoria') or src.get('kategoria', '')
            if ns.get('tagi'):
                song['tagi'] = ", ".join(dict.fromkeys(t.strip() for t in (src.get('tagi', '') + "," + ns['tagi']).split(",")
                                                       if t.strip()))
            song['uwagi'] = " | ".join(x for x in (src.get('uwagi', '') if k == 0 else "", ns.get('uwagi', ''),
                                                   f"rozdzielone z „{src['title']}”") if x)
            song['config'] = dict(src.get('config') or self.default_cfg())
            if k == 0:
                song['id'] = src['id']
            self.db.save(song)
            made.append(song['title'])
        self.pilot_invalidate()
        self.refresh_filters()
        self.refresh_list()
        self._refresh_pickers()
        self.open_song(src['id'])
        QMessageBox.information(self, APP_NAME, f"Powstało {len(made)} pieśni (pierwsza zachowała załączniki).\n"
                                "Można to cofnąć: Plik → Cofnij ostatnie zmiany w bazie.")

    # ================= tła =================
    def fill_bg_combo(self):
        self.bg_combo.blockSignals(True)
        self.bg_combo.clear()
        self.bg_combo.addItem("(brak – jednolity kolor)", "")
        for name in list_backgrounds():
            path = resolve_background(name, 1920, 1080)
            icon = QIcon(QPixmap(path).scaled(64, 36, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)) if path else QIcon()
            label = name.replace('jasny_', 'jasne: ').replace('_', ' ').replace('choral', 'chorał').replace('gradual', 'graduał')
            label = label.replace('boze', 'Boże').replace('swiety', 'Święty').replace('witraz', 'witraż')
            self.bg_combo.addItem(icon, label, name)
        self.bg_combo.addItem("Inny plik…", "__inny__")
        self.bg_combo.blockSignals(False)

    def select_bg(self, name):
        self.bg_combo.blockSignals(True)
        i = self.bg_combo.findData(name)
        if i < 0 and name:
            self.bg_combo.insertItem(self.bg_combo.count() - 1, os.path.basename(name), name)
            i = self.bg_combo.findData(name)
        self.bg_combo.setCurrentIndex(max(0, i))
        self.bg_combo.blockSignals(False)

    def on_bg_combo(self, idx):
        if self.bg_combo.currentData() == "__inny__":
            path, _ = QFileDialog.getOpenFileName(self, "Obraz tła", os.path.expanduser("~"), "Obrazy (*.jpg *.jpeg *.png)")
            self.select_bg(path if path else (self.song or {}).get('config', {}).get('tlo', ''))
        self.apply_bg_preset(self.bg_combo.currentData() or '')
        self.on_edit()

    def _lit_changed(self, *_):
        """Kolor liturgiczny bez obrazu tła = ciemne tło – ciemny tekst zmień na jasny, żeby było go widać."""
        if not self.loading and self.w['kolor_lit'].currentData() and not self.bg_combo.currentData() \
                and not is_light_color(self.w['kolor_tla'].color) and not is_light_color(self.w['kolor_tekstu'].color):
            self.loading = True
            self.w['kolor_tekstu'].set_color('#ffffff')
            self.w['kolor_refrenu'].set_color('#ffe9a8')
            self.loading = False
        self.on_edit()

    def apply_bg_preset(self, name):
        """Zalecane kolory i marginesy dla wybranego tła (z tla/tla.json)."""
        pr = background_presets().get(name)
        if name == '':
            pr = {'kolor_tekstu': '#ffffff', 'kolor_refrenu': '#ffff99', 'margines_x': 7, 'margines_y': 5}
        if not pr:
            return
        was = self.loading
        self.loading = True
        for k in ('kolor_tekstu', 'kolor_refrenu'):
            if k in pr:
                self.w[k].set_color(pr[k])
        for k in ('margines_x', 'margines_y'):
            if k in pr:
                self.w[k].setValue(int(pr[k]))
        if 'jasne' in pr:
            self.w['przyciemnienie'].setValue(15 if pr['jasne'] else 25)
        self.loading = was

    # ================= slajdy =================
    def rebuild_deck(self):
        song = self.editor_song()
        deck, pt = build_song_deck(song)
        self.deck = deck
        row = max(0, self.thumbs.currentRow())
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        for i, s in enumerate(deck):
            self.thumbs.addItem(QListWidgetItem(QIcon(slide_pixmap(s, 200)), str(i + 1)))
        self.thumbs.blockSignals(False)
        self.thumbs.setCurrentRow(min(row, len(deck) - 1))
        self.view.set_slide(deck[self.thumbs.currentRow()] if deck else None)
        cfg = song_cfg(song)
        self.info.setText(f"{len(deck)} slajdów • czcionka {pt} pt" + (" (auto)" if cfg['auto_size'] else ""))
        if self.present and not self.present_set:
            self.present.set_deck(deck)

    def on_thumb(self, row):
        if hasattr(self, 'side_tabs'):
            self.side_tabs.setCurrentIndex(0)
        if 0 <= row < len(self.deck):
            self.view.set_slide(self.deck[row])
            if self.present and not self.present_set:
                self.present.show_index(row, emit=False)

    # ================= pokaz =================
    def fill_screen_menu(self):
        self.screen_menu.clear()
        cur = self.settings.value("screen", "")
        for sc in QGuiApplication.screens():
            g = sc.geometry()
            a = self.screen_menu.addAction(f"{sc.name()}  {g.width()}×{g.height()}")
            a.setCheckable(True)
            a.setChecked(sc.name() == cur)
            a.triggered.connect(lambda _=False, n=sc.name(): self.settings.setValue("screen", n))
        a = self.screen_menu.addAction("Automatycznie (drugi ekran, jeśli jest)")
        a.setCheckable(True)
        a.setChecked(not cur)
        a.triggered.connect(lambda: self.settings.setValue("screen", ""))

    def pick_screen(self):
        screens = QGuiApplication.screens()
        name = self.settings.value("screen", "")
        for sc in screens:
            if sc.name() == name:
                return sc
        mine = self.screen()
        others = [s for s in screens if s is not mine]
        return others[0] if others else mine

    def _open_present(self, deck, start, is_set):
        _diag(f"pokaz: start, {len(deck or [])} slajdów, od {start}, {'zestaw' if is_set else 'pieśń'}")
        if not deck:
            QMessageBox.information(self, APP_NAME, "Brak slajdów do pokazania.")
            return
        if self.present:
            self.present.close()
        self.present_set = is_set
        PresentWindow.keymap, PresentWindow.mouse = show_keymap(self.settings), show_mouse(self.settings)
        self.present = PresentWindow(deck, start, self.pick_screen())
        QApplication.instance().installEventFilter(self)
        self.statusBar().showMessage("Pokaz: strzałki, spacja, PgDown/PgUp albo stuknięcie w gładzik zmieniają slajd – "
                                     "także w tym oknie. Esc kończy. Ustawienia → Klawisze i mysz w pokazie.", 12000)
        self.present.changed.connect(self.on_present_changed)
        self.present.closed.connect(self.on_present_closed)
        self._combo_follow()                        # widok Combo: podgląd za rzutnikiem (gdy widoczny)
        self.present.showFullScreen()
        self.present.activateWindow()
        self.present.setFocus()

    def start_present(self, start=0):
        self._open_present(self.deck, max(0, start), False)

    def toggle_clean(self):
        if self.present:
            self.present.set_clean(not self.present.clean)

    def present_clean_background(self):
        """Rzutnik: samo tło bieżącej pieśni, bez tekstu (np. podczas nagrania)."""
        if not self.present:
            deck = self.deck or [blank_slide(self.editor_song()['config'])]
            self._open_present(deck, max(0, self.thumbs.currentRow()), False)
        if self.present:
            self.present.set_clean(True)

    def _combo_follow(self):
        """Combo idzie za rzutnikiem – ale tylko gdy jest na ekranie i dopiero po pokazaniu slajdu
        (ładowanie nut pieśni trwa: nie może zatrzymywać pokazu)."""
        if not hasattr(self, 'v_combo'):
            return
        if self.v_combo.isVisible():
            self.combo_timer.start()
        else:
            self.v_combo._stale = True

    def _combo_sync(self):
        if self.present and hasattr(self, 'v_combo'):
            self.v_combo._stale = False
            self.v_combo._sync_present()

    def on_present_changed(self, i):
        self._combo_follow()
        if not self.present_set:
            self.thumbs.blockSignals(True)
            self.thumbs.setCurrentRow(i)
            self.thumbs.blockSignals(False)
            if 0 <= i < len(self.deck):
                self.view.set_slide(self.deck[i])
        else:
            s = self.present.deck[i]
            self.statusBar().showMessage(f"Pokaz zestawu: slajd {i + 1}/{len(self.present.deck)} – {s.title}")

    def on_present_closed(self):
        _diag("pokaz: koniec")
        self.present = None
        self.present_set = False
        QApplication.instance().removeEventFilter(self)
        if hasattr(self, 'v_combo'):
            self.v_combo.on_present_closed()

    _TYPING = ('QLineEdit', 'QTextEdit', 'QPlainTextEdit', 'QAbstractSpinBox', 'QKeySequenceEdit')

    def eventFilter(self, obj, e):
        """W czasie pokazu klawisze i stuknięcia w podgląd sterują rzutnikiem z każdego okna programu."""
        pr = getattr(self, 'present', None)
        if pr is None or obj is pr:
            return False
        t = e.type()
        if t == QEvent.KeyPress and isinstance(obj, QWidget) and obj.window() is self:
            fw = QApplication.focusWidget()
            typing = fw is not None and any(fw.inherits(c) for c in self._TYPING) and \
                not getattr(fw, 'isReadOnly', lambda: False)()
            if typing or QApplication.activeModalWidget() is not None:
                return False
            a = pr.keymap.get(key_event_seq(e))
            if a and not e.isAutoRepeat():
                pr.do_action(a)
                return True
            return False
        if t == QEvent.MouseButtonPress and obj is self.view and pr.mouse.get('preview'):
            a = pr.mouse.get('left' if e.button() == Qt.LeftButton else 'right')
            if a:
                pr.do_action(a)
                return True
        return False

    # ================= zestaw =================
    def add_to_set(self):
        ids = self.selected_result_ids()
        if not ids and self.song and self.song.get('id'):
            ids = [self.song['id']]
        chosen = self.setlist.current_part()
        last = None
        for sid in ids:
            song = self.db.get(sid)
            if song:
                part = FREE_PART if self.set_kind() != 'msza' else (chosen or guess_mass_part(song) or "Przed mszą")
                last = self.setlist.add_song(part, sid, song['title'])
        if last is not None:
            self.setlist.scrollToItem(last)
        self.save_set()

    def remove_from_set(self):
        self.setlist.remove_selected()
        self.save_set()

    def clear_set(self):
        self.setlist.reset_parts()
        self.mass_combo.setCurrentIndex(0)
        self.save_set()

    def set_entries(self):
        """[(część, id pieśni)] w kolejności Mszy – same pieśni (bez fragmentów tekstowych)."""
        return self.setlist.entries()

    def set_items(self):
        """[(część, id pieśni albo TEXT_SID)] – pieśni i fragmenty tekstowe w kolejności zestawu."""
        return self.setlist.entries(with_text=True)

    def set_ids(self):
        return [sid for _, sid in self.set_entries()]

    def _set_parts(self):
        data = {}
        for part, sid in self.set_items():
            data.setdefault(part, []).append(sid)
        return data

    def set_kind(self):
        return self.m_kind.currentData() or 'msza'

    def _kind_changed(self, *_):
        kind = self.set_kind()
        self.setlist.set_kind(kind)
        for w_ in self.mass_only:
            w_.setVisible(kind == 'msza')
        self.m_name.setPlaceholderText(_ui("okazja, np. odpust, ślub, rocznica (nieobowiązkowo)") if kind == 'msza'
                                       else _ui("nazwa, np. Koncert kolęd, Próba chóru"))
        self.save_set()

    def mass_meta(self):
        """Dane Mszy z formularza nad zestawem."""
        return {'opis': getattr(self, '_event_note', '') or '', 'prowadzi': getattr(self, '_event_lead', '') or '',
                'rodzaj': self.set_kind(), 'nazwa': self.m_name.text().strip(),'data': self.m_date.date().toString("yyyy-MM-dd"), 'godzina': self.m_time.time().toString("HH:mm"),
                'miejsce': self.m_place.text().strip(), 'okres': self.m_okres.currentText().strip(),
                'dzien': getattr(self, '_mass_day', '') or '', 'motyw': self.mass_combo.currentData() or ''}

    def edit_current_event(self):
        """Dane bieżącego występu (otwartego zestawu) – to samo okno co ✎ w Kalendarzu."""
        if not getattr(self, 'current_set_id', None) or not self.db.get_set(self.current_set_id):
            self.store_set()                               # nowy, jeszcze nie zapisany – zapisz, żeby było co edytować
        self.v_events.edit_event(self.current_set_id)

    # ---- miejsca występów (lista do wyboru, do edycji)
    def known_places(self):
        try:
            lst = json.loads(self.settings.value("miejsca", "") or "[]")
        except Exception:
            lst = []
        if not lst and not self.settings.value("miejsca_init", False, type=bool):
            for z in self.db.sets():                       # pierwszy raz – miejsca z zapisanych występów
                p_ = ((self.db.get_set(z['id']) or {}).get('dane') or {}).get('meta', {}).get('miejsce', '').strip()
                if p_ and p_.rstrip(',;') not in lst:
                    lst.append(p_.rstrip(',;'))
            self.settings.setValue("miejsca_init", True)
            self._save_places(lst)
        return lst

    def _save_places(self, lst):
        self.settings.setValue("miejsca", json.dumps(sorted(dict.fromkeys(x for x in lst if x.strip()),
                                                            key=str.lower), ensure_ascii=False))
        if hasattr(self, 'm_place'):
            self.m_place.setCompleter(QCompleter(self.known_places_raw(), self.m_place))

    def known_places_raw(self):
        try:
            return json.loads(self.settings.value("miejsca", "") or "[]")
        except Exception:
            return []

    def remember_place(self, place):
        place = (place or "").strip().rstrip(',;')
        if place and place not in self.known_places():
            self._save_places(self.known_places() + [place])

    def edit_places(self, parent=None):
        """Lista miejsc: dodaj, zmień nazwę (także w zapisanych występach), usuń z listy."""
        from PySide6.QtWidgets import QListWidget, QInputDialog
        d = QDialog(parent or self)
        d.setWindowTitle(_ui("Miejsca występów"))
        self.places_renamed = {}
        lay = QVBoxLayout(d)
        lst = QListWidget()
        lst.addItems(self.known_places())
        lay.addWidget(lst, 1)
        row = QHBoxLayout()

        def add():
            t, ok = QInputDialog.getText(d, APP_NAME, _ui("Nowe miejsce:"))
            if ok and t.strip():
                lst.addItem(t.strip())

        def rename():
            it = lst.currentItem()
            if not it:
                return
            old = it.text()
            t, ok = QInputDialog.getText(d, APP_NAME, _ui("Nazwa miejsca:"), text=old)
            if not ok or not t.strip() or t.strip() == old:
                return
            it.setText(t.strip())
            self.places_renamed[old] = t.strip()
            if QMessageBox.question(d, APP_NAME, _ui_t("Zmienić „{a}” na „{b}” także w zapisanych występach?",
                                                       a=old, b=t.strip())) == QMessageBox.Yes:
                n = 0
                for z in self.db.sets():
                    full = self.db.get_set(z['id']) or {}
                    dane = full.get('dane') or {}
                    meta = dane.get('meta') or {}
                    if (meta.get('miejsce') or '').strip().rstrip(',;') == old:
                        meta['miejsce'] = t.strip()
                        title = self.mass_title(meta=dict({'rodzaj': 'msza', 'data': full.get('data') or
                                                           datetime.date.today().isoformat()}, **meta))
                        title = title.replace("Msza święta – ", "")
                        if meta.get('rodzaj') != 'msza' and (full.get('nazwa') or '').startswith("♪"):
                            title = "♪ " + title
                        self.db.save_set(z['id'], title, full.get('data'), dane)
                        n += 1
                if getattr(self, 'current_set_id', None) and self.m_place.text().strip().rstrip(',;') == old:
                    self.m_place.setText(t.strip())
                self.refresh_set_combo()
                self.statusBar().showMessage(_ui_t("Zmieniono miejsce w {a} występach.", a=n), 6000)

        def remove():
            it = lst.currentItem()
            if it:
                lst.takeItem(lst.row(it))
        for txt, fn in (("＋ Dodaj", add), ("✎ Zmień nazwę", rename), ("✕ Usuń z listy", remove)):
            b = QPushButton(_ui(txt))
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.resize(460, 420)
        if d.exec():
            self._save_places([lst.item(i).text() for i in range(lst.count())])
            if hasattr(self, 'v_events'):
                self.v_events.refresh()
            return True
        return False

    def mass_title(self, with_day=True, meta=None):
        m = meta or self.mass_meta()
        d = datetime.date.fromisoformat(m['data'])
        dni = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]
        head = "Msza święta" if m['rodzaj'] == 'msza' else (m['nazwa'] or "Zestaw utworów")
        t = f"{head} – {dni[d.weekday()]} {d.day}.{d.month:02d}.{d.year}, godz. {m.get('godzina') or '–'}"
        if m.get('miejsce'):
            t += f", {m['miejsce'].strip().rstrip(',;')}"
        if m['rodzaj'] == 'msza' and m.get('nazwa'):
            t += f" – {m['nazwa']}"                         # okazja Mszy
        return t

    def save_set(self, *_):
        if getattr(self, '_loading_set', False):
            return
        if getattr(self, 'current_set_id', None):        # otwarty występ – zmiany zapisują się w nim same
            if not hasattr(self, '_autostore'):
                self._autostore = QTimer(self, singleShot=True, interval=1500, timeout=self._store_quiet)
            self._autostore.start()
        self.settings.setValue("setlist_msza", json.dumps(self._set_parts(), ensure_ascii=False))
        self.settings.setValue("setlist_uwagi", json.dumps(self.setlist.all_notes(True), ensure_ascii=False))
        self.settings.setValue("setlist", json.dumps(self.set_ids()))
        self.settings.setValue("setlist_msza_motyw", self.mass_combo.currentData() or "")
        self.settings.setValue("setlist_meta", json.dumps(dict(self.mass_meta(), zid=getattr(self, 'current_set_id', None)),
                                                          ensure_ascii=False))

    def _apply_meta(self, meta):
        from PySide6.QtCore import QDate, QTime
        self._loading_set = True
        try:
            self.m_kind.setCurrentIndex(max(0, self.m_kind.findData(meta.get('rodzaj', 'msza'))))
            self.m_name.setText(meta.get('nazwa', ''))
            kind = self.set_kind()
            for w_ in self.mass_only:
                w_.setVisible(kind == 'msza')
            self.m_name.setPlaceholderText(_ui("okazja, np. odpust, ślub, rocznica (nieobowiązkowo)") if kind == 'msza'
                                           else _ui("nazwa, np. Koncert kolęd, Próba chóru"))
            if meta.get('data'):
                self.m_date.setDate(QDate.fromString(meta['data'], "yyyy-MM-dd"))
            if meta.get('godzina'):
                self.m_time.setTime(QTime.fromString(meta['godzina'], "HH:mm"))
            self.m_place.setText(meta.get('miejsce', ''))
            self._event_note, self._event_lead = meta.get('opis', ''), meta.get('prowadzi', '')
            self._update_day_info(set_okres=not meta.get('okres'))
            if meta.get('okres'):
                self.m_okres.setCurrentText(meta['okres'])
        finally:
            self._loading_set = False

    def _mass_date_changed(self, *_):
        self._update_day_info(set_okres=True)
        self.save_set()

    def _update_day_info(self, set_okres=False):
        import modul_liturgia as ml
        d = self.m_date.date().toPython()
        LIT_DATE[0] = d                                    # „kolor okresu” na slajdach – z daty zestawu
        info = ml.okres_liturgiczny(d)
        if set_okres:
            self.m_okres.blockSignals(True)
            self.m_okres.setCurrentText(info['okres'])
            self.m_okres.blockSignals(False)
        lit = self.db.get_liturgy(d.isoformat())
        self._mass_day = (lit or {}).get('meta', {}).get('dzien', '')
        txt = f"Rok {info['rok_niedzielny']}, {info['rok_powszedni']}"
        if self._mass_day:
            txt = f"{self._mass_day} • " + txt
        if lit:
            txt += " • liturgia pobrana"
        self.m_day.setText(txt)

    # ---- zapisane zestawy
    def refresh_set_combo(self):
        self.set_combo.blockSignals(True)
        self.set_combo.clear()
        self.set_combo.addItem("(niezapisany – 💾 zapisuje w bazie)", None)
        for z in self.db.sets():
            self.set_combo.addItem(z['nazwa'] or z['data'], z['id'])
        i = self.set_combo.findData(getattr(self, 'current_set_id', None))
        self.set_combo.setCurrentIndex(max(0, i))
        self.set_combo.blockSignals(False)

    def store_set(self):
        meta = self.mass_meta()
        name = self.mass_title().replace("Msza święta – ", "")
        if meta['rodzaj'] != 'msza':
            name = "♪ " + name
        zid = getattr(self, 'current_set_id', None)
        self.current_set_id = self.db.save_set(zid, name, meta['data'], {'meta': meta, 'czesci': self._set_parts(),
                                                                         'uwagi': self.setlist.all_notes(True)})
        self.refresh_set_combo()
        self.save_set()
        self.statusBar().showMessage(f"Zapisano zestaw: {name}", 5000)

    def _store_quiet(self):
        zid = getattr(self, 'current_set_id', None)
        if not zid or not self.db.get_set(zid):
            return
        meta = self.mass_meta()
        name = self.mass_title().replace("Msza święta – ", "")
        if meta['rodzaj'] != 'msza':
            name = "♪ " + name
        self.db.save_set(zid, name, meta['data'], {'meta': meta, 'czesci': self._set_parts(), 'uwagi': self.setlist.all_notes(True)})
        i = self.set_combo.findData(zid)
        if i >= 0 and self.set_combo.itemText(i) != name:
            self.refresh_set_combo()

    def new_set(self):
        if self.set_items() and QMessageBox.question(self, APP_NAME, "Zacząć nowy, pusty zestaw?\n"
                                                       "(Bieżący zostaje w bazie, jeśli był zapisany 💾.)") != QMessageBox.Yes:
            return
        self.current_set_id = None
        self.setlist.reset_parts()
        self.mass_combo.setCurrentIndex(0)
        self.refresh_set_combo()
        self.save_set()

    def load_saved_set(self, *_):
        zid = self.set_combo.currentData()
        if not zid:
            return
        z = self.db.get_set(zid)
        if not z:
            return
        self.current_set_id = zid
        self._fill_set(z['dane'].get('czesci', {}), z['dane'].get('meta', {}).get('rodzaj', 'msza'),
                       z['dane'].get('uwagi') or {})
        self._apply_meta(z['dane'].get('meta', {}))
        motyw = z['dane'].get('meta', {}).get('motyw', '')
        self.settings.setValue("setlist_msza_motyw", motyw)
        self.refresh_mass_combo()
        self.save_set()

    def delete_saved_set(self):
        zid = self.set_combo.currentData()
        if not zid or QMessageBox.question(self, APP_NAME, f"Usunąć z bazy zapisany zestaw „{self.set_combo.currentText()}”?") \
                != QMessageBox.Yes:
            return
        self.db.delete_set(zid)
        self.current_set_id = None
        self.refresh_set_combo()
        self.save_set()

    def _fill_set(self, data, kind=None, notes=None):
        if kind:
            self.setlist.kind = None                  # wymuś przebudowę
            self.setlist.set_kind(kind)
        self.setlist.reset_parts()
        notes = notes or {}
        names = [n for n, _ in self.setlist.part_list()]
        for part in names + [p for p in data if p not in names]:
            nl = notes.get(part) or []
            for j, sid in enumerate(data.get(part, [])):
                nj = nl[j] if j < len(nl) else None
                if sid == TEXT_SID:                       # fragment tekstowy
                    if nj and nj.get('fragment'):
                        self.setlist.add_song(part, TEXT_SID, frag_label(nj['fragment']), nj)
                    continue
                song = self.db.get(sid)
                if song:
                    self.setlist.add_song(part, sid, song['title'], nj)

    def restore_set(self):
        self.setlist.reset_parts()
        try:
            data = json.loads(self.settings.value("setlist_msza", "") or "null")
        except Exception:
            data = None
        if not isinstance(data, dict):                        # zestaw z wersji < 8.6: zwykła lista
            try:
                ids = json.loads(self.settings.value("setlist", "[]"))
            except Exception:
                ids = []
            data = {}
            for sid in ids:
                song = self.db.get(sid)
                if song:
                    data.setdefault(guess_mass_part(song) or "Przed mszą", []).append(sid)
        try:
            meta = json.loads(self.settings.value("setlist_meta", "") or "{}")
        except Exception:
            meta = {}
        try:
            notes = json.loads(self.settings.value("setlist_uwagi", "") or "{}")
        except Exception:
            notes = {}
        self._fill_set(data, meta.get('rodzaj', 'msza'), notes if isinstance(notes, dict) else {})
        self.refresh_mass_combo()
        self.current_set_id = meta.get('zid')
        if self.current_set_id and not self.db.get_set(self.current_set_id):
            self.current_set_id = None
        self._apply_meta(meta)
        self.refresh_set_combo()

    def ordinary_cycles(self):
        """{nazwa mszy: {część: (id, tytuł)}} – z tagów pieśni rozpoznanych jako części stałe."""
        cycles = {}
        for r in self.db.search(""):
            song = {'title': r['title'], 'tagi': r['tagi'] or '', 'kategoria': r['kategoria'] or ''}
            part = guess_mass_part(song)
            if part not in ORDINARY:
                continue
            for t in (x.strip() for x in song['tagi'].split(',')):
                if t and fold(t) not in PART_TAGS | {fold(x) for x in DEFAULT_TAGS} | {'czesci stale', 'czesci stale mszy'}:
                    name = t[:1].upper() + t[1:]
                    head = r['title'][:len(t)]
                    if fold(head) == fold(t):               # pisownia z tytułu: „Msza Rycerska – Kyrie”
                        name = head
                    key = next((k for k in cycles if fold(k) == fold(name)), None)
                    if key is None:
                        key = name
                    elif key != name and name != name[:1] + name[1:].lower():
                        cycles[name] = cycles.pop(key)       # wolę pisownię z wielkimi literami z tytułu
                        key = name
                    cycles.setdefault(key, {}).setdefault(part, (r['id'], r['title']))
        return cycles

    def refresh_mass_combo(self):
        keep = self.settings.value("setlist_msza_motyw", "") or ""
        self.mass_combo.blockSignals(True)
        self.mass_combo.clear()
        cycles = self.ordinary_cycles()
        self.mass_combo.addItem("(wybierz mszę – uzupełni Kyrie, Gloria, Sanctus, Agnus Dei)" if cycles
                                else "(brak – oznacz części stałe tagiem z nazwą mszy)", "")
        for name in sorted(cycles, key=fold):
            have = ", ".join(p for p in ORDINARY if p in cycles[name])
            self.mass_combo.addItem(f"{name}  ({have})", name)
        i = next((j for j in range(self.mass_combo.count())
                  if (self.mass_combo.itemData(j) or "").lower() == keep.lower()), 0)
        self.mass_combo.setCurrentIndex(max(0, i))
        self.mass_combo.blockSignals(False)

    def fill_ordinary(self, *_):
        if self.set_kind() != 'msza':
            return
        name = self.mass_combo.currentData()
        if not name:
            return
        cyc = next((v for k, v in self.ordinary_cycles().items() if k.lower() == name.lower()), {})
        for part in ORDINARY:
            if part in cyc:
                sid, title = cyc[part]
                self.setlist.add_song(part, sid, title)
        missing = [p for p in ORDINARY if p not in cyc]
        self.statusBar().showMessage(f"Części stałe: {name}" +
                                     (f" – brak w bazie: {', '.join(missing)}" if missing else ""), 8000)
        self.save_set()

    # ---- liturgia dnia
    def _go_liturgy(self):
        """Kafel „Liturgia z dnia”: dzisiejsza liturgia i propozycje pieśni (dodawanie do bieżącego zestawu)."""
        import datetime as _dt
        import modul_liturgia as ml
        d = _dt.date.today()
        try:
            okres = ml.okres_liturgiczny(d).get('okres')
        except Exception:
            okres = self.m_okres.currentText()

        def songs():
            return [self.db.get(r['id']) for r in self.db.search("")]

        def add(part, sid):
            song = self.db.get(sid)
            if not song:
                return
            if self.set_kind() != 'msza':
                QMessageBox.information(self, APP_NAME, "Bieżący zestaw nie jest Mszą – pieśń można dodać w „Zestawie na Mszę”.")
                return
            self.setlist.add_song(part, sid, song['title'])
            self.save_set()
            self.statusBar().showMessage(f"Dodano do zestawu ({part}): {song['title']}", 5000)

        def open_song(sid):
            if sid and self._ensure_open(sid):
                self.views.setCurrentIndex(self.V_ADV)

        dlg = ml.LiturgyDialog(d, self.db, songs, okres or self.m_okres.currentText(), [p for p, _ in MASS_PARTS],
                               add, open_song, self)
        dlg.show()

    def open_liturgy(self):
        import modul_liturgia as ml
        if self.set_kind() != 'msza':
            return
        d = self.m_date.date().toPython()

        def songs():
            return [self.db.get(r['id']) for r in self.db.search("")]

        def add(part, sid):
            song = self.db.get(sid)
            if song:
                self.setlist.add_song(part, sid, song['title'])
                self.save_set()
                self.statusBar().showMessage(f"Dodano do zestawu ({part}): {song['title']}", 5000)

        dlg = ml.LiturgyDialog(d, self.db, songs, self.m_okres.currentText(), [p for p, _ in MASS_PARTS],
                               add, lambda sid: sid and self.open_song(sid), self)
        dlg.finished.connect(lambda *_: (self._update_day_info(), self.save_set()))
        dlg.show()

    def export_song_blind(self):
        self.export_song_package(blind=True)

    def export_song_package(self, blind=False):
        song = self.editor_song()
        if not (song.get('refren') or song.get('zwrotki_raw')):
            QMessageBox.information(self, APP_NAME, "Pieśń nie ma tekstu.")
            return
        self.export_package(single=song, blind=blind)

    def export_blind(self):
        self.export_package(blind=True)

    def song_midi(self, song):
        """MIDI pieśni: dołączony plik MIDI albo przeliczony z nut MuseScore/MusicXML."""
        sid = song.get('id')
        if not sid:
            return None
        atts = list(self.db.attachments(sid))
        arr = self.song_arrangement(sid, song.get('_uwagi'))[0]
        if arr:                                            # najpierw pliki wybranej / preferowanej aranżacji
            atts.sort(key=lambda a: os.path.splitext(a['name'])[0] != arr)
            first = next((a for a in atts if os.path.splitext(a['name'])[0] == arr and
                          a['name'].lower().endswith(SCORE_EXT)), None)
            if first:                                      # nuty aranżacji mają pierwszeństwo przed cudzym MIDI
                full = self.db.attachment(first['id'])
                try:
                    mid = self._derived_now(full['id'], full['name'], full['data'])[1]
                except Exception:
                    mid = None
                if mid:
                    return mid
        for a in atts:
            if a['name'].lower().endswith(('.mid', '.midi', '.kar')):
                return self.db.attachment(a['id'])['data']
        for a in atts:
            if a['name'].lower().endswith(SCORE_EXT):
                full = self.db.attachment(a['id'])
                try:
                    mid = self._derived_now(full['id'], full['name'], full['data'])[1]
                except Exception:
                    mid = None
                if mid:
                    return mid
        return None

    def song_scores_pdf(self, song, sketch=False):
        """PDF-y nut pieśni: dołączone PDF albo przeliczone z MuseScore/MusicXML → [(nazwa, bajty)].
        sketch – z dorysowanym szkicem (✏️ Szkic) tych nut, jeśli jest."""
        out = []
        if not song.get('id'):
            return out
        sk_all = self.sketch._load(song['id']) if sketch and getattr(self, 'sketch', None) else {}

        def with_sk(att_name, pdf):
            if not sk_all.get(att_name):
                return pdf
            try:
                import modul_szkic
                return modul_szkic.pdf_with_sketch(bytes(pdf), sk_all[att_name])
            except Exception as e:
                print("Szkic w PDF:", e)
                return pdf
        for a in self.db.attachments(song['id']):
            low = a['name'].lower()
            if low.endswith('.pdf'):
                out.append((a['name'], with_sk(a['name'], self.db.attachment(a['id'])['data'])))
            elif low.endswith(SCORE_EXT):
                full = self.db.attachment(a['id'])
                try:
                    pdf = self._derived_now(full['id'], full['name'], full['data'])[0]
                except Exception:
                    pdf = None
                if pdf:
                    out.append((os.path.splitext(a['name'])[0] + ".pdf", with_sk(a['name'], pdf)))
        return out

    # ---------------- głosy w nagraniach do nauki
    VOICE_NAMES_MODES = [('proba', "nadane w zakładce Próba (domyślnie)"), ('midi', "z pliku MIDI / MuseScore")]
    VOICE_FALLBACK = [(True, "nagraj zastępstwo (tenor → bas, bas → tenor, alt i sopran → melodia)"),
                      (False, "pomiń brakujący głos")]

    def voices_overview(self, songs, sel="SATB", names='proba', fallback=True):
        """[(tytuł, opis głosów z modul_audio.describe_song albo None, błąd)] – które pieśni mają które głosy."""
        import modul_audio
        out = []
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for sg in songs:
                try:
                    mid = self.song_midi(sg)
                    if not mid:
                        out.append((sg.get('title', ''), None, _ui("brak nut MuseScore / MIDI")))
                        continue
                    out.append((sg.get('title', ''), modul_audio.describe_song(bytes(mid), sel, names, self.settings,
                                                                               fallback), ""))
                except Exception as e:
                    out.append((sg.get('title', ''), None, str(e)))
                QApplication.processEvents()
        finally:
            QApplication.restoreOverrideCursor()
        return out

    def voices_overview_text(self, ov):
        lines = [_ui("Głosy w nagraniach do nauki"), ""]
        for title, d, err in ov:
            lines.append(title)
            if d is None:
                lines.append("   " + _ui("bez nagrań") + f": {err}")
            else:
                for r, kind, txt in d['opis']:
                    mark = {'jest': "✔", 'zastępstwo': "↪", 'brak': "–"}[kind]
                    lines.append(f"   {mark} {r}: {txt}" if kind != 'jest' or len(d['opis']) > 1 else f"   ✔ {txt}")
                if d['pliki']:
                    lines.append("   " + _ui("pliki") + ": " + ", ".join(d['pliki']))
            lines.append("")
        return "\n".join(lines)

    def show_voices_overview(self, parent, songs, sel, names, fallback):
        from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView
        ov = self.voices_overview(songs, sel, names, fallback)
        d = QDialog(parent)
        d.setWindowTitle(_ui("Głosy w pieśniach"))
        lay = QVBoxLayout(d)
        info = QLabel(_ui("✔ – pieśń ma ten głos;  ↪ – nie ma, w nagraniu będzie zastępstwo;  – – brak nagrania tego głosu. "
                          "Nazwy głosów: ") + dict(self.VOICE_NAMES_MODES)[names])
        info.setWordWrap(True)
        lay.addWidget(info)
        t = QTableWidget(len(ov), 6)
        t.setHorizontalHeaderLabels([_ui("Pieśń"), "S", "A", "T", "B", _ui("Głosy w nutach")])
        for row, (title, dd, err) in enumerate(ov):
            t.setItem(row, 0, QTableWidgetItem(title))
            if dd is None:
                it = QTableWidgetItem("⚠ " + err)
                it.setForeground(QColor("#B05000"))
                t.setItem(row, 5, it)
                continue
            by = {r: (kind, txt) for r, kind, txt in dd['opis']}
            uni = len(dd['opis']) == 1
            for c, r in enumerate("SATB", 1):
                kind, txt = ('jest', _ui("melodia (unisono)")) if uni else by.get(r, ('brak', ""))
                it = QTableWidgetItem({'jest': "✔", 'zastępstwo': "↪", 'brak': "–"}[kind] +
                                      (" " + txt if kind != 'jest' or uni else ""))
                it.setToolTip(txt)
                if kind == 'zastępstwo':
                    it.setForeground(QColor("#3C6DBA"))
                elif kind == 'brak':
                    it.setForeground(QColor("#A02020"))
                t.setItem(row, c, it)
            t.setItem(row, 5, QTableWidgetItem(", ".join(dd['glosy'])))
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        lay.addWidget(t, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.resize(1000, 520)
        d.exec()

    def _voice_opts_rows(self, form, val, songs_fn, sel_fn, key_prefix):
        """Wspólne pola: nazwy głosów, zastępstwa, przegląd głosów. → (combo nazw, combo zastępstw)."""
        c_names = QComboBox()
        for k_, lab_ in self.VOICE_NAMES_MODES:
            c_names.addItem(lab_, k_)
        c_names.setCurrentIndex(max(0, c_names.findData(val(f"{key_prefix}names", "proba"))))
        c_names.setToolTip("Jak nazywać pliki głosów: nazwy nadane w „Próbie” (✎ przy mikserze) albo nazwy ścieżek z pliku")
        c_fb = QComboBox()
        for k_, lab_ in self.VOICE_FALLBACK:
            c_fb.addItem(lab_, k_)
        c_fb.setCurrentIndex(0 if val(f"{key_prefix}fallback", True) else 1)
        row = QHBoxLayout()
        row.addWidget(c_names, 1)
        b = QPushButton("🔍 Głosy w pieśniach…")
        b.setToolTip("Które pieśni mają które głosy, gdzie ich nie ma i co będzie w zamian")
        b.clicked.connect(lambda: self.show_voices_overview(form.parentWidget(), songs_fn(), sel_fn(),
                                                            c_names.currentData(), c_fb.currentData()))
        row.addWidget(b)
        form.addRow("Nazwy głosów:", row)
        form.addRow("Gdy pieśń nie ma głosu:", c_fb)
        return c_names, c_fb

    def learn_export(self):
        """Uproszczone okno: materiały do nauki pieśni dla scholi i chóru (zestaw albo jedna pieśń)."""
        import modul_audio
        st = self.settings
        val = lambda k, d: st.value(f"learn_{k}", d, type=type(d))
        dlg = QDialog(self)
        dlg.setWindowTitle("Eksport materiałów do nauki pieśni")
        lay = QVBoxLayout(dlg)
        n_set = len(self.set_entries())
        g0 = QGroupBox("Co?")
        f0 = QVBoxLayout(g0)
        r_set = QRadioButton(f"Bieżący zestaw ({n_set} pieśni)")
        r_one = QRadioButton("Jedna pieśń:")
        b_pick = QPushButton("Wybierz pieśń…")
        chosen = {'song': None}
        cur = self.song if self.song and self.song.get('id') else None
        if cur:
            chosen['song'] = cur
            b_pick.setText(cur.get('title', '') or "Wybierz pieśń…")
        r_set.setEnabled(n_set > 0)
        (r_set if n_set else r_one).setChecked(True)
        row = QHBoxLayout()
        row.addWidget(r_one)
        row.addWidget(b_pick, 1)
        f0.addWidget(r_set)
        f0.addLayout(row)
        lay.addWidget(g0)

        def pick():
            d = QDialog(dlg)
            d.setWindowTitle("Wybierz pieśń")
            dl = QVBoxLayout(d)
            q = QLineEdit()
            q.setPlaceholderText("Szukaj: tytuł albo słowa pieśni…")
            lst = QListWidget()
            dl.addWidget(q)
            dl.addWidget(lst, 1)

            def fill():
                lst.clear()
                for r in self.db.search(q.text())[:500]:
                    it = QListWidgetItem(r['title'] + (f"   · {r['spiewnik']}" if r['spiewnik'] else ""))
                    it.setData(Qt.UserRole, r['id'])
                    lst.addItem(it)
                if lst.count():
                    lst.setCurrentRow(0)
            q.textChanged.connect(fill)
            fill()
            bb_ = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb_.accepted.connect(d.accept)
            bb_.rejected.connect(d.reject)
            lst.itemDoubleClicked.connect(lambda _: d.accept())
            dl.addWidget(bb_)
            d.resize(480, 560)
            if d.exec() and lst.currentItem():
                song = self.db.get(lst.currentItem().data(Qt.UserRole))
                if song:
                    chosen['song'] = song
                    b_pick.setText(song['title'])
                    r_one.setChecked(True)
        b_pick.clicked.connect(pick)

        g1 = QGroupBox("Śpiewnik i nuty")
        f1 = QVBoxLayout(g1)
        c_pdf = QCheckBox("📕 Śpiewnik PDF – teksty i nuty w jednym pliku, ze spisem treści (do druku)")
        c_html = QCheckBox("📱 Śpiewnik na telefon i tablet (offline HTML – nuty, akordy z transpozycją, uwagi)")
        c_sc = QCheckBox("🎼 Nuty PDF osobno dla każdej pieśni")
        c_docx = QCheckBox("📄 Teksty do edycji (DOCX)")
        c_scb = QCheckBox("w śpiewnikach także nuty")
        for cb, k, d in ((c_pdf, "pdf", True), (c_html, "html", True), (c_sc, "sc", False), (c_docx, "docx", False),
                         (c_scb, "scb", True)):
            cb.setChecked(val(k, d))
        c_scb.setStyleSheet("margin-left: 24px;")
        for cb in (c_pdf, c_html, c_scb, c_sc, c_docx):
            f1.addWidget(cb)
        c_scb.setEnabled(c_pdf.isChecked() or c_html.isChecked())
        for cb in (c_pdf, c_html):
            cb.toggled.connect(lambda *_: c_scb.setEnabled(c_pdf.isChecked() or c_html.isChecked()))
        lay.addWidget(g1)

        g2 = QGroupBox("Nagrania MP3 do nauki głosów")
        f2 = QFormLayout(g2)
        c_audio = QCheckBox("Twórz nagrania z nut (MuseScore, MusicXML, MIDI)")
        c_audio.setChecked(val("audio", True))
        f2.addRow(c_audio)
        rv = QHBoxLayout()
        vcb = {}
        for role, label in (('S', "Sopran"), ('A', "Alt"), ('T', "Tenor"), ('B', "Bas")):
            cb = QCheckBox(label)
            cb.setChecked(role in val("voices", "SATB"))
            vcb[role] = cb
            rv.addWidget(cb)
        rv.addStretch(1)
        f2.addRow("Głosy:", rv)
        rw = QHBoxLayout()
        var = {}
        for key, label in (('full', "całość"), ('bg', "głos z podkładem"), ('solo', "sam głos")):
            cb = QCheckBox(label)
            cb.setChecked(key in val("variants", "full,bg").split(','))
            var[key] = cb
            rw.addWidget(cb)
        rw.addStretch(1)
        f2.addRow("Warianty:", rw)
        l_names, l_fb = self._voice_opts_rows(
            f2, val, lambda: ([chosen['song']] if r_one.isChecked() and chosen['song'] else
                              [s_ for s_ in self.set_songs()] if r_set.isChecked() else []),
            lambda: "".join(r for r, cb in vcb.items() if cb.isChecked()), "")
        c_slow = QCheckBox("także wolniej (75%) – do pierwszej nauki")
        c_slow.setChecked(val("slow", False))
        f2.addRow(c_slow)
        c_rec = QCheckBox("dołączone nagrania pieśni (np. z próby)")
        c_rec.setChecked(val("rec", True))
        f2.addRow(c_rec)
        aw = list(vcb.values()) + list(var.values()) + [c_slow, l_names, l_fb]
        for w_ in aw:
            w_.setEnabled(c_audio.isChecked())
        c_audio.toggled.connect(lambda on: [w_.setEnabled(on) for w_ in aw])
        if not modul_audio.soundfont():
            warn = QLabel("⚠ Brak SoundFontu – nagrania zabrzmią prostym tonem.")
            warn.setStyleSheet("color: #b05000;")
            f2.addRow(warn)
        lay.addWidget(g2)

        c_acc = QCheckBox("♿ Wersja dla niewidomych i słabowidzących (teksty DOCX i TXT z nagłówkami, duża czcionka)")
        c_acc.setChecked(val("acc", False))
        lay.addWidget(c_acc)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Wybierz folder i zapisz…")
        b_more = bb.addButton("⚙ Więcej opcji…", QDialogButtonBox.ResetRole)
        more = {'on': False}
        b_more.clicked.connect(lambda: (more.update(on=True), dlg.accept()))
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if not dlg.exec():
            return
        for k, v in (("pdf", c_pdf.isChecked()), ("html", c_html.isChecked()), ("sc", c_sc.isChecked()),
                     ("docx", c_docx.isChecked()), ("scb", c_scb.isChecked()), ("audio", c_audio.isChecked()),
                     ("voices", "".join(r for r, cb in vcb.items() if cb.isChecked())),
                     ("variants", ",".join(k for k, cb in var.items() if cb.isChecked())),
                     ("slow", c_slow.isChecked()), ("rec", c_rec.isChecked()), ("acc", c_acc.isChecked()),
                     ("names", l_names.currentData()), ("fallback", l_fb.currentData())):
            st.setValue(f"learn_{k}", v)
        single = None
        if r_one.isChecked():
            single = chosen['song']
            if not single:
                QMessageBox.information(self, APP_NAME, "Wybierz pieśń.")
                return
        if more['on']:
            self.export_package(single=single, blind=c_acc.isChecked())
            return
        texts = (['docx', 'txt'] if c_acc.isChecked() else []) + (['docx'] if c_docx.isChecked() else [])
        preset = {'acc': c_acc.isChecked(), 'texts': set(texts), 'scores': c_sc.isChecked(),
                  'recordings': c_rec.isChecked(), 'audio': c_audio.isChecked(),
                  'voices': "".join(r for r, cb in vcb.items() if cb.isChecked()),
                  'variants': [k for k, cb in var.items() if cb.isChecked()], 'slow': c_slow.isChecked(),
                  'names': l_names.currentData(), 'fallback': l_fb.currentData()}
        self.export_package(single=single, blind=c_acc.isChecked(), preset=preset,
                            extras={'pdf_book': c_pdf.isChecked(), 'html_book': c_html.isChecked(),
                                    'book_scores': c_scb.isChecked()})

    def export_package(self, single=None, blind=False, preset=None, extras=None):
        """Eksport materiałów zestawu albo pieśni do jednego folderu: teksty (DOCX/TXT/HTML), slajdy (PDF/PPTX),
        nuty (PDF), nagrania do nauki (MP3: całość i wybrane głosy). „Dla niewidomych” to wariant tekstów."""
        import modul_audio
        if single:
            entries, lit = [(None, single)], None
        else:
            entries = [(s['_czesc'], s) for s in self.set_songs(with_text=True)]
            lit = self.db.get_liturgy(self.mass_meta()['data']) if self.set_kind() == 'msza' else None
        if not entries and not lit:
            QMessageBox.information(self, APP_NAME, "Zestaw jest pusty.")
            return
        st = self.settings
        pre = "blindpkg" if blind else "pkg"
        val = lambda k, d: st.value(f"{pre}_{k}", d, type=type(d))
        dlg = QDialog(self)
        dlg.setWindowTitle(("Eksport dla niewidomych – " if blind else "Eksport materiałów – ") +
                           (f"„{single.get('title', '')}”" if single else "zestaw"))
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Wszystkie wybrane pliki trafią do jednego nowego folderu."))
        acc = QCheckBox("♿ Wersja dla niewidomych i słabowidzących (teksty z nagłówkami, bez obrazków, większa czcionka)")
        acc.setChecked(blind or val("acc", False))
        lay.addWidget(acc)

        gt = QGroupBox("Teksty")
        ft = QFormLayout(gt)
        row = QHBoxLayout()
        fmts = {}
        for key, label, d in (('docx', "DOCX", True), ('txt', "TXT", blind), ('html', "HTML", False)):
            cb = QCheckBox(label)
            cb.setChecked(val(f"t_{key}", d))
            fmts[key] = cb
            row.addWidget(cb)
        row.addStretch(1)
        ft.addRow("Formaty:", row)
        mode = QComboBox()
        mode.addItem("Pełne teksty liturgii", 'full')
        mode.addItem("Skrócone (początki czytań)", 'short')
        mode.addItem("Tylko pieśni", 'none')
        mode.setCurrentIndex(0 if lit else 2)
        if not single and self.set_kind() == 'msza':
            ft.addRow("Liturgia dnia:", mode)
        size = QSpinBox()
        size.setRange(10, 36)
        size.setSuffix(" pt")
        size.setValue(val("pt", 18 if blind else 13))
        ft.addRow("Czcionka:", size)
        lay.addWidget(gt)

        gs = QGroupBox("Slajdy i nuty")
        fs = QFormLayout(gs)
        row2 = QHBoxLayout()
        sl_pdf = QCheckBox("slajdy PDF")
        sl_pdf.setChecked(val("s_pdf", not blind))
        sl_pptx = QCheckBox("slajdy PPTX")
        sl_pptx.setChecked(val("s_pptx", False))
        row2.addWidget(sl_pdf)
        row2.addWidget(sl_pptx)
        row2.addStretch(1)
        fs.addRow("Slajdy:", row2)
        row3 = QHBoxLayout()
        sc = QCheckBox("nuty PDF (dołączone i z MuseScore)")
        sc.setChecked(val("n_pdf", not blind))
        sc_one = QCheckBox("także w jednym pliku")
        sc_one.setChecked(val("n_one", True))
        rec = QCheckBox("dołączone nagrania (mp3…)")
        rec.setChecked(val("n_rec", False))
        for w_ in (sc, sc_one, rec):
            row3.addWidget(w_)
        row3.addStretch(1)
        fs.addRow("Nuty:", row3)
        lay.addWidget(gs)

        ga = QGroupBox("Nagrania do nauki z nut (MIDI / MuseScore)")
        ga.setCheckable(True)
        ga.setChecked(val("audio", blind))
        al = QFormLayout(ga)
        rv = QHBoxLayout()
        vcb = {}
        for role, label in (('S', "Sopran"), ('A', "Alt"), ('T', "Tenor"), ('B', "Bas"), ('X', "inne")):
            cb = QCheckBox(label)
            cb.setChecked(role in val("a_voices", "SATB"))
            vcb[role] = cb
            rv.addWidget(cb)
        rv.addStretch(1)
        al.addRow("Głosy:", rv)
        rw = QHBoxLayout()
        var = {}
        for key, label, d in (('full', "całość", True), ('bg', "głos z podkładem", True), ('solo', "sam głos", False)):
            cb = QCheckBox(label)
            cb.setChecked(key in val("a_var", "full,bg").split(','))
            var[key] = cb
            rw.addWidget(cb)
        rw.addStretch(1)
        al.addRow("Warianty:", rw)
        p_names, p_fb = self._voice_opts_rows(al, val, lambda: [s_ for _, s_ in entries if s_.get('id')],
                                              lambda: "".join(r for r, cb in vcb.items() if cb.isChecked()), "a_")
        rt = QHBoxLayout()
        t_norm = QCheckBox("tempo z nut")
        t_norm.setChecked(val("a_tn", True))
        t_slow = QCheckBox("wolniej:")
        t_slow.setChecked(val("a_ts", False))
        slow = QSpinBox()
        slow.setRange(50, 95)
        slow.setSuffix(" %")
        slow.setValue(val("a_slow", 75))
        for w_ in (t_norm, t_slow, slow):
            rt.addWidget(w_)
        rt.addStretch(1)
        al.addRow("Tempo:", rt)
        bg = QSpinBox()
        bg.setRange(5, 80)
        bg.setSuffix(" %")
        bg.setValue(val("a_bg", 22))
        al.addRow("Głośność podkładu:", bg)
        vin = QComboBox()
        for key, label in (('sf:0:52', "Chór „aa”"), ('sf:0:53', "Chór „uu”"), ('sf:0:0', "Fortepian"),
                           ('sf:0:19', "Organy"), ('sf:0:73', "Flet")):
            vin.addItem(label, key)
        vin.setCurrentIndex(max(0, vin.findData(val("a_vin", 'sf:0:52'))))
        al.addRow("Brzmienie głosów:", vin)
        bin_ = QComboBox()
        for key, label in (('sf:0:19', "Organy kościelne"), ('sf:0:20', "Fisharmonia"), ('sf:0:48', "Smyczki"),
                           ('', "To samo co głosy")):
            bin_.addItem(label, key)
        bin_.setCurrentIndex(max(0, bin_.findData(val("a_bin", 'sf:0:19'))))
        al.addRow("Brzmienie podkładu:", bin_)
        afmt = QComboBox()
        for f in modul_audio.audio_formats():
            afmt.addItem(f.upper(), f)
        al.addRow("Format:", afmt)
        with_notes = [e for e in entries if e[1].get('id') and any(
            a['name'].lower().endswith(('.mid', '.midi', '.kar') + SCORE_EXT) for a in self.db.attachments(e[1]['id']))]
        est = QLabel()
        est.setWordWrap(True)
        al.addRow(est)
        lay.addWidget(ga)

        def update_estimate(*_):
            nv = sum(1 for cb in vcb.values() if cb.isChecked())
            vs = {k for k, cb in var.items() if cb.isChecked()}
            tempos = ([1.0] if t_norm.isChecked() else []) + ([slow.value() / 100] if t_slow.isChecked() else [])
            per = modul_audio.count_files(nv, vs, tempos)
            n = per * len(with_notes)
            warn = "  ⚠ dużo plików – ogranicz głosy lub warianty" if n > 40 else ""
            est.setText(f"Nuty ma {len(with_notes)} z {len(entries)} utworów → powstanie ok. {n} plików "
                        f"({per} na utwór).{warn}" + ("" if modul_audio.soundfont() else
                                                      "  ⚠ Brak SoundFontu – zabrzmi prosty ton."))
            est.setStyleSheet("color: #b05000;" if warn else "color: gray;")
        for w_ in list(vcb.values()) + list(var.values()) + [t_norm, t_slow]:
            w_.toggled.connect(update_estimate)
        slow.valueChanged.connect(update_estimate)
        update_estimate()
        if not with_notes:
            ga.setChecked(False)
            ga.setEnabled(False)

        def acc_changed(on):
            if on:
                fmts['docx'].setChecked(True)
                fmts['txt'].setChecked(True)
                size.setValue(max(size.value(), 18))
        acc.toggled.connect(acc_changed)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Wybierz folder i zapisz…")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if preset is not None:                  # uproszczone okno „Materiały do nauki pieśni” – bez tego okna
            acc.setChecked(preset.get('acc', False))
            for k, cb in fmts.items():
                cb.setChecked(k in preset.get('texts', ()))
            if preset.get('acc'):
                size.setValue(18)
            mode.setCurrentIndex(mode.findData('none'))
            sl_pdf.setChecked(False)
            sl_pptx.setChecked(False)
            sc.setChecked(preset.get('scores', False))
            sc_one.setChecked(True)
            rec.setChecked(preset.get('recordings', False))
            ga.setChecked(bool(preset.get('audio')) and ga.isEnabled())
            for r, cb in vcb.items():
                cb.setChecked(r in preset.get('voices', "SATB"))
            for k, cb in var.items():
                cb.setChecked(k in preset.get('variants', ('full', 'bg')))
            t_norm.setChecked(True)
            t_slow.setChecked(preset.get('slow', False))
            p_names.setCurrentIndex(max(0, p_names.findData(preset.get('names', 'proba'))))
            p_fb.setCurrentIndex(0 if preset.get('fallback', True) else 1)
        elif not dlg.exec():
            return
        extras = extras or {}
        # zapamiętaj wybór
        for k, cb in (fmts.items() if preset is None else ()):
            st.setValue(f"{pre}_t_{k}", cb.isChecked())
        for k, v in (("acc", acc.isChecked()), ("pt", size.value()), ("s_pdf", sl_pdf.isChecked()),
                     ("s_pptx", sl_pptx.isChecked()), ("n_pdf", sc.isChecked()), ("n_one", sc_one.isChecked()),
                     ("n_rec", rec.isChecked()), ("audio", ga.isChecked()),
                     ("a_voices", "".join(r for r, cb in vcb.items() if cb.isChecked())),
                     ("a_var", ",".join(k for k, cb in var.items() if cb.isChecked())), ("a_tn", t_norm.isChecked()),
                     ("a_ts", t_slow.isChecked()), ("a_slow", slow.value()), ("a_bg", bg.value()),
                     ("a_vin", vin.currentData()), ("a_bin", bin_.currentData()),
                     ("a_names", p_names.currentData()), ("a_fallback", p_fb.currentData())):
            if preset is None:
                st.setValue(f"{pre}_{k}", v)
        chosen = [k for k, cb in fmts.items() if cb.isChecked()]
        tempos = ([1.0] if t_norm.isChecked() else []) + ([slow.value() / 100] if t_slow.isChecked() else [])
        audio = ga.isChecked() and ga.isEnabled() and tempos and (
            var['full'].isChecked() or (any(cb.isChecked() for cb in vcb.values()) and
                                        (var['bg'].isChecked() or var['solo'].isChecked())))
        if not (chosen or audio or sl_pdf.isChecked() or sl_pptx.isChecked() or sc.isChecked() or rec.isChecked()
                or extras.get('pdf_book') or extras.get('html_book')):
            QMessageBox.information(self, APP_NAME, "Nie wybrano niczego do zapisania.")
            return
        m = self.mass_meta()
        if single:
            base = single.get('title') or 'Pieśń'
        elif m['rodzaj'] != 'msza':
            base = f"{m['nazwa'] or 'Zestaw'} {m['data']}"
        else:
            base = f"Msza {m['data']} {m['godzina'].replace(':', '.')}"
        if acc.isChecked():
            base += " – dla niewidomych"
        base = modul_audio._safe(base.replace(':', '.'))
        parent = QFileDialog.getExistingDirectory(self, "Folder, w którym powstanie folder z materiałami",
                                                  st.value("export_dir", os.path.expanduser("~")))
        if not parent:
            return
        st.setValue("export_dir", parent)
        out = os.path.join(parent, base)
        k = 2
        while os.path.exists(out):
            out = os.path.join(parent, base + f" ({k})")
            k += 1
        os.makedirs(out)
        errors, written = [], []
        if not single and any(s_.get('_uwagi') or s_.get('_fragment') for _, s_ in entries):
            try:
                pth = os.path.join(out, "00 Plan występu.html")
                with open(pth, "w", encoding="utf-8") as f:
                    f.write(self.plan_html([s_ for _, s_ in entries]))
                written.append(pth)
            except Exception as e:
                errors.append(f"plan: {e}")
        labels = [f"{n + 1:02d} " + (f"{part} – " if part and part != FREE_PART else "") +
                  (frag_title(song['_fragment']) if song.get('_fragment') else song.get('title', ''))
                  for n, (part, song) in enumerate(entries)] if len(entries) > 1 else [entries[0][1].get('title', '')]
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog("Przygotowuję materiały…", "Przerwij", 0, 100 * (len(entries) + 2), self)
        pd.setWindowTitle("Eksport materiałów")
        pd.setMinimumDuration(0)
        step = [0]

        def tick(label, inc=100):
            step[0] += inc
            pd.setValue(min(pd.maximum(), step[0]))
            pd.setLabelText(label)
            QApplication.processEvents()
            return not pd.wasCanceled()
        # nuty PDF i dołączone nagrania
        all_pdfs = []
        if sc.isChecked() or rec.isChecked():
            for (part, song), label in zip(entries, labels):
                if not tick(f"Nuty: {song.get('title', '')}", 0):
                    break
                if sc.isChecked():
                    for j, (name, data) in enumerate(self.song_scores_pdf(song)):
                        path = os.path.join(out, "nuty", f"{modul_audio._safe(label)} – nuty" + (f" {j + 1}" if j else "") + ".pdf")
                        os.makedirs(os.path.dirname(path), exist_ok=True)
                        with open(path, 'wb') as f:
                            f.write(data)
                        written.append(path)
                        all_pdfs.append(path)
                    extra = texts_html(song)              # tekst dnia do melodii / fragment – zaraz po nutach
                    if extra:
                        path = os.path.join(out, "nuty", f"{modul_audio._safe(label)} – tekst.pdf")
                        os.makedirs(os.path.dirname(path), exist_ok=True)
                        with open(path, 'wb') as f:
                            f.write(html_pdf(extra, song.get('title', ''), 18 if acc.isChecked() else 13))
                        written.append(path)
                        all_pdfs.append(path)
                if rec.isChecked() and song.get('id'):
                    for a in self.db.attachments(song['id']):
                        if a['kind'] == 'Nagranie':
                            path = os.path.join(out, "nagrania", f"{modul_audio._safe(label)} – {a['name']}")
                            os.makedirs(os.path.dirname(path), exist_ok=True)
                            with open(path, 'wb') as f:
                                f.write(self.db.attachment(a['id'])['data'])
                            written.append(path)
                                
            if sc.isChecked() and sc_one.isChecked() and len(all_pdfs) > 1:
                try:
                    from pypdf import PdfWriter
                    wr = PdfWriter()
                    for pth in all_pdfs:
                        wr.append(pth)
                    one = os.path.join(out, f"{base} – nuty.pdf")
                    with open(one, 'wb') as f:
                        wr.write(f)
                    written.append(one)
                except Exception as e:
                    errors.append(f"łączenie nut: {e}")
        # nagrania do nauki
        if audio:
            opts = {'voices_sel': "".join(r for r, cb in vcb.items() if cb.isChecked()),
                    'variants': [k for k, cb in var.items() if cb.isChecked()], 'tempos': tempos,
                    'bg': bg.value() / 100, 'voice_instr': vin.currentData(), 'bg_instr': bin_.currentData(),
                    'format': afmt.currentData(), 'names': p_names.currentData(), 'fallback': p_fb.currentData(),
                    'settings': self.settings}
            adir = os.path.join(out, "nagrania")
            try:                                          # które pieśni mają które głosy i co jest w zamian
                ov = self.voices_overview([s_ for e_, s_ in entries if (e_, s_) in with_notes], opts['voices_sel'],
                                          opts['names'], opts['fallback'])
                pth = os.path.join(out, "00 Głosy w nagraniach.txt")
                with open(pth, "w", encoding="utf-8") as f:
                    f.write(self.voices_overview_text(ov))
                written.append(pth)
            except Exception as e:
                errors.append(f"opis głosów: {e}")
            for (part, song), label in zip(entries, labels):
                if (part, song) not in with_notes:
                    continue
                if not tick(f"Nagrania: {song.get('title', '')}\n(synteza głosów może chwilę potrwać)", 0):
                    break
                try:
                    mid = self.song_midi(song)
                    if not mid:
                        raise RuntimeError("brak MIDI (zainstaluj MuseScore, aby przeliczyć nuty)")
                    files = modul_audio.render_song(mid, adir, label, opts)
                    song['_nagrania'] = [os.path.basename(f) for f in files]
                    written += files
                except Exception as e:
                    errors.append(f"{song.get('title', '')}: {e}")
                tick(f"Nagrania: {song.get('title', '')}")
        # teksty
        try:
            tick("Teksty…", 0)
            if single:
                prog = mass_program(entries, None, single.get('title') or "Pieśń", "", 'none')
            else:
                prog = mass_program(entries, lit, self.mass_title(),
                                    self._mass_subtitle() if m['rodzaj'] == 'msza' else "", mode.currentData())
            for kind in chosen:
                path = os.path.join(out, base + "." + kind)
                export_program(prog, path, kind, size.value())
                written.append(path)
        except Exception as e:
            errors.append(f"teksty: {e}")
        # slajdy
        try:
            if sl_pdf.isChecked() or sl_pptx.isChecked():
                tick("Slajdy…", 0)
                deck = build_set_deck([s for _, s in entries], self.sep_chk.isChecked()) if not single else \
                    (self.deck or build_song_deck(single))
                if sl_pdf.isChecked():
                    export_pdf(deck, os.path.join(out, base + " – slajdy.pdf"))
                    written.append("slajdy.pdf")
                if sl_pptx.isChecked():
                    export_pptx(deck, os.path.join(out, base + " – slajdy.pptx"))
                    written.append("slajdy.pptx")
        except Exception as e:
            errors.append(f"slajdy: {e}")
        # śpiewniki: PDF (teksty + nuty) i offline HTML (telefon, tablet)
        book_songs = [song for _, song in entries]
        book_title = single.get('title', 'Pieśń') if single else base
        if extras.get('pdf_book') and not pd.wasCanceled():
            try:
                pth = os.path.join(out, f"{base} – śpiewnik.pdf")
                if export_songbook_pdf(book_songs, pth, book_title,
                                       self.song_scores_pdf if extras.get('book_scores', True) else None,
                                       18 if acc.isChecked() else 13,
                                       progress=lambda i, n, t: tick(f"Śpiewnik PDF: {t}", 0)):
                    written.append(pth)
            except Exception as e:
                errors.append(f"śpiewnik PDF: {e}")
        if extras.get('html_book') and not pd.wasCanceled():
            try:
                tick("Śpiewnik offline HTML…", 0)
                pth = os.path.join(out, f"{base} – śpiewnik na telefon.html")
                with open(pth, "w", encoding="utf-8") as f:
                    f.write(self.build_songbook('set', extras.get('book_scores', True), book_title,
                                                songs=[s_ for s_ in book_songs if s_.get('id')]))
                written.append(pth)
            except Exception as e:
                errors.append(f"śpiewnik HTML: {e}")
        pd.setValue(pd.maximum())
        msg = f"Zapisano {len(written)} plików w folderze:\n{out}"
        if errors:
            msg += "\n\nNie udało się:\n  " + "\n  ".join(errors[:10])
        QMessageBox.information(self, APP_NAME, msg)
        QDesktopServices.openUrl(QUrl.fromLocalFile(out))

    def export_team_package(self):
        """Jeden plik ZIP dla zespołu (schola, chór, muzycy): plan z tonacjami i uwagami, śpiewnik na telefon,
        nuty PDF (osobno i w jednym pliku), oryginalne pliki nut i nagrania pieśni, slajdy PDF i paczka .lcpak
        do wczytania w innym Liber Canticorum."""
        import zipfile
        import modul_audio
        import modul_paczka as pk
        songs = self.set_songs(with_text=True)            # z fragmentami tekstowymi (plan, nuty, slajdy)
        if not any(s_.get('id') for s_ in songs):
            QMessageBox.information(self, APP_NAME, "Zestaw jest pusty.")
            return
        st = self.settings
        dlg = QDialog(self)
        dlg.setWindowTitle("Paczka dla zespołu")
        lay = QVBoxLayout(dlg)
        lab = QLabel(f"<b>{H.escape(self.mass_title())}</b> – {sum(1 for s_ in songs if s_.get('id'))} pieśni.<br>Jeden plik ZIP do wysłania "
                     "zespołowi (e-mail, komunikator, dysk). Zawsze jest w nim <b>plan występu</b> (tonacje – też "
                     "z nut i z transpozycji w „Próbie” – wykonawcy, uwagi).")
        lab.setWordWrap(True)
        lay.addWidget(lab)
        opts = {}
        for key, txt, d in (('book', "📱 Śpiewnik na telefon (jeden plik HTML: teksty, akordy, nuty)", True),
                            ('scores', "🎼 Nuty PDF – każda pieśń osobno i wszystkie w jednym pliku", True),
                            ('orig', "📂 Oryginalne pliki pieśni: MuseScore, MusicXML, MIDI, nagrania, obrazy", True),
                            ('slides', "🖥 Slajdy PDF całego zestawu", False),
                            ('lcpak', "📦 Paczka .lcpak – dla osób z Liber Canticorum (wczytują wszystko jednym kliknięciem)", True),
                            ('plan_big', "🔠 Plan występu dużą czcionką", False),
                            ('sketch', "✏️ Nuty ze szkicami (uwagi, oddechy, crescendo… dorysowane w programie)", True),
                            ('only_arr', "🎯 Tylko nuty wybranej aranżacji (z zestawu albo preferowanej): PDF, MuseScore, MIDI", True)):
            cb = QCheckBox(txt)
            cb.setChecked(st.value(f"team_{key}", d, type=bool))
            lay.addWidget(cb)
            opts[key] = cb
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Zapisz paczkę ZIP…")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if not dlg.exec():
            return
        for k, cb in opts.items():
            st.setValue(f"team_{k}", cb.isChecked())
        on = {k: cb.isChecked() for k, cb in opts.items()}
        base = modul_audio._safe(self.mass_title().replace(':', '.'))[:90] or "Zestaw"
        last = st.value("export_dir", os.path.expanduser("~"))
        path, _ = QFileDialog.getSaveFileName(self, "Zapisz paczkę dla zespołu",
                                              os.path.join(last, base + " – paczka dla zespołu.zip"), "ZIP (*.zip)")
        if not path:
            return
        if not path.lower().endswith(".zip"):
            path += ".zip"
        st.setValue("export_dir", os.path.dirname(path))
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog("Przygotowuję paczkę…", "Przerwij", 0, len(songs) * 2 + 4, self)
        pd.setWindowTitle("Paczka dla zespołu")
        pd.setMinimumDuration(0)
        errors, n_files = [], 0
        step = [0]

        def tick(txt):
            step[0] += 1
            pd.setValue(min(pd.maximum(), step[0]))
            pd.setLabelText(txt)
            QApplication.processEvents()
            return not pd.wasCanceled()
        labels = [f"{n + 1:02d} " + (f"{s_['_czesc']} – " if s_.get('_czesc') and s_['_czesc'] != FREE_PART else "")
                  + (frag_title(s_['_fragment']) if s_.get('_fragment') else s_.get('title', '')) for n, s_ in enumerate(songs)]
        labels = [modul_audio._safe(x)[:100] for x in labels]
        arrs = self.set_arrangements(songs) if on.get('only_arr') else {}
        tmp = path + ".part"
        try:
            with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
                def put(name, data):
                    nonlocal n_files
                    z.writestr(f"{base}/{name}", data)
                    n_files += 1
                tick("Plan występu…")
                put("00 Plan występu.html", self.plan_html(songs, on.get('plan_big')).encode('utf-8'))
                try:
                    plan_pdf = self._plan_pdf(songs, on.get('plan_big'))
                    put("00 Plan występu.pdf", plan_pdf)
                except Exception as e:
                    plan_pdf = None
                    errors.append(f"plan PDF: {e}")
                if on['book']:
                    tick("Śpiewnik na telefon…")
                    try:
                        put(f"{base} – śpiewnik na telefon.html",
                            self.build_songbook('set', True, base, songs=[s_ for s_ in songs if s_.get('id')]).encode('utf-8'))
                    except Exception as e:
                        errors.append(f"śpiewnik: {e}")
                pdfs = []
                for s_, label in zip(songs, labels):
                    if not tick(s_.get('title', '')):
                        break
                    if on['scores']:
                        try:
                            sc = self._set_scores_pdf(s_, '', on.get('sketch')) if on.get('only_arr') else \
                                self.song_scores_pdf(s_, on.get('sketch'))
                            for j, (name, data) in enumerate(sc):
                                put(f"nuty/{label} – nuty" + (f" {j + 1}" if j else "") + ".pdf", data)
                                pdfs.append(data)
                            extra = texts_html(s_)            # tekst dnia / fragment – zaraz po nutach
                            if extra:
                                tp = html_pdf(extra, s_.get('title', ''), 14 if on.get('plan_big') else 13)
                                put(f"nuty/{label} – tekst.pdf", tp)
                                pdfs.append(tp)
                        except Exception as e:
                            errors.append(f"nuty {s_.get('title', '')}: {e}")
                    if on['orig'] and s_.get('id'):
                        for a in self.db.attachments(s_['id']):
                            if a['name'].lower().endswith('.pdf') and on['scores']:
                                continue                      # PDF-y są już w „nuty/”
                            if not self.in_arrangement(arrs, s_['id'], a['name']):
                                continue                      # nuty innej aranżacji
                            row = self.db.attachment(a['id'])
                            put(f"materiały/{label}/{pk.safe_name(a['name'])}", bytes(row['data']))
                if on['scores'] and pdfs:
                    try:
                        from pypdf import PdfWriter, PdfReader
                        wr = PdfWriter()
                        for data in ([plan_pdf] if plan_pdf else []) + pdfs:     # pierwsza strona – plan występu
                            wr.append(PdfReader(io.BytesIO(data)))
                        bio = io.BytesIO()
                        wr.write(bio)
                        put(f"{base} – wszystkie nuty.pdf", bio.getvalue())
                    except Exception as e:
                        errors.append(f"łączenie nut: {e}")
                if on['slides'] and not pd.wasCanceled():
                    tick("Slajdy…")
                    try:
                        sp = os.path.join(tempfile.gettempdir(), "lc_team_slajdy.pdf")
                        export_pdf(build_set_deck(songs, self.sep_chk.isChecked()), sp)
                        with open(sp, 'rb') as f:
                            put(f"{base} – slajdy.pdf", f.read())
                        os.remove(sp)
                    except Exception as e:
                        errors.append(f"slajdy: {e}")
                if on['lcpak'] and not pd.wasCanceled():
                    tick("Paczka .lcpak…")
                    try:
                        lp = os.path.join(tempfile.gettempdir(), "lc_team" + pk.EXT)
                        pk.export_package(self.db, list(dict.fromkeys(s_['id'] for s_ in songs if s_.get('id'))), lp, VERSION,
                                          att_filter=(lambda sid, a: self.in_arrangement(arrs, sid, a['name'])) if arrs else None,
                                          cfg_extra={sid: {'aranzacja': v[0]} for sid, v in arrs.items()})
                        with open(lp, 'rb') as f:
                            put(f"{base}{pk.EXT}", f.read())
                        os.remove(lp)
                    except Exception as e:
                        errors.append(f"paczka .lcpak: {e}")
                readme = (f"{self.mass_title()}\n\n"
                          "00 Plan występu.html – kolejność, tonacje, wykonawcy, uwagi (otwórz w przeglądarce, można drukować)\n"
                          + ("śpiewnik na telefon.html – teksty, akordy z transpozycją i nuty bez internetu\n" if on['book'] else "")
                          + ("nuty/ – nuty PDF; „wszystkie nuty.pdf” – całość do druku\n" if on['scores'] else "")
                          + ("materiały/ – oryginalne pliki pieśni (MuseScore, MIDI, nagrania…)\n" if on['orig'] else "")
                          + (f"{pk.EXT} – w Liber Canticorum: Plik → „📦 Wczytaj paczkę pieśni…” (albo przeciągnij plik na okno)\n"
                             if on['lcpak'] else "")
                          + f"\nPrzygotowano w Liber Canticorum {VERSION}.\n")
                put("PRZECZYTAJ.txt", readme.encode('utf-8'))
            if pd.wasCanceled():
                os.remove(tmp)
                return
            os.replace(tmp, path)
        except Exception as e:
            pd.close()
            try:
                os.remove(tmp)
            except OSError:
                pass
            QMessageBox.critical(self, APP_NAME, f"Nie udało się zapisać paczki:\n{e}")
            return
        pd.setValue(pd.maximum())
        msg = f"Paczka dla zespołu gotowa ({n_files} plików, {os.path.getsize(path) / 1048576:.1f} MB):\n{path}"
        if errors:
            msg += "\n\nNie udało się:\n  " + "\n  ".join(errors[:10])
        QMessageBox.information(self, APP_NAME, msg)
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def day_texts_to_set(self):
        """Psalm responsoryjny i aklamacja z dnia: tekst z internetu (liturgia dnia) albo wpisany – jako pieśni
        (refren + zwrotki) do zestawu, w części „Psalm” / „Alleluja” obok melodii (albo na końcu zestawu)."""
        import modul_liturgia as ml
        d = self.m_date.date().toPython()
        lit = self.db.get_liturgy(d.isoformat())
        dlg = QDialog(self)
        dlg.setWindowTitle(_ui_t("Psalm i aklamacja z dnia – {a}", a=d.strftime("%d.%m.%Y")))
        lay = QVBoxLayout(dlg)
        info = QLabel()
        info.setWordWrap(True)
        lay.addWidget(info)
        b_get = QPushButton("🌐 Pobierz teksty z dnia z internetu")
        lay.addWidget(b_get)
        f = {}
        tree = self.setlist

        def melody_in(part, base):
            """Melodia (pieśń z nutami, nie tekst „z dnia”) w części zestawu → (numer w części, tytuł) albo None."""
            if self.set_kind() != 'msza' or part not in tree.parts:
                return None
            it_ = tree.parts[part]
            for k_ in range(it_.childCount()):
                sid_ = it_.child(k_).data(0, Qt.UserRole)
                sg_ = self.db.get(sid_) if sid_ != TEXT_SID else None
                if sg_ and not sg_['title'].startswith(base) and 'z dnia' not in (sg_.get('tagi') or ''):
                    return k_, sg_['title']
            return None
        attach = {}
        for key, title in (('psalm', "Psalm responsoryjny"), ('aklamacja', "Aklamacja przed Ewangelią")):
            gb = QGroupBox(title)
            gb.setCheckable(True)
            gb.setChecked(True)
            fl = QFormLayout(gb)
            sig = QLineEdit()
            sig.setPlaceholderText("np. Ps 23, 1-6")
            ref = QLineEdit()
            ref.setPlaceholderText("refren, np. Pan jest moim pasterzem" if key == 'psalm' else "np. Alleluja, alleluja, alleluja")
            body = QPlainTextEdit()
            body.setPlaceholderText("zwrotki – oddziel pustym wierszem" if key == 'psalm' else "werset przed Ewangelią")
            body.setMinimumHeight(150 if key == 'psalm' else 70)
            fl.addRow("Sigla:", sig)
            fl.addRow("Refren:", ref)
            fl.addRow("Zwrotki:" if key == 'psalm' else "Werset:", body)
            mel = melody_in("Psalm" if key == 'psalm' else "Alleluja",
                            "Psalm responsoryjny" if key == 'psalm' else "Aklamacja")
            if mel:                                      # melodia już w zestawie – tekst dnia dołącza się do niej
                cb = QCheckBox(_ui_t("Dołącz do melodii z zestawu: {a}", a=mel[1]))
                cb.setChecked(True)
                cb.setToolTip(_ui("Nuty melodii, a zaraz po nich ten tekst – w PDF na występ i w materiałach do "
                                  "nauki; na rzutniku – tylko refren. Bez zaznaczenia – osobna pieśń z tekstem."))
                fl.addRow(cb)
                attach[key] = (cb, mel[0])
            lay.addWidget(gb)
            f[key] = (gb, sig, ref, body)

        def fill(lit):
            sek = (lit or {}).get('sekcje', {})
            day = (lit or {}).get('meta', {}).get('dzien', '')
            info.setText((_ui_t("Liturgia: {a}", a=day) + " · " if day else "") +
                         (_ui("teksty z internetu – sprawdź i popraw") if sek else
                          _ui("Brak pobranej liturgii – pobierz albo wpisz teksty.")))
            for key, (gb, sig, ref, body) in f.items():
                s_ = sek.get(key)
                if not s_:
                    continue
                sig.setText(s_.get('sigla', ''))
                r = (s_.get('refren') or '').strip()
                lines = [l.strip() for l in (s_.get('tekst') or '').split("\n")]
                if key == 'aklamacja':
                    r = r or next((l for l in lines if re.match(r"(?i)^(alleluja|chwała tobie|chwała i cześć)", l)),
                                  "Alleluja, alleluja, alleluja")
                    body.setPlainText((s_.get('werset') or "\n".join(l for l in lines if l and l != r)).strip())
                else:
                    strophes, cur = [], []
                    for l in lines:
                        if not l or l == r or re.match(r"(?i)^(refren|r\.)\s*:?", l):
                            if cur:
                                strophes.append("\n".join(cur))
                                cur = []
                            continue
                        cur.append(l)
                    if cur:
                        strophes.append("\n".join(cur))
                    body.setPlainText("\n\n".join(strophes))
                ref.setText(re.sub(r"(?i)^(refren|r\.)\s*:?\s*", "", r))
        fill(lit)

        def get():
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                res = ml.fetch_any(d)
                self.db.set_liturgy(d.isoformat(), res)
                fill(res)
            except Exception as e:
                info.setText(_ui_t("Nie udało się pobrać: {a}", a=e))
            finally:
                QApplication.restoreOverrideCursor()
        b_get.clicked.connect(get)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Dodaj do zestawu")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.resize(700, 720)
        if not dlg.exec():
            return
        day = ((self.db.get_liturgy(d.isoformat()) or {}).get('meta', {}).get('dzien', '') or d.strftime("%d.%m.%Y"))
        added = []
        for key, part, base in (('psalm', "Psalm", "Psalm responsoryjny"), ('aklamacja', "Alleluja", "Aklamacja")):
            gb, sig, ref, body = f[key]
            if not gb.isChecked() or not (ref.text().strip() or body.toPlainText().strip()):
                continue
            if key in attach and attach[key][0].isChecked():      # tekst dnia do melodii z zestawu
                part_ = "Psalm" if key == 'psalm' else "Alleluja"
                j_ = attach[key][1]
                n_ = tree.notes(part_, j_)
                tree.set_notes(part_, j_, dict(n_, dzien={
                    'rodzaj': key, 'sigla': sig.text().strip(), 'dzien': day if day != d.strftime("%d.%m.%Y") else "",
                    'refren': ref.text().strip(), 'zwrotki': body.toPlainText().strip()}))
                added.append(f"{base} → {tree.parts[part_].child(j_).text(0)}")
                continue
            title = f"{base} – {day}" + (f" ({sig.text().strip()})" if sig.text().strip() else "")
            verses = [v.strip() for v in re.split(r"\n\s*\n", body.toPlainText().strip()) if v.strip()]
            zw = "\n\n".join(f"{i + 1}. {v}" if key == 'psalm' and len(verses) > 1 else v for i, v in enumerate(verses))
            sid = self.db.find_by_title(title)
            song = self.db.get(sid) if sid else {'title': title, 'config': self.default_cfg(), 'tagi': '', 'uwagi': ''}
            song.update({'title': title, 'refren': ref.text().strip(), 'zwrotki_raw': zw,
                         'kategoria': song.get('kategoria') or ("Psalmy" if key == 'psalm' else "Aklamacje"),
                         'zrodlo': f"liturgia dnia {d.isoformat()}"})
            song['tagi'] = norm_tags(", ".join(x for x in (song.get('tagi', ''), "z dnia", d.isoformat()) if x))
            sid = self.db.save(song)
            target = part if self.set_kind() == 'msza' and part in self.setlist.parts else FREE_PART
            if sid not in [s_ for p_, s_ in self.set_entries() if p_ == target]:
                self.setlist.add_song(target, sid, title)
            added.append(title)
        self.setlist._update_labels()
        self.save_set()
        self.refresh_list()
        self.pilot_invalidate()
        if added:
            self.statusBar().showMessage(_ui_t("Dodano do zestawu: {a}", a="; ".join(added)), 8000)

    def move_attachments_to_song(self, aids, new_title=None, target_sid=None):
        """Pliki (np. niepasujące nuty) do innej albo nowej pieśni – razem z przeliczonymi PDF / MIDI."""
        if target_sid is None:
            target_sid = self.db.save({'title': new_title or "Nowa pieśń", 'refren': '', 'zwrotki_raw': '',
                                       'config': self.default_cfg(), 'tagi': '', 'uwagi': '',
                                       'zrodlo': "nuty przeniesione z innej pieśni"})
        for aid in aids:
            self.db.con.execute("UPDATE attachments SET song_id=? WHERE id=?", (target_sid, aid))
        self.db.con.commit()
        self.pilot_invalidate()
        self.refresh_media()
        self.refresh_list()
        return target_sid

    def _move_arrangement(self, stem, new=True):
        sid = (self.song or {}).get('id')
        if not sid:
            return
        aids = [a['id'] for a in self.db.attachments(sid) if os.path.splitext(a['name'])[0] == stem]
        if new:
            guess = stem
            row = next((self.db.attachment(i) for i in aids if self.db.attachment(i)['name'].lower().endswith(SCORE_EXT)), None)
            if row:
                import modul_nuty
                guess = (modul_nuty.score_info(row['name'], bytes(row['data'])) or {}).get('title') or stem
            title, ok = QInputDialog.getText(self, APP_NAME, _ui("Tytuł nowej pieśni dla tych nut:"), text=guess)
            if not ok or not title.strip():
                return
            nsid = self.move_attachments_to_song(aids, title.strip())
            if QMessageBox.question(self, APP_NAME, _ui_t("Przeniesiono {n} plików do nowej pieśni „{a}”. Otworzyć ją?",
                                                          n=len(aids), a=title.strip())) == QMessageBox.Yes:
                self.open_song(nsid)
            return
        titles = [(r['id'], r['title'] + (f"  · {r['spiewnik']}" if r['spiewnik'] else "")) for r in self.db.search("")]
        labels = [t for _, t in titles]
        d = QInputDialog(self)
        d.setWindowTitle(APP_NAME)
        d.setLabelText(_ui("Do której pieśni przenieść te nuty? (wpisz kilka liter tytułu)"))
        d.setComboBoxItems(labels)
        d.setComboBoxEditable(True)
        if not d.exec():
            return
        txt = d.textValue()
        tsid = next((i for i, t in titles if t == txt), None)
        if tsid is None or tsid == sid:
            return
        self.move_attachments_to_song(aids, target_sid=tsid)
        self.statusBar().showMessage(_ui_t("Przeniesiono {n} plików do: {a}", n=len(aids), a=txt), 8000)

    def set_slides_lit(self, key):
        """Kolor liturgiczny dla wszystkich slajdów (także w trwającym pokazie) albo „jak w pieśni”."""
        self.settings.setValue("slajdy_lit2", key)
        LIT_OVERRIDE[0] = None if key == "__piesn__" else key
        self._refresh_slides()

    def set_slides_lit_level(self, key):
        self.settings.setValue("slajdy_lit_poziom", key)
        LIT_LEVEL[0] = key
        self._refresh_slides()

    def _refresh_slides(self):
        try:
            self.rebuild_deck()
        except Exception:
            pass
        if self.present:
            self.present.update()
            for w_ in self.present.findChildren(QWidget):
                w_.update()
        self.pilot_invalidate()

    def set_ui_lit(self, key):
        """Kolory liturgiczne w programie: kreski (domyślnie), pełna skórka okresu albo wyłączone."""
        import modul_widoki as _mw
        self.settings.setValue("ui_lit", key)
        _mw.apply_theme(QApplication.instance(), self.settings.value("skorka", "") or 'pergamin', key)
        self.views.tabBar().update()

    def set_skin(self, key):
        """Nowa skórka – od razu (paleta i style programu); kilka kolorów pojedynczych okien – po ponownym starcie."""
        import modul_widoki as _mw
        self.settings.setValue("skorka", key)
        self.settings.setValue("pergamin", key != 'system')
        self.settings.sync()
        _mw.apply_theme(QApplication.instance(), key, self.settings.value("ui_lit", "akcent"))
        name = dict(_mw.theme_names()).get(key, key)
        self.statusBar().showMessage(_ui_t("Skórka: {a}. Niektóre kolory zmienią się w pełni po ponownym uruchomieniu.",
                                           a=_ui(name)), 8000)

    def open_accessible(self):
        """Tryb dostępny dla osób niewidomych: klawiatura, czytnik ekranu, brajl (modul_dostepny)."""
        import modul_dostepny
        if getattr(self, '_acc_win', None) is not None and self._acc_win.isVisible():
            self._acc_win.raise_()
            self._acc_win.activateWindow()
            return
        self._acc_win = modul_dostepny.AccessibleWindow(self)
        self._acc_win.show()
        self._acc_win.activateWindow()
        self._acc_win.lst.setFocus()

    def bulk_materials(self, paths=None):
        """Materiały (nuty, nagrania, filmy…) do wielu pieśni naraz – dopasowanie po nazwach plików."""
        if self.dirty and not self.maybe_save():
            return
        import modul_hurt
        dlg = modul_hurt.BulkDialog(self, paths)
        dlg.exec()
        self.refresh_media() if self.song and self.song.get('id') else None

    # ---- teksty w zestawie: fragmenty tekstowe i tekst dnia do melodii
    def fragment_dialog(self, fr=None, parent=None, attach_choice=None):
        """Okno fragmentu tekstowego → {'typ', 'tytul', 'tekst'} albo None.
        attach_choice – tytuł zaznaczonej pieśni: pole „dołącz do tej pieśni” (wynik: fr['_przy_piesni'])."""
        fr = dict(fr or {'typ': 'czytany'})
        d = QDialog(parent or self)
        d.setWindowTitle(_ui("Fragment tekstowy w zestawie"))
        form = QFormLayout(d)
        kind = QComboBox()
        for key, lab, icon in FRAG_TYPES:
            kind.addItem(f"{icon} {_ui(lab)}", key)
        kind.setCurrentIndex(max(0, kind.findData(fr.get('typ') or 'czytany')))
        kind.setToolTip(_ui("Ogłoszenie pokazuje się też na rzutniku; pozostałe – w planie, w PDF z nutami, "
                            "w pilocie i w materiałach do nauki"))
        title = QLineEdit(fr.get('tytul', ''))
        title.setPlaceholderText(_ui("np. Intencja, Wprowadzenie, Po Komunii – cisza, Wymowa łaciny"))
        text = QPlainTextEdit(fr.get('tekst', ''))
        text.setPlaceholderText(_ui("Treść – akapity oddziel pustym wierszem"))
        text.setMinimumHeight(220)
        form.addRow(_ui("Rodzaj:"), kind)
        form.addRow(_ui("Tytuł:"), title)
        form.addRow(_ui("Treść:"), text)
        att = None
        if attach_choice:
            att = QCheckBox(_ui_t("Dołącz do pieśni „{a}” (notatka przy pieśni na ten występ)", a=attach_choice))
            att.setToolTip(_ui("Bez zaznaczenia – osobna pozycja w zestawie, za zaznaczoną pieśnią"))
            form.addRow(att)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        form.addRow(bb)
        d.resize(640, 460)
        text.setFocus()
        if not d.exec() or not text.toPlainText().strip():
            return None
        out = {'typ': kind.currentData(), 'tytul': title.text().strip(), 'tekst': text.toPlainText().strip()}
        if att is not None and att.isChecked():
            out['_przy_piesni'] = True
        return out

    def add_text_fragment(self, part=None, index=None, song_target=None, parent=None):
        """Nowy fragment tekstowy: osobna pozycja w części part (na pozycji index) albo notatka przy pieśni
        song_target = (część, numer w części)."""
        tree = self.setlist
        title = None
        if song_target:
            it = tree.parts[song_target[0]].child(song_target[1])
            title = it.text(0) if it is not None and it.data(0, Qt.UserRole) != TEXT_SID else None
        fr = self.fragment_dialog(parent=parent, attach_choice=title)
        if not fr:
            return False
        if fr.pop('_przy_piesni', False) and song_target:
            n = tree.notes(*song_target)
            tree.set_notes(song_target[0], song_target[1], dict(n, fragmenty=(n.get('fragmenty') or []) + [fr]))
        else:
            if part is None:
                part = song_target[0] if song_target else (tree.current_part() or
                                                           (FREE_PART if self.set_kind() != 'msza' else "Przed mszą"))
            tree.insert_text(part, index, fr)
        self.save_set()
        self.pilot_invalidate()
        return True

    def edit_set_item_texts(self, part, j, parent=None):
        """Pozycja zestawu: fragment tekstowy – jego okno; pieśń – tekst dnia do melodii i fragmenty przy pieśni."""
        tree = self.setlist
        it = tree.parts[part].child(j)
        if it is None:
            return False
        notes = tree.notes(part, j)
        if it.data(0, Qt.UserRole) == TEXT_SID:
            fr = self.fragment_dialog(notes.get('fragment'), parent)
            if not fr:
                return False
            tree.set_notes(part, j, dict(notes, fragment=fr))
            self.save_set()
            self.pilot_invalidate()
            return True
        import modul_liturgia as ml
        dz = dict(notes.get('dzien') or {})
        frs = [dict(x) for x in (notes.get('fragmenty') or [])]
        d = QDialog(parent or self)
        d.setWindowTitle(_ui_t("Teksty na ten występ – {a}", a=it.text(0)))
        lay = QVBoxLayout(d)
        hint = QLabel(_ui("Tekst dnia do tej melodii (antyfona, psalm, aklamacja): na rzutniku – tylko refren; w PDF "
                          "z nutami i w materiałach do nauki – strona zaraz po nutach; w pilocie – pod nutami."))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #7a6a55;")
        lay.addWidget(hint)
        gb = QGroupBox(_ui("📜 Tekst dnia do melodii"))
        fl = QFormLayout(gb)
        kind = QComboBox()
        for key, lab in DAY_KINDS:
            kind.addItem(_ui(lab), key)
        guess = 'psalm' if part == "Psalm" else 'aklamacja' if part == "Alleluja" else 'antyfona'
        kind.setCurrentIndex(max(0, kind.findData(dz.get('rodzaj') or guess)))
        sig = QLineEdit(dz.get('sigla', ''))
        sig.setPlaceholderText(_ui("np. Ps 23, 1-6"))
        day = QLineEdit(dz.get('dzien', ''))
        day.setPlaceholderText(_ui("np. XV niedziela zwykła"))
        ref = QPlainTextEdit(dz.get('refren', ''))
        ref.setPlaceholderText(_ui("refren / antyfona – to pokaże się na rzutniku"))
        ref.setFixedHeight(64)
        body = QPlainTextEdit(dz.get('zwrotki', ''))
        body.setPlaceholderText(_ui("zwrotki (werset) – oddziel pustym wierszem"))
        body.setMinimumHeight(170)
        row = QHBoxLayout()
        b_lit = QPushButton(_ui("📖 Z liturgii dnia"))
        b_lit.setToolTip(_ui("Psalm albo aklamacja z liturgii z daty występu (pobrana wcześniej albo z internetu)"))
        b_clr = QPushButton(_ui("✕ Wyczyść"))
        row.addWidget(b_lit)
        row.addWidget(b_clr)
        row.addStretch(1)
        fl.addRow(_ui("Rodzaj:"), kind)
        fl.addRow(_ui("Sigla:"), sig)
        fl.addRow(_ui("Dzień:"), day)
        fl.addRow(_ui("Refren:"), ref)
        fl.addRow(_ui("Zwrotki:"), body)
        fl.addRow(row)
        lay.addWidget(gb)
        info = QLabel()
        info.setStyleSheet("color: #7a6a55;")
        lay.addWidget(info)

        def from_lit():
            key = kind.currentData() if kind.currentData() in ('psalm', 'aklamacja') else guess
            if key not in ('psalm', 'aklamacja'):
                key = 'psalm'
            date = self.m_date.date().toPython()
            lit = self.db.get_liturgy(date.isoformat())
            if not (lit or {}).get('sekcje', {}).get(key):
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    lit = ml.fetch_any(date)
                    self.db.set_liturgy(date.isoformat(), lit)
                except Exception as e:
                    info.setText(_ui_t("Nie udało się pobrać: {a}", a=e))
                    return
                finally:
                    QApplication.restoreOverrideCursor()
            t = liturgy_day_text(lit, key)
            if not t:
                info.setText(_ui("W liturgii z tej daty nie ma tego tekstu – wpisz go."))
                return
            kind.setCurrentIndex(max(0, kind.findData(key)))
            sig.setText(t['sigla'])
            day.setText(t['dzien'])
            ref.setPlainText(t['refren'])
            body.setPlainText(t['zwrotki'])
            info.setText(_ui_t("Z liturgii: {a} – sprawdź i popraw.", a=date.strftime("%d.%m.%Y")))
        b_lit.clicked.connect(from_lit)
        b_clr.clicked.connect(lambda: [w_.clear() for w_ in (sig, day, ref, body)])

        g2 = QGroupBox(_ui("Fragmenty przy tej pieśni (tylko na ten występ)"))
        v2 = QVBoxLayout(g2)
        lst = QListWidget()
        lst.setMaximumHeight(120)
        v2.addWidget(lst)

        def fill_list():
            lst.clear()
            for fr in frs:
                lst.addItem(frag_label(fr) + " – " + fr.get('tekst', '').replace("\n", " ")[:80])
        fill_list()
        r2 = QHBoxLayout()

        def add_fr():
            fr = self.fragment_dialog(parent=d)
            if fr:
                frs.append(fr)
                fill_list()

        def edit_fr(*_):
            k = lst.currentRow()
            if 0 <= k < len(frs):
                fr = self.fragment_dialog(frs[k], parent=d)
                if fr:
                    frs[k] = fr
                    fill_list()

        def del_fr():
            k = lst.currentRow()
            if 0 <= k < len(frs):
                del frs[k]
                fill_list()
        lst.itemDoubleClicked.connect(edit_fr)
        for txt, fn in (("＋ Dodaj", add_fr), ("✎ Zmień", edit_fr), ("✕ Usuń", del_fr)):
            b = QPushButton(_ui(txt))
            b.clicked.connect(fn)
            r2.addWidget(b)
        r2.addStretch(1)
        v2.addLayout(r2)
        lay.addWidget(g2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.resize(720, 760)
        if not d.exec():
            return False
        new_dz = {'rodzaj': kind.currentData(), 'sigla': sig.text().strip(), 'dzien': day.text().strip(),
                  'refren': ref.toPlainText().strip(), 'zwrotki': body.toPlainText().strip()}
        tree.set_notes(part, j, dict(notes, dzien=new_dz if has_day_text(new_dz) else "", fragmenty=frs or ""))
        self.save_set()
        self.pilot_invalidate()
        return True

    def set_songs(self, with_text=False):
        """Pieśni zestawu (słowniki z '_czesc' i '_uwagi' – w nich tekst dnia i fragmenty przy pieśni).
        with_text – także fragmenty tekstowe jako pozycje: {'id': None, '_fragment': {...}, …}."""
        if self.dirty and self.song and self.song.get('id') in self.set_ids():
            self.save_song()
        out = []
        idx = {}
        for part, sid in self.set_items():
            j = idx[part] = idx.get(part, -1) + 1
            if sid == TEXT_SID:
                fr = self.setlist.notes(part, j).get('fragment') or {}
                if with_text and (fr.get('tekst') or '').strip():
                    out.append({'id': None, 'title': frag_title(fr), 'refren': '', 'zwrotki_raw': fr.get('tekst', ''),
                                'config': self.default_cfg(), 'kategoria': '', 'tagi': '', 'uwagi': '', 'spiewnik': '',
                                '_czesc': part, '_uwagi': {}, '_fragment': fr})
                continue
            song = self.db.get(sid)
            if song:
                song = dict(song)
                song['_czesc'] = part
                song['_uwagi'] = self.setlist.notes(part, j)
                out.append(song)
        return out

    def _notes_selected(self):
        it = self.setlist.currentItem()
        if it is None or it.parent() is None:
            QMessageBox.information(self, APP_NAME, "Zaznacz pieśń w zestawie.")
            return
        part = it.parent().data(0, Qt.UserRole + 1)
        self.v_mass.edit_notes(part, it.parent().indexOfChild(it))

    def song_key(self, sid, arr=None):
        """Tonacja pieśni z nut: (napis, tonacja w nutach, transpozycja) – z ostatnią transpozycją z „Próby”.
        arr – aranżacja (nazwa plików bez rozszerzenia); bez niej – preferowana albo pierwsze nuty.
        („”, „”, 0), gdy pieśń nie ma pliku nut z tonacją."""
        import modul_nuty as mn
        k = self.settings.value(f"proba_transp/{sid}", 0, type=int) if sid else 0
        cache = self.__dict__.setdefault('_key_cache', {})
        arr = arr if arr is not None else (self.song_arrangement(sid)[0] if sid else "")
        atts = list(self.db.attachments(sid)) if sid else []
        if arr:                                            # tylko nuty tej aranżacji (PDF bez nut MuseScore – nie wiadomo)
            atts = [a for a in atts if os.path.splitext(a['name'])[0] == arr]
        for a in atts:
            if not a['name'].lower().endswith(SCORE_EXT):
                continue
            ck = (a['id'], a['size'])
            if ck not in cache:
                row = self.db.attachment(a['id'])
                d = self.db.get_derived(a['id'])
                try:
                    cache[ck] = mn.score_key(a['name'], bytes(row['data']), bytes(d['mid']) if d and d['mid'] else None)
                except Exception:
                    cache[ck] = None
            key = cache[ck]
            if key is None:
                continue
            orig = mn.key_name(*key)
            if not k:
                return orig, orig, 0
            return mn.key_name(*mn.transposed_key(key, k)), orig, k
        return "", "", 0

    # ================= plan występu =================
    def plan_rows(self, songs):
        """Wiersze planu: część, pieśń, śpiewnik, aranżacja, tonacja (wpisana albo z nut), wykonawca, uwagi."""
        rows = []
        n = 0
        for s_ in songs:
            fr = s_.get('_fragment')
            if fr:                                        # fragment tekstowy – wiersz bez numeru, z treścią
                txt = (fr.get('tekst') or '').strip()
                rows.append({'n': '·', 'part': s_.get('_czesc') if s_.get('_czesc') not in (None, FREE_PART) else '',
                             'title': frag_label(fr), 'book': '', 'arr': '', 'arr_how': '', 'key': '', 'key_how': '',
                             'perf': '', 'rem': txt if len(txt) <= 400 else txt[:400].rstrip() + "…",
                             'att': ''})
                continue
            n += 1
            u = s_.get('_uwagi') or {}
            arr, _lab, how_arr = self.song_arrangement(s_.get('id'), u)
            key, key_how = u.get('tonacja', ''), ''
            if not key:                                   # nic nie wpisano – tonacja z nut (i z transpozycji w „Próbie”)
                auto, orig, k = self.song_key(s_.get('id'), arr)
                if auto:
                    key = auto
                    key_how = _ui("z nut") if not k else _ui_t("transpozycja {a} z {b}", a=f"{k:+d}", b=orig)
            rows.append({'n': n, 'part': s_.get('_czesc') if s_.get('_czesc') not in (None, FREE_PART) else '',
                         'title': s_.get('title', ''), 'book': s_.get('spiewnik') or '',
                         'arr': arr.replace('_', ' ').strip() if arr else '',
                         'arr_how': _ui("preferowana") if how_arr == 'preferowana' else '',
                         'key': key, 'key_how': key_how, 'perf': u.get('wykonawca', ''),
                         'rem': u.get('uwagi', ''), 'att': u.get('zwroc', '')})
            dz = u.get('dzien') or {}
            if has_day_text(dz):                          # tekst dnia do tej melodii
                first = next((l.strip() for l in ((dz.get('refren') or '') + "\n" + (dz.get('zwrotki') or '')).splitlines()
                              if l.strip()), '')
                rows[-1]['book'] = " · ".join(x for x in (rows[-1]['book'], "📜 " + day_heading(dz) +
                                                          (f": „{first}”" if first else "")) if x)
            for fr2 in song_text_extras(s_):              # fragmenty przy pieśni: uwagi dla muzyków → „na co zwrócić uwagę”
                line = f"{frag_label(fr2)}: {fr2['tekst'].strip()}"
                key2 = 'att' if fr2.get('typ') == 'muzycy' else 'rem'
                rows[-1][key2] = "\n".join(x for x in (rows[-1][key2], line) if x)
        return rows

    def plan_head(self):
        """(nagłówek, linia z datą / godziną / miejscem, dzień liturgiczny, kolor akcentu)."""
        m = self.mass_meta()
        try:
            d = datetime.date.fromisoformat(m['data'])
        except Exception:
            d = datetime.date.today()
        dni = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]
        mies = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września",
                "października", "listopada", "grudnia"]
        head = "Msza święta" if m['rodzaj'] == 'msza' else (m['nazwa'] or "Zestaw utworów")
        line = [f"{_ui(dni[d.weekday()])} {d.day} {_ui(mies[d.month - 1])} {d.year}"]
        if m.get('godzina'):
            line.append(_ui_t("godz. {a}", a=m['godzina']))
        if m.get('miejsce'):
            line.append(m['miejsce'].strip().rstrip(",;"))
        day = (m.get('dzien') or '').strip()
        if m['rodzaj'] == 'msza' and m.get('nazwa'):
            head = f"Msza święta – {m['nazwa']}"
        if not day and m['rodzaj'] == 'msza':
            try:
                import modul_liturgia as ml
                day = ml.okres_liturgiczny(d)['opis']
            except Exception:
                day = ''
        try:
            import modul_widoki as mwk
            accent = mwk.LIT_UI.get(mwk.liturgical_theme(d)) if m['rodzaj'] == 'msza' else None
        except Exception:
            accent = None
        return head, " · ".join(line), day, accent or "#7B2D3A"

    def plan_html(self, songs=None, big=None):
        """Plan występu do przeglądarki (druk z przeglądarki; A− / A+ – wielkość liter)."""
        songs = self.set_songs(with_text=True) if songs is None else songs
        if big is None:
            big = self.settings.value("plan_duza_czcionka", False, type=bool)
        rows = self.plan_rows(songs)
        head, line, day, accent = self.plan_head()
        e = H.escape
        cols = self._plan_cols(rows)
        th = "".join(f"<th class='{c}'>{e(_ui(lab))}</th>" for c, lab in cols)
        body = []
        for r in rows:
            cells = []
            for c, _ in cols:
                cells.append(f"<td class='{c}'>{self._plan_cell(r, c, html_mode=True)}</td>")
            body.append("<tr>" + "".join(cells) + "</tr>")
        sm, bg = e(_ui("A− mniejsze litery")), e(_ui("A+ duże litery"))
        return f"""<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><title>{e(head)} – {e(line)}</title>
<style>
body{{font-family:"DejaVu Sans",Arial,sans-serif;margin:1.6em;font-size:10pt;color:#222}}body.big{{font-size:15pt}}
.head{{border-left:6px solid {accent};padding:.1em 0 .1em .7em;margin-bottom:.9em}}
h1{{font-size:1.7em;margin:0;font-weight:bold}}.line{{font-size:1.1em;margin-top:.15em}}.day{{color:#666;font-style:italic}}
table{{border-collapse:collapse;width:100%}}th{{background:{accent};color:#fff;text-align:left;font-size:.85em;
padding:.35em .5em;font-weight:bold}}td{{padding:.4em .5em;vertical-align:top;border-bottom:1px solid #ddd}}
tr:nth-child(even) td{{background:#f6f3ee}}td.n{{color:#888;width:1.5em}}td.part{{color:#555;font-size:.9em;white-space:nowrap}}
td.title b{{font-size:1.05em}}.small{{color:#888;font-size:.82em}}td.key b{{white-space:nowrap}}td.att{{color:#a02020;font-weight:bold}}
.foot{{margin-top:1.2em;color:#999;font-size:.8em}}.sz{{float:right}}.sz button{{font-size:11pt;margin-left:.3em}}
@media print{{body{{margin:0}}.sz{{display:none}}tr{{page-break-inside:avoid}}}}
</style></head><body class="{'big' if big else ''}"><div class="sz"><button onclick="document.body.classList.remove('big')">{sm}</button>
<button onclick="document.body.classList.add('big')">{bg}</button></div>
<div class="head"><h1>{e(head)}</h1><div class="line">{e(line)}</div>{f"<div class='day'>{e(day)}</div>" if day else ""}</div>
<table><thead><tr>{th}</tr></thead><tbody>{''.join(body)}</tbody></table>
<div class="foot">{e(_ui("Plan występu"))} · {e(APP_NAME)} {e(VERSION)}</div></body></html>"""

    PLAN_COLS = [('n', "#"), ('part', "Część"), ('title', "Pieśń"), ('arr', "Aranżacja"), ('key', "Tonacja"),
                 ('perf', "Wykonawca"), ('rem', "Uwagi"), ('att', "Na co zwrócić uwagę")]

    def _plan_cols(self, rows):
        """Kolumny planu – bez pustych (np. bez „Części” w zestawie bez okazji, bez pustych uwag)."""
        keep = []
        for c, lab in self.PLAN_COLS:
            if c in ('n', 'title') or any(r.get(c) for r in rows):
                keep.append((c, lab))
        return keep

    def _plan_cell(self, r, c, html_mode=False, small_pt=None):
        e = H.escape
        sm = (lambda t: f"<span class='small'>{e(t)}</span>") if html_mode else \
             (lambda t: f"<span style='color:#888;font-size:{small_pt}pt'>{e(t)}</span>")
        if c == 'n':
            return str(r['n'])
        if c == 'title':
            return f"<b>{e(r['title'])}</b>" + (f"<br>{sm(r['book'])}" if r['book'] else "")
        if c == 'arr':
            return e(r['arr']) + (f"<br>{sm('(' + r['arr_how'] + ')')}" if r['arr'] and r['arr_how'] else "")
        if c == 'key':
            return (f"<b>{e(r['key'])}</b>" if r['key'] else "") + (f"<br>{sm('(' + r['key_how'] + ')')}" if r['key_how'] else "")
        return e(str(r.get(c) or '')).replace("\n", "<br>")

    def _set_scores_pdf(self, song, want='', sketch=False):
        """Nuty pieśni do PDF zestawu: want = '1L' / '2L' / '4L' (nazwa pliku), 'all' – wszystkie,
        '' – aranżacja z zestawu albo preferowana; bez dopasowania – pierwsze nuty. Bez dubli (PDF i MuseScore tej samej nazwy)."""
        found = self.song_scores_pdf(song, sketch)
        seen, uniq = set(), []
        for name, data in sorted(found, key=lambda x: 0 if x[0].lower().endswith('.pdf') else 1):
            stem = os.path.splitext(name)[0]
            if stem not in seen:
                seen.add(stem)
                uniq.append((name, data))
        if want == 'all' or len(uniq) <= 1:
            return uniq
        if want in ('1L', '2L', '4L'):
            rx = re.compile(r"(?<![0-9])" + want[0] + r"\s*l(?![a-ząćęłńóśźż])", re.I)
            hit = [x for x in uniq if rx.search(os.path.splitext(x[0])[0])]
            if hit:
                return hit[:1]
        arr = self.set_arrangements([song]).get(song.get('id'), ("",))[0]     # z zestawu / preferowana / pierwsza
        hit = [x for x in uniq if os.path.splitext(x[0])[0] == arr] if arr else []
        return hit[:1] or uniq[:1]

    def set_arrangements(self, songs):
        """{id pieśni: (wybrana aranżacja, {wszystkie aranżacje pieśni})} – z zestawu albo preferowana, inaczej pierwsza."""
        out = {}
        for sg in songs:
            sid = sg.get('id')
            if not sid or sid in out:
                continue
            stems = [st_ for st_, _, _ in arrangements(self.db, sid)]
            if not stems:
                continue
            arr = self.song_arrangement(sid, sg.get('_uwagi') or {})[0] or stems[0]
            out[sid] = (arr, set(stems))
        return out

    @staticmethod
    def in_arrangement(arrs, sid, name):
        """Czy plik pieśni należy do wybranej aranżacji (pliki spoza aranżacji, np. osobne nagrania – tak)."""
        if sid not in arrs:
            return True
        arr, stems = arrs[sid]
        stem = os.path.splitext(name)[0]
        return stem == arr or stem not in stems

    def export_set_pdf(self, where='zestaw'):
        """Zestaw w jednym PDF: plan występu (tabela), teksty pieśni i nuty – z zakładek Zestaw, Próba, Występ."""
        import io
        songs = self.set_songs(with_text=True)
        n_songs = sum(1 for s_ in songs if s_.get('id'))
        if not songs:
            QMessageBox.information(self, APP_NAME, "Zestaw jest pusty – najpierw dodaj pieśni.")
            return
        st = self.settings
        d = QDialog(self)
        d.setWindowTitle("Eksportuj zestaw w PDF")
        lay = QVBoxLayout(d)
        n_txt = len(songs) - n_songs + sum(1 for s_ in songs if s_.get('id') and (
            has_day_text((s_.get('_uwagi') or {}).get('dzien')) or song_text_extras(s_)))
        lay.addWidget(QLabel(f"<b>{H.escape(self.mass_title())}</b> – {n_songs} " + _ui("pieśni") +
                             (" · " + _ui_t("teksty do nut: {a}", a=n_txt) if n_txt else "")))
        c_plan = QCheckBox("Plan występu (tabela: część, pieśń, aranżacja, tonacja, wykonawca, uwagi)")
        c_pbig = QCheckBox("Plan występu dużą czcionką")
        c_pbig.setChecked(st.value("plan_duza_czcionka", False, type=bool))
        c_psty = QComboBox()
        for k_, lab_ in self.PLAN_STYLES:
            c_psty.addItem(lab_, k_)
        c_psty.setCurrentIndex(max(0, c_psty.findData(st.value("plan_styl", "lista", type=str))))
        c_psty.setToolTip("Wygląd planu występu w PDF")
        c_text = QCheckBox("Teksty pieśni")
        c_sc = QCheckBox("Nuty")
        for c, k, dflt in ((c_plan, 'plan', True), (c_text, 'teksty', where != 'wystep'), (c_sc, 'nuty', True)):
            c.setChecked(st.value(f"pdf_zestaw/{where}/{k}", dflt, type=bool))
            lay.addWidget(c)
            if c is c_plan:
                prow = QHBoxLayout()
                prow.addSpacing(24)
                prow.addWidget(QLabel("Wygląd:"))
                prow.addWidget(c_psty, 1)
                prow.addWidget(c_pbig)
                lay.addLayout(prow)
                for w_ in (c_pbig, c_psty):
                    c_plan.toggled.connect(w_.setEnabled)
                    w_.setEnabled(c_plan.isChecked())
        row = QHBoxLayout()
        row.addSpacing(24)
        which = QComboBox()
        for txt, key in (("aranżacja z zestawu / preferowana", ''), ("1L – organista", '1L'), ("2L", '2L'),
                         ("4L – schola", '4L'), ("wszystkie nuty pieśni", 'all')):
            which.addItem(txt, key)
        dflt = st.value("wystep_nuty", "", type=str) if where == 'wystep' else ''
        which.setCurrentIndex(max(0, which.findData(st.value(f"pdf_zestaw/{where}/ktore", dflt, type=str))))
        which.setToolTip("Gdy pieśń ma kilka nut: według nazwy pliku (…_1L, …_2L, …_4L) albo aranżacja wybrana w zestawie")
        c_sc.toggled.connect(which.setEnabled)
        which.setEnabled(c_sc.isChecked())
        row.addWidget(QLabel("Które nuty:"))
        row.addWidget(which, 1)
        lay.addLayout(row)
        c_sk = QCheckBox("Nuty ze szkicami (✏️ Szkic: uwagi, oddechy, crescendo…)")
        c_sk.setChecked(st.value(f"pdf_zestaw/{where}/szkic", True, type=bool))
        c_sc.toggled.connect(c_sk.setEnabled)
        c_sk.setEnabled(c_sc.isChecked())
        srow = QHBoxLayout()
        srow.addSpacing(24)
        srow.addWidget(c_sk, 1)
        lay.addLayout(srow)
        big = QCheckBox("Duże litery w tekstach (dla słabiej widzących)")
        big.setChecked(st.value(f"pdf_zestaw/{where}/duze", False, type=bool))
        lay.addWidget(big)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Zapisz PDF…")
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        if not d.exec():
            return
        for c, k in ((c_plan, 'plan'), (c_text, 'teksty'), (c_sc, 'nuty'), (big, 'duze'), (c_sk, 'szkic')):
            st.setValue(f"pdf_zestaw/{where}/{k}", c.isChecked())
        st.setValue("plan_duza_czcionka", c_pbig.isChecked())
        st.setValue("plan_styl", c_psty.currentData())
        want = which.currentData()
        st.setValue(f"pdf_zestaw/{where}/ktore", want)
        if not (c_plan.isChecked() or c_text.isChecked() or c_sc.isChecked()):
            return
        last = st.value("export_dir", os.path.expanduser("~"))
        path, _ = QFileDialog.getSaveFileName(self, "Eksportuj zestaw w PDF",
                                              os.path.join(last, sanitize_name(self.mass_title()) + ".pdf"), "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith('.pdf'):
            path += '.pdf'
        st.setValue("export_dir", os.path.dirname(path))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            from pypdf import PdfReader, PdfWriter
            wr = PdfWriter()
            if c_plan.isChecked():
                wr.append(PdfReader(io.BytesIO(self._plan_pdf(songs))))
            if c_text.isChecked() or c_sc.isChecked():
                import tempfile
                tmp = os.path.join(tempfile.mkdtemp(), "zestaw.pdf")
                if c_text.isChecked():
                    export_songbook_pdf(songs, tmp, self.mass_title(),
                                        (lambda sg: self._set_scores_pdf(sg, want, c_sk.isChecked())) if c_sc.isChecked() else None,
                                        18 if big.isChecked() else 13)
                    wr.append(PdfReader(tmp))
                else:                                       # same nuty – po kolei, z zakładkami
                    for n, sg in enumerate(songs, 1):
                        first = len(wr.pages)
                        for _, data in ([] if sg.get('_fragment') else self._set_scores_pdf(sg, want, c_sk.isChecked())):
                            try:
                                wr.append(PdfReader(io.BytesIO(bytes(data))))
                            except Exception:
                                pass
                        extra = texts_html(sg)              # tekst dnia i fragmenty – strona zaraz po nutach
                        if extra:
                            wr.append(PdfReader(io.BytesIO(html_pdf(extra, sg.get('title', ''),
                                                                    18 if big.isChecked() else 13))))
                        if len(wr.pages) > first:
                            label = frag_label(sg['_fragment']) if sg.get('_fragment') else sg.get('title', '')
                            wr.add_outline_item(f"{n}. {label}", first)
            wr.add_metadata({"/Title": self.mass_title(), "/Creator": f"{APP_NAME} {VERSION}"})
            with open(path, "wb") as f:
                wr.write(f)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, APP_NAME, _ui_t("Nie udało się zapisać PDF: {a}", a=e))
            return
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(_ui_t("Zapisano: {a}", a=path), 8000)
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    PLAN_STYLES = [('lista', "Lista – elegancka, pionowo (bez wąskich kolumn)"),
                   ('kolor', "Tabela z paskiem w kolorze okresu liturgicznego"),
                   ('klasyczna', "Tabela klasyczna – pismo szeryfowe, cienkie linie"),
                   ('kompakt', "Tabela kompaktowa – drobne pismo, dużo pieśni na stronie")]

    def _plan_pdf(self, songs, big=None, style=None):
        """Plan występu jako PDF. style: 'lista' (pionowo, bez kolumn), 'kolor', 'klasyczna', 'kompakt' (tabele poziomo);
        big – duże litery. Domyślnie – według ustawień."""
        from PySide6.QtGui import QPageLayout
        from PySide6.QtCore import QBuffer, QIODevice
        st = self.settings
        if big is None:
            big = st.value("plan_duza_czcionka", False, type=bool)
        style = style or st.value("plan_styl", "lista", type=str)
        if style not in dict(self.PLAN_STYLES):
            style = 'lista'
        rows = self.plan_rows(songs)
        head, line, day, accent = self.plan_head()
        e = H.escape
        serif = style in ('lista', 'klasyczna')
        pt = {'lista': 10.5, 'kolor': 9, 'klasyczna': 9.5, 'kompakt': 7.5}[style] * (1.4 if big else 1)
        pt = round(pt, 1)
        small = lambda t, k=0.82: f"<span style='color:#808080;font-size:{round(pt * k, 1)}pt'>{e(t)}</span>"
        ink = accent if style in ('lista', 'kolor') else "#7B2D3A"

        def rule(color, n=1):                                 # cienka linia na całą szerokość
            return (f"<table width='100%' cellspacing='0' cellpadding='0'><tr><td bgcolor='{color}'>"
                    f"<span style='font-size:{n}pt'>&nbsp;</span></td></tr></table>")
        # --- nagłówek
        if style == 'kompakt':
            top = (f"<p style='margin:0'><span style='font-size:{round(pt * 1.7)}pt'><b>{e(head)}</b></span>"
                   f"&nbsp;&nbsp;<span style='font-size:{round(pt * 1.15, 1)}pt'>{e(line)}</span>"
                   + (f"&nbsp;&nbsp;{small(day, 1)}" if day else "") + "</p>")
        elif style == 'klasyczna':
            top = (f"<p align='center' style='margin:0'><span style='font-size:{round(pt * 2.2)}pt;color:{ink}'>{e(head)}</span></p>"
                   f"<p align='center' style='margin:0'><span style='font-size:{round(pt * 1.2, 1)}pt'>{e(line)}</span></p>"
                   + (f"<p align='center' style='margin:0'><i>{small(day, 1)}</i></p>" if day else "")
                   + "<p style='margin:0'>&nbsp;</p>")
        else:
            top = (f"<table width='100%' cellspacing='0' cellpadding='0'><tr><td width='6' bgcolor='{accent}'></td>"
                   f"<td width='12'></td><td><span style='font-size:{round(pt * (2.1 if serif else 1.9))}pt'><b>{e(head)}</b></span><br>"
                   f"<span style='font-size:{round(pt * 1.15, 1)}pt'>{e(line)}</span>"
                   + (f"<br><i>{small(day, 0.95)}</i>" if day else "") + "</td></tr></table><p style='margin:0'>&nbsp;</p>")
        # --- treść
        if style == 'lista':
            parts = []
            for r in rows:
                det = []
                if r['key']:
                    det.append(f"<b>{e(r['key'])}</b>" + (" " + small("(" + r['key_how'] + ")") if r['key_how'] else ""))
                if r['perf']:
                    det.append(e(r['perf']))
                if r['arr']:
                    det.append(small(_ui("aranżacja") + ": " + r['arr'] + (f" ({r['arr_how']})" if r['arr_how'] else ""), 0.9))
                body = (f"<span style='font-size:{round(pt * 1.12, 1)}pt'><b>{e(r['title'])}</b></span>"
                        + (f"&nbsp; {small(r['book'])}" if r['book'] else ""))
                if det:
                    body += "<br>" + " &nbsp;·&nbsp; ".join(det)
                if r['rem']:
                    body += f"<br><i>{e(r['rem']).replace(chr(10), '<br>')}</i>"
                if r['att']:
                    body += f"<br><span style='color:#A02020'><b>⚠ {e(r['att']).replace(chr(10), '<br>')}</b></span>"
                part = (f"<span style='color:{ink};font-size:{round(pt * 0.78, 1)}pt'><b>{e(r['part'].upper())}</b></span>"
                        if r['part'] else "")
                gap = f"<p style='margin:0'><span style='font-size:{3 if big else 2}pt'>&nbsp;</span></p>"
                parts.append(gap + f"<table width='100%' cellspacing='0' cellpadding='0'><tr>"
                             f"<td width='5%'><span style='color:#999999'>{r['n']}</span></td>"
                             f"<td width='{22 if big else 19}%'>{part}</td><td>{body}</td></tr></table>" + gap + rule('#E4DED3', 0.5))
            table = "".join(parts)
        else:
            cols = self._plan_cols(rows)
            width = {'n': 4 if big else 3, 'part': 13 if big else 11, 'title': 23, 'arr': 13, 'key': 9, 'perf': 14,
                     'rem': 13, 'att': 14}
            tot = sum(width[c] for c, _ in cols)
            hpt = round(pt * 0.82, 1)
            if style == 'kolor':
                hcell = lambda lab: f"<span style='color:#ffffff;font-size:{hpt}pt'><b>{e(_ui(lab))}</b></span>"
                hbg = f" bgcolor='{accent}'"
            elif style == 'klasyczna':
                hcell = lambda lab: f"<span style='color:{ink};font-size:{hpt}pt'><b><i>{e(_ui(lab))}</i></b></span>"
                hbg = ""
            else:
                hcell = lambda lab: f"<span style='font-size:{hpt}pt'><b>{e(_ui(lab))}</b></span>"
                hbg = " bgcolor='#E8E8E8'"
            th = "".join(f"<th align='left'{hbg} width='{round(100 * width[c] / tot)}%'>{hcell(lab)}</th>" for c, lab in cols)
            body = []
            zebra = {'kolor': '#F6F3EE', 'klasyczna': '#FAF6EE', 'kompakt': '#F2F2F2'}[style]
            for i, r in enumerate(rows):
                bg = f" bgcolor='{zebra}'" if i % 2 else ""
                cells = []
                for c, _ in cols:
                    inner = self._plan_cell(r, c, small_pt=round(pt * 0.8, 1))
                    if c == 'att' and inner:
                        inner = f"<span style='color:#A02020'><b>{inner}</b></span>"
                    elif c in ('n', 'part') and inner:
                        inner = f"<span style='color:#666666'>{inner}</span>"
                    cells.append(f"<td{bg}>{inner}</td>")
                body.append("<tr>" + "".join(cells) + "</tr>")
            table = (f"<table width='100%' cellspacing='0' cellpadding='{5 if big else (3 if style == 'kompakt' else 4)}'>"
                     f"<thead><tr>{th}</tr></thead><tbody>{''.join(body)}</tbody></table>"
                     + rule(ink if style == 'klasyczna' else '#CCCCCC', 0.5))
            if style == 'klasyczna':                      # cienka linia w kolorze pod nagłówkiem strony
                top += rule(ink, 0.5) + "<p style='margin:0'><span style='font-size:3pt'>&nbsp;</span></p>"
        foot = f"<p style='margin-top:8px'>{small(_ui('Plan występu') + ' · ' + APP_NAME + ' ' + VERSION, 0.75)}</p>"
        html = top + table + foot
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        pw = QPdfWriter(buf)
        pw.setPageSize(QPageSize(QPageSize.A4))
        pw.setPageOrientation(QPageLayout.Portrait if style == 'lista' else QPageLayout.Landscape)
        pw.setPageMargins(QMarginsF(16, 14, 16, 14) if style == 'lista' else QMarginsF(14, 12, 14, 12), QPageLayout.Millimeter)
        pw.setResolution(72)
        pw.setTitle(f"{head} – {line}")
        pw.setCreator(f"{APP_NAME} {VERSION}")
        doc = QTextDocument()
        f = QFont()
        f.setFamilies(["Georgia", "Cambria", "Noto Serif", "DejaVu Serif", "Liberation Serif", "Times New Roman"] if serif else
                      ["Segoe UI", "Calibri", "Noto Sans", "DejaVu Sans", "Liberation Sans", "Arial"])
        f.setStyleHint(QFont.Serif if serif else QFont.SansSerif)
        f.setPointSizeF(pt)
        doc.setDefaultFont(f)
        doc.setDocumentMargin(0)
        doc.setHtml(html)
        doc.setPageSize(QSizeF(pw.width(), pw.height()))
        doc.print_(pw)
        buf.close()
        return bytes(buf.data())

    def open_plan(self):
        songs = self.set_songs(with_text=True)
        if not songs:
            QMessageBox.information(self, APP_NAME, "Zestaw jest pusty.")
            return
        import tempfile
        path = os.path.join(tempfile.gettempdir(), sanitize_name("Plan " + self.mass_title()) + ".html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.plan_html(songs))
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def present_setlist(self):
        songs = self.set_songs(with_text=True)
        if not any(s_.get('id') for s_ in songs):
            QMessageBox.information(self, APP_NAME, "Zestaw jest pusty – dodaj pieśni z listy wyszukiwania.")
            return
        self._open_present(build_set_deck(songs, self.sep_chk.isChecked()), 0, True)

    # ================= eksport =================
    FILTERS = {'pdf': "PDF (*.pdf)", 'pptx': "PowerPoint (*.pptx)", 'docx': "Word – dostępny dla czytników ekranu (*.docx)"}

    def _export(self, base, kind, deck_fn, songs_fn, title=None, subtitle=None):
        last = self.settings.value("export_dir", os.path.expanduser("~"))
        path, _ = QFileDialog.getSaveFileName(self, "Eksport", os.path.join(last, f"{sanitize_name(base)}.{kind}"), self.FILTERS[kind])
        if not path:
            return
        if not path.lower().endswith('.' + kind):
            path += '.' + kind
        self.settings.setValue("export_dir", os.path.dirname(path))
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            if kind == 'docx':
                export_docx(songs_fn(), path, title or base.replace('_', ' '), subtitle=subtitle)
            else:
                deck = deck_fn()
                (export_pdf if kind == 'pdf' else export_pptx)(deck, path)
            self.statusBar().showMessage(f"Zapisano: {path}", 6000)
        except Exception as e:
            QMessageBox.critical(self, APP_NAME, f"Błąd eksportu:\n{e}")
        finally:
            QApplication.restoreOverrideCursor()

    def export_current(self, kind):
        if not self.deck and kind != 'docx':
            QMessageBox.information(self, APP_NAME, "Brak slajdów do eksportu.")
            return
        song = self.editor_song()
        self._export(song['title'], kind, lambda: self.deck, lambda: [song])

    def export_set(self, kind):
        songs = self.set_songs()
        if not songs:
            QMessageBox.information(self, APP_NAME, "Zestaw jest pusty.")
            return
        m = self.mass_meta()
        base = (f"Msza {m['data']} {m['godzina'].replace(':', '.')}" if m['rodzaj'] == 'msza'
                else f"{m['nazwa'] or 'Zestaw'} {m['data']}") + (f" {m['miejsce']}" if m['miejsce'] else "")
        if kind == 'docx':
            self._export(base, kind, None, lambda: songs, title=self.mass_title(), subtitle=self._mass_subtitle())
        else:
            self._export(base, kind, lambda: build_set_deck(songs, self.sep_chk.isChecked()), lambda: songs)

    def _mass_subtitle(self):
        m = self.mass_meta()
        return " • ".join(x for x in (m.get('dzien'), m.get('okres')) if x)

    # ================= nuty i nagrania =================
    def refresh_media(self):
        if hasattr(self, '_prev_cache'):
            self._prev_cache.clear()                        # pliki mogły się zmienić
        self.att_list.clear()
        self.yt_list.clear()
        sid = (self.song or {}).get('id')
        pref_stem = preferred_arrangement(self.db.get(sid)) if sid else ""
        if sid:
            for a in self.db.attachments(sid):
                it = QListWidgetItem(f"[{a['kind']}]  " + (f"{a['opis']}:  " if a['opis'] else "") +
                                     f"{a['name']}   ({a['size'] // 1024 + 1} KB)")
                it.setData(Qt.UserRole, a['id'])
                it.setData(Qt.UserRole + 1, a['kind'])
                it.setData(Qt.UserRole + 2, a['name'])
                if a['name'].lower().endswith(SCORE_EXT):
                    d = self.db.get_derived(a['id'])
                    it.setText(it.text() + ("   ✓ podgląd i MIDI" if d and d['pdf'] else "   (podgląd po konwersji w MuseScore)"))
                if pref_stem and os.path.splitext(a['name'])[0] == pref_stem:     # preferowana aranżacja
                    it.setText("✔ " + it.text() + "   " + _ui("(preferowana)"))
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.att_list.addItem(it)
            for line in (self.song.get('youtube') or '').splitlines():
                if line.strip():
                    url, _, title = line.partition('\t')
                    it = QListWidgetItem(title or url)
                    it.setData(Qt.UserRole, url)
                    it.setToolTip(url)
                    self.yt_list.addItem(it)
        self.pref_arr.blockSignals(True)
        self.pref_arr.clear()
        arrs = arrangements(self.db, sid) if sid else []
        self.pref_arr.addItem(_ui("(pierwsze nuty z listy)") if arrs else _ui("(brak nut)"), "")
        for stem, label, _ in arrs:
            self.pref_arr.addItem(label, stem)
        self.pref_arr.setCurrentIndex(max(0, self.pref_arr.findData(preferred_arrangement(self.song))))
        self.pref_arr.setEnabled(len(arrs) > 1 or bool(preferred_arrangement(self.song)))
        self.pref_arr.blockSignals(False)
        self.ver_list.clear()
        if sid:
            for v in self.db.versions(sid):
                first = first_line_key(v['refren'], v['zwrotki'])
                it = QListWidgetItem(f"{v['nazwa']}   – {(v['zwrotki'] or v['refren'] or '').strip().splitlines()[0][:60] if (v['zwrotki'] or v['refren'] or '').strip() else '(pusty)'}")
                it.setData(Qt.UserRole, v['id'])
                it.setToolTip(first)
                self.ver_list.addItem(it)
        self.media_hint.setText("" if sid else "Zapisz pieśń w bazie, aby dołączać nuty, wersje i nagrania.")
        self._att_buttons()
        self._ver_buttons()

    def _ver_buttons(self, *_):
        it = self.ver_list.currentItem()
        for k in ('view', 'use', 'ren', 'del'):
            self.b_ver[k].setEnabled(it is not None)
        self.b_ver['add'].setEnabled(bool((self.song or {}).get('id')))

    def _cur_version(self):
        it = self.ver_list.currentItem()
        return self.db.get_version(it.data(Qt.UserRole)) if it else None

    def show_version(self):
        v = self._cur_version()
        if not v:
            return
        import difflib
        main = self.editor_song()
        a = (("Ref.: " + main['refren'] + "\n\n") if main['refren'] else "") + main['zwrotki_raw']
        b = (("Ref.: " + v['refren'] + "\n\n") if v['refren'] else "") + (v['zwrotki'] or '')
        d = QDialog(self)
        d.setWindowTitle(f"Wersja: {v['nazwa']}")
        d.resize(1100, 650)
        lay = QVBoxLayout(d)
        info = " | ".join(x for x in (v.get('zrodlo'), v.get('uwagi'), (v.get('dodano') or '')[:10]) if x)
        if info:
            lay.addWidget(QLabel(info))
        hd = difflib.HtmlDiff(wrapcolumn=55)
        tb = QTextBrowser()
        tb.setHtml(hd.make_file(a.splitlines(), b.splitlines(), "Tekst główny", H.escape(v['nazwa']), context=False)
                   .replace('<table class="diff" summary="Legends">', '<table style="display:none">'))
        lay.addWidget(tb, 1)
        row = QHBoxLayout()
        bu = QPushButton("Ustaw tę wersję jako tekst główny")
        bu.clicked.connect(lambda: (d.accept(), self.use_version()))
        row.addWidget(bu)
        row.addStretch(1)
        bc = QPushButton("Zamknij")
        bc.clicked.connect(d.reject)
        row.addWidget(bc)
        lay.addLayout(row)
        d.exec()

    def use_version(self):
        v = self._cur_version()
        if not v or not self.ensure_saved("Aby zmienić tekst główny"):
            return
        self.db.snapshot(f"Zamiana tekstu głównego „{self.song['title']}” na wersję „{v['nazwa']}”")
        song = self.db.use_version(v['id'])
        if song:
            self.dirty = False
            self.load_into_editor(self.db.get(song['id']))
            self.refresh_media()
            self.refresh_list()
            self.pilot_invalidate()
            self.statusBar().showMessage("Wersja jest teraz tekstem głównym; poprzedni tekst został zapisany jako wersja.", 7000)

    def rename_version(self):
        v = self._cur_version()
        if not v:
            return
        name, ok = QInputDialog.getText(self, APP_NAME, "Nazwa wersji:", text=v['nazwa'])
        if ok and name.strip():
            self.db.rename_version(v['id'], name.strip())
            self.refresh_media()

    def delete_version(self):
        v = self._cur_version()
        if v and QMessageBox.question(self, APP_NAME, f"Usunąć wersję tekstu „{v['nazwa']}”?") == QMessageBox.Yes:
            self.db.snapshot(f"Usunięcie wersji „{v['nazwa']}”")
            self.db.delete_version(v['id'])
            self.refresh_media()

    def describe_attachment(self):
        it = self.att_list.currentItem()
        if not it:
            return
        aid = it.data(Qt.UserRole)
        row = self.db.con.execute("SELECT COALESCE(opis, '') FROM attachments WHERE id=?", (aid,)).fetchone()
        presets = ["", "Melodia", "Melodia z akordami", "Chór SATB", "Chór 3-głosowy", "Schola", "Organy", "Fortepian",
                   "Gitara", "Kwartet smyczkowy", "Nagranie"] + sorted({v['opis'] for v in map(dict, self.db.con.execute(
                       "SELECT DISTINCT opis FROM attachments WHERE COALESCE(opis, '') <> ''"))})
        cur = row[0] if row else ""
        items = list(dict.fromkeys([cur] + presets))
        text, ok = QInputDialog.getItem(self, APP_NAME, "Wersja / aranżacja tego pliku\n"
                                        "(np. „Chór SATB”, „Organy”, „Śpiewnik oazowy 2026”):", items, 0, True)
        if ok:
            self.db.set_attachment_desc(aid, text)
            self.refresh_media()

    def _att_menu(self, pos):
        it = self.att_list.itemAt(pos)
        if not it:
            return
        self.att_list.setCurrentItem(it)
        name = it.data(Qt.UserRole + 2) or ''
        stem = os.path.splitext(name)[0]
        sid = (self.song or {}).get('id')
        is_arr = any(s_ == stem for s_, _, _ in arrangements(self.db, sid)) if sid else False
        m = QMenu(self)
        if is_arr:
            if preferred_arrangement(self.db.get(sid)) == stem:
                m.addAction(_ui("✖ To już nie jest preferowana aranżacja"), lambda: self._set_pref_from_menu(""))
            else:
                m.addAction(_ui_t("★ Ustaw jako preferowaną aranżację: {a}", a=stem), lambda: self._set_pref_from_menu(stem))
            m.addSeparator()
        m.addAction(_ui("➜ Te nuty to inna pieśń – zapisz jako nową pieśń…"), lambda: self._move_arrangement(stem, True))
        m.addAction(_ui("➜ Przenieś te nuty do innej pieśni…"), lambda: self._move_arrangement(stem, False))
        m.addSeparator()
        if name.lower().endswith(SCORE_EXT):
            m.addAction(_ui("🎵 Utwórz Music PDF (nuty + MusicXML + MIDI + MP3 głosów)…"), self.make_music_pdf)
            m.addSeparator()
        for txt, fn in (("👁 Podgląd nut", self.preview_attachment), ("Otwórz w programie (MuseScore…)", self.open_attachment),
                        ("MIDI – odtwarzanie głosów…", self.play_midi), ("Wersja / aranżacja (opis)…", self.describe_attachment),
                        ("Zapisz jako…", self.save_attachment), ("Usuń", self.delete_attachment)):
            a = m.addAction(_ui(txt), fn)
            key = {"👁 Podgląd nut": 'view', "MIDI – odtwarzanie głosów…": 'midi'}.get(txt)
            if key and key in self.b_att:
                a.setEnabled(self.b_att[key].isEnabled())
        m.exec(self.att_list.viewport().mapToGlobal(pos))

    def _set_pref_from_menu(self, stem):
        sid = (self.song or {}).get('id')
        if not sid:
            return
        self.set_preferred_arrangement(sid, stem)
        self.song.setdefault('config', {})['aranzacja'] = stem
        row = self.att_list.currentRow()
        self.refresh_media()
        self.att_list.setCurrentRow(row)
        self.statusBar().showMessage(_ui_t("Preferowana aranżacja: {a}", a=stem or _ui("pierwsze nuty z listy")), 5000)

    def _pref_arr_changed(self, *_):
        """Preferowana aranżacja – zapis od razu w bazie (bez „Zapisz”), w ustawieniach pieśni."""
        sid = (self.song or {}).get('id')
        if not sid:
            return
        stem = self.pref_arr.currentData() or ""
        self.set_preferred_arrangement(sid, stem)
        self.song.setdefault('config', {})['aranzacja'] = stem
        row = self.att_list.currentRow()
        self.refresh_media()
        self.att_list.setCurrentRow(row)
        self.statusBar().showMessage(_ui_t("Preferowana aranżacja: {a}", a=stem or _ui("pierwsze nuty z listy")), 5000)

    def set_preferred_arrangement(self, sid, stem):
        r = self.db.con.execute("SELECT config FROM songs WHERE id=?", (sid,)).fetchone()
        cfg = json.loads((r['config'] if r else None) or '{}')
        if stem:
            cfg['aranzacja'] = stem
        else:
            cfg.pop('aranzacja', None)
        self.db.con.execute("UPDATE songs SET config=? WHERE id=?", (json.dumps(cfg, ensure_ascii=False), sid))
        self.db.con.commit()
        self.pilot_invalidate()

    def song_arrangement(self, sid, notes=None):
        """Aranżacja do użycia: wybrana w zestawie (uwagi) albo preferowana pieśni; „”, gdy brak wyboru.
        Zwraca (klucz, etykieta, skąd: 'zestaw' / 'preferowana' / '')."""
        arrs = {stem: label for stem, label, _ in arrangements(self.db, sid)} if sid else {}
        want = (notes or {}).get('aranzacja')
        if want and want in arrs:
            return want, arrs[want], 'zestaw'
        pref = preferred_arrangement(self.db.get(sid)) if sid else ""
        if pref and pref in arrs:
            return pref, arrs[pref], 'preferowana'
        return "", "", ""

    def arrangement_attachment(self, sid, stem):
        """Załącznik do pokazania / odtworzenia z danej aranżacji: nuty MuseScore / MusicXML, potem PDF, MIDI, obraz."""
        for s_, _, atts in arrangements(self.db, sid):
            if s_ == stem:
                for ext in (SCORE_EXT, ('.pdf',), ('.mid', '.midi', '.kar'), ('.png', '.jpg', '.jpeg')):
                    for a in atts:
                        if a['name'].lower().endswith(ext):
                            return a['id']
        return None

    def _side_preview(self, *_):
        """Kliknięty plik nut (PDF, obraz, MuseScore / MusicXML) – od razu podgląd w prawej kolumnie."""
        it = self.att_list.currentItem()
        if not it or not hasattr(self, 'score_view'):
            return
        aid, name = it.data(Qt.UserRole), (it.data(Qt.UserRole + 2) or '').lower()
        if not name.endswith(('.pdf', '.png', '.jpg', '.jpeg') + SCORE_EXT):
            return
        import modul_nuty
        key = aid
        if key not in self._prev_cache:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            msg, pages = "", []
            try:
                a = self.db.attachment(aid)
                data = bytes(a['data'])
                if name.endswith('.pdf'):
                    pages = modul_nuty.pdf_pages_to_jpeg(data, width=1100, quality=80, max_pages=20)
                elif name.endswith(('.png', '.jpg', '.jpeg')):
                    pages = [data]
                else:
                    d = self.db.get_derived(aid)
                    if d and d['pdf']:
                        pages = modul_nuty.pdf_pages_to_jpeg(bytes(d['pdf']), width=1100, quality=80, max_pages=20)
                    else:
                        th = modul_nuty.mscz_thumbnail(data)
                        pages = [th] if th else []
                        msg = _ui("Miniatura 1. strony – pełny podgląd po przeliczeniu w MuseScore (trwa w tle).")
                        if self.musescore():
                            self.convert_in_background(aid)
                        key = None                            # po przeliczeniu – pełny podgląd
            except Exception as e:
                msg = _ui_t("Nie da się pokazać tego pliku: {a}", a=e)
            finally:
                QApplication.restoreOverrideCursor()
            if key is not None:
                self._prev_cache = {k: v for k, v in list(self._prev_cache.items())[-8:]}
                self._prev_cache[key] = (pages, msg)
        else:
            pages, msg = self._prev_cache[key]
        self.score_view.set_pages(pages, msg)
        self._prev_aid = aid
        self.side_tabs.setTabText(1, _ui_t("Nuty: {a}", a=it.data(Qt.UserRole + 2)))
        self.side_tabs.setCurrentIndex(1)

    def _att_buttons(self, *_):
        it = self.att_list.currentItem()
        for k in ('open', 'save', 'del', 'desc', 'move'):
            self.b_att[k].setEnabled(it is not None)
        name = (it.data(Qt.UserRole + 2) or '').lower() if it else ''
        self.b_att['view'].setEnabled(name.endswith(('.pdf', '.png', '.jpg', '.jpeg') + SCORE_EXT))
        self.b_att['midi'].setEnabled(name.endswith(('.mid', '.midi', '.kar') + SCORE_EXT))
        self.b_att['lyrics'].setEnabled(name.endswith(('.pdf', '.mid', '.midi', '.kar') + SCORE_EXT))
        self.b_att['omr'].setEnabled(name.endswith(('.pdf', '.png', '.jpg', '.jpeg', '.tif', '.tiff')))

    def add_attachments(self):
        if not self.ensure_saved("Aby dołączyć pliki"):
            return
        last = self.settings.value("attach_dir", os.path.expanduser("~"))
        exts = " ".join("*" + e for e in ATTACH_KINDS)
        paths, _ = QFileDialog.getOpenFileNames(self, "Dołącz nuty / pliki", last, f"Nuty i nagrania ({exts});;Wszystkie (*)")
        if not paths:
            return
        self.settings.setValue("attach_dir", os.path.dirname(paths[0]))
        for p in paths:
            aid = self.db.add_attachment(self.song['id'], p)
            self.convert_in_background(aid)
            self._music_pdf_extract(self.song['id'], aid)
        self.pilot_invalidate()
        self.refresh_media()
        self.refresh_list()

    def _attachment_tempfile(self):
        it = self.att_list.currentItem()
        if not it:
            return None
        a = self.db.attachment(it.data(Qt.UserRole))
        folder = os.path.join(tempfile.gettempdir(), "spiewnik_zalaczniki")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{a['id']}_{a['name']}")
        with open(path, 'wb') as f:
            f.write(a['data'])
        return path

    def _watch_edit(self, path, aid):
        """Plik otwarty do edycji (MuseScore…): po zapisaniu zmian program proponuje wczytać go z powrotem do bazy.
        MusicXML zapisany w MuseScore jako .mscz (obok) – propozycja dodania jako nowy plik nut pieśni."""
        if not hasattr(self, '_edits'):
            self._edits = {}
            self._edit_timer = QTimer(self, interval=2000, timeout=self._check_edits)
        try:
            st = os.stat(path)
        except OSError:
            return
        stem = os.path.splitext(path)[0]
        self._edits[path] = {'aid': aid, 'mtime': st.st_mtime, 'size': st.st_size, 'mscz': stem + ".mscz",
                             'mscz_seen': os.path.exists(stem + ".mscz") and not path.lower().endswith('.mscz'),
                             'asking': False}
        self._edit_timer.start()

    def _check_edits(self):
        for path, e in list(self._edits.items()):
            if e['asking']:
                continue
            row = self.db.attachment(e['aid'])
            if not row:
                self._edits.pop(path, None)
                continue
            try:
                st = os.stat(path)
            except OSError:
                continue
            if (st.st_mtime, st.st_size) != (e['mtime'], e['size']) and st.st_size > 0:
                e['asking'] = True
                time.sleep(0.3)                              # zapis mógł jeszcze trwać
                with open(path, 'rb') as f:
                    data = f.read()
                e['mtime'], e['size'] = st.st_mtime, st.st_size
                if data != bytes(row['data']):
                    auto = self.settings.value("edycja_auto_import", False, type=bool)
                    ok = auto or QMessageBox.question(
                        self, APP_NAME, _ui_t("Nuty „{a}” zostały zmienione i zapisane w MuseScore.\n"
                                              "Wczytać nową wersję do bazy (podgląd, MIDI i głosy przeliczą się same)?",
                                              a=row['name'])) == QMessageBox.Yes
                    if ok:
                        self.db.replace_attachment_data(e['aid'], data)
                        self.convert_in_background(e['aid'])
                        self.pilot_invalidate()
                        if getattr(self, '_prev_cache', None) is not None:
                            self._prev_cache.clear()
                        self.refresh_media()
                        self.statusBar().showMessage(_ui_t("Wczytano poprawione nuty: {a}", a=row['name']), 8000)
                e['asking'] = False
            mscz = e['mscz']
            if not e['mscz_seen'] and os.path.exists(mscz) and not path.lower().endswith('.mscz'):
                e['mscz_seen'] = True                        # MusicXML zapisany w MuseScore jako .mscz
                e['asking'] = True
                name = row['name'].rsplit('.', 1)[0] + ".mscz"
                if QMessageBox.question(self, APP_NAME, _ui_t("MuseScore zapisał nuty jako nowy plik „{a}”.\n"
                                                              "Dodać go do tej pieśni?", a=name)) == QMessageBox.Yes:
                    time.sleep(0.3)
                    with open(mscz, 'rb') as f:
                        aid = self.db.add_attachment_bytes(row['song_id'], name, f.read(), row['opis'] or "")
                    self.convert_in_background(aid)
                    self.refresh_media()
                    self._watch_edit(mscz, aid)
                e['asking'] = False

    def open_attachment(self):
        path = self._attachment_tempfile()
        it = self.att_list.currentItem()
        if path and it:
            self._watch_edit(path, it.data(Qt.UserRole))
        if path and path.lower().endswith(SCORE_EXT):          # pliki MuseScore – wprost w MuseScore (też AppImage)
            exe = self.musescore()
            if exe:
                import modul_nuty
                if modul_nuty.open_in_musescore(exe, path):
                    self.statusBar().showMessage(f"Otwieram w MuseScore: {os.path.basename(path)}", 5000)
                    return
        if path and not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            QMessageBox.warning(self, APP_NAME, "Brak programu do otwarcia tego pliku (np. MuseScore dla .mscz).")

    def make_music_pdf(self):
        """Music PDF z zaznaczonego pliku MuseScore / MusicXML: nuty PDF z MusicXML, MIDI i MP3 (całość i głosy) w środku."""
        it = self.att_list.currentItem()
        if not it:
            return
        a = self.db.attachment(it.data(Qt.UserRole))
        exe = self.musescore()
        if not a or not exe:
            QMessageBox.information(self, APP_NAME, _ui("Music PDF tworzy MuseScore – wskaż go w Ustawienia → MuseScore."))
            return
        stem = os.path.splitext(a['name'])[0]
        path, _ = QFileDialog.getSaveFileName(self, _ui("Zapisz Music PDF"),
                                              os.path.join(os.path.expanduser("~"), stem + ".pdf"), "PDF (*.pdf)")
        if not path:
            return
        self._mpdf_cel = (path, (self.song or {}).get('id'), stem)
        name, data = a['name'], bytes(a['data'] or b'')
        self.statusBar().showMessage(_ui("Music PDF: MuseScore przygotowuje nuty i nagrania (to może potrwać kilka minut)…"))

        def work():
            import modul_music_pdf as mp
            try:
                self._mpdf_done.emit(mp.build(exe, name, data, progress=self._mpdf_step.emit), None)
            except Exception as e:                      # błąd MuseScore albo pypdf – pokazany w oknie
                self._mpdf_done.emit(None, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _on_music_pdf(self, data, err):
        path, sid, stem = getattr(self, '_mpdf_cel', (None, None, ""))
        if err or not data or not path:
            self.statusBar().clearMessage()
            QMessageBox.warning(self, APP_NAME, _ui("Nie udało się utworzyć Music PDF.") + "\n" + (err or ""))
            return
        with open(path, 'wb') as f:
            f.write(data)
        import modul_music_pdf as mp
        o = mp.info(data) or {}
        glosy = ", ".join(g.get('nazwa', '') for g in o.get('glosy', [])) or _ui("tylko całość")
        self.statusBar().showMessage(_ui("Zapisano Music PDF: ") + path, 10000)
        if sid and QMessageBox.question(self, APP_NAME, _ui_t("Zapisano Music PDF.\nNagrania głosów: {g}\n\nDodać go też do plików tej pieśni?", g=glosy)) == QMessageBox.Yes:
            self.db.add_attachment_bytes(sid, stem + " (Music PDF).pdf", data, _ui("Music PDF"))
            self.pilot_invalidate()
            self.refresh_media()

    def _music_pdf_extract(self, sid, aid):
        """Dołączony Music PDF: MusicXML z jego środka jako osobny plik pieśni (aranżacja z głosami także w telefonie)."""
        row = self.db.attachment(aid)
        if not row or not row['name'].lower().endswith('.pdf'):
            return
        import modul_music_pdf as mp
        z = mp.read(bytes(row['data'] or b''))
        mx = next((v for k, v in z.items() if k.lower().endswith(('.mxl', '.musicxml'))), None)
        if not mx:
            return
        stem = os.path.splitext(row['name'])[0]
        nid = self.db.add_attachment_bytes(sid, stem + ".mxl", mp.to_mxl(mp.from_mxl(mx)), _ui("z Music PDF"))
        self.convert_in_background(nid)
        self.statusBar().showMessage(_ui_t("Music PDF: dodano nuty MusicXML z jego środka ({n}).", n=stem + ".mxl"), 8000)

    def save_attachment(self):
        it = self.att_list.currentItem()
        if not it:
            return
        a = self.db.attachment(it.data(Qt.UserRole))
        path, _ = QFileDialog.getSaveFileName(self, "Zapisz plik", os.path.join(os.path.expanduser("~"), a['name']))
        if path:
            with open(path, 'wb') as f:
                f.write(a['data'])

    def delete_attachment(self):
        it = self.att_list.currentItem()
        if it and QMessageBox.question(self, APP_NAME, f"Usunąć załącznik „{it.text()}”?") == QMessageBox.Yes:
            self.db.delete_attachment(it.data(Qt.UserRole))
            self.pilot_invalidate()
            self.refresh_media()
            self.refresh_list()

    # --- MuseScore: konwersja do PDF (podgląd) i MIDI (głosy)
    def musescore(self):
        import modul_nuty
        return modul_nuty.find_musescore(self.settings.value("musescore", ""))

    def set_musescore_path(self):
        import modul_nuty
        cur = self.musescore() or ""
        apps = modul_nuty.find_appimages()
        start = os.path.dirname(cur) if cur and not cur.startswith('flatpak:') else (os.path.dirname(apps[0]) if apps else os.path.expanduser("~"))
        path, _ = QFileDialog.getOpenFileName(
            self, "Wskaż MuseScore: plik AppImage (Linux), MuseScore4.exe (Windows), mscore…", start,
            "MuseScore (*.AppImage *.appimage *.exe mscore* MuseScore* musescore*);;Wszystkie pliki (*)")
        if not path:
            return
        if not modul_nuty.ensure_executable(path):
            QMessageBox.warning(self, APP_NAME, f"Nie mogę nadać prawa do uruchamiania plikowi:\n{path}\n\n"
                                                 "W terminalu: chmod +x \"" + path + "\"")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ver = modul_nuty.musescore_version(path)
        finally:
            QApplication.restoreOverrideCursor()
        if not ver:
            msg = ("Nie udało się uruchomić tego pliku jako MuseScore.\n\n"
                   "Dla AppImage spróbuj w terminalu:  \"" + path + "\" --version\n"
                   "Jeśli pojawi się błąd FUSE, zainstaluj:  sudo apt install libfuse2  (Ubuntu 22.04: libfuse2,\n"
                   "Ubuntu 24.04 / Mint 22: libfuse2t64).") if path.lower().endswith('.appimage') else \
                  "Nie udało się uruchomić tego pliku jako MuseScore."
            if QMessageBox.question(self, APP_NAME, msg + "\n\nZapisać tę ścieżkę mimo to?") != QMessageBox.Yes:
                return
        self.settings.setValue("musescore", path)
        nofuse = path in modul_nuty._APPIMAGE_NOFUSE
        QMessageBox.information(self, APP_NAME, f"MuseScore: {path}\n{ver or '(nie odpowiada na --version)'}\n\n"
                                "Sprawdź konwersję: Ustawienia → Test MuseScore." +
                                ("\n\nAppImage działa bez FUSE (tryb rozpakowania) – konwersje mogą trwać kilka sekund dłużej. "
                                 "Szybciej: sudo apt install libfuse2 (lub libfuse2t64)." if nofuse else ""))

    def musescore_failed(self, what):
        """Komunikat, gdy MuseScore nie przeliczył pliku – z rozróżnieniem przyczyny i dziennikiem."""
        import modul_nuty
        exe = self.musescore()
        if not exe:
            QMessageBox.information(self, APP_NAME, f"{what}: do plików MuseScore potrzebny jest MuseScore na tym komputerze.\n"
                                                    "Wskaż go: Ustawienia → Ścieżka do MuseScore (np. plik .AppImage).")
            return
        box = QMessageBox(QMessageBox.Warning, APP_NAME,
                          f"{what}: MuseScore ({os.path.basename(exe)}) nie przeliczył tego pliku do MIDI/PDF.\n\n"
                          "Uruchom: Ustawienia → Test MuseScore – i jeśli test też się nie uda, skopiuj raport "
                          "(przycisk „Pokaż szczegóły”).", parent=self)
        box.setDetailedText(modul_nuty.last_log_text() or "(brak dziennika)")
        box.exec()

    def test_musescore(self):
        import modul_nuty
        exe = self.musescore()
        if not exe:
            QMessageBox.information(self, APP_NAME, "Nie znaleziono MuseScore. Wskaż go: Ustawienia → Ścieżka do MuseScore.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage("Test MuseScore – próbna konwersja (do kilku minut przy pierwszym uruchomieniu)…")
        QApplication.processEvents()
        try:
            report, ok = modul_nuty.test_musescore(exe)
        finally:
            QApplication.restoreOverrideCursor()
        box = QMessageBox(QMessageBox.Information if ok else QMessageBox.Warning, "Test MuseScore",
                          ("✓ MuseScore działa: podgląd nut i MIDI – odtwarzanie głosów będą dostępne." if ok else
                           "✗ MuseScore nie przeliczył próbnego utworu.\nSkopiuj raport (Pokaż szczegóły → zaznacz → Ctrl+C) "
                           "i prześlij go, to dopasuję program do Twojej wersji MuseScore."), parent=self)
        box.setDetailedText(report)
        b_copy = box.addButton("Kopiuj raport", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Ok)
        box.exec()
        if box.clickedButton() is b_copy:
            QApplication.clipboard().setText(report)
            self.statusBar().showMessage("Raport testu skopiowany do schowka.", 6000)
        if ok:                                                # wcześniej nieudane konwersje – spróbuj ponownie
            self.refresh_media()

    def convert_in_background(self, aid):
        """Pliki MuseScore/MusicXML: w tle przelicz do PDF i MIDI (zapamiętane w bazie)."""
        row = self.db.attachment(aid)
        if not row or not row['name'].lower().endswith(SCORE_EXT):
            return
        exe = self.musescore()
        if not exe:
            self.statusBar().showMessage("Brak MuseScore – plik zapisany, podgląd tylko jako miniatura (Ustawienia → MuseScore).", 8000)
            return
        import modul_nuty
        name, data = row['name'], row['data']
        self.statusBar().showMessage(f"MuseScore przelicza „{name}” do PDF i MIDI…")

        def work():
            res = modul_nuty.convert_score(exe, name, data)
            self._conv_done.emit(aid, res.get('pdf') or b'', res.get('mid') or b'', res.get('spos') or b'')

        threading.Thread(target=work, daemon=True).start()

    def _on_conv_done(self, aid, pdf, mid, pos):
        if not self.db.attachment(aid):
            return
        self.db.set_derived(aid, pdf or None, mid or None, pos or None)
        self.pilot_invalidate()
        self.refresh_media()
        if getattr(self, '_prev_aid', None) == aid and self.side_tabs.currentIndex() == 1:   # podgląd czekał na MuseScore
            for i in range(self.att_list.count()):
                if self.att_list.item(i).data(Qt.UserRole) == aid:
                    self.att_list.setCurrentRow(i)
        self.statusBar().showMessage("MuseScore: gotowy podgląd nut i MIDI." if pdf else
                                    "MuseScore nie przeliczył pliku – uruchom Ustawienia → Test MuseScore.", 10000)

    def _derived_now(self, aid, name, data):
        """PDF/MIDI z pliku MuseScore – z bazy albo przeliczone teraz (z kursorem oczekiwania)."""
        d = self.db.get_derived(aid)
        exe = self.musescore()
        if d and (d['pdf'] or d['mid']) and ((d['pos'] and d['mid']) or not exe):
            return d['pdf'], d['mid'], d['pos']
        if not exe:
            return None, None, None
        import modul_nuty
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage(f"MuseScore przelicza „{name}”…")
        QApplication.processEvents()
        try:
            res = modul_nuty.convert_score(exe, name, data)
        finally:
            QApplication.restoreOverrideCursor()
        self.db.set_derived(aid, res.get('pdf'), res.get('mid'), res.get('spos'))
        self.pilot_invalidate()
        return res.get('pdf'), res.get('mid'), res.get('spos')

    def _staves_for(self, a):
        """(partie z widocznością, funkcja przeliczająca nuty z inną widocznością) dla pliku MuseScore."""
        import modul_nuty
        name, data, aid = a['name'], a['data'], a['id']
        parts = modul_nuty.staves_visibility(name, data)
        if len(parts) < 2 or not self.musescore():
            return None
        saved = self.settings.value(f"staves/{aid}", "")
        try:
            want = json.loads(saved) if saved else None
        except ValueError:
            want = None
        if want and len(want) == len(parts):
            parts = [(nm, bool(w)) for (nm, _), w in zip(parts, want)]

        def render(want):
            new = modul_nuty.set_staves_visibility(name, data, want)
            if not new:
                return None
            d = self.db.get_derived(aid)
            need_mid = not (d and d['mid'])
            res = modul_nuty.convert_score(self.musescore(), name, new,
                                           outs=('pdf', 'spos', 'mid') if need_mid else ('pdf', 'spos'))
            if res.get('pdf') and res.get('spos'):
                mid = res.get('mid') if need_mid else d['mid']        # dźwięk ten sam – widoczność go nie zmienia
                self.db.set_derived(aid, res['pdf'], mid, res['spos'])   # widać wszędzie (podgląd, Nuty, odtwarzacz)
                self.settings.setValue(f"staves/{aid}", json.dumps([bool(w) for w in want]))
                self.pilot_invalidate()
            return res.get('pdf'), res.get('spos')
        return parts, render

    def preview_attachment(self):
        it = self.att_list.currentItem()
        if not it:
            return
        import modul_nuty
        a = self.db.attachment(it.data(Qt.UserRole))
        name, data, low = a['name'], a['data'], a['name'].lower()
        midi, info, score = None, "", None
        if low.endswith('.pdf'):
            pages = modul_nuty.pdf_pages_to_jpeg(data, width=1600, quality=85)
        elif low.endswith(('.png', '.jpg', '.jpeg')):
            pages = [data]
        elif low.endswith(SCORE_EXT):
            pdf, midi, pos = self._derived_now(a['id'], name, data)
            score = (pdf, pos) if pdf and pos else None
            meta = modul_nuty.score_info(name, data)
            info = " • ".join(x for x in (meta.get('title'), meta.get('composer'),
                                          ("głosy: " + ", ".join(meta['parts'])) if meta.get('parts') else "") if x)
            if pdf:
                pages = modul_nuty.pdf_pages_to_jpeg(pdf, width=1600, quality=85)
            else:
                thumb = modul_nuty.mscz_thumbnail(data)
                pages = [thumb] if thumb else []
                info = (info + " • " if info else "") + (
                    "Pokazuję miniaturę 1. strony – MuseScore nie przeliczył pliku (Ustawienia → Test MuseScore)."
                    if self.musescore() else
                    "Pokazuję miniaturę 1. strony – pełny podgląd wymaga MuseScore (Ustawienia → Ścieżka do MuseScore).")
        else:
            return
        if not pages:
            QMessageBox.information(self, APP_NAME, "Nie udało się przygotować podglądu tego pliku.")
            return
        dlg = modul_nuty.ScoreViewer(f"{self.song['title']} – {name}", pages, info, midi, self.open_attachment, self, score=score)
        self.midi_dialogs.append(dlg)
        dlg.finished.connect(lambda *_: self.midi_dialogs.remove(dlg) if dlg in self.midi_dialogs else None)
        dlg.show()

    def play_midi(self):
        it = self.att_list.currentItem()
        if not it:
            return
        a = self.db.attachment(it.data(Qt.UserRole))
        data, score = a['data'], None
        if a['name'].lower().endswith(SCORE_EXT):
            pdf, data, pos = self._derived_now(a['id'], a['name'], a['data'])
            score = (pdf, pos) if pdf and pos else None
            if not data:
                self.musescore_failed("MIDI – odtwarzanie głosów")
                return
        staves = self._staves_for(a) if score else None
        transposer = None
        if score and self.musescore():
            name, raw, exe = a['name'], a['data'], self.musescore()

            def transposer(k, want, colors=None):
                import modul_nuty as mn
                new = mn.transpose_score(name, raw, k, want)
                if new and colors:
                    new = mn.color_score(name, new, colors) or new
                if not new:
                    return None
                res = mn.convert_score(exe, name, new, outs=('pdf', 'spos'))
                return res.get('pdf'), res.get('spos')
        try:
            import modul_nuty
            dlg = modul_nuty.MidiPlayerDialog(data, f"{self.song['title']} – {a['name']}", self, score=score,
                                              staves=staves, transposer=transposer)
        except Exception as e:
            QMessageBox.critical(self, APP_NAME, f"Nie można uruchomić odtwarzacza MIDI:\n{e}")
            return
        self.midi_dialogs.append(dlg)
        dlg.finished.connect(lambda *_: self.midi_dialogs.remove(dlg) if dlg in self.midi_dialogs else None)
        dlg.show()

    def search_scores(self):
        try:
            import modul_nuty
        except Exception as e:
            QMessageBox.critical(self, APP_NAME, f"Brak modułu nut:\n{e}")
            return
        if getattr(self, 'score_dlg', None) and self.score_dlg.isVisible():
            self._score_target()
            self.score_dlg.q.setText(re.sub(r"\s+[–—-]\s+", " ", self.editor_song()['title']))
            self.score_dlg.search_musescore()
            self.score_dlg.raise_()
            self.score_dlg.activateWindow()
            return
        self.score_dlg = modul_nuty.ScoreSearchDialog(self.editor_song()['title'], self.settings, self)
        self.score_dlg.files_downloaded.connect(self._attach_downloaded)
        self._score_target()
        self.score_dlg.show()                      # niemodalne – program dalej działa

    def _score_target(self):
        """Okno szukania nut zapisuje do pieśni, dla której je otwarto (nawet gdy w międzyczasie otworzysz inną)."""
        dlg = self.score_dlg
        sid = self.song.get('id') if self.song else None
        title = self.song.get('title', '') if self.song else ''
        dlg.target_sid, dlg.target_title = sid, title
        dlg.setWindowTitle(f"Szukaj i dołącz nuty – do pieśni „{title}”" if sid else "Szukaj i dołącz nuty")
        if hasattr(dlg, 'b_save'):
            dlg.b_save.setToolTip(f"Zapisuje zaznaczone pliki jako nuty pieśni „{title}”" if sid else "")

    # --- przeciągnij i upuść na okno programu
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        local = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile() and os.path.isfile(u.toLocalFile())]
        remote = [u.toString() for u in e.mimeData().urls() if u.scheme() in ('http', 'https')]
        e.acceptProposedAction()
        lyrics_ext = ('.docx', '.odt', '.txt', '.htm', '.html', '.json')
        for p in [p for p in local if p.lower().endswith('.lcpak')]:     # paczka pieśni z innej instancji
            self.import_lcpak(p)
        local = [p for p in local if not p.lower().endswith('.lcpak')]
        attach, lyrics = [], []
        for p in local:
            low = p.lower()
            if low.endswith(lyrics_ext):
                lyrics.append(p)
            elif low.endswith('.pdf') and self.tabs.currentIndex() != 2:
                box = QMessageBox(QMessageBox.Question, APP_NAME, f"Plik PDF: {os.path.basename(p)}\nCo z nim zrobić?")
                b1 = box.addButton("Dołącz jako nuty", QMessageBox.AcceptRole)
                b2 = box.addButton("Importuj tekst pieśni", QMessageBox.ActionRole)
                box.addButton(QMessageBox.Cancel)
                box.exec()
                if box.clickedButton() is b1:
                    attach.append(p)
                elif box.clickedButton() is b2:
                    lyrics.append(p)
            else:
                attach.append(p)
        files = []
        for p in attach:
            with open(p, 'rb') as f:
                files.append((os.path.basename(p), f.read()))
        for url in remote:
            try:
                import modul_nuty
                QApplication.setOverrideCursor(Qt.WaitCursor)
                data, ctype, fname = modul_nuty.download(url)
            except Exception as ex:
                self.statusBar().showMessage(f"Nie udało się pobrać {url}: {ex}", 8000)
                continue
            finally:
                QApplication.restoreOverrideCursor()
            if ctype == 'text/html':
                self.statusBar().showMessage("Upuszczono link do strony – pobierz plik w przeglądarce i przeciągnij plik.", 8000)
                continue
            files.append((fname or os.path.basename(url.split('?')[0]) or "plik", data))
        if files:
            self.tabs.setCurrentIndex(2)
            self._attach_downloaded(files)
        if lyrics:
            self.import_paths(lyrics)

    def _attach_downloaded(self, files):
        """files: [(nazwa, bajty)] pobrane w oknie szukania nut – do pieśni, dla której otwarto okno."""
        dlg = getattr(self, 'score_dlg', None)
        sid = getattr(dlg, 'target_sid', None) if dlg else None
        if not sid or not self.db.get(sid):
            if not self.ensure_saved("Aby dołączyć pobrane nuty"):
                return
            sid = self.song['id']
            if dlg:
                self._score_target()
        title = self.db.get(sid)['title']
        have = {bytes(self.db.attachment(a['id'])['data']) for a in self.db.attachments(sid)}
        added, same = [], []
        for name, data in files:
            if bytes(data) in have:                       # ten sam plik już jest przy pieśni
                same.append(name)
                continue
            aid = self.db.add_attachment_bytes(sid, name, data)
            have.add(bytes(data))
            added.append(name)
            self.convert_in_background(aid)
        msg = (f"Dołączono do „{title}”: {', '.join(added)}" if added else "") + \
              (f"  (już były: {', '.join(same)})" if same else "")
        self.statusBar().showMessage(msg, 8000)
        if dlg:
            dlg.status.setText(msg)
        self.pilot_invalidate()
        self.refresh_media()
        self.refresh_list()

    # --- YouTube ---
    def _yt_lines(self):
        return [l for l in (self.song.get('youtube') or '').splitlines() if l.strip()]

    def _yt_store(self, lines):
        self.song['youtube'] = "\n".join(lines)
        self.db.set_youtube(self.song['id'], self.song['youtube'])
        self.refresh_media()

    def youtube_search(self):
        try:
            import modul_youtube
        except Exception as e:
            QMessageBox.critical(self, APP_NAME, f"Brak modułu YouTube:\n{e}")
            return
        dlg = modul_youtube.YouTubeSearchDialog(self.editor_song()['title'], self.settings, self)
        dlg.add_requested.connect(self._yt_add)
        dlg.play_requested.connect(self.play_youtube)
        dlg.exec()

    def youtube_add_link(self):
        url, ok = QInputDialog.getText(self, "Nagranie z YouTube", "Link do nagrania:")
        if ok and url.strip():
            title, ok2 = QInputDialog.getText(self, "Nagranie z YouTube", "Opis (np. wykonawca):")
            self._yt_add(url.strip(), title.strip() if ok2 else "")

    def _yt_add(self, url, title):
        if not self.ensure_saved("Aby zapamiętać nagranie"):
            return
        lines = [l for l in self._yt_lines() if l.split('\t')[0] != url]
        self._yt_store(lines + [f"{url}\t{title}".rstrip()])

    def youtube_remove(self):
        it = self.yt_list.currentItem()
        if it:
            self._yt_store([l for l in self._yt_lines() if l.split('\t')[0] != it.data(Qt.UserRole)])

    def play_youtube_selected(self, mode):
        it = self.yt_list.currentItem() or self.yt_list.item(0)
        if not it:
            QMessageBox.information(self, APP_NAME, "Brak nagrań – wyszukaj lub dodaj link.")
            return
        self.play_youtube(it.data(Qt.UserRole), mode)

    def play_youtube(self, url, mode):
        try:
            import modul_youtube
        except Exception as e:
            QMessageBox.critical(self, APP_NAME, f"Brak modułu YouTube:\n{e}")
            return
        if mode == 'audio':
            self.present_clean_background()
        if self.yt_player:
            self.yt_player.close()
        screen = self.pick_screen() if mode == 'video' else self.screen()
        self.yt_player = modul_youtube.play(url, mode, screen, self)
        if self.yt_player is None and mode != 'browser':
            self.statusBar().showMessage("Odtwarzanie w przeglądarce (brak PySide6-Addons dla wbudowanego odtwarzacza).", 8000)

    # ================= śpiewnik HTML (telefon / tablet) =================
    def _songbook_songs(self, scope):
        if scope == 'set':
            return self.set_songs()
        if scope == 'filter':
            ids = [self.results.topLevelItem(i).child(j).data(0, Qt.UserRole)
                   for i in range(self.results.topLevelItemCount()) for j in range(self.results.topLevelItem(i).childCount())]
            return [s for s in (self.db.get(i) for i in ids) if s]
        return [s for s in (self.db.get(r['id']) for r in self.db.search("")) if s]

    def build_songbook(self, scope, scores, title=None, songs=None, voices=None):
        """Śpiewnik offline HTML. voices – głosy z nut do próby w telefonie (domyślnie dla zestawu)."""
        import modul_html
        songs = self._songbook_songs(scope) if songs is None else songs
        if not songs:
            raise ValueError("Brak pieśni do eksportu.")
        title = title or (f"Zestaw {datetime.date.today()}" if scope == 'set' else "Śpiewnik")

        set_notes_by_sid = {}
        notes_all, seen0 = self.setlist.all_notes(), {}
        for part, sid_ in self.set_entries():
            j = seen0.get(part, 0)
            seen0[part] = j + 1
            nn_ = notes_all.get(part) or []
            set_notes_by_sid.setdefault(sid_, (nn_[j] if j < len(nn_) else {}) or {})

        def atts(sid):
            out = []
            arr = self.song_arrangement(sid, set_notes_by_sid.get(sid))[0]
            lst = list(self.db.attachments(sid))
            if arr:                                       # nuty wybranej aranżacji – pierwsze
                lst.sort(key=lambda a: os.path.splitext(a['name'])[0] != arr)
            for a in lst:
                low = a['name'].lower()
                if low.endswith(('.pdf', '.png', '.jpg', '.jpeg')):
                    out.append((a['name'], a['kind'], self.db.attachment(a['id'])['data']))
                elif low.endswith(SCORE_EXT):
                    d = self.db.get_derived(a['id'])
                    if d and d['pdf']:
                        out.append((a['name'], 'MuseScore', d['pdf']))
            return out

        def progress(i, n, t):
            self.statusBar().showMessage(f"Śpiewnik HTML: {i + 1}/{n} – {t}")
            QApplication.processEvents()

        notes, parts, seen = self.setlist.all_notes(), [], {}
        for part, sid in self.set_entries():             # części zestawu z uwagami dla muzyków
            j = seen.get(part, 0)
            seen[part] = j + 1
            nn = notes.get(part) or []
            if not parts or parts[-1][0] != part:
                parts.append((part, []))
            n_ = {k: v for k, v in ((nn[j] if j < len(nn) else {}) or {}).items() if v}
            arr, _, how = self.song_arrangement(sid, n_)
            if arr and not n_.get('aranzacja'):
                n_['aranzacja'] = arr
            if not n_.get('tonacja'):                    # tonacja z nut (i ostatniej transpozycji)
                auto = self.song_key(sid, arr or None)[0]
                if auto:
                    n_['tonacja'] = auto
            parts[-1][1].append({'id': sid, 'notes': n_})
        if voices is None:
            voices = scope == 'set'

        def voices_for(song):
            try:
                mid = self.song_midi(dict(song, _uwagi=set_notes_by_sid.get(song.get('id'))))
                return modul_html.voices_data(bytes(mid)) if mid else None
            except Exception as e:
                print("głosy do HTML:", e)
                return None
        return modul_html.build_songbook_html(songs, title, atts if scores else None, scores,
                                              set_ids=self.set_ids(), progress=progress, set_parts=parts,
                                              voices_for=voices_for if voices else None)

    def export_html(self, scope=None):
        if scope is None:
            items = ["Cała baza", "Tylko pieśni widoczne na liście (wyszukiwanie / filtr)", "Tylko zestaw"]
            choice, ok = QInputDialog.getItem(self, "Śpiewnik offline HTML", "Co wyeksportować?", items, 0, False)
            if not ok:
                return
            scope = ['all', 'filter', 'set'][items.index(choice)]
        scores = QMessageBox.question(self, "Śpiewnik offline HTML",
                                      "Dołączyć nuty (PDF i zdjęcia) – tryb dla organisty i chóru na tablecie?\n"
                                      "Plik będzie większy.") == QMessageBox.Yes
        base = self.mass_title().replace(":", ".") if scope == "set" else "Spiewnik"
        last = self.settings.value("html_dir", self.settings.value("export_dir", os.path.expanduser("~")))
        path, _ = QFileDialog.getSaveFileName(self, "Śpiewnik offline HTML", os.path.join(last, sanitize_name(base) + ".html"),
                                              "Strona HTML (*.html)")
        if not path:
            return
        if not path.lower().endswith('.html'):
            path += '.html'
        self.settings.setValue("html_dir", os.path.dirname(path))
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            text = self.build_songbook(scope, scores, base.replace('_', ' '))
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
            self.statusBar().showMessage(f"Zapisano śpiewnik: {path} ({len(text.encode()) // 1024} KB)", 8000)
        except Exception as e:
            QMessageBox.critical(self, APP_NAME, f"Błąd eksportu:\n{e}")
        finally:
            QApplication.restoreOverrideCursor()

    # ================= diagnostyka zawieszeń =================
    def diag_folder(self):
        return os.path.dirname(os.path.abspath(self.db.path))

    def start_diagnostics(self, quiet=False):
        import modul_diagnostyka as md
        path = md.start(self.diag_folder(), info=[("wersja", f"{VERSION} ({VERSION_LINE})"), ("baza", self.db.path)])
        self.settings.setValue("diagnostyka", True)
        if not quiet:
            self.statusBar().showMessage(f"Diagnostyka zawieszeń włączona – zapis do: {path}", 10000)
        return path

    def toggle_diagnostics(self):
        """Pomoc → Diagnostyka zawieszeń: zapis zawieszeń okna (ze stosem wywołań) i wolnych funkcji do pliku."""
        import modul_diagnostyka as md
        box = QMessageBox(self)
        box.setWindowTitle("Diagnostyka zawieszeń")
        if md.running():
            path = md.stop()
            self.settings.setValue("diagnostyka", False)
            box.setText("Diagnostyka wyłączona. Dziennik zapisano w pliku:\n\n" + path +
                        "\n\nWyślij ten plik (i ewentualnie plik „….awarie.txt” obok) autorom programu "
                        "albo prześlij go w rozmowie – pokaże, co zatrzymywało program.")
        else:
            path = self.start_diagnostics(quiet=True)
            box.setText("Diagnostyka włączona – także po ponownym uruchomieniu programu.\n\nDziennik:\n" + path +
                        "\n\nPoprowadź pokaz jak zwykle (także z pilota), aż wystąpi zatrzymanie. Potem wyłącz "
                        "diagnostykę tym samym poleceniem (Pomoc → Diagnostyka zawieszeń) i wyślij plik.\n\n"
                        "Program zapisuje: każde zawieszenie okna dłuższe niż 0,25 s (miejsce w kodzie, w którym stoi), "
                        "wolne funkcje (od 40 ms), błędy i ostrzeżenia. Plik nie zawiera tekstów pieśni i nigdzie "
                        "nie jest wysyłany.")
        b_dir = box.addButton("📂 Otwórz folder", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Ok)
        box.exec()
        if box.clickedButton() is b_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    # ================= pilot w telefonie =================
    def open_pilot(self, mode=None):
        """Pilot w telefonie. mode: None – pełny pilot (menu Pokaz); 'zestaw' / 'nuty' – z widoku Zestaw."""
        if not isinstance(mode, str):
            mode = None
        try:
            import modul_pilot
        except Exception as e:
            QMessageBox.critical(self, APP_NAME, f"Brak modułu pilota:\n{e}")
            return
        if self.pilot is None or not self.pilot.running:
            self.pilot_set = False
            self.pilot = modul_pilot.PilotServer(self.db.path, self)
            self.pilot.note = _diag
            if getattr(self, '_pilot_pins', None):  # ponowne włączenie: ten sam PIN – telefony nie tracą połączenia
                self.pilot.token, self.pilot.view_token = self._pilot_pins
            self.pilot.command.connect(self.on_pilot_command)
            self.pilot.uploaded.connect(self.on_pilot_upload)
            self.pilot.songbook_wanted.connect(self.on_pilot_songbook)
            self.pilot.song_wanted.connect(self.on_pilot_song)
            try:
                self.pilot.start()
            except Exception as e:
                QMessageBox.critical(self, APP_NAME, str(e))
                self.pilot = None
                return
            self._pilot_ver = None
            self.pilot_publish()
            self.pilot_timer.start()
        if mode in ('zestaw', 'nuty'):
            self.pilot_set = True                   # podgląd na telefonie: slajdy zestawu, także przed pokazem
            self._pilot_ver = None
            self.pilot_publish()
            dlg = modul_pilot.PilotDialog(self.pilot, self, modes=('zestaw', 'nuty'), mode=mode)
        else:
            dlg = modul_pilot.PilotDialog(self.pilot, self)
        dlg.resize(460, 600)
        res = dlg.exec()
        self._pilot_pins = (dlg.server.token, dlg.server.view_token)
        if res == 2:
            self.pilot_timer.stop()
            self.pilot = None
            self.statusBar().showMessage("Pilot wyłączony.", 4000)
        else:
            self.statusBar().showMessage(f"Pilot działa: {self.pilot.url(False)}  PIN {self.pilot.token}")

    def pilot_invalidate(self):
        self._pilot_set_cache = (None, None, None, None)  # baza się zmieniła – dane zestawu i pieśni policz od nowa
        self._pilot_song_cache = (0, None, [])
        if self.pilot:
            self.pilot.invalidate()
            if not self.present:                    # w pokazie slajdy się nie zmieniają – miniatury zostają
                self._pilot_ver = None

    def _pilot_thumb_step(self):
        """Kilka miniatur na raz (do ~20 ms), żeby pokaz na rzutniku nie stawał przy dużym zestawie."""
        import modul_pilot
        job = self._thumb_job
        if not job or not self.pilot or not self.pilot.running:
            self.thumb_timer.stop()
            return
        t0 = time.perf_counter()
        deck, imgs = job['deck'], job['imgs']
        while len(imgs) < len(deck) and time.perf_counter() - t0 < 0.02:
            imgs.append(modul_pilot.render_thumb(deck[len(imgs)], paint_slide))
        if len(imgs) >= len(deck):
            self.thumb_timer.stop()
            self.pilot_publish()

    def _pilot_deck(self):
        if self.present:
            return self.present.deck, self.present.i
        if self.pilot_set:                          # pilot zestawu przed pokazem – slajdy zestawu od początku
            deck = self._pilot_setdeck()
            if deck:
                return deck, 0
        return self.deck, max(0, self.thumbs.currentRow())

    def _pilot_setdeck(self):
        """Slajdy zestawu do podglądu w pilocie (budowane tylko po zmianie zestawu)."""
        key = (tuple(self.set_items()), json.dumps(self.setlist.all_notes(True), sort_keys=True, default=str),
               self.sep_chk.isChecked())
        if self._pilot_set_deck[0] != key:
            songs = self.set_songs(with_text=True)
            self._pilot_set_deck = (key, build_set_deck(songs, self.sep_chk.isChecked()) if songs else [])
        return self._pilot_set_deck[1]

    def pilot_publish(self):
        if not self.pilot or not self.pilot.running:
            return
        deck, idx = self._pilot_deck()
        base = f"{id(deck)}-{len(deck)}"
        images = None
        if base != self._pilot_ver:                 # nowe slajdy – miniatury powstają w tle (thumb_timer)
            self._pilot_ver = base
            self._thumb_job = {'deck': deck, 'imgs': [], 'sent': False}
            self.thumb_timer.start()
            images = []
        job = self._thumb_job
        done = bool(job) and len(job['imgs']) >= len(job['deck'])
        if done and not job['sent']:
            images, job['sent'] = list(job['imgs']), True
        ver = base if done else base + "-p"         # telefon dociąga miniatury, gdy są gotowe
        sid = deck[idx].song_id if deck and 0 <= idx < len(deck) and deck[idx].song_id else None
        if not sid and deck and 0 <= idx < len(deck):     # przerwa między pieśniami – muzycy widzą następną
            sid = next((sl.song_id for sl in deck[idx:] if sl.song_id), None)
        sid = sid or (self.song or {}).get('id')
        if self._pilot_song_cache[0] != sid:             # pieśń i jej załączniki – raz na pieśń
            song_ = self.db.get(sid) if sid else None
            self._pilot_song_cache = (sid, song_, [{'id': a['id'], 'name': a['name'], 'kind': a['kind']}
                                                  for a in self.db.attachments(sid)] if sid else [])
        song, atts = self._pilot_song_cache[1], self._pilot_song_cache[2]
        entries, notes = self.set_entries(), self.setlist.all_notes()
        ckey = (tuple(self.set_items()), json.dumps(self.setlist.all_notes(True), sort_keys=True, default=str,
                                                     ensure_ascii=False))
        if self._pilot_set_cache[0] != ckey:            # zestaw się zmienił – policz raz
            self._pilot_set_cache = (ckey, self._pilot_set_notes(entries, notes), [
                {'id': sid_, 'part': part if part != FREE_PART else '', 'song': (self.db.get(sid_) or {}).get('title', ''),
                 'title': (f"{part}: " if part != FREE_PART else "") + (self.db.get(sid_) or {}).get('title', '')}
                for part, sid_ in entries], self._pilot_set_texts())
        set_notes, setlist, set_texts = self._pilot_set_cache[1], self._pilot_set_cache[2], self._pilot_set_cache[3]
        set_index = -1
        if deck and self.present_set:                   # pozycja zestawu = kolejny ciąg slajdów jednej pieśni
            runs, prev = [], None
            nxt = next((k for k in range(idx, len(deck)) if deck[k].song_id), idx)
            for k, sl in enumerate(deck[:nxt + 1]):
                if sl.song_id and sl.song_id != prev:
                    runs.append(sl.song_id)
                prev = sl.song_id
            starts = self._set_run_starts(deck)
            if len(starts) == len(entries) and runs:
                set_index = len(runs) - 1
        if set_index < 0 and sid:
            set_index = next((k for k, (_, e) in enumerate(entries) if e == sid), -1)
        cur_items = deck[idx].items if deck and 0 <= idx < len(deck) else []
        state = {
            'ver': ver, 'presenting': self.present is not None, 'set_mode': bool(self.present_set),
            'index': idx, 'count': len(deck), 'black': bool(self.present and self.present.black),
            'clean': bool(self.present and self.present.clean),
            'title': (deck[idx].title if deck and 0 <= idx < len(deck) else self.editor_song()['title']),
            'slides': [{'song': s.title} for s in deck],
            'setlist': setlist,
            'set_title': self.mass_title(), 'set_kind': self.set_kind(),
            'song_id': sid, 'song_title': song['title'] if song else '', 'attachments': atts,
            'set_index': set_index, 'set_notes': set_notes, 'set_texts': set_texts,
            'slide_items': [{'kind': k, 'text': MS.plain(t)} for k, t in cur_items],
            'song_ver': hash(tuple((song or {}).get(k, '') for k in ('title', 'refren', 'zwrotki_raw', 'akordy'))) & 0xffffffff,
        }
        self.pilot.publish(state, images)

    def _pilot_set_texts(self):
        """Fragmenty tekstowe zestawu dla telefonu: {'at': numer pieśni, przed którą stoi, 'part', 'label', 'text'}."""
        out, k, seen = [], 0, {}
        for part, sid in self.set_items():
            j = seen.get(part, 0)
            seen[part] = j + 1
            if sid != TEXT_SID:
                k += 1
                continue
            fr = self.setlist.notes(part, j).get('fragment') or {}
            if (fr.get('tekst') or '').strip():
                out.append({'at': k, 'part': part if part != FREE_PART else '', 'label': frag_label(fr),
                            'text': fr['tekst'].strip(), 'typ': fr.get('typ') or 'czytany'})
        return out

    def _pilot_set_notes(self, entries, notes):
        """Uwagi dla muzyków równolegle do pozycji zestawu (aranżacja, tonacja z nut) – liczone raz na zestaw.
        Tekst dnia do melodii i fragmenty przy pieśni – gotowe do pokazania (nagłówek, bloki z etykietami)."""
        set_notes, seen = [], {}
        for part, e_sid in entries:
            j = seen.get(part, 0)
            seen[part] = j + 1
            nn = notes.get(part) or []
            sn = {k: v for k, v in ((nn[j] if j < len(nn) else {}) or {}).items() if v}
            dz = sn.pop('dzien', None)
            if has_day_text(dz):
                sn['dzien_tytul'] = day_heading(dz)
                sn['dzien_bloki'] = [{'label': _ui("Ref.") if lab == _ui("Refren:") else
                                      ((re.sub(r"\D", "", lab) + ".") if lab and re.search(r"\d", lab) else ""),
                                      'lines': lines} for lab, lines in day_blocks(dz)]
            frs = sn.pop('fragmenty', None)
            if frs:
                sn['fragmenty'] = [{'label': frag_label(f), 'text': f['tekst'].strip()} for f in frs
                                   if (f.get('tekst') or '').strip()]
            arr = self.song_arrangement(e_sid, sn)[0]
            if arr and not sn.get('aranzacja'):
                sn['aranzacja'] = arr
            if not sn.get('tonacja'):                   # tonacja z nut, gdy nikt jej nie wpisał
                auto = self.song_key(e_sid, arr or None)[0]
                if auto:
                    sn['tonacja'] = auto
            set_notes.append(sn)
        return set_notes

    @staticmethod
    def _set_run_starts(deck):
        """Indeksy pierwszych slajdów kolejnych pieśni w pokazie zestawu."""
        out, prev = [], None
        for k, sl in enumerate(deck):
            if sl.song_id and sl.song_id != prev:
                out.append(k)
            prev = sl.song_id
        return out

    def on_pilot_song(self, sid):
        """Tekst, akordy i nuty pieśni dla widoku muzyka na tablecie (wątek okna)."""
        song = self.db.get(sid)
        if not song:
            self.pilot.provide_song(sid, None)
            return
        blocks = []
        for label, lines in song_blocks(dict(song, config=dict(song.get('config') or {}, powtarzaj_refren=False))):
            kind = 'ref' if label == "Refren:" else 'verse'
            num = re.match(r"Zwrotka (\d+):", label or "")
            blocks.append({'kind': kind, 'label': "Ref." if kind == 'ref' else (num.group(1) + "." if num else ""),
                           'lines': lines})
        view = ('.pdf', '.png', '.jpg', '.jpeg') + SCORE_EXT
        atts = [{'id': a['id'], 'name': a['opis'] or a['name']} for a in self.db.attachments(sid)
                if a['name'].lower().endswith(view)]
        self.pilot.provide_song(sid, {'id': sid, 'title': song['title'], 'blocks': blocks,
                                      'chords': song.get('akordy', '') or '', 'scores': atts,
                                      'cat': song.get('kategoria', ''), 'src': song.get('spiewnik', '')})

    def on_pilot_command(self, c):
        cmd, arg = c.get('cmd'), c.get('arg')
        _diag(f"pilot: {cmd} {'' if arg is None else arg}{' (zestaw)' if c.get('set') else ''}")
        p = self.present
        if c.get('set') and cmd in ('next', 'prev', 'goto', 'start', 'open_set', 'next_song', 'prev_song') \
                and not (p and self.present_set):
            # pilot zestawu: pierwszy ruch otwiera pokaz zestawu (od wskazanego slajdu), nigdy pojedynczej pieśni
            if not self.set_songs():
                self.statusBar().showMessage("Pilot zestawu: zestaw jest pusty – dodaj pieśni.", 8000)
                return
            self.present_setlist()
            if self.present and cmd == 'goto' and isinstance(arg, int):
                self.present.show_index(arg)
            self.pilot_publish()
            return
        if cmd in ('next_song', 'prev_song') and p:
            p.do_action(cmd)
            self.pilot_publish()
            return
        if cmd == 'goto_entry' and isinstance(arg, int):
            entries = self.set_entries()
            if not 0 <= arg < len(entries):
                return
            if not (p and self.present_set):
                self.present_setlist()
                p = self.present
            if p:
                starts = self._set_run_starts(p.deck)
                if len(starts) == len(entries):
                    p.show_index(starts[arg])
                else:
                    k = next((i for i, sl in enumerate(p.deck) if sl.song_id == entries[arg][1]), None)
                    if k is not None:
                        p.show_index(k)
            self.pilot_publish()
            return
        if cmd in ('next', 'prev', 'goto'):
            if not p:
                start = int(arg) if cmd == 'goto' and isinstance(arg, int) else max(0, self.thumbs.currentRow())
                self.start_present(start)
                return
            i = p.i + 1 if cmd == 'next' else p.i - 1 if cmd == 'prev' else int(arg) if isinstance(arg, int) else p.i
            p.show_index(i)
        elif cmd == 'black' and p:
            p.black = not p.black
            p.update()
        elif cmd == 'clean' and p:
            p.set_clean(not p.clean)
        elif cmd == 'start':
            self.start_present(max(0, self.thumbs.currentRow()))
        elif cmd == 'stop' and p:
            p.close()
        elif cmd == 'open_set':
            self.present_setlist()
        elif cmd == 'open_song' and isinstance(arg, int):
            if self.dirty:
                if self.song and self.song.get('id'):
                    self.save_song()                     # pilot nie może pytać – zapisz zmiany
                else:
                    self.statusBar().showMessage("Pilot: na komputerze jest niezapisana nowa pieśń – najpierw ją zapisz.", 8000)
                    return
            s = self.db.get(arg)
            if not s:
                return
            self.load_into_editor(s)
            if p and not self.present_set:
                p.set_deck(self.deck)
                p.show_index(0)
            else:
                self.start_present(0)
        self.pilot_publish()

    def on_pilot_upload(self, sid, name, data):
        if not self.db.get(sid):
            return
        aid = self.db.add_attachment_bytes(sid, name, data)
        self.convert_in_background(aid)
        self.pilot_invalidate()
        if self.song and self.song.get('id') == sid:
            self.refresh_media()
        self.refresh_list()
        self.statusBar().showMessage(f"Z telefonu dodano: {name}", 6000)

    def on_pilot_songbook(self, scope, scores):
        try:
            text = self.build_songbook(scope, scores)
            name = ("Zestaw" if scope == 'set' else "Spiewnik") + f"_{datetime.date.today()}.html"
            self.pilot.provide_songbook(scope, scores, text.encode('utf-8'), name)
            self.statusBar().showMessage(f"Pilot: wysłano śpiewnik offline ({len(text.encode()) // 1024} KB)", 6000)
        except Exception as e:
            self.pilot.provide_songbook(scope, scores, None, "")
            self.statusBar().showMessage(f"Pilot: błąd śpiewnika – {e}", 8000)

    # ================= import =================
    def import_files(self):
        last = self.settings.value("import_dir", os.path.expanduser("~"))
        paths, _ = QFileDialog.getOpenFileNames(self, "Import pieśni", last,
                                                "Teksty (*.docx *.odt *.pdf *.txt *.html *.htm *.json *.pptx *.pptm *.ppt *.odp);;"
                                                "Prezentacje (*.pptx *.pptm *.ppsx *.ppt *.pps *.odp *.zip);;"
                                                "Nuty ze słowami (*.mscz *.mscx *.musicxml *.mxl *.xml *.pdf *.mid *.kar);;Wszystkie (*)")
        if not paths:
            return
        self.settings.setValue("import_dir", os.path.dirname(paths[0]))
        self.import_paths(paths)

    def search_online(self):
        """Okno: teksty w śpiewnikach internetowych → nuty w MuseScore (melodia, potem aranżacje) → dostępność dla bazy."""
        import modul_szukaj as ms
        if getattr(self, 'online_dlg', None) and self.online_dlg.isVisible():
            self.online_dlg.raise_()
            self.online_dlg.activateWindow()
            return

        def songs(scope):
            if scope == 'all':
                ids = [r['id'] for r in self.db.search("")]
            else:
                ids = []
                for i in range(self.results.topLevelItemCount()):
                    top = self.results.topLevelItem(i)
                    ids += [top.child(j).data(0, Qt.UserRole) for j in range(top.childCount())] or \
                        ([top.data(0, Qt.UserRole)] if top.data(0, Qt.UserRole) else [])
            return [s for s in (self.db.get(i) for i in ids if i) if s]

        def import_song(sg):
            if not self.maybe_save():
                return
            song = {'title': sg['title'], 'refren': sg.get('refren', ''), 'zwrotki_raw': sg.get('zwrotki_raw', ''),
                    'uwagi': sg.get('uwagi', ''), 'kategoria': sg.get('kategoria', ''), 'tagi': sg.get('tagi', ''),
                    'zrodlo': sg.get('zrodlo', ''), 'youtube': sg.get('youtube', ''),
                    'config': dict(self.default_cfg(), numeruj=sg.get('zwrotki_raw', '').count("\n\n") > 0)}
            self.new_song(ask=False, song=song)     # przy zapisie: pytanie o połączenie z podobną pieśnią w bazie
            self.raise_()
            self.statusBar().showMessage("Wczytano do edytora – sprawdź i zapisz (Ctrl+S).", 6000)

        def insert(sg):
            cur = self.editor_song()
            if (cur.get('refren') or cur.get('zwrotki_raw')) and QMessageBox.question(
                    self, APP_NAME, "Bieżąca pieśń ma już tekst. Zastąpić go tekstem ze śpiewnika?") != QMessageBox.Yes:
                return
            cur['refren'], cur['zwrotki_raw'] = sg.get('refren', ''), sg.get('zwrotki_raw', '')
            cur['title'] = cur.get('title') or sg['title']
            if sg.get('zrodlo') and not cur.get('zrodlo'):
                cur['zrodlo'] = sg['zrodlo']
            self.load_into_editor(cur)
            self.set_dirty(True)
            self.statusBar().showMessage("Wstawiono tekst – sprawdź i zapisz (Ctrl+S).", 6000)

        q = self.editor_song().get('title') or self.search.text()
        self.online_dlg = ms.SearchDialog(self.db.con, q, songs, import_song, insert, self.search_scores, self)
        self.online_dlg.show()

    def import_collection(self, coll, source=""):
        """Import wielu pieśni z jednej strony / pliku (np. dział śpiewnika internetowego)."""
        import modul_przeglad as mpz
        import modul_prezentacje as mp
        if not self.maybe_save():
            return
        cats = sorted(set(DEFAULT_CATEGORIES) | {c for c, _ in self.db.categories() if c})
        try:
            extra = json.loads(QSettings("LiberCanticorum", "LiberCanticorum").value("extra_sources", "[]") or "[]")
        except Exception:
            extra = []
        srcs = sorted({s for s, _ in self.db.sources() if s} | {n for _, n in SPIEWNIKI_ADRESY} | set(extra), key=fold)
        dlg = mpz.ReviewDialog(coll, lambda sg: self.db.find_similar(sg['title'], sg.get('refren', ''),
                                                                     sg.get('zwrotki_raw', '')),
                               cats, source, self, get_fn=self.db.get, sources=srcs,
                               rebuild_fn=lambda sl, t, c: mp.song_from_slides(sl, t, c))
        if not dlg.exec():
            return
        songs = dlg.chosen()
        if not songs:
            return
        self.db.snapshot(f"Import {len(songs)} pieśni: {source or coll.get('naglowek') or 'zbiór'}")
        merged, same = [], []
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog("Importuję pieśni…", "Przerwij", 0, len(songs), self)
        pd.setMinimumDuration(300)
        ok, errors = [], []
        for i, sg in enumerate(songs):
            if pd.wasCanceled():
                break
            pd.setValue(i)
            pd.setLabelText(sg['title'])
            QApplication.processEvents()
            song = {'title': sg['title'], 'refren': sg['refren'], 'zwrotki_raw': sg['zwrotki_raw'],
                    'uwagi': sg['uwagi'], 'tagi': sg.get('tagi', ''), 'kategoria': sg.get('kategoria', ''),
                    'zrodlo': source, 'youtube': sg.get('youtube', ''), 'akordy': sg.get('akordy', ''),
                    'spiewnik': sg.get('spiewnik', ''),
                    'config': dict(self.default_cfg(),
                                   numeruj=sg.get('numeruj', sg['zwrotki_raw'].count("\n\n") > 0))}
            try:
                label = (sg.get('uwagi') or '').split(" | ")[0] or source or sg['title']
                if sg.get('_akcja') == 'merge' and sg.get('_cel') and self.db.get(sg['_cel']):
                    song, what = self.db.merge_import(sg['_cel'], song, version_name=label)
                    if not what or what == ["tekst bez zmian"]:
                        same.append(sg['title'])
                    else:
                        merged.append(f"{sg['title']} → {song['title']}" + (f" ({', '.join(what)})" if what else ""))
                else:
                    self.db.save(song)
                    label = ""
                have = {(a['name'], a['size']) for a in self.db.attachments(song['id'])}
                if dlg.mp3.isChecked() and song.get('id'):
                    import modul_nuty
                    for line in song['youtube'].splitlines():
                        u = line.split("\t")[0]
                        if re.search(r"\.(mp3|ogg|m4a|wav)(\?|$)", u, re.I):
                            data, _, fname = modul_nuty.download(u)
                            name = fname or urllib.parse.unquote(u.rsplit('/', 1)[-1].split('?')[0])
                            if (name, len(data)) not in have:
                                self.db.add_attachment_bytes(song['id'], name, data, label)
                if getattr(dlg, 'pages', None) is not None and dlg.pages.isChecked() and sg.get('pdf') \
                        and sg.get('strony') and song.get('id'):
                    import modul_slowa_z_nut as sn
                    if sg.get('regiony'):                   # nuty-obrazki: tylko fragmenty stron z tą częścią
                        import modul_pdf_obrazy as mo
                        data = mo.render_regions(sg['pdf'], sg['regiony'])
                    else:
                        data = sn.pdf_pages_bytes(sg['pdf'], sg['strony'])
                    safe = re.sub(r'[\\/:*?"<>|]+', ' ', sg['title']).strip() or "nuty"
                    if (f"{safe} – nuty.pdf", len(data)) not in have:
                        self.db.add_attachment_bytes(song['id'], f"{safe} – nuty.pdf", data,
                                                     (sg.get('uwagi') or '').split(" | ")[0])
                ok.append(sg['title'])
            except Exception as e:
                errors.append(f"{sg['title']}: {e}")
        pd.setValue(len(songs))
        self.pilot_invalidate()
        self.refresh_filters()
        self.refresh_list()
        n_new = len(ok) - len(merged) - len(same)
        msg = f"Nowe pieśni: {n_new}."
        if merged:
            msg += f"\nDołączone do istniejących: {len(merged)}\n  " + "\n  ".join(merged[:15])
        if same:
            msg += f"\nJuż były w bazie z tym samym tekstem (uzupełniono tylko uwagi, tagi, nuty): {len(same)}"
        msg += "\n\nZmiany można cofnąć: Plik → Cofnij ostatnie zmiany w bazie…"
        if errors:
            msg += "\n\nBłędy:\n  " + "\n  ".join(errors[:12])
        QMessageBox.information(self, APP_NAME, msg)

    def import_songbook_pdf(self, path):
        """Śpiewnik PDF z wieloma pieśniami z nutami → lista do zaznaczenia (słowa + strony z nutami)."""
        import modul_slowa_z_nut as sn
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog("Czytam śpiewnik…", None, 0, 100, self)
        pd.setWindowTitle(APP_NAME)
        pd.setMinimumDuration(200)

        def prog(i, n):
            pd.setValue(int(100 * i / max(n, 1)))
            QApplication.processEvents()
        try:
            coll = sn.songbook_pdf(path, prog)
        except Exception as e:
            coll = None
            QMessageBox.warning(self, APP_NAME, f"Nie udało się odczytać śpiewnika:\n{e}")
        finally:
            pd.close()
        if not coll:
            return False
        self.import_collection(coll, os.path.basename(path))
        return True

    def import_image_songbook_pdf(self, path):
        """Śpiewnik, w którym nuty są obrazkami, a tekstem tylko nagłówki (msze: Kyrie, Sanctus…)."""
        import modul_pdf_obrazy as mo
        from PySide6.QtWidgets import QProgressDialog
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok = mo.looks_like_image_songbook(path)
        finally:
            QApplication.restoreOverrideCursor()
        if not ok:
            return False
        pd = QProgressDialog("Czytam śpiewnik (nuty są obrazkami" + (", odczyt OCR" if mo.ocr_available() else "")
                             + ")…", None, 0, 100, self)
        pd.setWindowTitle(APP_NAME)
        pd.setMinimumDuration(200)

        def prog(i, k):
            pd.setValue(int(100 * i / max(k, 1)))
            QApplication.processEvents()
        try:
            coll = mo.collection(path, prog)
        except Exception as e:
            coll = None
            QMessageBox.warning(self, APP_NAME, f"Nie udało się odczytać śpiewnika:\n{e}")
        finally:
            pd.close()
        if not coll:
            return False
        self.import_collection(coll, os.path.basename(path))
        return True

    def import_text_songbook_pdf(self, path):
        """Śpiewnik tekstowy PDF (numerowane tytuły, zwrotki, akordy) → lista pieśni do zaznaczenia."""
        import modul_pdf_tekst as pt
        from PySide6.QtWidgets import QProgressDialog
        try:
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(path)
            n = len(doc)
            doc.close()
        except Exception:
            return False
        if n < 2:
            return False
        pd = QProgressDialog("Czytam śpiewnik…", None, 0, 100, self)
        pd.setWindowTitle(APP_NAME)
        pd.setMinimumDuration(300)

        def prog(i, k):
            pd.setValue(int(100 * i / max(k, 1)))
            QApplication.processEvents()
        try:
            coll = pt.collection(path, prog)
        except Exception:
            coll = None
        finally:
            pd.close()
        if not coll or len(coll['piesni']) < 3:
            return False
        self.import_collection(coll, os.path.basename(path))
        return True

    def import_start(self):
        """Kafelek Start: pojedyncze pliki albo cały folder z prezentacjami."""
        box = QMessageBox(self)
        box.setWindowTitle("Import")
        box.setText("Co chcesz zaimportować?")
        b_files = box.addButton("📄 Pliki (PDF, DOCX, TXT, PowerPoint, nuty)…", QMessageBox.AcceptRole)
        b_dir = box.addButton("📂 Cały folder z prezentacjami (PowerPoint, Impress)…", QMessageBox.AcceptRole)
        b_zip = box.addButton("🗜 Folder spakowany (ZIP)…", QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() is b_files:
            self.import_files()
        elif box.clickedButton() is b_dir:
            self.import_presentation_folder()
        elif box.clickedButton() is b_zip:
            last = self.settings.value("import_dir", os.path.expanduser("~"))
            path, _ = QFileDialog.getOpenFileName(self, "Folder z prezentacjami spakowany ZIP", last, "ZIP (*.zip)")
            if path:
                self.settings.setValue("import_dir", os.path.dirname(path))
                self.import_presentation_zip(path)

    def import_presentation_zip(self, path):
        """Archiwum ZIP z prezentacjami: rozpakowanie samych prezentacji do folderu tymczasowego i import jak z folderu."""
        import modul_prezentacje as mp
        import tempfile
        with tempfile.TemporaryDirectory(prefix="lc_zip_") as tmp:
            try:
                QApplication.setOverrideCursor(Qt.WaitCursor)
                n = mp.extract_presentations(path, tmp)
            except Exception as e:
                QMessageBox.critical(self, APP_NAME, f"Nie udało się otworzyć archiwum:\n{e}")
                return
            finally:
                QApplication.restoreOverrideCursor()
            if not n:
                QMessageBox.information(self, APP_NAME, "W archiwum nie ma prezentacji (.pptx, .ppt, .odp).")
                return
            root = tmp
            subs = [d for d in os.listdir(tmp) if os.path.isdir(os.path.join(tmp, d))]
            if len(subs) == 1 and not [f for f in os.listdir(tmp) if os.path.isfile(os.path.join(tmp, f))]:
                root = os.path.join(tmp, subs[0])          # ZIP z jednym folderem w środku
            self.import_presentations(mp.find_presentations(root), os.path.splitext(os.path.basename(path))[0])

    def import_presentation_folder(self):
        import modul_prezentacje as mp
        last = self.settings.value("import_dir", os.path.expanduser("~"))
        folder = QFileDialog.getExistingDirectory(self, "Folder z prezentacjami pieśni (podfoldery = kategorie)", last)
        if not folder:
            return
        self.settings.setValue("import_dir", folder)
        items = mp.find_presentations(folder)
        if not items:
            QMessageBox.information(self, APP_NAME, "W tym folderze nie ma prezentacji (.pptx, .ppt, .odp).")
            return
        self.import_presentations(items, os.path.basename(os.path.normpath(folder)))

    def import_presentations(self, items, source=""):
        """items: [(ścieżka, kategoria)] – każda prezentacja to jedna pieśń, slajd to zwrotka, powtórzony slajd to refren."""
        import modul_prezentacje as mp
        from PySide6.QtWidgets import QProgressDialog
        pd = QProgressDialog("Czytam prezentacje…", "Przerwij", 0, len(items), self)
        pd.setWindowTitle("Import prezentacji")
        pd.setMinimumDuration(300)
        songs, errors, seen, dup = [], [], {}, 0
        for i, (path, cat) in enumerate(items):
            if pd.wasCanceled():
                return
            pd.setValue(i)
            pd.setLabelText(os.path.basename(path))
            QApplication.processEvents()
            try:
                # zwykle jedna pieśń; zbiór refrenów psalmów / aklamacji („psalm.pptx”) – każdy slajd osobno
                found = mp.songs_from_file(path, cat)
            except Exception as e:
                errors.append(f"{os.path.basename(path)}: {e}")
                continue
            if not any(sg['refren'].strip() or sg['zwrotki_raw'].strip() for sg in found):
                errors.append(f"{os.path.basename(path)}: brak tekstu na slajdach")
                continue
            where = os.path.join(cat, os.path.basename(path)) if cat else os.path.basename(path)
            for sg in found:
                if not (sg['refren'].strip() or sg['zwrotki_raw'].strip()):
                    continue
                key = (fold(sg['title']), fold(sg['refren'] + sg['zwrotki_raw']))
                if key in seen:                     # ta sama pieśń w kilku folderach – raz, z kategorią z podfolderu
                    dup += 1
                    first = songs[seen[key]]
                    if cat and not first['kategoria']:
                        first['kategoria'] = cat
                        first['uwagi'] = " | ".join(x for x in (where, sg['uwagi']) if x)
                    continue
                seen[key] = len(songs)
                sg['uwagi'] = " | ".join(x for x in (where, sg['uwagi']) if x)
                songs.append(sg)
        pd.setValue(len(items))
        if not songs:
            QMessageBox.warning(self, APP_NAME, "Nie odczytano żadnej pieśni.\n\n" + "\n".join(errors[:12]))
            return
        head = f"Prezentacje: {len(songs)} pieśni"
        if dup:
            head += f" (pominięto {dup} powtórzonych w kilku folderach)"
        if errors:
            head += f"; nie odczytano {len(errors)} plików"
        if errors:
            QMessageBox.information(self, APP_NAME, "Tych plików nie udało się odczytać:\n  " + "\n  ".join(errors[:20]) +
                                    ("\n  …" if len(errors) > 20 else ""))
        self.import_collection({'naglowek': head, 'kategoria': '', 'piesni': songs}, source or "prezentacje")

    def import_paths(self, paths):
        import modul_prezentacje as mp
        zips = [p for p in paths if p.lower().endswith('.zip') and mp.zip_has_presentations(p)]
        for z in zips:
            self.import_presentation_zip(z)
        paths = [p for p in paths if p not in zips]
        if not paths:
            return
        pres = [p for p in paths if mp.is_presentation(p)]
        if pres:
            self.import_presentations([(p, "") for p in pres], os.path.basename(os.path.dirname(pres[0])))
            paths = [p for p in paths if p not in pres]
            if not paths:
                return
        if len(paths) == 1 and paths[0].lower().endswith('.pdf'):
            import modul_slowa_z_nut as sn
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                book = sn.looks_like_songbook(paths[0])
            finally:
                QApplication.restoreOverrideCursor()
            if book and self.import_songbook_pdf(paths[0]):
                return
            if not book and self.import_image_songbook_pdf(paths[0]):
                return
            if not book and self.import_text_songbook_pdf(paths[0]):
                return
        if len(paths) == 1 and not paths[0].lower().endswith('.json'):
            try:
                text, hint, first = read_any(paths[0])
            except Exception as e:
                QMessageBox.critical(self, APP_NAME, f"Nie udało się odczytać pliku:\n{e}")
                return
            import modul_zbior as zb
            coll = zb.parse_collection(text, os.path.splitext(os.path.basename(paths[0]))[0])
            if coll:
                self.import_collection(coll, os.path.basename(paths[0]))
                return
            import modul_akordy as ak
            text, chords = ak.separate(text)              # akordy nad słowami → osobno (widok dla gitarzystów)
            pre = best_lyrics_range(text) if not first else None
            dlg = ImportDialog(text, hint, first, pre, self)
            if dlg.exec() and self.maybe_save():
                s = dlg.result_song()
                if chords:
                    cl = chords.splitlines()
                    if cl and fold(cl[0]) == fold(s.get('title', '')):
                        cl = cl[1:]
                    s['akordy'] = "\n".join(cl).strip("\n")
                s['zrodlo'] = os.path.basename(paths[0])
                s['config'] = dict(self.default_cfg(), numeruj=s['config']['numeruj'])
                self.new_song(ask=False, song=s)
                if self._is_score_file(paths[0]):
                    self._pending_attach = paths[0]
                    self.statusBar().showMessage("Po zapisaniu pieśni plik nut zostanie do niej dołączony.", 10000)
            return
        self.batch_import(paths)

    def batch_import(self, paths):
        cat, ok = QInputDialog.getItem(self, "Import", "Kategoria dla importowanych pieśni (można zmienić później):",
                                       [""] + DEFAULT_CATEGORIES, 0, True)
        cat = cat.strip() if ok else ""
        self.db.snapshot(f"Import {len(paths)} plików")
        ok_list, skipped, errors = [], [], []
        for p in paths:
            try:
                s = import_file_to_song(p)
                if self.db.find_by_title(s['title']):
                    skipped.append(s['title'])
                    continue
                if not p.lower().endswith('.json'):
                    s['config'] = dict(self.default_cfg(), numeruj=s['config'].get('numeruj', True))
                if cat and not s.get('kategoria'):
                    s['kategoria'] = cat
                self.db.save(s)
                if self._is_score_file(p) and s.get('id'):
                    self.convert_in_background(self.db.add_attachment(s['id'], p))
                ok_list.append(s['title'])
            except Exception as e:
                errors.append(f"{os.path.basename(p)}: {e}")
        self.pilot_invalidate()
        self.refresh_filters()
        self.refresh_list()
        msg = f"Zaimportowano: {len(ok_list)}"
        if skipped:
            msg += f"\nPominięto (już są w bazie): {len(skipped)}\n  " + "\n  ".join(skipped[:15])
        if errors:
            msg += f"\nBłędy: {len(errors)}\n  " + "\n  ".join(errors[:15])
        QMessageBox.information(self, APP_NAME, msg)

    @staticmethod
    def _is_score_file(path):
        import modul_slowa_z_nut as sn
        low = path.lower()
        if low.endswith(sn.SCORE_LYRICS_EXT):
            return True
        if low.endswith('.pdf'):
            try:
                return bool(sn.read_score_pdf(path))
            except Exception:
                return False
        return False

    def import_from_scores(self):
        last = self.settings.value("import_dir", os.path.expanduser("~"))
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Słowa z nut", last,
            "Nuty ze słowami (*.mscz *.mscx *.musicxml *.mxl *.xml *.pdf *.mid *.midi *.kar);;Wszystkie (*)")
        if not paths:
            return
        self.settings.setValue("import_dir", os.path.dirname(paths[0]))
        self.import_paths(paths)

    # --- rozpoznawanie nut ze skanu (Audiveris)
    def audiveris(self):
        import modul_omr
        return modul_omr.find_audiveris(self.settings.value("audiveris", ""))

    def set_audiveris_path(self):
        import modul_omr
        cur = self.audiveris()
        path, _ = QFileDialog.getOpenFileName(
            self, "Wskaż program Audiveris (Audiveris, Audiveris.exe, Audiveris.bat)",
            os.path.dirname(cur[0]) if cur and os.path.isabs(cur[0]) else os.path.expanduser("~"),
            "Audiveris (Audiveris* audiveris*);;Wszystkie pliki (*)")
        if path:
            self.settings.setValue("audiveris", path)
            self.settings.sync()
            self.statusBar().showMessage(f"Audiveris: {path}", 6000)
        elif not cur:
            modul_omr.install_help(self)

    def omr_from_file(self):
        if not self.ensure_saved("Aby dołączyć rozpoznane nuty"):
            return
        last = self.settings.value("attach_dir", os.path.expanduser("~"))
        path, _ = QFileDialog.getOpenFileName(self, "Skan, zdjęcie albo PDF z nutami", last,
                                              "Nuty – obraz lub PDF (*.png *.jpg *.jpeg *.tif *.tiff *.pdf);;Wszystkie (*)")
        if not path:
            return
        self.settings.setValue("attach_dir", os.path.dirname(path))
        attach_src = QMessageBox.question(self, APP_NAME, "Dołączyć do pieśni także sam skan (obok rozpoznanych nut)?") \
            == QMessageBox.Yes
        if attach_src:
            aid = self.db.add_attachment(self.song['id'], path)
            self.db.set_attachment_desc(aid, "Skan")
            self.refresh_media()
        self._run_omr(path)

    def omr_attachment(self):
        it = self.att_list.currentItem()
        if not it or not self.ensure_saved("Aby rozpoznać nuty"):
            return
        import modul_omr
        a = self.db.attachment(it.data(Qt.UserRole))
        tmp = os.path.join(modul_omr.work_dir(), os.path.basename(a['name']) or "skan.pdf")
        with open(tmp, 'wb') as f:
            f.write(a['data'])
        self._run_omr(tmp)

    def _run_omr(self, path):
        import modul_omr
        cmd = self.audiveris()
        if not cmd:
            modul_omr.install_help(self)
            return
        sheets, orig = "", path
        if path.lower().endswith('.pdf'):
            try:
                import pypdfium2 as pdfium
                doc = pdfium.PdfDocument(path)
                n = len(doc)
                doc.close()
            except Exception:
                n = 1
            if n > 1:
                txt, ok = QInputDialog.getText(self, APP_NAME, f"PDF ma {n} stron. Które rozpoznać? "
                                               "(np. 3 albo 3-4; puste = wszystkie)")
                if not ok:
                    return
                sheets = txt.strip()
            pages = modul_omr.parse_pages(sheets, n)
            if modul_omr.pdf_is_vector(path, pages):
                # PDF wektorowy (np. z programu do nut) – Audiveris widzi tylko obrazy: kopia rastrowa 300 dpi
                ras = os.path.join(modul_omr.work_dir(), os.path.splitext(os.path.basename(path))[0] + " (300 dpi).pdf")
                try:
                    QApplication.setOverrideCursor(Qt.WaitCursor)
                    modul_omr.rasterize_pdf(path, ras, pages)
                    path, sheets = ras, ""              # w kopii są już tylko wybrane strony
                    self.statusBar().showMessage("PDF wektorowy – rozpoznaję z kopii rastrowej 300 dpi", 8000)
                except Exception as e:
                    QMessageBox.warning(self, APP_NAME, f"Nie udało się zrobić kopii rastrowej PDF:\n{e}")
                finally:
                    QApplication.restoreOverrideCursor()
        dlg = modul_omr.OmrDialog(cmd, path, sheets, "pol", self)
        got = []
        dlg.finished_ok.connect(got.extend)
        dlg.exec()
        if not got:
            if dlg.result() != QDialog.Rejected or dlg.b.text() == "Zamknij":
                QMessageBox.information(self, APP_NAME, "Nie udało się rozpoznać nut. Sprawdź dziennik w oknie Audiveris "
                                        "albo spróbuj skanu w 300 dpi.")
            return
        sid = self.song['id']
        base = os.path.splitext(os.path.basename(orig))[0]
        new_ids = []
        for k, f in enumerate(got):
            with open(f, 'rb') as fh:
                data = fh.read()
            name = f"{self.song['title'] or base}" + (f" ({k + 1})" if len(got) > 1 else "") + " – rozpoznane" + \
                os.path.splitext(f)[1]
            aid = self.db.add_attachment_bytes(sid, re.sub(r'[\\/:*?"<>|]+', ' ', name), data,
                                               "Rozpoznane ze skanu (Audiveris) – do sprawdzenia")
            new_ids.append(aid)
        self.refresh_media()
        self.refresh_list()
        self.pilot_invalidate()
        cur = self.editor_song()
        msg = (f"Rozpoznane nuty dołączono do pieśni ({len(got)} plik"
               + ("i" if 1 < len(got) < 5 else "ów" if len(got) >= 5 else "") + "). "
               "Otwórz je w MuseScore, popraw błędy rozpoznania i zapisz – MuseScore zapisze .mscz, "
               "który też możesz dołączyć.")
        if not (cur.get('refren') or cur.get('zwrotki_raw')):
            if QMessageBox.question(self, APP_NAME, msg + "\n\nPieśń nie ma tekstu – wstawić słowa odczytane spod nut?") \
                    == QMessageBox.Yes:
                for i in range(self.att_list.count()):
                    if self.att_list.item(i).data(Qt.UserRole) == new_ids[0]:
                        self.att_list.setCurrentRow(i)
                        self.lyrics_from_attachment()
                        break
        else:
            QMessageBox.information(self, APP_NAME, msg)

    def lyrics_from_attachment(self):
        """Słowa spod nut z załącznika → refren i zwrotki bieżącej pieśni (po podglądzie)."""
        it = self.att_list.currentItem()
        if not it:
            return
        import tempfile
        import modul_slowa_z_nut as sn
        a = self.db.attachment(it.data(Qt.UserRole))
        tmp = os.path.join(tempfile.mkdtemp(prefix="lc_slowa_"), os.path.basename(a['name']) or "nuty")
        with open(tmp, 'wb') as f:
            f.write(a['data'])
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            song = sn.lyrics_from_file(tmp)
        except Exception as e:
            song, err = None, str(e)
        else:
            err = "To nie wygląda na nuty ze słowami (np. skan bez warstwy tekstu)."
        finally:
            QApplication.restoreOverrideCursor()
        if not song or not (song['zwrotki'] or song['refren']):
            QMessageBox.information(self, APP_NAME, f"Nie udało się odczytać słów z „{a['name']}”.\n{err}")
            return
        dlg = ImportDialog(sn.song_to_text(song), self.song.get('title') or song['title'], True, None, self)
        dlg.setWindowTitle("Słowa z nut – sprawdź i popraw")
        if not dlg.exec():
            return
        new = dlg.result_song()
        cur = self.editor_song()
        if (cur.get('refren') or cur.get('zwrotki_raw')) and QMessageBox.question(
                self, APP_NAME, "Pieśń ma już tekst. Zastąpić go słowami z nut?") != QMessageBox.Yes:
            return
        cur['refren'], cur['zwrotki_raw'] = new['refren'], new['zwrotki_raw']
        if not cur.get('title'):
            cur['title'] = new['title']
        self.load_into_editor(cur)
        self.set_dirty(True)
        self.tabs.setCurrentIndex(0)
        self.statusBar().showMessage("Wstawiono słowa z nut – sprawdź podział na wiersze i zapisz.", 8000)

    def import_json_v6(self):
        d = QFileDialog.getExistingDirectory(self, "Folder z plikami JSON z wersji 6.x")
        if d:
            paths = [os.path.join(d, f) for f in sorted(os.listdir(d))
                     if f.endswith('.json') and not f.startswith(('_last_session', 'slajdy_config'))]
            self.batch_import(paths)

    def import_url(self):
        url, ok = QInputDialog.getText(self, "Import ze strony", "Adres strony z tekstem pieśni:")
        if not ok or not url.strip():
            return
        import modul_zbior as zb
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            raw = fetch_url(url.strip())
            text, title = html_to_text(raw)
            coll_text, _ = html_to_text(zb.html_for_collection(raw))
        except Exception as e:
            QMessageBox.critical(self, APP_NAME, f"Nie udało się pobrać strony:\n{e}")
            return
        finally:
            QApplication.restoreOverrideCursor()
        coll = zb.parse_collection(coll_text, zb.source_name(url.strip(), title)) or \
            zb.parse_collection(text, zb.source_name(url.strip(), title))
        if coll:
            self.import_collection(coll, url.strip())
            return
        dlg = ImportDialog(text, title, False, best_lyrics_range(text), self)
        if dlg.exec() and self.maybe_save():
            s = dlg.result_song()
            s['zrodlo'] = url.strip()
            s['config'] = dict(self.default_cfg(), numeruj=s['config']['numeruj'])
            self.new_song(ask=False, song=s)

    def previous_databases(self):
        """Bazy z poprzednich instalacji: foldery obok tego programu i ostatnio używane ścieżki."""
        import glob
        cur = os.path.realpath(self.db.path)
        top = os.path.dirname(APP_DIR) if os.path.basename(APP_DIR) == "program" else APP_DIR
        parent = os.path.dirname(top)
        found = _old_install_dbs() + glob.glob(os.path.join(parent, "*", "spiewnik.db")) + \
            glob.glob(os.path.join(parent, "*", "liber_canticorum.db")) + \
            glob.glob(os.path.join(parent, "*", "program", "liber_canticorum.db"))
        for org, app in (("Spiewnik", "SpiewnikSlajdy"), ("LiberCanticorum", "LiberCanticorum")):
            p = QSettings(org, app).value("db_path", "")
            if p:
                found.append(p)
        out = []
        for p in found:
            rp = os.path.realpath(p)
            if os.path.isfile(rp) and rp != cur and rp not in out:
                out.append(rp)
        return sorted(out, key=os.path.getmtime, reverse=True)

    def import_previous(self):
        if not self.maybe_save():
            return
        cands = self.previous_databases()
        labels = []
        for p in cands:
            try:
                con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
                n = con.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
                con.close()
            except sqlite3.Error:
                continue
            labels.append((f"{p}   ({n} pieśni, {datetime.datetime.fromtimestamp(os.path.getmtime(p)):%Y-%m-%d %H:%M})", p))
        other = "Wskaż plik bazy (.db)…"
        choice, ok = QInputDialog.getItem(self, "Import z poprzedniej instalacji", "Znalezione bazy pieśni:",
                                          [l for l, _ in labels] + [other], 0, False)
        if not ok:
            return
        if choice == other:
            path, _ = QFileDialog.getOpenFileName(self, "Baza pieśni z poprzedniej instalacji",
                                                  os.path.expanduser("~") if SYSTEM_INSTALL else os.path.dirname(APP_DIR),
                                                  "Baza śpiewnika (*.db)")
            if not path:
                return
        else:
            path = dict(labels)[choice]
        box = QMessageBox(QMessageBox.Question, "Import z poprzedniej instalacji",
                          f"Baza: {path}\n\nCo zrobić?\n\n"
                          "• Dołącz pieśni – dodaje pieśni (z nutami, nagraniami i podglądami), których tu jeszcze nie ma.\n"
                          "• Zastąp bieżącą bazę – bieżąca baza zostaje zachowana jako kopia zapasowa (.bak).", parent=self)
        b_merge = box.addButton("Dołącz pieśni", QMessageBox.AcceptRole)
        b_repl = box.addButton("Zastąp bieżącą bazę", QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        chk = QCheckBox("Przenieś też ustawienia z poprzedniej wersji (motywy, zestaw, MuseScore, SoundFont…)")
        box.setCheckBox(chk)
        box.exec()
        clicked = box.clickedButton()
        if clicked not in (b_merge, b_repl):
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if clicked is b_merge:
                self.db.snapshot(f"Dołączenie pieśni z innej bazy: {os.path.basename(path)}")
                added, skipped, n_att = self.db.merge_from(
                    path, lambda k, n: (self.statusBar().showMessage(f"Import: {k + 1}/{n}"), QApplication.processEvents()))
                msg = (f"Dodano pieśni: {len(added)}.\nDołączono nut i nagrań: {n_att}.\n"
                       f"Pieśni, które już były (uzupełnione o brakujące nuty i pola): {len(skipped)}.")
                if skipped:
                    msg += "\n  " + "\n  ".join(skipped[:12]) + ("\n  …" if len(skipped) > 12 else "")
            else:
                import shutil
                target = self.db.path
                backup = f"{target}.bak-{datetime.datetime.now():%Y%m%d-%H%M%S}"
                self.db.con.close()
                if os.path.exists(target):
                    shutil.copy2(target, backup)
                shutil.copy2(path, target)
                self.db = SongDB(target)                    # migracja kolumn starszych baz przy otwarciu
                msg = f"Bieżąca baza zastąpiona bazą:\n{path}\n\nKopia zapasowa poprzedniej:\n{backup}"
            if chk.isChecked():
                msg += "\n\n" + self.import_old_settings()
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, APP_NAME, f"Import nie powiódł się:\n{e}")
            return
        QApplication.restoreOverrideCursor()
        self.pilot_invalidate()
        self.refresh_filters()
        self.refresh_list()
        self.restore_set()
        self.new_song(ask=False)
        QMessageBox.information(self, "Import z poprzedniej instalacji", msg)

    def import_old_settings(self):
        """Kopiuje ustawienia z wersji „Śpiewnik – slajdy” (7.x) – bez ścieżki bazy."""
        old = QSettings("Spiewnik", "SpiewnikSlajdy")
        keys = [k for k in old.allKeys() if k not in ("db_path",)]
        for k in keys:
            self.settings.setValue(k, old.value(k))
        self.settings.sync()
        return (f"Przeniesiono ustawień: {len(keys)}. Część (motywy ikon, pasek narzędzi) zadziała po ponownym "
                "uruchomieniu programu.") if keys else "Nie znaleziono ustawień z poprzedniej wersji."

    def choose_db(self):
        if not self.maybe_save():
            return
        path, _ = QFileDialog.getSaveFileName(self, "Baza pieśni", os.path.dirname(self.db.path),
                                              "Baza śpiewnika (*.db)", options=QFileDialog.DontConfirmOverwrite)
        if path:
            self.settings.setValue("db_path", path)
            self.db = SongDB(path)
            self.statusBar().showMessage(f"Baza: {path}")
            self.refresh_filters()
            self.refresh_list()
            self.restore_set()
            self.new_song(ask=False)

    def closeEvent(self, e):
        if not self.maybe_save():
            e.ignore()
            return
        for w in [self.present, self.yt_player] + list(self.midi_dialogs):
            if w:
                w.close()
        if self.pilot:
            self.pilot.stop()
        try:
            self.v_rehearsal.panel.shutdown()
        except Exception:
            pass
        try:
            self.sketch.flush()
        except Exception:
            pass
        try:
            self.settings.sync()
        except Exception:
            pass
        e.accept()


def migrate_settings():
    """Ustawienia z wcześniejszych wersji („Śpiewnik – slajdy”) przechodzą do Liber Canticorum."""
    new = QSettings("LiberCanticorum", "LiberCanticorum")
    if new.allKeys():
        return
    old = QSettings("Spiewnik", "SpiewnikSlajdy")
    for k in old.allKeys():
        new.setValue(k, old.value(k))
    new.sync()


def _old_install_dbs():
    """Bazy z wcześniejszych wersji w folderach obok (układ stary: baza w folderze głównym,
    nowy od 9.1: w podfolderze „program”)."""
    import glob
    top = os.path.dirname(APP_DIR) if os.path.basename(APP_DIR) == "program" else APP_DIR
    parent = os.path.dirname(top)
    out = []
    parents = [parent]
    if SYSTEM_INSTALL or not os.access(APP_DIR, os.W_OK):     # instalacja w /opt: szukaj rozpakowanych wersji w ~
        home = os.path.expanduser("~")
        parents += [home] + glob.glob(os.path.join(home, "*")) + glob.glob(os.path.join(home, "*", "*"))
    for pat in ("Spiewnik_slajdy*", "LiberCanticorum*"):
        for d in [d for par in parents if os.path.isdir(par) for d in glob.glob(os.path.join(par, pat))]:
            if not os.path.isdir(d) or os.path.realpath(d) == os.path.realpath(top):
                continue
            for f in ("spiewnik.db", "liber_canticorum.db", os.path.join("program", "liber_canticorum.db")):
                if os.path.isfile(os.path.join(d, f)):
                    out.append(os.path.join(d, f))
    return out


def default_db_path():
    """Baza pieśni: wskazana w ustawieniach, obok programu, albo przejęta z wcześniejszej wersji."""
    import glob
    import shutil
    s = QSettings("LiberCanticorum", "LiberCanticorum")
    p = s.value("db_path", "")
    if p and os.path.exists(p):
        return p
    if SYSTEM_INSTALL or not os.access(APP_DIR, os.W_OK):
        legacy = os.path.join(os.path.expanduser("~"), "liber_canticorum.db")    # do 0.64.5: baza w ~
        if os.path.exists(legacy):
            return legacy
        base = user_data_dir()
        os.makedirs(base, exist_ok=True)
    else:
        base = APP_DIR
    target = os.path.join(base, "liber_canticorum.db")
    if os.path.exists(target):
        return target
    if os.path.exists(os.path.join(base, "spiewnik.db")):          # program rozpakowany w starym folderze
        return os.path.join(base, "spiewnik.db")
    old = sorted(_old_install_dbs(), key=os.path.getmtime, reverse=True)      # stare wersje obok
    if old:
        shutil.copy2(old[0], target)                                 # kopia – stara baza zostaje nietknięta
        s.setValue("migrated_from", old[0])
    return target


def app_icon():
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256, 512):
        path = os.path.join(APP_DIR, "ikony", f"liber_canticorum_{size}.png")
        if os.path.exists(path):
            icon.addFile(path, QSize(size, size))
    return icon


def main():
    if APP_DIR not in sys.path:
        sys.path.insert(0, APP_DIR)            # moduły modul_nuty / modul_youtube obok programu
    if sys.platform == "win32":                # własna ikona na pasku zadań Windows
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LiberCanticorum.LiberCanticorum")
        except Exception:
            pass
    try:                                       # pozwala później (po sprawdzeniu) wczytać wbudowaną przeglądarkę
        from PySide6.QtCore import QCoreApplication
        QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("LiberCanticorum")
    app.setWindowIcon(app_icon())
    try:
        import modul_widoki
        qs_ = QSettings("LiberCanticorum", "LiberCanticorum")
        modul_widoki.apply_theme(app, qs_.value("skorka", "") or
                                 ('pergamin' if qs_.value("pergamin", True, type=bool) else 'system'),
                                 qs_.value("ui_lit", "akcent"))
    except Exception:
        pass
    migrate_settings()
    load_mass_parts()
    try:                                                   # język interfejsu (pliki i18n/*.json)
        import modul_i18n
        lang = QSettings("LiberCanticorum", "LiberCanticorum").value("language", "") or modul_i18n.system_language()
        modul_i18n.load(lang)
        modul_i18n.install(app)
    except Exception as e:
        print("Tłumaczenia:", e)
    w = MainWindow(default_db_path())
    w.show()
    if os.environ.get("LC_DEBUG") or QSettings("LiberCanticorum", "LiberCanticorum").value("diagnostyka", False, type=bool):
        try:
            p = w.start_diagnostics(quiet=True)
            w.statusBar().showMessage(f"Diagnostyka zawieszeń jest włączona – zapis do: {p}", 12000)
        except Exception as e:
            print("Diagnostyka:", e)
    mig = QSettings("LiberCanticorum", "LiberCanticorum").value("migrated_from", "")
    if mig and not QSettings("LiberCanticorum", "LiberCanticorum").value("migrated_info_shown", False, type=bool):
        QSettings("LiberCanticorum", "LiberCanticorum").setValue("migrated_info_shown", True)
        w.statusBar().showMessage(f"Przejęto bazę pieśni z wcześniejszej wersji: {mig} (kopia – oryginał nietknięty).", 15000)
    code = app.exec()
    try:
        import modul_diagnostyka
        if modul_diagnostyka.running():
            modul_diagnostyka.stop()                       # podsumowanie czasu funkcji na końcu dziennika
            QSettings("LiberCanticorum", "LiberCanticorum").setValue("diagnostyka", True)
    except Exception:
        pass
    # Zakończenie bez sprzątania obiektów Qt przez Pythona: PySide6 + Python 3.14 potrafi przy tym
    # paść (SIGBUS w ~QObject przy destroyQCoreApplication). Dane są już zapisane – zamykamy bazę
    # i ustawienia, a potem kończymy proces od razu.
    try:
        w.db.con.commit()
        w.db.con.close()
    except Exception:
        pass
    try:
        QSettings("LiberCanticorum", "LiberCanticorum").sync()
        from PySide6.QtCore import QThreadPool
        QThreadPool.globalInstance().waitForDone(3000)
    except Exception:
        pass
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    main()
