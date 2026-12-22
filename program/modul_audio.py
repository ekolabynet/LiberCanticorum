# -*- coding: utf-8 -*-
"""Liber Canticorum – nagrania do nauki (MP3) z nut.

Z pliku MIDI (dołączonego albo przeliczonego z MuseScore) powstają:
  * „całość” – wszystkie głosy,
  * każdy głos osobno, na delikatnym podkładzie całej harmonii (organy albo chór, ciszej),
dla śpiewaków, którzy uczą się ze słuchu (także niewidomych).
Brzmienia z SoundFontu (modul_brzmienia); zapis MP3 przez soundfile (libsndfile ≥ 1.1), a gdy MP3
niedostępne – OGG albo WAV. Licencja: GPL-3.0-or-later.
"""
import os
import re
import shutil

DEFAULT_OPTS = {'full': True, 'voices': True, 'bg': 0.22, 'voice_instr': 'sf:0:52', 'bg_instr': 'sf:0:19',
                'tempo': 1.0, 'format': 'mp3', 'split': True}


def _safe(name):
    name = re.sub(r'[\\/:*?"<>|]+', ' ', name or '').strip()
    return re.sub(r'\s+', ' ', name)[:80] or "utwór"


def audio_formats():
    """Dostępne formaty zapisu (MP3, jeśli libsndfile go obsługuje)."""
    try:
        import soundfile as sf
        av = sf.available_formats()
    except Exception:
        return ['wav']
    out = [f for f in ('mp3', 'ogg', 'flac', 'wav') if f.upper() in av]
    if 'mp3' not in out and shutil.which('ffmpeg'):
        out.insert(0, 'mp3')                           # MP3 przez ffmpeg, gdy libsndfile go nie ma
    return out


def soundfont():
    import modul_brzmienia as B
    try:
        from PySide6.QtCore import QSettings
        custom = QSettings("LiberCanticorum", "LiberCanticorum").value("soundfont", "") or ""
    except Exception:
        custom = ""
    for p in B.find_soundfonts(custom):
        try:
            return B.load_soundfont(p)
        except Exception:
            continue
    return None


def _render(voice, instr, sf, sr, length, tempo, seed=0):
    import numpy as np
    import modul_brzmienia as B
    buf = np.zeros(length, np.float32)
    for k, (start, dur, pitch, vel) in enumerate(voice.notes):
        seg = B.render_note(instr, pitch, max(0.03, dur / tempo), vel, sf, sr, seed=seed * 1000 + k)
        a = int(start / tempo * sr)
        if a < length:
            buf[a:a + len(seg)] += seg[:length - a]
    return buf


def _write(path, buf, sr, fmt):
    import numpy as np
    nz = np.nonzero(np.abs(buf) > 1e-4)[0]
    buf = buf[:nz[-1] + int(0.5 * sr)] if len(nz) else buf[:sr]
    peak = float(np.abs(buf).max()) if len(buf) else 0
    if peak > 0:
        buf = buf * (0.89 / peak)                       # ok. −1 dB
    if fmt == 'wav':
        from modul_nuty import write_wav
        write_wav(path, buf, sr)
        return path
    import soundfile as sf
    if fmt.upper() in sf.available_formats():
        sf.write(path, np.clip(buf, -1, 1), sr, format=fmt.upper())
        return path
    if fmt == 'mp3' and shutil.which('ffmpeg'):           # zapas: WAV → MP3 przez ffmpeg
        import subprocess
        import tempfile
        from modul_nuty import write_wav
        with tempfile.TemporaryDirectory() as tmp:
            w = os.path.join(tmp, "a.wav")
            write_wav(w, buf, sr)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", w, "-b:a", "192k", path], check=True)
        return path
    raise RuntimeError(f"Format {fmt.upper()} nie jest dostępny na tym komputerze.")


ROLE_NAMES = {'S': "Sopran", 'A': "Alt", 'T': "Tenor", 'B': "Bas", 'X': "Głos"}
_ROLE_WORDS = [('S', ("sopran", "soprano", "women", "kobiety", "melodia")), ('A', ("alt", "alto")),
               ('T', ("tenor",)), ('B', ("bas", "bass", "men", "mężczyźni"))]


def voice_roles(voices):
    """Rola każdego głosu: S/A/T/B – z nazwy (Sopran, Alt, Tenor, Bas…; też nadanej w Próbie), a gdy nazwa nic
    nie mówi – z wysokości głosów; X – akordy i głosy, których nie da się przypisać."""
    roles = [None] * len(voices)
    for i, v in enumerate(voices):
        if getattr(v, 'chords', False):
            roles[i] = 'X'
            continue
        low = v.name.lower()
        roles[i] = next((r for r, words in _ROLE_WORDS if any(w in low for w in words)), None)
    rest = sorted([i for i, r in enumerate(roles) if r is None], key=lambda i: -voices[i].mean_pitch)
    taken = {r for r in roles if r}
    free = [r for r in "SATB" if r not in taken]
    if rest:
        if len(rest) == 1:
            pick = [free[0]] if free else ['X']
        elif len(rest) == 2 and set(free) >= set("SATB"):
            pick = ['S', 'B' if voices[rest[1]].mean_pitch < 55 else 'A']
        elif len(rest) == 3 and set(free) >= set("SATB"):
            pick = ['S', 'A', 'B' if voices[rest[2]].mean_pitch < 52 else 'T']
        else:
            pick = free[:len(rest)]
        for k, i in enumerate(rest):
            roles[i] = pick[k] if k < len(pick) else 'X'
    return roles


# zastępstwa, gdy pieśń nie ma danego głosu: tenor śpiewa bas (albo melodię), bas – tenor, alt i sopran – melodię
SUBST = {'S': ('S',), 'A': ('S',), 'T': ('B', 'S'), 'B': ('T', 'S')}
ROLE_GEN = {'S': "sopranu", 'A': "altu", 'T': "tenoru", 'B': "basu"}


def load_voices(midi_bytes, names='proba', settings=None, split=True):
    """Głosy z MIDI. names='proba' – nazwy nadane w zakładce Próba (gdy są), 'midi' – nazwy ścieżek z pliku.
    → (głosy z nutami, zbiór numerów głosów nazwanych w Próbie)."""
    import modul_nuty as N
    raw, _ = N.load_midi(midi_bytes)
    voices = N.prepare_voices(raw, split=split)
    renamed = set()
    if names == 'proba':
        try:
            import modul_proba as P
            before = [v.name for v in voices]
            P.apply_saved_names(voices, midi_bytes, settings)
            renamed = {i for i, v in enumerate(voices) if v.name != before[i]}
        except Exception:
            pass
    keep = [i for i, v in enumerate(voices) if v.notes]
    return [voices[i] for i in keep], {keep.index(i) for i in renamed if i in keep}


def voice_plan(voices, sel="SATB", names='proba', renamed=(), fallback=True):
    """Co powstanie z głosów pieśni: [(rola, etykieta pliku, nr głosu, rola zastępcza albo None)] oraz opis
    dla ludzi: [(rola, 'jest' / 'zastępstwo' / 'brak', tekst)]. Pieśń jednogłosowa – jeden plik „Melodia”."""
    sung = [i for i, v in enumerate(voices) if not getattr(v, 'chords', False)]
    roles = voice_roles(voices)
    for i, v in enumerate(voices):
        if getattr(v, 'chords', False):
            roles[i] = 'X'
    label = {}
    for i, v in enumerate(voices):
        r = roles[i]
        if names == 'midi':                              # nazwa ścieżki z pliku (bez dopisanego „Sopran  (…)”)
            m = re.match(r".*?  \((.*)\)$", v.name)
            label[i] = (m.group(1) if m else v.name).strip() or ROLE_NAMES.get(r, "Głos")
        elif i in renamed or r == 'X':
            label[i] = v.name.split('  (')[0].strip() or ROLE_NAMES.get(r, "Głos")
        else:
            same = [j for j in range(len(voices)) if roles[j] == r]
            label[i] = ROLE_NAMES[r] + (f" {same.index(i) + 1}" if len(same) > 1 else "")
    items, desc = [], []
    if len(sung) <= 1:                                   # unisono: nagranie „całość” = melodia dla wszystkich
        desc.append(('S', 'jest', "jednogłosowo – wszyscy śpiewają melodię (nagranie „całość”)"))
        return items, desc, label
    top = max(sung, key=lambda i: voices[i].mean_pitch)
    for r in "SATB":
        own = [i for i in sung if roles[i] == r]
        if own:
            desc.append((r, 'jest', ", ".join(label[i] for i in own)))
            if r in sel:
                items += [(r, label[i], i, None) for i in own]
            continue
        sub = None
        for cand in SUBST[r]:
            pool = [i for i in sung if roles[i] == cand]
            if pool:
                sub = (pool[0], cand)
                break
        if sub is None:
            sub = (top, 'S')
        src = label[sub[0]] if sub[1] != 'S' or roles[sub[0]] == 'S' else "melodia"
        if fallback:
            desc.append((r, 'zastępstwo', f"brak głosu {ROLE_GEN[r]} – w zamian: {src}"))
            if r in sel:
                items.append((r, f"{ROLE_NAMES[r]} (w zamian: {src})", sub[0], sub[1]))
        else:
            desc.append((r, 'brak', f"brak głosu {ROLE_GEN[r]} – bez nagrania"))
    if 'X' in sel:
        items += [('X', label[i], i, None) for i in range(len(voices)) if roles[i] == 'X']
    return items, desc, label


def describe_song(midi_bytes, sel="SATB", names='proba', settings=None, fallback=True):
    """Krótki opis głosów pieśni do okna eksportu i do pliku „Głosy w nagraniach”."""
    voices, renamed = load_voices(midi_bytes, names, settings)
    items, desc, label = voice_plan(voices, sel, names, renamed, fallback)
    return {'glosy': [label[i] for i in range(len(voices))], 'opis': desc, 'pliki': [it[1] for it in items]}


def count_files(n_voices_sel, variants, tempos):
    """Ile plików powstanie dla jednej pieśni."""
    per = (1 if 'full' in variants else 0) + n_voices_sel * ((1 if 'bg' in variants else 0) + (1 if 'solo' in variants else 0))
    return per * max(1, len(tempos))


def render_song(midi_bytes, out_dir, prefix, opts=None, progress=None):
    """→ lista zapisanych plików. prefix np. „03 Komunia – Pan jest pasterzem moim”.
    opts: voices_sel – role do zapisu ('S','A','T','B','X'); variants – 'full' (całość), 'bg' (głos z podkładem),
    'solo' (sam głos); tempos – np. [1.0] albo [1.0, 0.75]."""
    import numpy as np
    import modul_brzmienia as B
    import modul_nuty as N
    o = dict(DEFAULT_OPTS, **(opts or {}))
    variants = set(o.get('variants') or (['full'] if o.get('full') else []) + (['bg'] if o.get('voices') else []))
    sel = set(o.get('voices_sel') or "SATBX")
    tempos = o.get('tempos') or [o.get('tempo', 1.0)]
    fmt = o['format'] if o['format'] in audio_formats() else audio_formats()[0]
    sf = soundfont()
    sr = B.SR
    vinstr = o['voice_instr'] if sf is not None and sf.preset_name(*map(int, o['voice_instr'].split(':')[1:])) else \
        ('sf:0:52' if sf is not None else 'wb:aa')
    binstr = o['bg_instr'] if sf is not None and o['bg_instr'] and sf.preset_name(*map(int, o['bg_instr'].split(':')[1:])) \
        else vinstr
    voices, renamed = load_voices(midi_bytes, o.get('names', 'proba'), o.get('settings'), o['split'])
    if not voices:
        raise RuntimeError("W pliku MIDI nie ma nut.")
    items, _desc, _lab = voice_plan(voices, sel, o.get('names', 'proba'), renamed, o.get('fallback', True))
    rms = lambda x: float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    os.makedirs(out_dir, exist_ok=True)
    files = []
    steps = len(tempos) * len(voices) * (2 if binstr != vinstr else 1)
    done = 0
    for tempo in tempos:
        suffix = "" if abs(tempo - 1.0) < 0.01 else f" (wolniej {int(round(tempo * 100))}%)"
        length = int((max(n[0] + n[1] for v in voices for n in v.notes) / tempo + 3.0) * sr)
        parts, harm = [], np.zeros(length, np.float32)
        for i, v in enumerate(voices):
            parts.append(_render(v, vinstr, sf, sr, length, tempo, seed=i))
            done += 1
            if progress:
                progress(done, steps)
        if binstr != vinstr:                            # podkład: cała harmonia innym brzmieniem (organy)
            for i, v in enumerate(voices):
                harm += _render(v, binstr, sf, sr, length, tempo, seed=50 + i)
                done += 1
                if progress:
                    progress(done, steps)
        else:
            harm = sum(parts)
        full = sum(parts)
        ref = np.mean([rms(p) for p in parts]) or 1.0
        harm_n = harm * (ref / (rms(harm) or 1.0))
        if 'full' in variants or len(voices) == 1:
            mix = full + (harm_n * 0.35 if binstr != vinstr else 0)
            files.append(_write(os.path.join(out_dir, f"{_safe(prefix)} – całość{suffix}.{fmt}"), mix, sr, fmt))
        for role, label, i, _sub in items:
            name = _safe(label)
            if 'bg' in variants:
                files.append(_write(os.path.join(out_dir, f"{_safe(prefix)} – {name} z podkładem{suffix}.{fmt}"),
                                    parts[i] + harm_n * o['bg'], sr, fmt))
            if 'solo' in variants:
                files.append(_write(os.path.join(out_dir, f"{_safe(prefix)} – {name} sam{suffix}.{fmt}"),
                                    parts[i], sr, fmt))
    return files
