# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Autorzy projektu Liber Canticorum
"""
Diagnostyka zawieszeń i przycięć (np. pokazu na rzutniku).

Po włączeniu (Pomoc → Diagnostyka zawieszeń albo zmienna środowiskowa LC_DEBUG=1) program zapisuje do pliku:
- **zawieszenia wątku okna** – osobny wątek-strażnik co 0,1 s sprawdza „bicie serca” okna (QTimer co 50 ms);
  gdy okno nie odpowiada dłużej niż próg (domyślnie 250 ms), zapisuje stos wywołań wątku okna, co 0,2 s,
  aż do końca zawieszenia, a potem jego czas trwania;
- **czas wybranych funkcji** (pokaz, rysowanie slajdu, pilot, budowanie slajdów, MuseScore…) – każde wywołanie
  dłuższe niż 40 ms;
- **błędy Pythona** i **komunikaty Qt** (ostrzeżenia, błędy),
- **twarde awarie** (faulthandler – stos wszystkich wątków).

Nic nie jest wysyłane – plik zostaje na dysku; można go przesłać autorom do analizy.
"""
import datetime
import faulthandler
import functools
import os
import platform
import sys
import threading
import time
import traceback

from PySide6.QtCore import QObject, QTimer, qInstallMessageHandler

_LOG = None          # aktywny Diagnostics


def _now():
    return datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]


class Diagnostics(QObject):
    def __init__(self, path, threshold=0.25, slow=0.04, parent=None):
        super().__init__(parent)
        self.path = path
        self.threshold = threshold
        self.slow = slow
        self.f = open(path, "a", encoding="utf-8", buffering=1)
        self.lock = threading.Lock()
        self.main_id = threading.main_thread().ident
        self.beat = time.monotonic()
        self.stall_from = None
        self.stall_n = 0
        self.last_stack = None
        self.stats = {}                                  # nazwa -> [liczba, suma, maks.]
        self.alive = True
        self._wrapped = []
        self.timer = QTimer(self, interval=50, timeout=self._heartbeat)
        self.timer.start()
        self.dog = threading.Thread(target=self._watch, name="diagnostyka-straznik", daemon=True)
        self.dog.start()
        try:
            self._fh = open(path + ".awarie.txt", "a", encoding="utf-8")
            faulthandler.enable(self._fh, all_threads=True)
        except Exception:
            self._fh = None
        self._old_hook = sys.excepthook
        sys.excepthook = self._excepthook
        self._old_thread_hook = getattr(threading, "excepthook", None)
        threading.excepthook = self._thread_excepthook
        self._old_qt = qInstallMessageHandler(self._qt_message)

    # ---------- zapis
    def write(self, text):
        with self.lock:
            try:
                self.f.write(text if text.endswith("\n") else text + "\n")
            except Exception:
                pass

    def header(self, info):
        self.write("=" * 78)
        self.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  Liber Canticorum – diagnostyka zawieszeń")
        for k, v in info:
            self.write(f"  {k}: {v}")
        self.write(f"  próg zawieszenia: {int(self.threshold * 1000)} ms, wolne wywołania: od {int(self.slow * 1000)} ms")
        self.write("=" * 78)

    # ---------- bicie serca i strażnik
    def _heartbeat(self):
        now = time.monotonic()
        if self.stall_from is not None:
            dur = now - self.stall_from
            self.write(f"{_now()}  ⏱ KONIEC ZAWIESZENIA – okno nie odpowiadało {dur * 1000:.0f} ms "
                       f"({self.stall_n} próbek stosu)\n")
            self.stall_from = None
            self.stall_n = 0
            self.last_stack = None
        self.beat = now

    def _main_stack(self):
        frame = sys._current_frames().get(self.main_id)
        if frame is None:
            return ["(brak stosu)"]
        return [ln.rstrip() for ln in traceback.format_stack(frame)]

    def _watch(self):
        while self.alive:
            time.sleep(0.1 if self.stall_from is None else 0.2)
            lag = time.monotonic() - self.beat
            if lag < self.threshold:
                continue
            if self.stall_from is None:
                self.stall_from = self.beat
                self.write(f"{_now()}  ⚠ ZAWIESZENIE – okno nie odpowiada od {lag * 1000:.0f} ms; stos wątku okna:")
            stack = self._main_stack()
            self.stall_n += 1
            if stack == self.last_stack:
                self.write(f"{_now()}    … nadal to samo miejsce ({lag * 1000:.0f} ms)")
            else:
                self.write(f"{_now()}    [{lag * 1000:.0f} ms]\n" + "\n".join("      " + s for s in "\n".join(stack[-14:]).splitlines()))
            self.last_stack = stack

    # ---------- błędy
    def _excepthook(self, et, ev, tb):
        self.write(f"{_now()}  ✖ BŁĄD PYTHONA:\n" + "".join(traceback.format_exception(et, ev, tb)))
        if self._old_hook:
            self._old_hook(et, ev, tb)

    def _thread_excepthook(self, args):
        self.write(f"{_now()}  ✖ BŁĄD W WĄTKU {getattr(args.thread, 'name', '?')}:\n"
                   + "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
        if self._old_thread_hook:
            self._old_thread_hook(args)

    def _qt_message(self, mode, ctx, msg):
        name = getattr(mode, "name", str(mode))
        if "Debug" not in name and "Info" not in name:
            self.write(f"{_now()}  Qt {name}: {msg}")

    # ---------- pomiar czasu funkcji
    def time_method(self, cls, name, label=None):
        fn = getattr(cls, name, None)
        if fn is None or getattr(fn, "_lc_diag", False):
            return
        label = label or f"{cls.__name__}.{name}"
        diag = self

        @functools.wraps(fn)
        def wrapper(*a, **k):
            t0 = time.perf_counter()
            try:
                return fn(*a, **k)
            finally:
                dt = time.perf_counter() - t0
                st = diag.stats.setdefault(label, [0, 0.0, 0.0])
                st[0] += 1
                st[1] += dt
                st[2] = max(st[2], dt)
                if dt >= diag.slow:
                    where = "okno" if threading.get_ident() == diag.main_id else threading.current_thread().name
                    diag.write(f"{_now()}  🐢 {label}: {dt * 1000:.0f} ms  [{where}]")
        wrapper._lc_diag = True
        setattr(cls, name, wrapper)
        self._wrapped.append((cls, name, fn))

    def summary(self):
        if not self.stats:
            return
        self.write(f"{_now()}  Podsumowanie (liczba wywołań, średnio, najdłużej):")
        for label, (n, tot, mx) in sorted(self.stats.items(), key=lambda kv: -kv[1][1]):
            self.write(f"      {label:45s} {n:7d}  {tot / n * 1000:7.1f} ms  {mx * 1000:7.0f} ms")

    def stop(self):
        self.summary()
        self.write(f"{_now()}  Diagnostyka wyłączona.\n")
        self.alive = False
        self.timer.stop()
        for cls, name, fn in self._wrapped:
            setattr(cls, name, fn)
        self._wrapped.clear()
        sys.excepthook = self._old_hook
        if self._old_thread_hook:
            threading.excepthook = self._old_thread_hook
        qInstallMessageHandler(self._old_qt)
        try:
            faulthandler.disable()
            if self._fh:
                self._fh.close()
        except Exception:
            pass
        with self.lock:
            self.f.close()


# Funkcje mierzone: (moduł, klasa, metoda)
TIMED = [
    ("liber_canticorum", "MainWindow", "pilot_publish"),
    ("liber_canticorum", "MainWindow", "on_pilot_command"),
    ("liber_canticorum", "MainWindow", "on_pilot_song"),
    ("liber_canticorum", "MainWindow", "on_pilot_songbook"),
    ("liber_canticorum", "MainWindow", "_pilot_setdeck"),
    ("liber_canticorum", "MainWindow", "_pilot_thumb_step"),
    ("liber_canticorum", "MainWindow", "_open_present"),
    ("liber_canticorum", "MainWindow", "present_setlist"),
    ("liber_canticorum", "MainWindow", "on_present_changed"),
    ("liber_canticorum", "MainWindow", "song_key"),
    ("liber_canticorum", "MainWindow", "song_arrangement"),
    ("liber_canticorum", "MainWindow", "set_entries"),
    ("liber_canticorum", "MainWindow", "set_songs"),
    ("liber_canticorum", "MainWindow", "rebuild_preview"),
    ("liber_canticorum", "MainWindow", "refresh_media"),
    ("liber_canticorum", "MainWindow", "convert_in_background"),
    ("liber_canticorum", "MainWindow", "eventFilter"),
    ("liber_canticorum", "PresentWindow", "show_index"),
    ("liber_canticorum", "PresentWindow", "paintEvent"),
    ("liber_canticorum", "PresentWindow", "keyPressEvent"),
    ("liber_canticorum", "PresentWindow", "do_action"),
    ("liber_canticorum", "PresentWindow", "set_deck"),
    ("modul_pilot", "PilotServer", "_pages"),
    ("modul_pilot", "PilotServer", "publish"),
    ("modul_pilot", "PilotServer", "search"),
]
TIMED_FUNCS = [("liber_canticorum", "paint_slide"), ("liber_canticorum", "build_set_deck"),
               ("liber_canticorum", "build_song_deck"), ("modul_pilot", "render_thumbs"), ("modul_pilot", "render_thumb")]


def _module(name):
    """Moduł działającego programu: liber_canticorum.py uruchamiany jest jako __main__ – nie importujemy go drugi raz."""
    import importlib
    if name == "liber_canticorum":
        m = sys.modules.get("__main__")
        if m is not None and hasattr(m, "MainWindow"):
            return m
    return sys.modules.get(name) or importlib.import_module(name)


def _wrap_func(diag, mod, name):
    fn = getattr(mod, name, None)
    if fn is None or getattr(fn, "_lc_diag", False):
        return

    @functools.wraps(fn)
    def wrapper(*a, **k):
        t0 = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            dt = time.perf_counter() - t0
            label = name
            st = diag.stats.setdefault(label, [0, 0.0, 0.0])
            st[0] += 1
            st[1] += dt
            st[2] = max(st[2], dt)
            if dt >= diag.slow:
                where = "okno" if threading.get_ident() == diag.main_id else threading.current_thread().name
                diag.write(f"{_now()}  🐢 {label}: {dt * 1000:.0f} ms  [{where}]")
    wrapper._lc_diag = True
    setattr(mod, name, wrapper)
    diag._wrapped.append((mod, name, fn))


def start(folder, info=(), threshold=0.25, slow=0.04):
    """Włącza diagnostykę; zwraca ścieżkę pliku dziennika."""
    global _LOG
    if _LOG:
        return _LOG.path
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"LiberCanticorum_diagnostyka_{datetime.datetime.now():%Y%m%d_%H%M%S}.log")
    d = Diagnostics(path, threshold, slow)
    base = [("system", f"{platform.system()} {platform.release()} ({platform.machine()})"),
            ("python", sys.version.split()[0])]
    try:
        import PySide6
        from PySide6.QtGui import QGuiApplication
        base.append(("PySide6", PySide6.__version__))
        app = QGuiApplication.instance()
        if app:
            base.append(("platforma Qt", app.platformName()))
            base.append(("ekrany", "; ".join(f"{s.name()} {s.size().width()}×{s.size().height()} @{s.devicePixelRatio():g}"
                                             f" {s.refreshRate():.0f} Hz" for s in app.screens())))
    except Exception:
        pass
    d.header(base + list(info))
    for modname, clsname, meth in TIMED:
        try:
            cls = getattr(_module(modname), clsname, None)
            if cls is not None:
                d.time_method(cls, meth)
        except Exception as e:
            d.write(f"  (nie mierzę {clsname}.{meth}: {e})")
    for modname, fn in TIMED_FUNCS:
        try:
            _wrap_func(d, _module(modname), fn)
        except Exception as e:
            d.write(f"  (nie mierzę {fn}: {e})")
    _LOG = d
    return path


def stop():
    global _LOG
    if _LOG:
        p = _LOG.path
        _LOG.stop()
        _LOG = None
        return p
    return None


def running():
    return _LOG is not None


def note(text):
    """Dowolny wpis z programu (np. „pokaz: slajd 5/40”)."""
    if _LOG:
        _LOG.write(f"{_now()}  · {text}")
