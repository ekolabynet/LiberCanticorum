"""Szkic → nuty MuseScore (półautomatycznie, z potwierdzeniem).

Symbole ze szkicu (modul_szkic) są przypisywane do miejsc w nutach:
  • strona i położenie poziome → segment nut (plik .spos z MuseScore: kolejne wejścia nut na stronach),
  • segment → chwila w utworze (kolejne wejścia nut w pliku .mscx – liczone tutaj),
  • położenie pionowe → pięciolinia (linie pięciolinii z eksportu SVG z MuseScore).
Potem do pliku .mscx (MuseScore 4) dopisywane są: artykulacje, fermaty, oddechy, dynamika, tempo, teksty,
akordy, widełki crescendo / decrescendo i łuki legato. Wynik – nowa wersja pliku .mscz; oryginał bez zmian.
"""
import io
import os
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from fractions import Fraction as F

DUR = {'long': F(4), 'breve': F(2), 'whole': F(1), 'half': F(1, 2), 'quarter': F(1, 4), 'eighth': F(1, 8),
       '16th': F(1, 16), '32nd': F(1, 32), '64th': F(1, 64), '128th': F(1, 128)}
GRACE = ('acciaccatura', 'appoggiatura', 'grace4', 'grace8after', 'grace16', 'grace16after', 'grace32',
         'grace32after')
ARTIC = {'>': ('articAccentAbove', "akcent"), '•': ('articStaccatoAbove', "staccato"),
         '–': ('articTenutoAbove', "tenuto")}
DYN_VEL = {'ppp': 16, 'pp': 33, 'p': 49, 'mp': 64, 'mf': 80, 'f': 96, 'ff': 112, 'fff': 126, 'sfz': 112,
           'sf': 112, 'fp': 96, 'sfp': 112, 'rfz': 112, 'fz': 112}
TPC = {'C': 14, 'G': 15, 'D': 16, 'A': 17, 'E': 18, 'B': 19, 'F': 13}   # B = H (niem.)


def _frac(s):
    n, d = s.split('/')
    return F(int(n), int(d))


def _fstr(f):
    return f"{f.numerator}/{f.denominator}"


# =====================================================================  odczyt .mscx
class Score:
    """Plik .mscx: takty, wejścia nut (ChordRest) każdej pięciolinii i głosu, z położeniem w XML."""

    def __init__(self, mscx_bytes):
        self.root = ET.fromstring(mscx_bytes)
        sc = self.root.find('Score')
        self.score = sc
        self.staves = sc.findall('Staff')
        self.measures = []                         # [(początek, długość)]
        self.cr = {}                               # (pięciolinia, głos) → [(tick, długość, element, rodzic, takt)]
        for si, st in enumerate(self.staves):
            t, sig, mi = F(0), F(1), 0
            for m in st.findall('Measure'):
                for ts in m.iter('TimeSig'):
                    sig = F(int(ts.findtext('sigN')), int(ts.findtext('sigD')))
                    break
                L = _frac(m.get('len')) if m.get('len') else sig
                if si == 0:
                    self.measures.append((t, L))
                for vi, v in enumerate(m.findall('voice')):
                    pos, tup = t, []
                    for el in list(v):
                        if el.tag == 'location':
                            fr = el.findtext('fractions')
                            if fr:
                                pos += _frac(fr)
                        elif el.tag == 'Tuplet':
                            tup.append(F(int(el.findtext('normalNotes')), int(el.findtext('actualNotes'))))
                        elif el.tag == 'endTuplet':
                            if tup:
                                tup.pop()
                        elif el.tag in ('Chord', 'Rest', 'MeasureRepeat'):
                            dt = el.findtext('durationType')
                            if dt == 'measure' or dt is None:
                                d = _frac(el.findtext('duration')) if el.findtext('duration') else L
                            else:
                                d = DUR.get(dt, F(1, 4))
                                dots = int(el.findtext('dots') or 0)
                                d = d * (2 - F(1, 2 ** dots))
                            for r in tup:
                                d *= r
                            if el.tag == 'Chord' and (el.find('Note') is None or any(c.tag in GRACE for c in el)):
                                continue
                            self.cr.setdefault((si, vi), []).append((pos, d, el, v, mi))
                            pos += d
                t += L
                mi += 1
        self.onsets = sorted({p for lst in self.cr.values() for p, _, el, _, _ in lst if el.tag in ('Chord', 'Rest')})

    def measure_of(self, tick):
        k = 0
        for i, (s, _) in enumerate(self.measures):
            if s <= tick:
                k = i
        return k

    def where(self, tick):
        """„takt 5, miara 2” (miara liczona w ćwierćnutach – czytelnie dla śpiewaka)."""
        mi = self.measure_of(tick)
        off = tick - self.measures[mi][0]
        beat = off * 4 + 1
        b = str(int(beat)) if beat.denominator == 1 else f"{float(beat):.1f}".rstrip('0').rstrip('.')
        return mi + 1, b

    def staff_onsets(self, si):
        return sorted({p for (s, _), lst in self.cr.items() if s == si for p, _, _, _, _ in lst})

    def chordrest_at(self, si, tick, chord=False):
        """ChordRest pięciolinii si zaczynający się w tick (najpierw głos 1); albo trwający w tej chwili."""
        best = None
        for (s, vi), lst in sorted(self.cr.items()):
            if s != si:
                continue
            for p, d, el, v, mi in lst:
                if chord and el.tag != 'Chord':
                    continue
                if p == tick:
                    return (p, d, el, v, mi, vi)
                if p < tick < p + d and best is None:
                    best = (p, d, el, v, mi, vi)
        return best

    def to_bytes(self):
        return ET.tostring(self.root, encoding='utf-8', xml_declaration=True)


# =====================================================================  układ stron (spos + svg)
def parse_spos(spos):
    s = spos.decode('utf-8', 'replace') if isinstance(spos, bytes) else spos
    els = []
    for m in re.finditer(r'<element id="(\d+)" x="([-\d.]+)" y="([-\d.]+)" sx="([-\d.]+)" sy="([-\d.]+)" page="(\d+)"', s):
        i, x, y, sx, sy, pg = m.groups()
        if float(sx) > 0:
            els.append((int(i), float(x), float(y), float(sx), float(sy), int(pg)))
    els.sort()
    return els


def parse_svg_staves(svg):
    """(szerokość strony w jednostkach SVG, [(góra, dół) pięciolinii]) – z linii pięciolinii."""
    s = svg.decode('utf-8', 'replace') if isinstance(svg, bytes) else svg
    vb = re.search(r'viewBox="[-\d.]+ [-\d.]+ ([\d.]+) ([\d.]+)"', s)
    width = float(vb.group(1)) if vb else 2977.2
    ys = []
    for m in re.finditer(r'class="StaffLines"[^>]*points="([-\d.]+),([-\d.]+) ([-\d.]+),([-\d.]+)"', s):
        ys.append((round(float(m.group(2)), 1), float(m.group(1)), float(m.group(3))))
    ys.sort()
    staves, cur = [], []
    for y, x1, x2 in ys:
        if cur and (y - cur[-1][0] > 60 or len(cur) == 5):
            staves.append(cur)
            cur = []
        cur.append((y, x1, x2))
    if cur:
        staves.append(cur)
    return width, [(st[0][0], st[-1][0]) for st in staves]


class Layout:
    """Strony nut: segmenty (x, system) i pięciolinie (y) w jednych jednostkach: ułamek szerokości strony."""

    def __init__(self, spos, svgs, n_staves):
        els = parse_spos(spos)
        self.pages = {}
        k = None
        for pg, svg in enumerate(svgs):
            w, staves = parse_svg_staves(svg)
            self.pages[pg] = {'w': w, 'staves': staves}
        # skala spos ↔ svg: górna linia pierwszego systemu (zwykle ×12)
        for i, x, y, sx, sy, pg in els:
            st = self.pages.get(pg, {}).get('staves')
            if st:
                k = y / st[0][0] if st[0][0] else None
                break
        k = k if k and 5 < k < 30 else 12.0
        self.segs = []                              # [(nr segmentu, strona, x_środek, y_góra, y_dół)] – ułamki szerokości
        for n, (i, x, y, sx, sy, pg) in enumerate(els):
            W = self.pages.get(pg, {}).get('w', 2977.2) * k
            self.segs.append((n, pg, (x + sx / 2) / W, y / W, (y + sy) / W))
        # pięciolinie przypisane do systemów
        self.systems = {}                           # strona → [(y_góra, y_dół, [(góra, dół, nr pięciolinii)])]
        for pg, info in self.pages.items():
            W = info['w']
            st = [(a / W, b / W) for a, b in info['staves']]
            tops = sorted({(round(s[3], 4), round(s[4], 4)) for s in self.segs if s[1] == pg})
            out = []
            for yt, yb in tops:
                inside = [s for s in st if yt - 0.01 <= s[0] <= yb + 0.01]
                out.append((yt, yb, [(a, b, j % max(1, n_staves)) for j, (a, b) in enumerate(inside)]))
            self.systems[pg] = out

    def locate(self, page, x, y):
        """(nr segmentu, nr pięciolinii, odległość) dla punktu szkicu."""
        systems = self.systems.get(page) or []
        if not systems:
            return None
        def sys_dist(sy):
            yt, yb, _ = sy
            return 0 if yt - 0.03 <= y <= yb + 0.02 else min(abs(y - yt), abs(y - yb))
        sy = min(systems, key=sys_dist)
        yt, yb, staves = sy
        staff = 0
        if staves:
            def st_dist(s):
                a, b, _ = s
                if a <= y <= b:
                    return 0
                return (a - y) * 0.6 if y < a else (y - b)           # nad pięciolinią – raczej ta pięciolinia
            staff = min(staves, key=st_dist)[2]
        segs = [s for s in self.segs if s[1] == page and abs(s[3] - yt) < 1e-3]
        if not segs:
            return None
        seg = min(segs, key=lambda s: abs(s[2] - x))
        return seg[0], staff, abs(seg[2] - x)

    def seg_before(self, page, x, y):
        """Segment tuż przed punktem (dla oddechu: po nucie, za którą stoi znak)."""
        loc = self.locate(page, x, y)
        if loc is None:
            return None
        n, staff, _ = loc
        seg = self.segs[n]
        if seg[2] > x and n > 0 and self.segs[n - 1][1] == page and abs(self.segs[n - 1][3] - seg[3]) < 1e-3:
            n -= 1
        return n, staff


# =====================================================================  propozycje
KINDS = {
    'artic': "artykulacja", 'fermata': "fermata", 'breath': "oddech", 'dyn': "dynamika", 'tempo': "tempo",
    'text': "tekst nad pięciolinią", 'harmony': "akord", 'hairpin': "widełki", 'slur': "łuk legato",
}


def proposals(score, layout, sketch):
    """Lista propozycji: słowniki z kluczami: on, kind, opis, staff, tick, end (dla widełek i łuków), data,
    page, src (element szkicu). sketch – {strona: [elementy]}."""
    out = []
    ticks = score.onsets
    def tick_of(seg_n):
        return ticks[min(seg_n, len(ticks) - 1)] if ticks else F(0)
    for pg, items in sorted(sketch.items(), key=lambda kv: int(kv[0])):
        pg = int(pg)
        for it in items:
            t = it['t']
            if t in ('pen', 'hl'):
                out.append({'on': False, 'kind': None, 'opis': "rysunek odręczny – zostaje tylko w szkicu",
                            'page': pg, 'src': it})
                continue
            if t in ('cresc', 'decresc', 'legato'):
                (x1, y1), (x2, y2) = it['pts'][0], it['pts'][-1]
                a, b = layout.locate(pg, min(x1, x2), y1), layout.locate(pg, max(x1, x2), y2)
                if a is None or b is None:
                    continue
                kind = 'slur' if t == 'legato' else 'hairpin'
                p = {'on': True, 'kind': kind, 'staff': a[1], 'tick': tick_of(a[0]), 'end': tick_of(b[0]),
                     'data': {'sub': 0 if t == 'cresc' else 1}, 'page': pg, 'src': it,
                     'label': {'cresc': "crescendo", 'decresc': "decrescendo", 'legato': "legato"}[t]}
                if p['end'] <= p['tick']:
                    nxt = [x for x in score.staff_onsets(a[1]) if x > p['tick']]
                    p['end'] = nxt[0] if nxt else p['tick']
                out.append(p)
                continue
            x, y = it['x'], it['y']
            s = it.get('s', '')
            if t == 'sym' and s == '’':
                loc = layout.seg_before(pg, x, y)
                if loc is None:
                    continue
                out.append({'on': True, 'kind': 'breath', 'staff': loc[1], 'tick': tick_of(loc[0]), 'data': {},
                            'page': pg, 'src': it, 'label': "oddech"})
                continue
            loc = layout.locate(pg, x, y)
            if loc is None:
                continue
            n, staff, _ = loc
            p = {'on': True, 'staff': staff, 'tick': tick_of(n), 'page': pg, 'src': it, 'data': {}}
            if t == 'sym':
                if s in ARTIC:
                    p.update(kind='artic', data={'sub': ARTIC[s][0]}, label=ARTIC[s][1])
                elif s == 'ferm':
                    p.update(kind='fermata', label="fermata")
                elif s.strip() in DYN_VEL:
                    p.update(kind='dyn', data={'sub': s.strip()}, label=f"dynamika {s.strip()}")
                elif s in ('↑', '↓', '−', '+'):
                    p.update(kind='text', on=False, data={'text': s}, label=f"znak „{s}” jako tekst")
                else:
                    p.update(kind='text', data={'text': s, 'italic': True}, label=f"„{s}”")
            elif t == 'text':
                k, txt = it.get('k', 'uwaga'), it.get('s', '')
                if k == 'akord' and parse_chord(txt):
                    p.update(kind='harmony', data={'text': txt}, label=f"akord {txt}")
                elif k == 'tempo':
                    m = re.search(r'=\s*(\d+)', txt)
                    if m:
                        p.update(kind='tempo', data={'bpm': int(m.group(1)), 'text': txt}, label=f"tempo {txt}")
                    else:
                        p.update(kind='text', data={'text': txt, 'italic': True}, label=f"„{txt}” (tempo)")
                else:
                    p.update(kind='text', data={'text': txt, 'italic': k == 'uwaga'},
                             label={'uwaga': "uwaga", 'slowa': "słowa", 'akord': "akord"}.get(k, "tekst") + f" „{txt}”")
            else:
                continue
            out.append(p)
    return out


def describe(score, p, staff_names):
    if p.get('kind') is None:
        return p['opis']
    m, b = score.where(p['tick'])
    st = staff_names[p['staff']] if p['staff'] < len(staff_names) else f"{p['staff'] + 1}"
    where = f"takt {m}, miara {b}"
    if p.get('end') is not None and p['kind'] in ('hairpin', 'slur'):
        m2, b2 = score.where(p['end'])
        where = f"od taktu {m}, miara {b} do taktu {m2}, miara {b2}"
    return f"{p['label']} – {where} – {st}"


def parse_chord(txt):
    """'G', 'D7', 'e', 'fis', 'Hm', 'B' (= B♭), 'C#m7', 'Es' → (tpc, nazwa) albo None."""
    t = txt.strip()
    m = re.match(r'^([A-Ha-h])(is|es|s|#|b)?(.*)$', t)
    if not m:
        return None
    root, acc, rest = m.groups()
    minor = root.islower()
    R = root.upper()
    if R == 'H':
        base = TPC['B']
    elif R == 'B' and not acc:
        base = TPC['B'] - 7                                  # B = B♭ (polska nazwa)
    else:
        base = TPC.get(R)
    if base is None:
        return None
    if acc in ('is', '#'):
        base += 7
    elif acc in ('es', 's', 'b'):
        base -= 7
    rest = rest.strip()
    low = rest.lower()
    if low.lstrip('-') in ('moll', 'mol'):                  # „a-moll”, „A moll”
        rest, minor = '', True
    elif low.lstrip('-') == 'dur':                          # „D-dur”
        rest, minor = '', False
    if minor and not rest.startswith('m'):
        rest = 'm' + rest
    if not (-1 <= base <= 33):
        return None
    return base, rest


# =====================================================================  zapis do .mscx
def _el(tag, children=(), text=None, **attr):
    e = ET.Element(tag, attr)
    if text is not None:
        e.text = text
    for c in children:
        e.append(c)
    return e


def _sub(tag, text):
    return _el(tag, text=str(text))


def _insert_before(parent, ref, new):
    kids = list(parent)
    parent.insert(kids.index(ref), new)


def _insert_after(parent, ref, new):
    kids = list(parent)
    parent.insert(kids.index(ref) + 1, new)


def _loc(diff):
    return _el('location', [_sub('fractions', _fstr(diff))])


def apply(score, props):
    """Dopisuje zaznaczone propozycje do score (w miejscu). Zwraca (ile dopisano, [problemy])."""
    done, problems = 0, []
    for p in props:
        if not p.get('on') or not p.get('kind'):
            continue
        k, si, tick, d = p['kind'], p['staff'], p['tick'], p.get('data') or {}
        need_chord = k in ('artic', 'slur')
        cr = score.chordrest_at(si, tick, chord=need_chord)
        if cr is None:
            problems.append(f"{p.get('label')}: brak nuty na tej pięciolinii w tym miejscu")
            continue
        ptick, pdur, el, voice, mi, vi = cr
        try:
            if k == 'artic':
                a = _el('Articulation', [_sub('subtype', d['sub'])])
                first_note = el.find('Note')
                _insert_before(el, first_note, a)
            elif k == 'fermata':
                _insert_before(voice, el, _el('Fermata', [_sub('subtype', 'fermataAbove')]))
            elif k == 'breath':
                _insert_after(voice, el, _el('Breath', [_sub('symbol', 'breathMarkComma')]))
            elif k == 'dyn':
                sub = d['sub']
                _insert_before(voice, el, _el('Dynamic', [_sub('subtype', sub), _sub('velocity', DYN_VEL.get(sub, 80))]))
            elif k == 'tempo':
                bpm = d['bpm']
                txt = _el('text')
                sym = _el('sym', text='metNoteQuarterUp')
                sym.tail = f" = {bpm}"
                txt.append(sym)
                _insert_before(voice, el, _el('Tempo', [_sub('tempo', f"{bpm / 60:.6f}"), _sub('followText', 1), txt]))
            elif k == 'text':
                body = _el('text')
                if d.get('italic'):
                    body.append(_el('i', text=d['text']))
                else:
                    body.text = d['text']
                _insert_before(voice, el, _el('StaffText', [body]))
            elif k == 'harmony':
                tpc, name = parse_chord(d['text'])
                info = [_sub('name', name)] if name else []
                info.append(_sub('root', tpc))
                try:                                       # MuseScore ≥ 4.6: <harmonyInfo>, starsze – bez niej
                    new_fmt = float(score.root.get('version', '4.0')) >= 4.6 or score.root.find('.//harmonyInfo') is not None
                except ValueError:
                    new_fmt = True
                _insert_before(voice, el, _el('Harmony', [_el('harmonyInfo', info)] if new_fmt else info))
            elif k in ('hairpin', 'slur'):
                end = p.get('end')
                vlist = score.cr.get((si, vi), [])
                ends = [x for x in vlist if x[0] == end and (k == 'hairpin' or x[2].tag == 'Chord')]
                if not ends:                                       # koniec w tym samym głosie – najbliższa nuta
                    cand = [x for x in vlist if x[0] > ptick and (k == 'hairpin' or x[2].tag == 'Chord')]
                    if not cand:
                        problems.append(f"{p.get('label')}: brak nuty końcowej w tym głosie")
                        continue
                    ends = [min(cand, key=lambda x: abs(x[0] - end))]
                etick, _, eel, evoice, _, = ends[0]
                if etick <= ptick:
                    problems.append(f"{p.get('label')}: koniec przed początkiem")
                    continue
                diff = etick - ptick
                if k == 'hairpin':
                    start = _el('Spanner', [_el('HairPin', [_sub('subtype', d.get('sub', 0))]),
                                            _el('next', [_loc(diff)])], type='HairPin')
                    stop = _el('Spanner', [_el('prev', [_loc(-diff)])], type='HairPin')
                    _insert_before(voice, el, start)
                    _insert_before(evoice, eel, stop)
                else:
                    start = _el('Spanner', [_el('Slur'), _el('next', [_loc(diff)])], type='Slur')
                    stop = _el('Spanner', [_el('prev', [_loc(-diff)])], type='Slur')
                    _insert_before(el, el.find('Note'), start)
                    _insert_before(eel, eel.find('Note'), stop)
            done += 1
        except Exception as e:                                     # pragma: no cover – pojedynczy element
            problems.append(f"{p.get('label')}: {e}")
    return done, problems


# =====================================================================  pliki .mscz
def read_mscx(name, data):
    """Treść .mscx z pliku .mscz albo .mscx; None dla innych formatów."""
    low = name.lower()
    if low.endswith('.mscx'):
        return data
    if low.endswith('.mscz'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            n = next((n for n in z.namelist() if n.endswith('.mscx') and '/' not in n.strip('/')), None) \
                or next((n for n in z.namelist() if n.endswith('.mscx')), None)
            return z.read(n) if n else None
    return None


def write_mscz(orig_name, orig_data, new_mscx):
    """Nowy .mscz: wszystko z oryginału, podmieniona partytura (bez starej miniatury)."""
    if orig_name.lower().endswith('.mscx'):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr("score.mscx", new_mscx)
            z.writestr("META-INF/container.xml",
                       '<?xml version="1.0" encoding="UTF-8"?><container><rootfiles>'
                       '<rootfile full-path="score.mscx"/></rootfiles></container>')
        return buf.getvalue()
    src = zipfile.ZipFile(io.BytesIO(orig_data))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for info in src.infolist():
            if info.filename.startswith('Thumbnails/'):
                continue
            data = src.read(info.filename)
            if info.filename.endswith('.mscx'):
                data = new_mscx
            z.writestr(info, data)
    return buf.getvalue()


def export_layout(exe, name, data, timeout=240):
    """(spos, [svg stron]) z MuseScore dla pliku nut."""
    import modul_nuty as N
    ext = os.path.splitext(name)[1].lower() or '.mscz'
    with tempfile.TemporaryDirectory(prefix="lc_szkic_") as tmp:
        src = os.path.join(tmp, "nuty" + ext)
        with open(src, 'wb') as f:
            f.write(data)
        spos_p = os.path.join(tmp, "wynik.spos")
        N.run_musescore(exe, ['-o', spos_p, src], timeout=timeout, folder=tmp, expect=spos_p)
        svg_p = os.path.join(tmp, "strona.svg")
        N.run_musescore(exe, ['-o', svg_p, src], timeout=timeout, folder=tmp,
                        expect=os.path.join(tmp, "strona-1.svg"))
        spos = open(spos_p, 'rb').read() if os.path.exists(spos_p) else None
        svgs, k = [], 1
        while os.path.exists(os.path.join(tmp, f"strona-{k}.svg")):
            svgs.append(open(os.path.join(tmp, f"strona-{k}.svg"), 'rb').read())
            k += 1
        if not svgs and os.path.exists(svg_p):
            svgs = [open(svg_p, 'rb').read()]
    return spos, svgs


def staff_names(score):
    names = []
    parts = score.score.findall('Part')
    for part in parts:
        ln = part.find('Instrument/longName')
        long_ = "".join(ln.itertext()).strip() if ln is not None else ""
        if ln is not None and ln.find('br') is not None:          # „Sopran<br/>Alt” → „Sopran / Alt”
            long_ = " / ".join(x.strip() for x in [ln.text or ""] + [b.tail or "" for b in ln.findall('br')] if x.strip())
        nm = (long_ or part.findtext('trackName') or "").strip()
        n = len(part.findall('Staff'))
        for j in range(n):
            names.append(nm + (f" ({j + 1})" if n > 1 else "") if nm else f"pięciolinia {len(names) + 1}")
    while len(names) < len(score.staves):
        names.append(f"pięciolinia {len(names) + 1}")
    return names


# =====================================================================  okno potwierdzenia
def confirm_dialog(parent, score, props, names, title="", open_label=None):
    """Tabela propozycji: zaznacz / odznacz, zmień pięciolinię, przesuń o nutę. Zwraca True po „Zapisz”."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout,
                                   QHeaderView, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
                                   QWidget)
    try:
        from modul_i18n import tr as _t
    except Exception:
        def _t(s):
            return s
    d = QDialog(parent)
    d.setWindowTitle(_t("Szkic → nuty MuseScore"))
    lay = QVBoxLayout(d)
    info = QLabel(_t("Sprawdź, gdzie trafi każdy znak. Odznacz to, czego nie chcesz; zmień pięciolinię albo przesuń "
                     "o nutę strzałkami. Oryginalne nuty zostaną bez zmian – powstanie nowy plik.") +
                  (f"<br><b>{title}</b>" if title else ""))
    info.setWordWrap(True)
    lay.addWidget(info)
    tab = QTableWidget(len(props), 5)
    tab.setHorizontalHeaderLabels(["", _t("Znak"), _t("Gdzie"), _t("Pięciolinia"), _t("Przesuń")])
    tab.setSelectionMode(QAbstractItemView.NoSelection)
    tab.verticalHeader().hide()

    def where(p):
        if not p.get('kind'):
            return "—"
        m, b = score.where(p['tick'])
        s = _t("takt {a}, miara {b}").replace("{a}", str(m)).replace("{b}", b)
        if p.get('end') is not None and p['kind'] in ('hairpin', 'slur'):
            m2, b2 = score.where(p['end'])
            s += " → " + _t("takt {a}, miara {b}").replace("{a}", str(m2)).replace("{b}", b2)
        return s

    def shift(row, step):
        p = props[row]
        ons = score.staff_onsets(p['staff']) or score.onsets
        if p['tick'] in ons:
            i = ons.index(p['tick'])
        else:
            i = max(0, sum(1 for x in ons if x < p['tick']) - (1 if step > 0 else 0))
        j = max(0, min(len(ons) - 1, i + step))
        delta = ons[j] - p['tick']
        p['tick'] = ons[j]
        if p.get('end') is not None:
            p['end'] = p['end'] + delta
        tab.item(row, 2).setText(where(p))

    for r, p in enumerate(props):
        chk = QCheckBox()
        chk.setChecked(bool(p.get('on')))
        chk.setEnabled(bool(p.get('kind')))
        chk.toggled.connect(lambda on, p=p: p.__setitem__('on', on))
        w = QWidget()
        hl = QHBoxLayout(w)
        hl.setContentsMargins(6, 0, 0, 0)
        hl.addWidget(chk)
        tab.setCellWidget(r, 0, w)
        tab.setItem(r, 1, QTableWidgetItem(p.get('label') or p.get('opis', '')))
        tab.setItem(r, 2, QTableWidgetItem(where(p)))
        if p.get('kind'):
            cb = QComboBox()
            cb.addItems(names)
            cb.setCurrentIndex(min(p['staff'], len(names) - 1))
            cb.currentIndexChanged.connect(lambda i, p=p: p.__setitem__('staff', i))
            tab.setCellWidget(r, 3, cb)
            mv = QWidget()
            ml = QHBoxLayout(mv)
            ml.setContentsMargins(0, 0, 0, 0)
            for txt, st in (("◀", -1), ("▶", 1)):
                b = QPushButton(txt)
                b.setFixedWidth(34)
                b.setToolTip(_t("o jedną nutę wcześniej") if st < 0 else _t("o jedną nutę później"))
                b.clicked.connect(lambda _=False, r=r, st=st: shift(r, st))
                ml.addWidget(b)
            tab.setCellWidget(r, 4, mv)
    h = tab.horizontalHeader()
    for c in range(5):
        h.setSectionResizeMode(c, QHeaderView.Stretch if c == 1 else QHeaderView.ResizeToContents)
    lay.addWidget(tab, 1)
    open_ms = QCheckBox(open_label or _t("Otwórz nowe nuty w MuseScore (po zapisaniu wrócą do programu)"))
    open_ms.setChecked(True)
    lay.addWidget(open_ms)
    bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Save).setText(_t("Zapisz nowe nuty"))
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    lay.addWidget(bb)
    d.resize(960, 560)
    ok = bool(d.exec())
    return ok, open_ms.isChecked()


# =====================================================================  melodia z wbudowanego edytora
def apply_melody(mel, props):
    """Propozycje → znaki w zdarzeniach melodii (modul_edytor.Melody). Zwraca (ile, [problemy])."""
    import modul_edytor as E
    starts, t = [], F(0)
    for ev in mel.events:
        starts.append(t)
        t += F(ev['dur'], 4 * E.Q)

    def at(tick, note=False):
        best = None
        for i, st in enumerate(starts):
            if note and E.is_rest(mel.events[i]):
                continue
            if st == tick:
                return i
            if st <= tick < st + F(mel.events[i]['dur'], 4 * E.Q):
                best = i
        if best is None and note:
            cand = [i for i in range(len(starts)) if not E.is_rest(mel.events[i])]
            best = min(cand, key=lambda i: abs(starts[i] - tick)) if cand else None
        return best
    art_of = {'articAccentAbove': 'accent', 'articStaccatoAbove': 'staccato', 'articTenutoAbove': 'tenuto'}
    done, problems = 0, []
    for p in props:
        if not p.get('on') or not p.get('kind'):
            continue
        k, d = p['kind'], p.get('data') or {}
        i = at(p['tick'], note=k in ('artic', 'fermata', 'breath', 'slur'))
        if i is None:
            problems.append(f"{p.get('label')}: brak nuty w tym miejscu melodii")
            continue
        ev = mel.events[i]
        if k == 'artic':
            ev['art'] = [a for a in (ev.get('art') or []) if a != art_of[d['sub']]] + [art_of[d['sub']]]
        elif k in ('fermata', 'breath'):
            ev['art'] = [a for a in (ev.get('art') or []) if a != k] + [k]
        elif k == 'dyn':
            if d['sub'] in E.DYNS:
                ev['dyn'] = d['sub']
            else:
                ev['words'] = ((ev.get('words') or '') + ' ' + d['sub']).strip()
        elif k == 'tempo':
            ev['tempo'] = d['bpm']
        elif k == 'text':
            ev['words'] = ((ev.get('words') or '') + ' ' + d['text']).strip()
        elif k == 'harmony':
            ev['chord'] = d['text']
        elif k in ('hairpin', 'slur'):
            j = at(p.get('end', p['tick']), note=k == 'slur')
            if j is None or j <= i:
                problems.append(f"{p.get('label')}: koniec przed początkiem")
                continue
            if k == 'slur':
                ev['slur'] = 'start'
                mel.events[j]['slur'] = 'stop'
            else:
                ev['wedge'] = 'cresc' if d.get('sub', 0) == 0 else 'dim'
                mel.events[j]['wedge_stop'] = True
        done += 1
    return done, problems
