# SPDX-License-Identifier: GPL-3.0-or-later
"""Style tekstu na slajdach (od 0.65.1): drobne style w tekście pieśni i twarde łamanie wiersza.

Zapis w tekście (refren, zwrotki):
    {akcent: Alleluja}          fragment w stylu „akcent” (nazwa bez polskich znaków i wielkości liter też działa)
    {tłumaczenie: Glory to God} fragment w stylu „tłumaczenie” (domyślnie w osobnym wierszu, kursywą, mniejszy)
    {b: …}  {i: …}  {u: …}       pogrubienie, kursywa (pochylenie), podkreślenie
    //                          twarde łamanie wiersza – nowy wiersz na slajdzie także przy „łącz wiersze”

Moduł bez Qt: rozbiór, czysty tekst (eksporty tekstowe) i HTML (widok Teksty, podglądy). Wygląd na slajdach
(QTextCharFormat) i w PPTX składa liber_canticorum na podstawie style_props().
"""
import html as _html
import json
import re

# właściwości stylu: None / '' = jak reszta tekstu
PROPS = {'nazwa': '', 'bold': None, 'italic': None, 'underline': None, 'font': '', 'size': 100, 'color': '',
         'line': False}

DEFAULT_STYLES = {
    'akcent': {'nazwa': "Akcent", 'bold': True, 'color': '#ffd27a'},
    'uwaga': {'nazwa': "Uwaga", 'bold': False, 'italic': True, 'size': 70, 'color': '#c9c2b4'},
    'podtytul': {'nazwa': "Podtytuł", 'bold': False, 'italic': True, 'size': 60, 'line': True},
    'tlumaczenie': {'nazwa': "Tłumaczenie", 'bold': False, 'italic': True, 'size': 75, 'color': '#a9c9ff', 'line': True},
    'b': {'nazwa': "Pogrubienie", 'bold': True},
    'i': {'nazwa': "Kursywa", 'italic': True},
    'u': {'nazwa': "Podkreślenie", 'underline': True},
    'zwykly': {'nazwa': "Zwykły (bez pogrubienia)", 'bold': False},
}
BUILTIN = tuple(DEFAULT_STYLES)
ALIASES = {'pogrubienie': 'b', 'bold': 'b', 'kursywa': 'i', 'pochylenie': 'i', 'italic': 'i',
           'podkreslenie': 'u', 'underline': 'u', 'zwykla': 'zwykly', 'normalny': 'zwykly'}

_FOLD = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
MARK = re.compile(r"\{\s*([A-Za-z0-9ĄĆĘŁŃÓŚŹŻąćęłńóśźż_][A-Za-z0-9ĄĆĘŁŃÓŚŹŻąćęłńóśźż_ -]{0,23}?)\s*:\s?([^{}]*)\}")
BREAK = re.compile(r"[ \t]*//[ \t]*")
TRAILING = re.compile(r"(\}|//)\s*$")          # wiersz kończy się znacznikiem – bez automatycznej interpunkcji

STYLES = {}


def key_of(name):
    """„Tłumaczenie” / „TLUMACZENIE ” → 'tlumaczenie' (z aliasami: kursywa → i)."""
    k = re.sub(r"[\s-]+", "_", (name or "").translate(_FOLD).strip().lower())
    return ALIASES.get(k, k)


def set_styles(user=None):
    """Style programu: wbudowane (z poprawkami użytkownika) + własne. user – {klucz: właściwości} albo JSON."""
    if isinstance(user, str):
        try:
            user = json.loads(user) if user.strip() else {}
        except ValueError:
            user = {}
    out = {}
    for k, st in DEFAULT_STYLES.items():
        out[k] = dict(PROPS, **st)
    for k, st in (user or {}).items():
        kk = key_of(k)
        if not kk or not isinstance(st, dict):
            continue
        base = out.get(kk, dict(PROPS, nazwa=st.get('nazwa') or k))
        out[kk] = dict(base, **{p: v for p, v in st.items() if p in PROPS})
    STYLES.clear()
    STYLES.update(out)
    return STYLES


def user_styles():
    """Różnice względem wbudowanych – to zapisujemy w ustawieniach."""
    out = {}
    for k, st in STYLES.items():
        base = dict(PROPS, **DEFAULT_STYLES[k]) if k in DEFAULT_STYLES else None
        diff = {p: v for p, v in st.items() if base is None or base.get(p) != v}
        if diff:
            out[k] = diff if base is not None else dict(st)
    return out


def style_props(key):
    """Właściwości stylu albo None (nieznana nazwa – tekst bez zmian)."""
    if not STYLES:
        set_styles()
    return STYLES.get(key_of(key)) if key else None


def has_marks(text):
    return bool(text) and ('//' in text or bool(MARK.search(text)))


def parse(text):
    """Tekst ze znacznikami → [(fragment, klucz stylu albo None)]; „//” → '\\n' wewnątrz fragmentów.
    Nieznany styl – sam tekst w środku (klucz None)."""
    out, pos = [], 0
    for m in MARK.finditer(text or ""):
        if m.start() > pos:
            out.append((BREAK.sub("\n", text[pos:m.start()]), None))
        k = key_of(m.group(1))
        out.append((BREAK.sub("\n", m.group(2)), k if style_props(k) else None))
        pos = m.end()
    if pos < len(text or ""):
        out.append((BREAK.sub("\n", text[pos:]), None))
    out = [(t, k) for t, k in out if t]
    # interpunkcja zaraz po fragmencie w osobnym wierszu („…Bogu}, a na ziemi”) – na koniec tego wiersza
    for i in range(len(out) - 1):
        t, k = out[i]
        st = style_props(k) if k else None
        if st and st.get('line'):
            m = re.match(r"\s*([,.;:!?…]+)", out[i + 1][0])
            if m:
                out[i] = (t.rstrip() + m.group(1), k)
                out[i + 1] = (out[i + 1][0][m.end():], out[i + 1][1])
    return [(t, k) for t, k in out if t]


def plain(text):
    """Czysty tekst bez znaczników: styl – sam tekst (osobny wiersz – w nowym wierszu), „//” → nowy wiersz."""
    if not has_marks(text):
        return text
    out = []
    for t, k in parse(text):
        st = style_props(k) if k else None
        if st and st.get('line'):
            if out and not out[-1].endswith("\n"):
                out[-1] = out[-1].rstrip() + "\n"
            out.append(t.strip() + "\n")
        else:
            if out and out[-1].endswith("\n"):
                t = t.lstrip()
            out.append(t)
    return "".join(out).rstrip("\n")


def plain_lines(lines):
    """Lista wierszy → lista wierszy bez znaczników („//” i style w osobnym wierszu dzielą wiersze)."""
    out = []
    for l in lines:
        out += plain(l).split("\n") if has_marks(l) else [l]
    return out


def to_html(text, esc=None, colors=True, light_bg=False):
    """Tekst ze znacznikami → HTML (span z inline CSS). colors=False – bez kolorów (papier, jasne tło);
    light_bg – kolory przyciemnione do czytania na jasnym tle."""
    esc = esc or _html.escape
    out = []
    for t, k in parse(text or ""):
        body = esc(t).replace("\n", "<br>")
        st = style_props(k) if k else None
        if not st:
            out.append(body)
            continue
        css = []
        if st.get('bold') is not None:
            css.append("font-weight:" + ("bold" if st['bold'] else "normal"))
        if st.get('italic') is not None:
            css.append("font-style:" + ("italic" if st['italic'] else "normal"))
        if st.get('underline'):
            css.append("text-decoration:underline")
        if st.get('font'):
            css.append(f"font-family:'{esc(st['font'])}'")
        if int(st.get('size') or 100) != 100:
            css.append(f"font-size:{int(st['size'])}%")
        if colors and st.get('color'):
            css.append("color:" + (darken(st['color']) if light_bg else st['color']))
        span = f"<span style=\"{';'.join(css)}\">{body.strip() if st.get('line') else body}</span>"
        if st.get('line'):
            if out and not out[-1].endswith("<br>"):
                out.append("<br>")
            out.append(span + "<br>")
        else:
            if out and out[-1].endswith("<br>"):
                body2 = body.lstrip()
                span = span.replace(f">{body}</span>", f">{body2}</span>") if body2 != body else span
            out.append(span)
    h = "".join(out)
    return h[:-4] if h.endswith("<br>") else h


def darken(color):
    """Jasny kolor ze slajdu (#ffd27a) → ciemniejszy do czytania na białym tle."""
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", (color or "").strip())
    if not m:
        return color
    r, g, b = (int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    if lum < 120:
        return "#" + m.group(1)
    f = 110 / lum
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c * f))) for c in (r, g, b))


def wrap(text, key):
    """Zaznaczony tekst → ze znacznikiem stylu (każdy wiersz osobno; puste wiersze bez zmian)."""
    name = key
    lines = text.split("\n")
    return "\n".join(f"{{{name}: {l.strip()}}}" if l.strip() else l for l in lines)


def unwrap(text):
    """Usuwa znaczniki stylów z tekstu (zostaje sam tekst; „//” zostaje)."""
    return MARK.sub(lambda m: m.group(2), text or "")


set_styles()
