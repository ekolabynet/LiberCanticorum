# SPDX-License-Identifier: GPL-3.0-or-later
"""Music PDF: zwykłe nuty PDF z załączonymi w środku plikami (PDF „embedded files”):
MusicXML (.mxl), MIDI i nagrania MP3 – całość i każdy głos osobno.

Każda przeglądarka PDF pokazuje nuty (i zwykle listę załączników), a Liber Canticorum – na komputerze
i w telefonie – wyjmuje z pliku MusicXML, MIDI i nagrania: głosy, akordy, transpozycja, odsłuch.
Opis zawartości: załącznik „music-pdf.json”.
"""
import io
import json
import re
import zipfile

FORMAT = "liber-canticorum-music-pdf"
WERSJA = 1
OPIS = "music-pdf.json"
MAX_ZALACZNIK = 64 * 1024 * 1024


def to_mxl(xml: bytes, name: str = "nuty.musicxml") -> bytes:
    """MusicXML skompresowany (.mxl) – mniejszy plik w PDF."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.recordare.musicxml", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0" encoding="UTF-8"?><container><rootfiles>'
                   f'<rootfile full-path="{name}" media-type="application/vnd.recordare.musicxml+xml"/>'
                   '</rootfiles></container>')
        z.writestr(name, xml)
    return b.getvalue()


def from_mxl(data: bytes) -> bytes:
    """Tekst MusicXML z .mxl (albo bez zmian, gdy to już MusicXML)."""
    if not data.startswith(b"PK"):
        return data
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = None
        if "META-INF/container.xml" in z.namelist():
            m = re.search(rb'full-path="([^"]+)"', z.read("META-INF/container.xml"))
            root = m.group(1).decode("utf-8", "replace") if m else None
        if not root:
            root = next(n for n in z.namelist() if not n.startswith("META-INF") and n.lower().endswith((".xml", ".musicxml")))
        return z.read(root)


def voice_parts(xml: bytes):
    """Partie z jednym głosem (każdy głos na osobnej pięciolinii): [(nazwa partii, MusicXML tylko z tą partią)].
    Pusta lista, gdy głosy są połączone na pięcioliniach albo jest tylko jedna partia – wtedy nagranie tylko całości."""
    txt = xml.decode("utf-8", "replace")
    czesci = re.findall(r'<score-part\s+id="([^"]+)"[\s\S]*?</score-part>', txt)
    if len(czesci) < 2:
        return []
    wynik = []
    for pid in czesci:
        m = re.search(r'<part\s+id="%s"[\s\S]*?</part>' % re.escape(pid), txt)
        if not m:
            return []
        glosy = set(re.findall(r"<voice>\s*([^<]+?)\s*</voice>", m.group(0)))
        pieciolinie = set(re.findall(r"<staff>\s*([^<]+?)\s*</staff>", m.group(0)))
        if len(glosy) > 1 or len(pieciolinie) > 1:
            return []
        sp = re.search(r'<score-part\s+id="%s"[\s\S]*?</score-part>' % re.escape(pid), txt).group(0)
        nazwa = (re.search(r"<part-name[^>]*>([^<]*)</part-name>", sp) or [None, ""])[1].strip() or pid
        tylko = txt
        for inny in czesci:
            if inny == pid:
                continue
            tylko = re.sub(r'<score-part\s+id="%s"[\s\S]*?</score-part>' % re.escape(inny), "", tylko)
            tylko = re.sub(r'<part\s+id="%s"[\s\S]*?</part>' % re.escape(inny), "", tylko)
        tylko = re.sub(r"<part-group[^>]*/>|<part-group[\s\S]*?</part-group>", "", tylko)
        wynik.append((nazwa, tylko.encode("utf-8")))
    return wynik


def _bezpieczna(n: str) -> str:
    n = re.sub(r"[^\w\- ]+", "", n, flags=re.UNICODE).strip().replace(" ", "-")
    return n[:40] or "glos"


def make(pdf: bytes, xml: bytes = None, mid: bytes = None, mp3: bytes = None, voices=None, title: str = "") -> bytes:
    """Music PDF: nuty [pdf] z załączonymi MusicXML (.mxl), MIDI, MP3 całości i MP3 głosów ([(nazwa, bajty)])."""
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    pliki = {}

    def dodaj(nazwa, dane, rola):
        if dane:
            w.add_attachment(nazwa, dane)
            pliki[nazwa] = rola
    dodaj("nuty.mxl", to_mxl(from_mxl(xml)) if xml else None, "musicxml")
    dodaj("nuty.mid", mid, "midi")
    dodaj("calosc.mp3", mp3, "mp3")
    glosy = []
    for nazwa, dane in voices or []:
        plik = "glos-%s.mp3" % _bezpieczna(nazwa)
        dodaj(plik, dane, "mp3-glos")
        if dane:
            glosy.append({"nazwa": nazwa, "plik": plik})
    opis = {"format": FORMAT, "wersja": WERSJA, "tytul": title, "pliki": pliki, "glosy": glosy}
    w.add_attachment(OPIS, json.dumps(opis, ensure_ascii=False, indent=1).encode("utf-8"))
    w.add_metadata({"/Title": title or "Nuty", "/LiberCanticorum": "%s %d" % (FORMAT, WERSJA)})
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def read(data: bytes) -> dict:
    """Załączniki PDF: {nazwa: bajty} (pusty słownik, gdy ich nie ma albo PDF jest uszkodzony)."""
    try:
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(data))
        wynik = {}
        for nazwa, lista in (r.attachments or {}).items():
            if lista and len(lista[0]) <= MAX_ZALACZNIK:
                wynik[str(nazwa)] = bytes(lista[0])
        return wynik
    except Exception:
        return {}


def info(data: bytes):
    """Opis Music PDF (słownik z music-pdf.json) albo None, gdy to zwykły PDF."""
    z = read(data)
    try:
        o = json.loads(z[OPIS].decode("utf-8")) if OPIS in z else None
    except Exception:
        o = None
    if o and o.get("format") == FORMAT:
        return o
    if any(n.lower().endswith((".mxl", ".musicxml")) for n in z):     # PDF z MusicXML z innego programu
        return {"format": "", "pliki": {n: "" for n in z}, "glosy": []}
    return None


def build(exe, name, data, with_voices=True, progress=None):
    """Z pliku MuseScore / MusicXML przez MuseScore: nuty PDF, MusicXML, MIDI, MP3 całości i głosów → Music PDF.
    [progress(tekst)] – opis kroku. Zwraca bajty Music PDF albo zgłasza RuntimeError."""
    import modul_nuty
    low = name.lower()
    def krok(t):
        if progress:
            progress(t)
    krok("PDF, MusicXML, MIDI…")
    outs = ("pdf", "mid", "mp3") + (() if low.endswith((".musicxml", ".xml", ".mxl")) else ("musicxml",))
    res = modul_nuty.convert_score(exe, name, data, outs=outs)
    if not res.get("pdf"):
        raise RuntimeError("MuseScore nie utworzył nut PDF (Ustawienia → Test MuseScore).")
    xml = res.get("musicxml") or (from_mxl(data) if low.endswith((".musicxml", ".xml", ".mxl")) else None)
    voices = []
    if with_voices and xml:
        czesci = voice_parts(xml)
        for i, (nazwa, tylko) in enumerate(czesci):
            krok("Nagranie głosu %d z %d: %s" % (i + 1, len(czesci), nazwa))
            r = modul_nuty.convert_score(exe, "glos.musicxml", tylko, outs=("mp3",))
            if r.get("mp3"):
                voices.append((nazwa, r["mp3"]))
    title = ""
    if xml:
        m = re.search(rb"<work-title>([^<]*)</work-title>", xml) or re.search(rb"<movement-title>([^<]*)</movement-title>", xml)
        title = m.group(1).decode("utf-8", "replace").strip() if m else ""
    return make(res["pdf"], xml=xml, mid=res.get("mid"), mp3=res.get("mp3"), voices=voices, title=title)
