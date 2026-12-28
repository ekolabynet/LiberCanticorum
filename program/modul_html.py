# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Autorzy projektu Liber Canticorum
"""
Śpiewnik offline w jednym pliku HTML – na telefon i tablet (Android, iPhone, iPad, komputer).

Plik działa bez internetu i bez programu: wystarczy otworzyć go w przeglądarce.
* lista pieśni z wyszukiwaniem (bez polskich znaków) i kategoriami, zestaw w kolejności,
* tryb TEKST (dla scholi / śpiewających): duża czcionka, motyw jasny / ciemny / sepia,
* tryb SLAJDY: pełny ekran jak w programie (tła, kolory) – np. telefon/tablet podłączony do rzutnika,
* tryb NUTY (dla organisty / chóru): strony PDF jako obrazy, przewracanie dotknięciem, klawiszami
  lub pedałem Bluetooth, dwie strony obok siebie w poziomie, ekran nie gaśnie.

Plik powstaje w programie (Eksport → Śpiewnik HTML) albo pobiera się przez pilota po Wi-Fi.
"""
import base64
import datetime
import html
import json
import os

import liber_canticorum as S


def favicon_uri():
    """Ikona programu (64 px) jako data URI – do strony pilota i śpiewnika offline."""
    import base64
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ikony", "liber_canticorum_64.png")
    try:
        with open(path, "rb") as f:
            return "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")
    except OSError:
        return ""


def _b64(data, mime="image/jpeg"):
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


# napisy śpiewnika offline: klucz → tekst polski (tłumaczony przy eksporcie na język interfejsu programu)
UI = {
    'theme': "Motyw", 'search': "Szukaj: tytuł lub słowa…", 'slides': "▶ Slajdy", 'scores': "♪ Nuty",
    'chords': "🎸 Akordy", 'text': "🎸 Tekst", 'tr_down': "Transpozycja o pół tonu w dół",
    'tr_up': "Transpozycja o pół tonu w górę", 'key': "Tonacja", 'tr_0': "Bez transpozycji",
    'flats': "Bemole zamiast krzyżyków (Es, As zamiast Dis, Gis)", 'prev': "◀ pieśń", 'next': "pieśń ▶",
    'all': "wszystkie", 'nocat': "(bez kategorii)", 'foot': "{n} pieśni · {d} · działa bez internetu",
    'set': "Zestaw", 'set_slides': "▶ Slajdy całego zestawu", 'has_scores': "♪ nuty", 'sl': "{n} sl.",
    'none': "Brak wyników.", 'performer': "Wykonawca", 'notes': "Uwagi", 'watch': "Na co zwrócić uwagę",
    'refrain': "Refren", 'verse': "Zwrotka {n}", 'notext': "(brak tekstu)", 'page': "strona {n} / {m}",
    'arr': "Aranżacja", 'rehearse': "🎤 Próba", 'play': "▶ Graj", 'pause': "⏸ Pauza", 'my_voice': "Mój głos",
    'mode_all': "wszystkie głosy", 'mode_bg': "mój głos na tle", 'mode_mine': "tylko mój głos",
    'mode_minus': "bez mojego głosu", 'tempo': "Tempo", 'transp': "Transpozycja", 'metro': "🥁 Metronom",
    'ph_prev': "◀ fraza", 'ph_next': "fraza ▶", 'ph_rep': "↺ powtórz", 'start_note': "🎵 dźwięk początkowy",
    'phrase': "Fraza {n} z {m}", 'ph_end': "Koniec frazy {n} – powtórz albo dalej.", 'song_end': "Koniec pieśni.",
    'from_start': "⏮", 'mixer': "Głosy", 'starts': "zaczyna: {a}", 'loop_ab': "Pętla A–B", 'set_a': "A", 'set_b': "B",
    'semitones': "półt.", 'no_voices': "Ta pieśń nie ma nut do odtworzenia.", 'back': "Wróć", 'solo': "solo",
    'menu': "Menu", 'open_song': "Otwórz pieśń", 'show_slides': "Pokaż slajdy", 'sound_hint':
    "Dźwięk: chór „aa” syntezowany w telefonie – działa bez internetu. Głośniki albo słuchawki.",
}


def ui_texts():
    """Napisy śpiewnika w języku interfejsu programu (cudzysłowy bezpieczne dla HTML/JS)."""
    try:
        import modul_i18n
        tr, lang = modul_i18n.tr_template, modul_i18n.LANG
    except Exception:
        tr, lang = (lambda t: t), 'pl'
    out = {}
    for k, v in UI.items():
        t = tr(v) or v
        if t.count("{") != v.count("{"):
            t = v
        out[k] = t.replace('"', '”').replace("`", "´").replace("<", "‹").replace(">", "›")
    return out, lang


def _chords_js():
    """Transpozycja akordów (ten sam algorytm co modul_akordy.py) – wklejana do pliku, bez zewnętrznych skryptów."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "akordy.js"), encoding="utf-8") as f:
        return f.read()


def voices_data(midi):
    """Głosy z MIDI do próby w telefonie: nuty każdego głosu, uderzenia metronomu, frazy ze słowami."""
    import modul_nuty as mn
    import modul_proba as mp
    raw, _ = mn.load_midi(midi)
    voices = mp.apply_saved_names(mn.prepare_voices(raw, split=True), midi)
    if not voices:
        return None
    beats, meter = mp.midi_beats(midi)
    out = {'v': [{'n': v.name, 'c': bool(v.chords),
                  'notes': [[round(a, 3), round(d, 3), int(p), int(vel)] for a, d, p, vel in v.notes]} for v in voices],
           'beats': [[round(t, 3), a] for t, a in beats], 'meter': list(meter), 'ph': []}
    lyr = mn.load_midi_lyrics(midi)
    if lyr:
        groups, chunks = mn.lyric_layout(lyr)
        end_all = max((n[0] + n[1] for v in voices for n in v.notes), default=0)
        for a, b in chunks:
            words = "".join((g[1][0] if g[1] else "") for g in groups[a:b]).strip()
            out['ph'].append([round(groups[a][0], 3), round(groups[b][0] if b < len(groups) else end_all, 3),
                              " ".join(words.split())])
    return out


def build_songbook_html(songs, title="Śpiewnik", attachments_for=None, include_scores=True,
                        include_backgrounds=True, set_ids=None, progress=None, set_parts=None, voices_for=None):
    """songs – lista pieśni (słowniki z bazy); attachments_for(song_id) -> [(nazwa, rodzaj, bajty)].
    set_ids – kolejność zestawu (opcjonalnie). Zwraca tekst HTML."""
    import modul_nuty
    assets = {}                  # klucz -> data URI (tła i strony nut, bez duplikatów)
    out_songs = []
    for n, song in enumerate(songs):
        if progress:
            progress(n, len(songs), song.get('title', ''))
        cfg = S.song_cfg(song)
        deck, _ = S.build_song_deck(song)
        W, H = S.slide_dims(cfg)
        bg_key, light = None, S.is_light_color(cfg['kolor_tla'])
        if include_backgrounds and deck:
            path = S.resolve_background(cfg.get('tlo', ''), W, H)
            if path:
                bg_key = "bg:" + path
                if bg_key not in assets:
                    with open(path, "rb") as f:
                        assets[bg_key] = _b64(f.read(), "image/png" if path.lower().endswith(".png") else "image/jpeg")
                light = S.background_is_light(deck[0])
        ref = S.clean_refren_text(song.get('refren', ''))
        lyrics = {
            'ref': S.MS.plain_lines([l.strip() for l in ref.splitlines() if l.strip()]),
            'verses': [S.MS.plain_lines(v.split("\n"))
                       for v in S.process_verses(song.get('zwrotki_raw', ''), auto_punctuate=False, reflow=False)],
            'repeat': bool(cfg.get('powtarzaj_refren')),
        }
        scores = []
        if include_scores and attachments_for and song.get('id'):
            for name, kind, data in attachments_for(song['id']):
                low = name.lower()
                if low.endswith(".pdf") or data[:5] == b"%PDF-":
                    pages = modul_nuty.pdf_pages_to_jpeg(data, width=1400, quality=72)
                    keys = []
                    for i, pg in enumerate(pages):
                        k = f"sc:{song['id']}:{name}:{i}"
                        assets[k] = _b64(pg)
                        keys.append(k)
                    if keys:
                        scores.append({'name': name, 'pages': keys})
                elif low.endswith((".png", ".jpg", ".jpeg")):
                    k = f"sc:{song['id']}:{name}"
                    assets[k] = _b64(data, "image/png" if low.endswith(".png") else "image/jpeg")
                    scores.append({'name': name, 'pages': [k]})
        lit = S.lit_color_key(S.LIT_OVERRIDE[0] if S.LIT_OVERRIDE[0] is not None else cfg.get('kolor_lit', ''))
        out_songs.append({
            'rh': (voices_for(song) if voices_for else None),
            'id': song.get('id') or n + 1, 'title': song.get('title', ''), 'cat': song.get('kategoria', ''),
            'tags': song.get('tagi', ''), 'notes': song.get('uwagi', ''), 'lyrics': lyrics, 'scores': scores,
            'chords': song.get('akordy', '') or '',
            'slides': [{'items': [(k, S.MS.plain(t)) for k, t in s.items], 'px': s.px} for s in deck],
            'look': {'W': W, 'H': H, 'mx': float(cfg.get('margines_x', 7)), 'my': float(cfg.get('margines_y', 5)),
                     'font': cfg['font'], 'text': cfg['kolor_tekstu'], 'ref': cfg['kolor_refrenu'], 'bgc': cfg['kolor_tla'],
                     'bg': bg_key, 'dim': int(cfg.get('przyciemnienie', 0)) if bg_key else 0, 'light': light,
                     'shadow': bool(cfg.get('cien')) and bool(bg_key),
                     'lit': S.LIT_COLORS[lit][0] if lit else '', 'litl': S.LIT_LEVEL[0],
                     'litbg': S.LIT_COLORS[lit][1] if lit and S.LIT_LEVEL[0] == 'tlo' else ''},
        })
    data = {'title': title, 'made': datetime.date.today().isoformat(), 'songs': out_songs,
            'set': [i for i in (set_ids or []) if any(s['id'] == i for s in out_songs)],
            'parts': [{'part': p, 'items': [it for it in items if any(s['id'] == it['id'] for s in out_songs)]}
                      for p, items in (set_parts or [])],
            'version': S.VERSION}
    js_data = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    js_assets = json.dumps(assets).replace("</", "<\\/")
    T, lang = ui_texts()
    page = TEMPLATE
    for k, v in T.items():                          # napisy w HTML (atrybuty, przyciski)
        page = page.replace(f"__T_{k}__", html.escape(v, quote=True))
    return (page.replace("__LANG__", lang).replace("__I18N__", json.dumps(T, ensure_ascii=False).replace("</", "<\\/"))
            .replace("__TITLE__", html.escape(title))
            .replace("__CHORDS_JS__", _chords_js().replace("</", "<\\/"))
            .replace("__DATA__", js_data).replace("__ASSETS__", js_assets).replace("__FAVICON__", favicon_uri()))


TEMPLATE = r"""<!DOCTYPE html>
<html lang="__LANG__"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#1b1d22">
<meta name="generator" content="Liber Canticorum (GPL-3.0-or-later)">
<link rel="icon" href="__FAVICON__">
<title>__TITLE__</title>
<style>
:root{--bg:#f6f1e6;--fg:#2b1d12;--mut:#7d6a55;--card:#fffaf0;--line:#e3d6bf;--acc:#a3201c;--btn:#ebe1cd}
body.dark{--bg:#15171b;--fg:#ece8df;--mut:#9aa0aa;--card:#1e2126;--line:#2c3038;--acc:#e0b85a;--btn:#2a2e36}
body.sepia{--bg:#efe2c4;--fg:#3b2a17;--mut:#7d6a55;--card:#f6ebd2;--line:#d8c39c;--acc:#9b2c1c;--btn:#e3d2ad}
[hidden]{display:none!important}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;background:var(--bg);color:var(--fg);font:17px/1.4 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line);padding:10px 12px;padding-top:max(10px,env(safe-area-inset-top))}
.bar{display:flex;gap:8px;align-items:center}
.bar h1{flex:1;font-size:18px;margin:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
button{font:inherit;color:var(--fg);background:var(--btn);border:0;border-radius:10px;padding:9px 12px}
button.acc{background:var(--acc);color:#fff}
input,select{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px;width:100%}
.filters{display:grid;grid-template-columns:1fr auto;gap:8px;margin-top:8px}
main{padding:8px 12px 80px;max-width:900px;margin:auto}
h2.cat{font-size:14px;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);margin:18px 4px 6px}
.song{display:flex;justify-content:space-between;align-items:center;padding:12px;margin:4px 0;background:var(--card);border:1px solid var(--line);border-radius:12px}
.song small{color:var(--mut)}
.badge{font-size:12px;color:var(--mut);margin-left:6px}
.view{display:none}.view.act{display:block}
.tools{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}
.lyr{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;font-size:var(--fs,22px);line-height:1.45}
.lyr .ref{color:var(--acc);font-weight:600}
.lyr p{margin:0 0 .8em}
.lyr .lab{font-size:.7em;color:var(--mut);display:block}
.pt{display:block;font-size:.72em;font-style:italic;color:var(--mut);margin-top:.35em}.pt+br{display:none}
.meta{color:var(--mut);font-size:14px;margin:4px 2px}
.chd .l{white-space:pre-wrap;margin:0}.chd .w{display:inline-block;position:relative;padding-top:1.15em;white-space:pre}
.chd .w b{position:absolute;top:0;left:0;color:var(--acc);font-size:.85em}.chd .side{float:right;color:var(--acc);font-weight:700;font-size:.85em}
.chd .gap{height:.7em}
#key{display:inline-block;min-width:3.4em;text-align:center;color:var(--acc)}button.on{outline:2px solid var(--acc)}
.nb{border:1px solid var(--line);border-radius:10px;padding:6px 10px;margin:6px 0 10px}.nb b{color:var(--acc)}
.part{margin:12px 0 2px;color:var(--acc);font-size:13px;text-transform:uppercase;letter-spacing:.04em}
.song .sn{display:block;color:var(--mut);font-size:13px}
/* pełny ekran: slajdy i nuty */
#stage{position:fixed;inset:0;background:#000;display:none;z-index:20;touch-action:manipulation;user-select:none}
#slide{position:absolute;overflow:hidden;background:#000 center/cover no-repeat}
#veil{position:absolute;inset:0}
#tbox{position:absolute;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;font-weight:700;overflow:hidden}
#tbox p{margin:0;white-space:pre-line}
#hud{position:absolute;top:8px;right:8px;display:flex;gap:6px;opacity:0;transition:opacity .3s}
#hud.show{opacity:1}
#hud button{background:#000a;color:#fff;padding:10px 14px}
#cnt{position:absolute;left:10px;bottom:8px;color:#fff8;font-size:13px;opacity:0;transition:opacity .3s}
#cnt.show{opacity:1}
#pages{position:absolute;inset:0;display:flex;justify-content:center;align-items:center;gap:6px;background:#fff}
#pages img{max-width:100%;max-height:100%;object-fit:contain;flex:1 1 0;min-width:0}
.sc img{width:100%;border:1px solid var(--line);border-radius:6px;margin:6px 0;background:#fff}
footer{color:var(--mut);font-size:12px;text-align:center;margin:30px 0}
#frame{position:absolute;pointer-events:none}
.rh{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin:8px 0}
.rh .row{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:6px 0}
.rh button{min-height:46px;min-width:46px;font-size:17px}
.rh .big{flex:1;font-size:20px;font-weight:700}
.rh input[type=range]{flex:1;width:auto;padding:0;accent-color:var(--acc);min-height:34px}
.rh label{display:flex;align-items:center;gap:6px}
.rh .vrow{display:grid;grid-template-columns:auto 1fr auto auto;gap:6px;align-items:center;margin:4px 0}
.rh .vrow input[type=checkbox]{width:26px;height:26px}
.rh .st{font-weight:600;color:var(--acc);min-height:1.4em}
.rh select{width:auto;flex:1}
.song:focus,button:focus-visible{outline:3px solid var(--acc);outline-offset:2px}
</style></head><body>
<header><div class="bar"><button id="back" hidden onclick="home()" aria-label="__T_back__">←</button><h1 id="h1"></h1>
<button onclick="theme()" title="__T_theme__" aria-label="__T_theme__">◐</button></div>
<div class="filters" id="filters"><input id="q" placeholder="__T_search__" oninput="list()"><select id="cat" onchange="list()"></select></div></header>
<main>
<div class="view act" id="vList"><div id="setbox"></div><div id="songs"></div><footer id="foot"></footer></div>
<div class="view" id="vSong">
 <div class="tools"><button class="acc" onclick="present(cur,0)">__T_slides__</button><button id="bScore" onclick="scoresFull(cur)">__T_scores__</button>
 <button id="bRh" onclick="rhOpen()" hidden>__T_rehearse__</button><button id="bCh" onclick="toggleCh()">__T_chords__</button><span id="trb" hidden><button onclick="tr(-1)" title="__T_tr_down__">−½</button><b id="key" title="__T_key__"></b><button onclick="tr(1)" title="__T_tr_up__">+½</button><button onclick="tr(0)" title="__T_tr_0__">0</button><button id="bFl" onclick="flat()" title="__T_flats__">♭</button></span>
 <button onclick="fs(-2)">A−</button><button onclick="fs(2)">A+</button><button onclick="nextSong(-1)">__T_prev__</button><button onclick="nextSong(1)">__T_next__</button></div>
 <div class="meta" id="smeta"></div><div class="nb" id="snotes" hidden></div><div class="rh" id="rh" hidden></div><div class="lyr" id="lyr"></div><div class="sc" id="sc"></div>
</div>
</main>
<div id="stage"><div id="slide"><div id="veil"></div><div id="frame"></div><div id="tbox"></div></div><div id="pages" hidden></div>
<div id="hud"><button onclick="step(-1)">◀</button><button onclick="step(1)">▶</button><button onclick="closeStage()">✕</button></div><div id="cnt"></div></div>
<script>__CHORDS_JS__</script>
<script id="data" type="application/json">__DATA__</script>
<script id="i18n" type="application/json">__I18N__</script>
<script id="assets" type="application/json">__ASSETS__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent);
const A=JSON.parse(document.getElementById('assets').textContent);
const T=JSON.parse(document.getElementById('i18n').textContent);
const tf=(s,o)=>s.replace(/\{(\w+)\}/g,(m,k)=>k in o?o[k]:m);
const $=id=>document.getElementById(id);
const fold=t=>(t||'').toLowerCase().replace(/ł/g,'l').normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/[^a-z0-9]+/g,' ').trim();
D.songs.forEach(s=>s._f=fold(s.title+' '+s.lyrics.ref.join(' ')+' '+s.lyrics.verses.flat().join(' ')+' '+s.tags+' '+s.cat));
const byId=Object.fromEntries(D.songs.map(s=>[s.id,s]));
let cur=null,order=D.songs,mode=null,deck=[],di=0,wake=null;
const esc=t=>String(t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function store(k,v){try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch(e){return null}}
// ---- motyw i czcionka
const THEMES=['','sepia','dark'];let th=+(store('sp_th')||0);document.body.className=THEMES[th];
function theme(){th=(th+1)%3;document.body.className=THEMES[th];store('sp_th',th);}
let FS=+(store('sp_fs')||22);document.documentElement.style.setProperty('--fs',FS+'px');
function fs(d){FS=Math.max(14,Math.min(48,FS+d));document.documentElement.style.setProperty('--fs',FS+'px');store('sp_fs',FS);}
// ---- lista
function init(){$('h1').textContent=D.title;const cats=[...new Set(D.songs.map(s=>s.cat||''))].sort();
 $('cat').innerHTML=`<option value="*">${esc(T.all)}</option>`+cats.map(c=>`<option value="${esc(c)}">${esc(c||T.nocat)}</option>`).join('');
 $('foot').textContent=tf(T.foot,{n:D.songs.length,d:D.made})+' · Liber Canticorum';
 if(D.set.length){let i=0,h=`<h2 class="cat">${esc(T.set)}</h2>`;
  const P=(D.parts&&D.parts.length)?D.parts:[{part:'',items:D.set.map(id=>({id,notes:{}}))}];
  P.forEach(p=>{if(!p.items.length)return;if(p.part)h+=`<div class="part">${esc(p.part)}</div>`;
   p.items.forEach(it=>{const s=byId[it.id];if(!s)return;const n=noteLine(it.notes);SETN.push(it.notes||{});
    h+=`<div class="song" role="button" tabindex="0" onkeydown="if(event.key==='Enter')this.click()" onclick="openSong(${it.id},true,${i})"><span>${i+1}. ${esc(s.title)}${n?`<small class="sn">${esc(n)}</small>`:''}</span><button class="acc" aria-label="${esc(T.show_slides)}: ${esc(s.title)}" onclick="event.stopPropagation();presentSet(${i})">▶</button></div>`;i++;});});
  $('setbox').innerHTML=h
  +`<div class="tools"><button class="acc" onclick="presentSet(0)">${esc(T.set_slides)}</button></div>`;}
 list();}
function list(){const q=fold($('q').value),c=$('cat').value;
 const L=D.songs.filter(s=>(c==='*'||(s.cat||'')===c)&&q.split(' ').every(w=>s._f.includes(w)));
 const g={};L.forEach(s=>(g[s.cat||'']=g[s.cat||'']||[]).push(s));
 $('songs').innerHTML=Object.keys(g).sort().map(k=>`<h2 class="cat">${esc(k||T.nocat)}</h2>`+g[k].sort((a,b)=>a.title.localeCompare(b.title,document.documentElement.lang||'pl')).map(s=>
  `<div class="song" role="button" tabindex="0" onkeydown="if(event.key==='Enter')this.click()" onclick="openSong(${s.id})"><span>${esc(s.title)}${s.scores.length?`<span class="badge">${esc(T.has_scores)}</span>`:''}</span><small>${esc(tf(T.sl,{n:s.slides.length}))}</small></div>`).join('')).join('')||`<p class="meta">${esc(T.none)}</p>`;
 $('setbox').hidden=!!(q||c!=='*');order=L;}
function home(){rhClose();show('vList');$('back').hidden=true;$('filters').hidden=false;$('h1').textContent=D.title;history.replaceState(null,'','#');}
function show(v){document.querySelectorAll('.view').forEach(x=>x.classList.toggle('act',x.id===v));scrollTo(0,0);}
// ---- uwagi dla muzyków przy pieśniach zestawu
const SETN=[],NF=[['aranzacja',T.arr],['wykonawca',T.performer],['tonacja',T.key],['uwagi',T.notes],['zwroc',T.watch]];
function noteLine(n){n=n||{};return NF.filter(([f])=>n[f]).map(([f,l])=>f==='tonacja'||f==='aranzacja'?l+': '+n[f]:n[f]).join(' · ');}
let setIdx=-1;
// ---- pieśń
function openSong(id,fromSet,idx){const s=byId[id];cur=s;if(fromSet){order=D.set.map(i=>byId[i]);setIdx=idx!==undefined?idx:D.set.indexOf(id);}else setIdx=-1;
 const n=setIdx>=0?SETN[setIdx]||{}:{},nl=NF.filter(([f])=>n[f]);
 $('snotes').hidden=!nl.length;$('snotes').innerHTML=nl.map(([f,l])=>`<div><b>${esc(l)}:</b> ${esc(n[f])}</div>`).join('');
 $('h1').textContent=s.title;$('back').hidden=false;$('filters').hidden=true;
 $('smeta').textContent=[s.cat,s.notes].filter(Boolean).join(' · ');
 const L=s.lyrics,lh=Chords.lyricHtml;let h='';if(L.ref.length)h+=`<p class="ref"><span class="lab">${esc(T.refrain)}</span>${L.ref.map(lh).join('<br>')}</p>`;
 L.verses.forEach((v,i)=>{let lines=v.slice(),lab='';const m=lines[0].match(/^(\d+)\.\s*(.*)$/);if(m){lab=esc(tf(T.verse,{n:m[1]}));lines[0]=m[2];}
  h+=`<p>${lab?`<span class="lab">${lab}</span>`:''}${lines.map(lh).join('<br>')}</p>`;
  if(L.ref.length&&L.repeat&&i<L.verses.length-1)h+=`<p class="ref"><span class="lab">${esc(T.refrain)}</span>${lh(L.ref.find(l=>l.replace(/\[[^\]]*\]/g,'').trim())||L.ref[0])}…</p>`;});
 $('lyr').innerHTML=h||`<p class="meta">${esc(T.notext)}</p>`;
 $('bCh').hidden=!s.chords;if(CH&&s.chords)drawCh();else{$('trb').hidden=true;}
 $('bScore').hidden=!s.scores.length;$('bRh').hidden=!s.rh;rhClose();
 $('sc').innerHTML=s.scores.map(sc=>`<h2 class="cat">${esc(sc.name)}</h2>`+sc.pages.map(k=>`<img loading="lazy" src="${A[k]}">`).join('')).join('');
 show('vSong');history.replaceState(null,'','#'+id);}
function nextSong(d){if(!cur)return;const inSet=setIdx>=0;const i=inSet?setIdx:order.indexOf(cur);const n=order[i+d];if(n)inSet?openSong(n.id,true,i+d):openSong(n.id);}
// ---- akordy (widok dla gitarzystów)
let CH=store('sp_ch')==='1',TR=0,FL=store('sp_fl')==='1';
function trKey(){return 'sp_tr_'+(cur&&cur.id);}
function tline(t){return TR?Chords.transposeText(t,TR,FL):t;}
function drawCh(){const s=cur;let h='';TR=+(store(trKey())||0);const txt=tline(s.chords||'');
 const key=Chords.firstChord(txt);$('key').textContent=(key||'·')+(TR?` (${TR>0?'+':''}${TR})`:'');$('bFl').classList.toggle('on',FL);
 txt.split('\n').forEach(line=>{let [body,side]=line.split('‖');
 const pts=Chords.splitPartTitles(body);
 if(pts.some(p=>p[0])){h+=`<div class="pt">${esc(pts.filter(p=>p[0]).map(p=>p[1]).join(' · '))}</div>`;
  body=pts.filter(p=>!p[0]).map(p=>p[1]).join('').replace(/^\s+/,'');if(!body.trim()&&!side)return;}
 if(!body.trim()&&!side){h+='<div class="gap"></div>';return;}
 let parts=body.split(/(\[[^\]]*\])/),out='',pend='';
 parts.forEach(p=>{if(/^\[.*\]$/.test(p)){if(pend)out+=`<span class="w"><b>${esc(pend)}</b> </span>`;pend=p.slice(1,-1);return;}
  if(!p&&!pend)return;out+=pend?`<span class="w"><b>${esc(pend)}</b>${esc(p)||' '}</span>`:esc(p);pend='';});
 if(pend)out+=`<span class="w"><b>${esc(pend)}</b> </span>`;
 h+=`<p class="l">${side?`<span class="side">${esc(side.trim())}</span>`:''}${out}</p>`;});
 $('lyr').innerHTML=`<div class="chd">${h}</div>`;$('trb').hidden=false;$('bCh').textContent=T.text;}
function toggleCh(){CH=!CH;store('sp_ch',CH?'1':'0');$('bCh').textContent=T.chords;setIdx>=0?openSong(cur.id,true,setIdx):openSong(cur.id);}
function tr(d){TR=d?(((TR+d)%12)+18)%12-6:0;store(trKey(),TR);drawCh();}
function flat(){FL=!FL;store('sp_fl',FL?'1':'0');drawCh();}
// ---- pełny ekran
async function enter(){const st=$('stage');st.style.display='block';
 try{if(st.requestFullscreen)await st.requestFullscreen();else if(st.webkitRequestFullscreen)st.webkitRequestFullscreen();}catch(e){}
 try{wake=await navigator.wakeLock.request('screen');}catch(e){}
 hud();}
function closeStage(){$('stage').style.display='none';mode=null;if(document.fullscreenElement)document.exitFullscreen().catch(()=>{});if(wake){wake.release().catch(()=>{});wake=null;}}
document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement&&mode)closeStage();});
let ht=null;function hud(){$('hud').classList.add('show');$('cnt').classList.add('show');clearTimeout(ht);ht=setTimeout(()=>{$('hud').classList.remove('show');$('cnt').classList.remove('show');},2500);}
function present(s,start){deck=s.slides.map(sl=>({s,sl}));if(!deck.length)return;mode='slides';di=start||0;$('pages').hidden=true;$('slide').hidden=false;enter().then(drawSlide);}
function presentSet(i){deck=[];D.set.forEach((id,k)=>{const s=byId[id];if(k>0)deck.push({s,sl:null});s.slides.forEach(sl=>deck.push({s,sl}));});
 let start=0;for(let k=0,c=0;k<deck.length;k++){if(deck[k].sl&&deck[k].s===byId[D.set[i]]){start=k;break;}}
 mode='slides';di=start;$('pages').hidden=true;$('slide').hidden=false;enter().then(drawSlide);}
function drawSlide(){if(mode!=='slides')return;const {s,sl}=deck[di],L=s.look,box=$('slide'),t=$('tbox');
 const vw=innerWidth,vh=innerHeight,sc=Math.min(vw/L.W,vh/L.H),w=L.W*sc,h=L.H*sc;
 Object.assign(box.style,{width:w+'px',height:h+'px',left:(vw-w)/2+'px',top:(vh-h)/2+'px',backgroundColor:L.bgc,backgroundImage:L.bg?`url(${A[L.bg]})`:'none'});
 const tint=L.litbg?(L.bg?`linear-gradient(${L.litbg}46,${L.litbg}46)`:`linear-gradient(${L.litbg},#000)`):'';
 $('veil').style.background=[L.dim?`linear-gradient(${L.light?`rgba(246,238,217,${L.dim/100})`:`rgba(0,0,0,${L.dim/100})`},${L.light?`rgba(246,238,217,${L.dim/100})`:`rgba(0,0,0,${L.dim/100})`})`:'',tint].filter(Boolean).join(',')||'none';
 const ak=L.litl==='akcent',fr=$('frame'),ins=h*(ak?.03:.022),bw=ak?Math.max(1.2,h*.005):Math.max(2,h*.018);Object.assign(fr.style,{left:ins+'px',top:ins+'px',right:ins+'px',bottom:ins+'px',
  border:L.lit&&sl?`${bw}px solid ${L.lit}${ak?'d2':''}`:'none',borderRadius:ak?h*.01+'px':'0',boxShadow:L.lit&&sl&&!ak?`inset 0 0 0 ${Math.max(1,h*.004)}px #D4AF4A`:'none'});
 Object.assign(t.style,{left:L.mx+'%',right:L.mx+'%',top:L.my+'%',bottom:L.my+'%',fontFamily:`"${L.font}",Arial,Helvetica,sans-serif`});
 const light=isLight(L.text);t.style.textShadow=!L.shadow?'none':light?`${h*.004}px ${h*.004}px ${h*.004}px rgba(0,0,0,.8)`:`0 0 ${h*.008}px rgba(250,244,228,.95),0 0 ${h*.004}px rgba(250,244,228,.95)`;
 if(!sl){t.innerHTML='';box.style.backgroundImage='none';box.style.backgroundColor='#000';$('veil').style.background='none';}
 else{let size=sl.px/1080*h;t.innerHTML=sl.items.map(([k,x],i)=>`<p style="color:${k==='ref'?L.ref:L.text};margin-bottom:${i<sl.items.length-1?.45:0}em">${esc(x)}</p>`).join('');
  t.style.fontSize=size+'px';t.style.lineHeight='1.15';let n=0;while(t.scrollHeight>t.clientHeight+1&&n++<40){size*=.95;t.style.fontSize=size+'px';}}
 $('cnt').textContent=`${s.title} · ${di+1}/${deck.length}`;}
function isLight(c){const m=c.match(/[0-9a-f]{2}/gi);if(!m)return true;const[r,g,b]=m.map(x=>parseInt(x,16));return .299*r+.587*g+.114*b>140;}
// ---- nuty (organista / chór)
let pages=[],pi=0;
function scoresFull(s){pages=s.scores.flatMap(sc=>sc.pages);if(!pages.length)return;mode='pages';pi=0;$('slide').hidden=true;$('pages').hidden=false;enter().then(drawPages);}
function drawPages(){if(mode!=='pages')return;const two=innerWidth>innerHeight*1.15&&pages.length>1;
 const ks=two?[pages[pi],pages[pi+1]].filter(Boolean):[pages[pi]];$('pages').innerHTML=ks.map(k=>`<img src="${A[k]}">`).join('');
 $('cnt').textContent=`${cur.title} · `+tf(T.page,{n:`${pi+1}${two&&ks.length>1?'–'+(pi+2):''}`,m:pages.length});}
function step(d){hud();if(mode==='slides'){di=Math.max(0,Math.min(deck.length-1,di+d));drawSlide();}
 else if(mode==='pages'){const two=innerWidth>innerHeight*1.15?2:1;pi=Math.max(0,Math.min(pages.length-1,pi+d*two));drawPages();}}
$('stage').addEventListener('click',e=>{if(e.target.closest('#hud'))return;step(e.clientX<innerWidth/3?-1:1);});
let tx=null;$('stage').addEventListener('touchstart',e=>tx=e.touches[0].clientX,{passive:true});
$('stage').addEventListener('touchend',e=>{if(tx===null)return;const dx=e.changedTouches[0].clientX-tx;tx=null;if(Math.abs(dx)>50){e.preventDefault();step(dx<0?1:-1);}});
document.addEventListener('keydown',e=>{if(!mode)return;if(['ArrowRight','ArrowDown','PageDown',' ','Enter'].includes(e.key)){e.preventDefault();step(1);}
 else if(['ArrowLeft','ArrowUp','PageUp','Backspace'].includes(e.key)){e.preventDefault();step(-1);}else if(e.key==='Escape')closeStage();});
addEventListener('resize',()=>{if(mode==='slides')drawSlide();if(mode==='pages')drawPages();});
document.addEventListener('visibilitychange',async()=>{if(mode&&document.visibilityState==='visible'){try{wake=await navigator.wakeLock.request('screen');}catch(e){}}});
// ---- próba: głosy z nut, chór „aa” syntezowany w telefonie (Web Audio) – bez internetu
let AC=null,RH=null;const WAVES={};
function ac(){if(!AC){AC=new (window.AudioContext||window.webkitAudioContext)();}if(AC.state==='suspended')AC.resume();return AC;}
const FORM=[[730,90,1],[1090,110,.55],[2440,170,.22],[3000,250,.12]];
function fg(f){let g=.02;for(const[F,B,A]of FORM)g+=A/(1+((f-F)/(B/2))**2);return g;}
function wave(p){if(WAVES[p])return WAVES[p];const f0=440*2**((p-69)/12),K=Math.max(1,Math.min(24,Math.floor(4500/f0)));
 const re=new Float32Array(K+1),im=new Float32Array(K+1);for(let k=1;k<=K;k++)im[k]=fg(k*f0)/Math.sqrt(k);
 return WAVES[p]=ac().createPeriodicWave(re,im);}
const PCN=['C','Cis','D','Dis','E','F','Fis','G','Gis','A','B','H'];
const nn=m=>PCN[((m%12)+12)%12]+(Math.floor(m/12)-1);
function say(t){const e=$('rhst');if(e)e.textContent=t;}
function rhOpen(){const s=cur;if(!s.rh)return;const R=s.rh;rhStop();
 const sung=R.v.map((v,i)=>[v,i]).filter(([v])=>!v.c).map(([v,i])=>i);
 const want=store('sp_mine')||'Alt';let mine=sung.find(i=>R.v[i].n.toLowerCase().startsWith(want.toLowerCase()));
 if(mine===undefined)mine=sung.length>1?sung[1]:(sung[0]||0);
 RH={s,R,mine,mode:store('sp_rhmode')||'bg',tempo:100,tr:+(store('sp_rhtr_'+s.id)||0),vol:R.v.map(()=>1),on:R.v.map(()=>true),solo:-1,
  pos:0,playing:false,ph:-1,loop:null,stopAtB:false,met:store('sp_met')==='1',nodes:[],
  phr:R.ph.length>1?R.ph:phrasesFromNotes(R.v[mine].notes)};
 const vrows=R.v.map((v,i)=>`<div class="vrow"><input type="checkbox" id="von${i}" checked aria-label="${esc(v.n)}" onchange="rhGain()">
  <label for="von${i}">${esc(v.n)}</label><input type="range" id="vvol${i}" min="0" max="100" value="100" aria-label="${esc(v.n)} – głośność" oninput="rhGain()">
  <button id="vsolo${i}" onclick="rhSolo(${i})" aria-pressed="false">${esc(T.solo)}</button></div>`).join('');
 $('rh').innerHTML=`<div class="row"><button class="big acc" id="rhPlay" onclick="rhToggle()">${esc(T.play)}</button><button onclick="rhSeek(0)" aria-label="⏮">${esc(T.from_start)}</button></div>
 <div class="row"><input type="range" id="rhPos" min="0" max="1000" value="0" aria-label="pozycja" onchange="rhSeek(this.value/1000*rhEnd())"><span id="rhTime">0:00</span></div>
 <div class="row"><button onclick="rhPhrase(-1)">${esc(T.ph_prev)}</button><button onclick="rhPhrase(0)">${esc(T.ph_rep)}</button><button onclick="rhPhrase(1)">${esc(T.ph_next)}</button><button onclick="rhStartNote()">${esc(T.start_note)}</button></div>
 <div class="st" id="rhst" role="status" aria-live="polite"></div>
 <div class="row"><label>${esc(T.my_voice)} <select id="rhMine" onchange="rhMine(this.value)">${sung.map(i=>`<option value="${i}" ${i===mine?'selected':''}>${esc(R.v[i].n)}</option>`).join('')}</select></label>
  <select id="rhMode" onchange="RH.mode=this.value;store('sp_rhmode',this.value);rhGain()" aria-label="${esc(T.mixer)}">${[['all',T.mode_all],['bg',T.mode_bg],['mine',T.mode_mine],['minus',T.mode_minus]].map(([k,l])=>`<option value="${k}" ${k===RH.mode?'selected':''}>${esc(l)}</option>`).join('')}</select></div>
 <div class="row"><label style="flex:1">${esc(T.tempo)} <input type="range" id="rhTempo" min="40" max="160" value="100" oninput="rhTempo(this.value)"></label><b id="rhTv">100%</b></div>
 <div class="row">${esc(T.transp)} <button onclick="rhTr(-1)" aria-label="−½">−½</button><b id="rhTrv">0</b><button onclick="rhTr(1)" aria-label="+½">+½</button>
  <button id="rhMet" onclick="rhMet()" aria-pressed="${RH.met}">${esc(T.metro)}</button>
  <button onclick="rhAB('a')">${esc(T.set_a)}</button><button onclick="rhAB('b')">${esc(T.set_b)}</button><button id="rhLoop" onclick="rhLoop()" aria-pressed="false">🔁</button></div>
 <details><summary>${esc(T.mixer)}</summary>${vrows}</details><p class="meta">${esc(T.sound_hint)}</p>`;
 $('rhTrv').textContent=(RH.tr>0?'+':'')+RH.tr;$('rhMet').classList.toggle('on',RH.met);
 $('rh').hidden=false;rhGain();$('rh').scrollIntoView({behavior:'smooth'});}
function rhClose(){rhStop();$('rh').hidden=true;RH&&(RH=null);}
function phrasesFromNotes(N){if(!N.length)return[];N=N.slice().sort((a,b)=>a[0]-b[0]);const d=N.map(n=>n[1]).sort((a,b)=>a-b),med=d[d.length>>1];
 const out=[];let st=N[0][0];for(let k=0;k<N.length;k++){const[s,du]=N[k],e=s+du,nx=k+1<N.length?N[k+1][0]:null;
  if(nx===null||nx-e>=.2||(du>=2.2*med&&e-st>2)||e-st>=9){out.push([st,e,'']);if(nx!==null)st=nx;}}return out;}
function rhEnd(){return Math.max(...RH.R.v.flatMap(v=>v.notes.map(n=>n[0]+n[1])),1);}
function rhGains(){const R=RH.R,g=[];R.v.forEach((v,i)=>{let x=RH.vol[i]*(RH.on[i]?1:0);
 if(RH.solo>=0)x=i===RH.solo?RH.vol[i]:0;else if(RH.mode==='bg')x*=i===RH.mine?1:.3;else if(RH.mode==='mine')x*=i===RH.mine?1:0;else if(RH.mode==='minus')x*=i===RH.mine?0:.85;
 if(v.c)x*=.55;g.push(x);});return g;}
function rhGain(){if(!RH)return;RH.R.v.forEach((v,i)=>{const on=$('von'+i),vol=$('vvol'+i);if(on)RH.on[i]=on.checked;if(vol)RH.vol[i]=vol.value/100;});
 const g=rhGains();if(RH.gn)RH.gn.forEach((n,i)=>n.gain.setTargetAtTime(g[i],ac().currentTime,.03));}
function rhSolo(i){RH.solo=RH.solo===i?-1:i;RH.R.v.forEach((v,k)=>{const b=$('vsolo'+k);if(b){b.classList.toggle('on',RH.solo===k);b.setAttribute('aria-pressed',RH.solo===k);}});rhGain();}
function rhMine(i){RH.mine=+i;store('sp_mine',RH.R.v[RH.mine].n.split(' ')[0]);if(!(RH.R.ph.length>1))RH.phr=phrasesFromNotes(RH.R.v[RH.mine].notes);rhGain();}
function rhNow(){return RH.playing?RH.p0+(ac().currentTime-RH.t0)*RH.tempo/100:RH.pos;}
function rhNote(t,dur,p,vel,dest){const a=ac(),f0=440*2**((p-69)/12),g=a.createGain(),lv=vel/127*.22;
 g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(lv,t+.07);g.gain.setValueAtTime(lv,t+Math.max(.08,dur));g.gain.linearRampToValueAtTime(0,t+Math.max(.08,dur)+.14);g.connect(dest);
 const lfo=a.createOscillator(),ld=a.createGain();lfo.frequency.value=5.3+Math.random()*.5;ld.gain.setValueAtTime(0,t);ld.gain.linearRampToValueAtTime(f0*.012,t+.6);lfo.connect(ld);
 const os=[];for(const det of[-6,5]){const o=a.createOscillator();o.setPeriodicWave(wave(p));o.frequency.value=f0;o.detune.value=det;ld.connect(o.frequency);o.connect(g);o.start(t);o.stop(t+dur+.3);os.push(o);}
 lfo.start(t);lfo.stop(t+dur+.3);RH.nodes.push(...os,lfo);}
function rhClick(t,acc){const a=ac(),o=a.createOscillator(),g=a.createGain();o.frequency.value=acc===2?1760:acc===3?1480:1175;g.gain.setValueAtTime(acc===2?.35:acc===3?.3:.25,t);g.gain.exponentialRampToValueAtTime(.001,t+.04);o.connect(g);g.connect(a.destination);o.start(t);o.stop(t+.05);RH.nodes.push(o);}
function rhSched(){if(!RH||!RH.playing)return;const a=ac(),now=rhNow(),hor=now+.35*RH.tempo/100,R=RH.R;
 const tOf=x=>RH.t0+(x-RH.p0)/(RH.tempo/100);
 R.v.forEach((v,i)=>{let k=RH.idx[i];while(k<v.notes.length&&v.notes[k][0]<hor){const[s,d,p,vel]=v.notes[k];if(s>=RH.p0-1e-3&&(!RH.loop||s<RH.loop[1]))rhNote(Math.max(a.currentTime,tOf(s)),d/(RH.tempo/100),p+RH.tr,vel,RH.gn[i]);k++;}RH.idx[i]=k;});
 if(RH.met){let k=RH.bi;while(k<R.beats.length&&R.beats[k][0]<hor){if(R.beats[k][0]>=RH.p0-1e-3)rhClick(Math.max(a.currentTime,tOf(R.beats[k][0])),R.beats[k][1]);k++;}RH.bi=k;}
 const end=RH.loop?RH.loop[1]:rhEnd()+.4;
 if(now>=end){if(RH.loop&&!RH.stopAtB){rhPlayFrom(RH.loop[0]);return;}const ph=RH.stopAtB;rhStop();RH.pos=ph?RH.loop[0]:0;
  if(ph){RH.loop=null;RH.stopAtB=false;say(tf(T.ph_end,{n:RH.ph+1}));}else say(T.song_end);}
 const tot=rhEnd(),pos=Math.min(now,tot);$('rhPos').value=Math.round(1000*pos/tot);const sec=pos/(RH.tempo/100);$('rhTime').textContent=`${Math.floor(sec/60)}:${String(Math.floor(sec%60)).padStart(2,'0')}`;}
function rhPlayFrom(p){rhStop();const a=ac(),R=RH.R;RH.gn=R.v.map(()=>{const g=a.createGain();g.connect(a.destination);return g;});const gg=rhGains();RH.gn.forEach((n,i)=>n.gain.value=gg[i]);
 RH.p0=p;RH.t0=a.currentTime+.08;RH.idx=R.v.map(v=>{let k=0;while(k<v.notes.length&&v.notes[k][0]<p-1e-3)k++;return k;});
 RH.bi=0;while(RH.bi<R.beats.length&&R.beats[RH.bi][0]<p-1e-3)RH.bi++;RH.playing=true;$('rhPlay').textContent=T.pause;
 RH.timer=setInterval(rhSched,40);rhSched();try{navigator.wakeLock&&navigator.wakeLock.request('screen').then(w=>RH.wl=w).catch(()=>{});}catch(e){}}
function rhStop(keep){if(!RH)return;if(RH.playing)RH.pos=rhNow();RH.playing=false;clearInterval(RH.timer);RH.nodes.forEach(n=>{try{n.stop();}catch(e){}});RH.nodes=[];
 if(RH.gn&&!keep){RH.gn.forEach(g=>{try{g.disconnect();}catch(e){}});RH.gn=null;}if($('rhPlay'))$('rhPlay').textContent=T.play;}
function rhToggle(){ac();if(RH.playing){rhStop();return;}RH.stopAtB=false;rhPlayFrom(RH.pos>=rhEnd()?0:RH.pos);}
function rhSeek(p){const was=RH.playing;rhStop();RH.pos=+p;if(was)rhPlayFrom(RH.pos);else rhSched2();}
function rhSched2(){const tot=rhEnd();$('rhPos').value=Math.round(1000*RH.pos/tot);}
function rhTempo(v){RH.tempo=+v;$('rhTv').textContent=v+'%';if(RH.playing){const p=rhNow();rhPlayFrom(p);}}
function rhTr(d){RH.tr=Math.max(-12,Math.min(12,RH.tr+d));store('sp_rhtr_'+RH.s.id,RH.tr);$('rhTrv').textContent=(RH.tr>0?'+':'')+RH.tr;if(RH.playing)rhPlayFrom(rhNow());}
function rhMet(){RH.met=!RH.met;store('sp_met',RH.met?'1':'0');$('rhMet').classList.toggle('on',RH.met);$('rhMet').setAttribute('aria-pressed',RH.met);if(RH.playing)rhPlayFrom(rhNow());}
function rhAB(w){const p=rhNow();if(!RH.ab)RH.ab=[0,rhEnd()];if(w==='a')RH.ab[0]=p;else RH.ab[1]=Math.max(p,RH.ab[0]+.5);say(`A–B: ${RH.ab[0].toFixed(1)} – ${RH.ab[1].toFixed(1)} s`);}
function rhLoop(){const on=!(RH.loop&&!RH.stopAtB);RH.loop=on?(RH.ab||[0,rhEnd()]):null;RH.stopAtB=false;$('rhLoop').classList.toggle('on',on);$('rhLoop').setAttribute('aria-pressed',on);say(T.loop_ab+(on?' ✓':' ✕'));}
function firstNote(a,b){const N=RH.R.v[RH.mine].notes;for(const n of N)if(n[0]>=a-.05&&n[0]<b)return n[2]+RH.tr;return null;}
function rhPhrase(d){ac();const P=RH.phr;if(!P.length)return;if(d===0&&RH.ph<0)d=1;RH.ph=Math.max(0,Math.min(P.length-1,RH.ph+d));
 const[a,b,w]=P[RH.ph],f=firstNote(a,b);say(tf(T.phrase,{n:RH.ph+1,m:P.length})+(f!==null?', '+tf(T.starts,{a:nn(f)}):'')+(w?': '+w:''));
 RH.loop=[Math.max(0,a-.1),b+.25];RH.stopAtB=true;rhPlayFrom(RH.loop[0]);}
function rhStartNote(){ac();const P=RH.phr,ph=RH.ph>=0&&P[RH.ph]?P[RH.ph]:[0,1e9];const f=firstNote(ph[0],ph[1]);if(f===null)return;rhStop();
 RH.nodes=RH.nodes||[];const g=ac().createGain();g.gain.value=1;g.connect(ac().destination);rhNote(ac().currentTime+.05,1.3,f,100,g);say(tf(T.starts,{a:nn(f)}));}
init();const h=+location.hash.slice(1);if(byId[h])openSong(h);
</script></body></html>
"""
