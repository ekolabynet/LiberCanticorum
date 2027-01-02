// SPDX-License-Identifier: GPL-3.0-or-later
// Liber Canticorum: nuty z MusicXML (Verovio, lokalnie, bez internetu). Dane i ustawienia przez most LC.
// Widoki: „linia” (organista: melodia ze zwrotkami i akordami – ułożonymi z czterogłosu, gdy ich brak) albo „calosc”.
// Odsłuch i kursor: MIDI z głosów rozdzielonych według zapisu w pliku (partia, pięciolinia, głos).
"use strict";
let tk = null, tkM = null, xmlCaly = "", dok = null, xmlLinia = null, xmlLiniaBez = null, xmlGlosy = null, nazwyGlosow = [];
let xmlZlaczone = null, xmlCaloscA = null;
const INTERWAL = {1:"m2",2:"M2",3:"m3",4:"M3",5:"P4",6:"A4"};
const BEMOL = [0xEA64, 0xE260, 0xED60];
const AKOMP = /organ|organy|piano|fortepian|akomp|accomp|keyboard|klawisz|harmonium|fisharmon|pf\b|org\b/i;
const NAZWY4 = ["Sopran", "Alt", "Tenor", "Bas"];

function info(t) { const e = document.getElementById("info"); e.textContent = t || ""; e.style.display = t ? "block" : "none"; }
const dzieci = (el, tag) => [...el.children].filter(c => c.tagName === tag);
const pierwsze = (el, tag) => [...el.children].find(c => c.tagName === tag);
const tekstZ = (el, tag) => { const c = el && pierwsze(el, tag); return c ? c.textContent.trim() : ""; };
const serial = d => new XMLSerializer().serializeToString(d);
function parsuj(x) {
  const d = new DOMParser().parseFromString(x, "application/xml");
  return d.getElementsByTagName("parsererror").length ? null : d;
}

// ---------- czas i wysokość nut (w ćwierćnutach od początku utworu) ----------

const KROK = {C:0, D:2, E:4, F:5, G:7, A:9, B:11};
function wysokosc(nuta) {
  const p = pierwsze(nuta, "pitch");
  if (!p) return null;
  return 12 * (parseInt(tekstZ(p, "octave")) + 1) + KROK[tekstZ(p, "step")] + (parseFloat(tekstZ(p, "alter")) || 0);
}

/** Nuty partii z czasem: {el, t, koniec, midi, glos, pieciolinia, takt}; też metrum i tonacja w taktach. */
function czasy(partia) {
  let dziel = 1, t = 0, start = 0, poprz = 0;
  const nuty = [], takty = [];
  let metrum = [4, 4], kwinty = 0;
  dzieci(partia, "measure").forEach((takt, ti) => {
    start = t; let maks = t;
    for (const el of takt.children) {
      if (el.tagName === "attributes") {
        const d = tekstZ(el, "divisions"); if (d) dziel = parseFloat(d) || 1;
        const tm = pierwsze(el, "time"); if (tm) metrum = [parseInt(tekstZ(tm, "beats")) || 4, parseInt(tekstZ(tm, "beat-type")) || 4];
        const k = pierwsze(el, "key"); if (k && tekstZ(k, "fifths")) kwinty = parseInt(tekstZ(k, "fifths")) || 0;
      } else if (el.tagName === "backup") { t -= (parseFloat(tekstZ(el, "duration")) || 0) / dziel; }
      else if (el.tagName === "forward") { t += (parseFloat(tekstZ(el, "duration")) || 0) / dziel; maks = Math.max(maks, t); }
      else if (el.tagName === "note") {
        if (pierwsze(el, "grace")) continue;
        const dl = (parseFloat(tekstZ(el, "duration")) || 0) / dziel;
        const akord = !!pierwsze(el, "chord");
        const t0 = akord ? poprz : t;
        nuty.push({el, t: t0, koniec: t0 + dl, midi: pierwsze(el, "rest") ? null : wysokosc(el),
                   glos: tekstZ(el, "voice") || "1", pieciolinia: tekstZ(el, "staff") || "1", takt: ti});
        if (!akord) { poprz = t; t += dl; }
        maks = Math.max(maks, t);
      }
    }
    t = maks;
    takty.push({start, koniec: maks, metrum: metrum.slice(), kwinty});
  });
  return {nuty, takty};
}

// ---------- głosy ----------

/** Lista głosów [{partia, pieciolinia, glos}] w kolejności zapisu (partia, pięciolinia, numer głosu). */
function glosyPartii(partia) {
  const k = new Map();
  partia.querySelectorAll("note").forEach(n => {
    if (pierwsze(n, "rest") && !pierwsze(n, "pitch")) { /* pauzy też wyznaczają głos */ }
    const g = tekstZ(n, "voice") || "1", s = tekstZ(n, "staff") || "1";
    const key = s + "|" + g;
    if (!k.has(key)) k.set(key, {pieciolinia: s, glos: g, nut: 0});
    if (pierwsze(n, "pitch")) k.get(key).nut++;
  });
  return [...k.values()].filter(v => v.nut > 0)
    .sort((a, b) => (parseInt(a.pieciolinia) - parseInt(b.pieciolinia)) || (parseInt(a.glos) - parseInt(b.glos)));
}

/** Kopia partii z jednym głosem (i jedną pięciolinią): bez innych głosów, bez cofnięć. */
function jedenGlos(partia, pieciolinia, glos, zAkordami) {
  const p = partia.cloneNode(true);
  dzieci(p, "measure").forEach(takt => {
    for (const el of [...takt.children]) {
      const tag = el.tagName;
      if (tag === "backup") el.remove();
      else if (tag === "note" || tag === "forward") {
        const g = tekstZ(el, "voice") || "1", s = tekstZ(el, "staff") || "1";
        if (g !== glos || s !== pieciolinia) el.remove();
        else { const st = pierwsze(el, "staff"); if (st) st.remove(); }
      } else if (tag === "harmony" && !zAkordami) el.remove();
      else if (tag === "attributes") {
        const stv = pierwsze(el, "staves"); if (stv) stv.remove();
        dzieci(el, "clef").forEach(c => {
          const nr = c.getAttribute("number") || "1";
          if (nr !== pieciolinia) c.remove(); else c.removeAttribute("number");
        });
      } else if (tag === "direction") {
        const st = pierwsze(el, "staff");
        if (st && st.textContent.trim() !== pieciolinia) el.remove(); else if (st) st.remove();
      }
    }
  });
  return p;
}

/** Utwór z głosami rozdzielonymi wg zapisu w pliku; akompaniament (organy, fortepian) zostaje jedną partią. */
function podzielone(d) {
  const w = d.cloneNode(true);
  const spis = w.getElementsByTagName("part-list")[0];
  const czesci = [...w.getElementsByTagName("part")];
  const wyniki = [];        // {partia, nazwa, akomp}
  czesci.forEach(p => {
    const id = p.getAttribute("id");
    const sp = spis && [...spis.getElementsByTagName("score-part")].find(s => s.getAttribute("id") === id);
    const nazwa = sp ? tekstZ(sp, "part-name") : "";
    const gl = glosyPartii(p);
    // akompaniament = partia w akordach (np. organy, fortepian); czterogłos zapisany jako „Piano” – do podziału
    const akomp = czyAkompaniament(p, nazwa);
    if (akomp || gl.length < 2) { wyniki.push({p, nazwa, akomp, sp}); return; }
    gl.forEach((g, i) => {
      const np = jedenGlos(p, g.pieciolinia, g.glos, i === 0);
      np.setAttribute("id", id + "_" + g.pieciolinia + "_" + g.glos);
      wyniki.push({p: np, nazwa: nazwa + " " + (i + 1), akomp: false, sp: null, zrodlo: p, nsp: sp});
    });
  });
  // nazwy: zawsze SATB, gdy liczba się zgadza – głosy z klucza wiolinowego to S, A, z basowego T, B
  const spiew = wyniki.filter(x => !x.akomp);
  const basowy = x => { const c = x.p.querySelector("clef > sign"); return c && c.textContent.trim() === "F"; };
  const gorne = spiew.filter(x => !basowy(x)), dolne = spiew.filter(basowy);
  if (spiew.length >= 2 && spiew.length <= 4 && gorne.length <= 2 && dolne.length <= 2) {
    const g = gorne.length === 1 ? ["Sopran"] : ["Sopran", "Alt"];
    const d = dolne.length === 1 ? ["Bas"] : ["Tenor", "Bas"];
    gorne.forEach((x, i) => x.nazwa = g[i]); dolne.forEach((x, i) => x.nazwa = d[i]);
    if (dolne.length === 0 && gorne.length === 2) { gorne[0].nazwa = "Sopran"; gorne[1].nazwa = "Alt"; }
  } else if (spiew.length === 4) spiew.forEach((x, i) => x.nazwa = NAZWY4[i]);
  // akompaniament w akordach – zawsze „Akordy”, jako najniższy (ostatni) głos
  wyniki.filter(x => x.akomp).forEach(x => x.nazwa = "Akordy");
  wyniki.sort((a, b) => (a.akomp ? 1 : 0) - (b.akomp ? 1 : 0));
  // zapis: nowa lista partii i partie w tej kolejności
  if (spis) [...spis.getElementsByTagName("score-part")].forEach(s => s.remove());
  [...spis ? spis.getElementsByTagName("part-group") : []].forEach(g => g.remove());
  czesci.forEach(p => p.remove());
  const korzen = w.documentElement;
  wyniki.forEach(x => {
    const sp = w.createElement("score-part");
    sp.setAttribute("id", x.p.getAttribute("id"));
    const pn = w.createElement("part-name"); pn.textContent = x.nazwa; sp.appendChild(pn);
    if (spis) spis.appendChild(sp);
    korzen.appendChild(x.p);
  });
  nazwyGlosow = wyniki.map(x => x.nazwa);
  return serial(w);
}

// ---------- jedna linia i akordy ----------

const WZORY = [["major",[0,4,7]],["minor",[0,3,7]],["dominant",[0,4,7,10]],["major-seventh",[0,4,7,11]],
  ["minor-seventh",[0,3,7,10]],["diminished",[0,3,6]],["half-diminished",[0,3,6,10]],["augmented",[0,4,8]],
  ["suspended-fourth",[0,5,7]],["major",[0,4]],["minor",[0,3]],["dominant",[0,4,10]],["major",[0,7]]];

/** Akord z brzmiących dźwięków: {pryma, rodzaj, bas} albo null. */
function akord(wys) {
  const pcs = [...new Set(wys.map(m => ((m % 12) + 12) % 12))];
  if (pcs.length < 2) return null;
  const bas = ((Math.min(...wys) % 12) + 12) % 12;
  let best = null;
  for (const r of pcs) for (const [rodzaj, iv] of WZORY) {
    const rel = pcs.map(p => (p - r + 12) % 12);
    const trafione = rel.filter(x => iv.includes(x)).length, obce = rel.length - trafione, braki = iv.length - trafione;
    const wynik = trafione * 2 - obce * 3 - braki * 1.2 + (r === bas ? 0.6 : 0) - WZORY.findIndex(w => w[0] === rodzaj && w[1] === iv) * 0.01;
    if (!best || wynik > best.wynik) best = {pryma: r, rodzaj, bas, wynik};
  }
  return best && best.wynik > 1 ? best : null;
}

function nazwaDzwieku(pc, kwinty) {
  const krzyz = ["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"];
  const bemol = ["C","Db","D","Eb","E","F","Gb","G","Ab","A","Bb","B"];
  const mieszane = ["C","C#","D","Eb","E","F","F#","G","Ab","A","Bb","B"];
  const n = (kwinty >= 2 ? krzyz : kwinty <= -1 ? bemol : mieszane)[pc];
  return {krok: n[0], alter: n.length > 1 ? (n[1] === "#" ? 1 : -1) : 0};
}

function elHarmonii(d, a, kwinty, przesuniecie, dziel) {
  const h = d.createElement("harmony");
  const root = d.createElement("root");
  const r = nazwaDzwieku(a.pryma, kwinty);
  const rs = d.createElement("root-step"); rs.textContent = r.krok; root.appendChild(rs);
  if (r.alter) { const ra = d.createElement("root-alter"); ra.textContent = r.alter; root.appendChild(ra); }
  h.appendChild(root);
  const k = d.createElement("kind"); k.textContent = a.rodzaj; h.appendChild(k);
  if (a.bas !== a.pryma) {
    const b = d.createElement("bass"), bn = nazwaDzwieku(a.bas, kwinty);
    const bs = d.createElement("bass-step"); bs.textContent = bn.krok; b.appendChild(bs);
    if (bn.alter) { const ba = d.createElement("bass-alter"); ba.textContent = bn.alter; b.appendChild(ba); }
    h.appendChild(b);
  }
  if (przesuniecie > 0) { const o = d.createElement("offset"); o.textContent = Math.round(przesuniecie * dziel); h.appendChild(o); }
  return h;
}

/** Organista: pierwszy głos pierwszej partii (melodia ze zwrotkami); akordy z pliku albo ułożone z czterogłosu. */
function czyAkompaniament(p, nazwa) {
  const nuty = [...p.getElementsByTagName("note")].filter(n => pierwsze(n, "pitch"));
  const wAkordach = nuty.length ? nuty.filter(n => pierwsze(n, "chord")).length / nuty.length : 0;
  return wAkordach > 0.3 || (AKOMP.test(nazwa) && glosyPartii(p).length < 2);
}

function linia(d, zAkordami) {
  const w = d.cloneNode(true);
  const czesci = [...w.getElementsByTagName("part")];
  if (!czesci.length) return serial(w);
  const spis = w.getElementsByTagName("part-list")[0];
  const nazwa = p => { const sp = spis && [...spis.getElementsByTagName("score-part")].find(s => s.getAttribute("id") === p.getAttribute("id")); return sp ? tekstZ(sp, "part-name") : ""; };
  // melodia: pierwsza partia śpiewana z nutami (nie akompaniament w akordach), jej górny głos
  const p0 = czesci.find(p => glosyPartii(p).length && !czyAkompaniament(p, nazwa(p))) || czesci.find(p => glosyPartii(p).length) || czesci[0];
  const gl = glosyPartii(p0);
  const mel = gl.length ? jedenGlos(p0, gl[0].pieciolinia, gl[0].glos, true) : p0.cloneNode(true);
  if (spis) {                                  // w spisie zostaje tylko ta partia (bez klamer grup), bez nazwy
    const id = p0.getAttribute("id");
    [...spis.children].forEach(c => { if (!(c.tagName === "score-part" && c.getAttribute("id") === id)) c.remove(); });
    [...spis.getElementsByTagName("part-name")].forEach(n => n.textContent = "");
  }
  czesci.forEach(p => p.remove());
  w.documentElement.appendChild(mel);
  const maAkordy = !!mel.getElementsByTagName("harmony").length;
  if (zAkordami && !maAkordy) dopiszAkordy(d, mel);
  if (!zAkordami) [...mel.getElementsByTagName("harmony")].forEach(h => h.remove());
  return serial(w);
}

/** Akordy z wszystkich głosów (bez akompaniamentu, gdy są głosy śpiewane) na każdą miarę, gdy zmienia się harmonia. */
function dopiszAkordy(d, mel) {
  const spis = d.getElementsByTagName("part-list")[0];
  const czesci = [...d.getElementsByTagName("part")];
  const nazwa = p => { const sp = spis && [...spis.getElementsByTagName("score-part")].find(s => s.getAttribute("id") === p.getAttribute("id")); return sp ? tekstZ(sp, "part-name") : ""; };
  const spiewane = czesci.filter(p => !AKOMP.test(nazwa(p)));
  const zrodla = (spiewane.length ? spiewane : czesci).map(czasy);
  const wszystkie = zrodla.flatMap(z => z.nuty).filter(n => n.midi !== null);
  const melC = czasy(mel);
  const dziel = parseFloat((mel.querySelector("divisions") || {}).textContent) || 1;
  let poprzedni = "";
  melC.takty.forEach((tk_, ti) => {
    const [licz, mian] = tk_.metrum;
    let miara = 4 / mian;
    if (mian === 8 && licz % 3 === 0) miara *= 3;           // 6/8, 9/8, 12/8 – miara na ćwierćnutę z kropką
    for (let t = tk_.start; t < tk_.koniec - 1e-6; t += miara) {
      const wchodza = wszystkie.some(n => Math.abs(n.t - t) < 1e-6);
      if (!wchodza) continue;
      const brzmi = wszystkie.filter(n => n.t <= t + 1e-6 && n.koniec > t + 1e-6).map(n => n.midi);
      const a = akord(brzmi);
      if (!a) continue;
      const klucz = a.pryma + a.rodzaj + a.bas;
      if (klucz === poprzedni) continue;
      poprzedni = klucz;
      // przed nutą melodii, która wtedy się zaczyna, albo z przesunięciem przed nutą, która trwa
      const nm = melC.nuty.filter(n => n.takt === ti && !pierwsze(n.el, "chord"));
      const start = nm.find(n => Math.abs(n.t - t) < 1e-6);
      const trwa = start || nm.filter(n => n.t < t).pop();
      if (!trwa) continue;
      trwa.el.parentNode.insertBefore(elHarmonii(mel.ownerDocument, a, tk_.kwinty, start ? 0 : t - trwa.t, dziel), trwa.el);
    }
  });
}

// ---------- pięciolinie złączone (2 głosy na pięciolinii) ----------

function ustawGlos(n, nr, trzonek) {
  let v = pierwsze(n, "voice");
  if (!v) { v = n.ownerDocument.createElement("voice"); const typ = pierwsze(n, "type"); n.insertBefore(v, typ || null); }
  v.textContent = nr;
  if (pierwsze(n, "rest")) return;
  let st = pierwsze(n, "stem");
  if (!st) { st = n.ownerDocument.createElement("stem"); const po = pierwsze(n, "notehead") || pierwsze(n, "staff") || pierwsze(n, "beam") || pierwsze(n, "notations") || pierwsze(n, "lyric"); n.insertBefore(st, po || null); }
  st.textContent = trzonek;
}

/** Dwie partie jednogłosowe → jedna pięciolinia z głosem 1 (trzonki w górę) i 2 (w dół). */
function zlacz(w, gora, dol, nazwa, basowy) {
  const div = p => parseFloat((p.querySelector("divisions") || {}).textContent) || 1;
  const k = div(gora) / div(dol);
  if (Math.abs(k - Math.round(k)) > 1e-9 || k < 1) return null;      // inne podziały – nie łączymy
  const p = gora.cloneNode(true);
  const mD = dzieci(dol, "measure");
  dzieci(p, "measure").forEach((m, i) => {
    let dl = 0;
    for (const el of m.children) {
      if (el.tagName === "note") { if (!pierwsze(el, "chord") && !pierwsze(el, "grace")) dl += parseFloat(tekstZ(el, "duration")) || 0; ustawGlos(el, "1", "up"); }
      else if (el.tagName === "forward") dl += parseFloat(tekstZ(el, "duration")) || 0;
      else if (el.tagName === "backup") dl -= parseFloat(tekstZ(el, "duration")) || 0;
    }
    if (basowy) dzieci(m, "attributes").forEach(a => dzieci(a, "clef").forEach(c => {
      c.innerHTML = "<sign>F</sign><line>4</line>";
    }));
    const m2 = mD[i];
    if (!m2) return;
    const bk = w.createElement("backup"); const bd = w.createElement("duration"); bd.textContent = Math.round(dl); bk.appendChild(bd);
    m.appendChild(bk);
    for (const el of m2.children) {
      if (el.tagName !== "note" && el.tagName !== "forward") continue;
      const c = el.cloneNode(true);
      const d = pierwsze(c, "duration"); if (d) d.textContent = Math.round((parseFloat(d.textContent) || 0) * k);
      if (c.tagName === "note") { dzieci(c, "lyric").forEach(l => l.remove()); ustawGlos(c, "2", "down"); }
      else { const v = pierwsze(c, "voice") || c.appendChild(w.createElement("voice")); v.textContent = "2"; }
      m.appendChild(c);
    }
  });
  p.setAttribute("id", p.getAttribute("id") + "_zl");
  return {p, nazwa};
}

/** Czterogłos na dwóch pięcioliniach: S+A (wiolinowa), T+B (basowa); akompaniament bez zmian. */
function zlaczone() {
  if (xmlGlosy === null) xmlGlosy = dok ? podzielone(dok) : xmlCaly;
  const w = parsuj(xmlGlosy);
  if (!w) return xmlCaly;
  const spis = w.getElementsByTagName("part-list")[0];
  const czesci = [...w.getElementsByTagName("part")];
  const nazwaP = p => { const sp = [...spis.getElementsByTagName("score-part")].find(s => s.getAttribute("id") === p.getAttribute("id")); return sp ? tekstZ(sp, "part-name") : ""; };
  const spiew = czesci.filter(p => !/^Akompaniament/.test(nazwaP(p)));
  if (spiew.length !== 4) return xmlCaly;
  const g = zlacz(w, spiew[0], spiew[1], "Sopran, Alt", false), d = zlacz(w, spiew[2], spiew[3], "Tenor, Bas", true);
  if (!g || !d) return xmlCaly;
  const akomp = czesci.filter(p => !spiew.includes(p));
  [...spis.getElementsByTagName("score-part")].forEach(s => s.remove());
  czesci.forEach(p => p.remove());
  [[g.p, g.nazwa], [d.p, d.nazwa]].concat(akomp.map(p => [p, nazwaP(p)])).forEach(([p, n]) => {
    const sp = w.createElement("score-part"); sp.setAttribute("id", p.getAttribute("id"));
    const pn = w.createElement("part-name"); pn.textContent = n; sp.appendChild(pn); spis.appendChild(sp);
    w.documentElement.appendChild(p);
  });
  return serial(w);
}

/** Całe nuty z akordami ułożonymi z czterogłosu nad pierwszą partią śpiewaną (gdy w nutach ich nie ma). */
function caloscZAkordami() {
  if (!dok || dok.getElementsByTagName("harmony").length) return xmlCaly;
  const w = dok.cloneNode(true);
  const spis = w.getElementsByTagName("part-list")[0];
  const nazwa = p => { const sp = spis && [...spis.getElementsByTagName("score-part")].find(s => s.getAttribute("id") === p.getAttribute("id")); return sp ? tekstZ(sp, "part-name") : ""; };
  const czesci = [...w.getElementsByTagName("part")];
  const p0 = czesci.find(p => glosyPartii(p).length && !czyAkompaniament(p, nazwa(p)));
  if (!p0) return xmlCaly;
  dopiszAkordy(dok, p0);
  return serial(w);
}

// ---------- rysowanie ----------

/** Polskie nazwy akordów: B → H, B♭ (znak albo „Bb”) → B. Także bas po ukośniku (C/B → C/H). */
function polskie(kontener) {
  kontener.querySelectorAll("g.harm tspan").forEach(t => {
    if (t.children.length || t.getAttribute("font-family")) return;
    const s = t.textContent;
    if (!/(^|\/)B/.test(s)) return;
    const nast = t.nextElementSibling;
    const bemol = !!(nast && nast.getAttribute("font-family") && BEMOL.includes((nast.textContent || " ").codePointAt(0)));
    t.textContent = s.replace(/(^|\/)B(b?)/g, (m, p, b, off) => {
      if (b) return p + "B";
      if (bemol && off + m.length === s.length) { nast.remove(); return p + "B"; }
      return p + "H";
    });
  });
}

function opcje() { try { return JSON.parse(LC.opcje()); } catch (e) { return {}; } }

function wyswietlany(o) {
  if (o.widok === "rozdzielone") { if (xmlGlosy === null) xmlGlosy = dok ? podzielone(dok) : xmlCaly; return xmlGlosy; }
  if (o.widok === "zlaczone") { if (xmlZlaczone === null) xmlZlaczone = zlaczone(); return xmlZlaczone; }
  if (o.widok !== "linia") {
    if (o.akordy === true) { if (xmlCaloscA === null) xmlCaloscA = caloscZAkordami(); return xmlCaloscA; }
    return xmlCaly;
  }
  const zA = o.akordy !== false;
  if (zA) { if (xmlLinia === null) xmlLinia = linia(dok, true); return xmlLinia; }
  if (xmlLiniaBez === null) xmlLiniaBez = linia(dok, false); return xmlLiniaBez;
}

function rysuj() {
  if (!tk) return;
  const o = opcje();
  const t = Math.max(-6, Math.min(6, o.transpozycja | 0));
  const skala = Math.max(20, Math.min(90, o.skala || 45));
  const szer = Math.max(300, document.documentElement.clientWidth || 400);
  tk.setOptions({
    pageWidth: Math.round(szer * 100 / skala), scale: skala, adjustPageHeight: true, breaks: "auto",
    pageMarginLeft: 40, pageMarginRight: 40, pageMarginTop: 40, footer: "none", header: "auto", xmlIdSeed: 1,
    transpose: t === 0 ? "" : (t < 0 ? "-" : "") + INTERWAL[Math.abs(t)],
  });
  if (!tk.loadData(wyswietlany(o))) { info("Nie udało się odczytać tego pliku MusicXML."); LC.blad("wczytanie"); return; }
  const n = tk.getPageCount(), k = document.getElementById("nuty");
  let html = "";
  for (let i = 1; i <= n; i++) html += tk.renderToSVG(i);
  k.innerHTML = html;
  mapa = null;
  if (o.polskie !== false) polskie(k);
  info("");
  LC.narysowano(n, document.querySelectorAll("g.harm").length, document.querySelectorAll("g.staff").length);
}

/** MIDI z bieżącą transpozycją i widokiem – base64 do aplikacji. */
function midi() { if (tk) LC.midi(tk.renderToMIDI()); }

const KIND = {"major":[0,4,7],"minor":[0,3,7],"augmented":[0,4,8],"diminished":[0,3,6],"dominant":[0,4,7,10],
  "major-seventh":[0,4,7,11],"minor-seventh":[0,3,7,10],"half-diminished":[0,3,6,10],"diminished-seventh":[0,3,6,9],
  "suspended-fourth":[0,5,7],"suspended-second":[0,2,7],"major-sixth":[0,4,7,9],"minor-sixth":[0,3,7,9],"power":[0,7],
  "dominant-ninth":[0,4,7,10,14],"major-ninth":[0,4,7,11,14],"minor-ninth":[0,3,7,10,14]};

/** Symbole akordów z czasem (ćwierćnuty): z partii, która je ma, albo ułożone z czterogłosu (jedna linia). */
function symboleAkordow() {
  if (!dok) return [];
  let partia = [...dok.getElementsByTagName("part")].find(p => p.getElementsByTagName("harmony").length);
  if (!partia) {
    if (xmlLinia === null) xmlLinia = linia(dok, true);
    const d = parsuj(xmlLinia); partia = d && d.getElementsByTagName("part")[0];
  }
  if (!partia) return [];
  const out = [];
  let dziel = 1, t = 0, koniec = 0;
  for (const takt of dzieci(partia, "measure")) {
    let maks = t;
    for (const el of takt.children) {
      if (el.tagName === "attributes") { const d = tekstZ(el, "divisions"); if (d) dziel = parseFloat(d) || 1; }
      else if (el.tagName === "backup") t -= (parseFloat(tekstZ(el, "duration")) || 0) / dziel;
      else if (el.tagName === "forward") { t += (parseFloat(tekstZ(el, "duration")) || 0) / dziel; maks = Math.max(maks, t); }
      else if (el.tagName === "harmony") {
        const r = pierwsze(el, "root"); if (!r) continue;
        const pr = (KROK[tekstZ(r, "root-step")] + (parseFloat(tekstZ(r, "root-alter")) || 0) + 12) % 12;
        const b = pierwsze(el, "bass");
        const bas = b ? (KROK[tekstZ(b, "bass-step")] + (parseFloat(tekstZ(b, "bass-alter")) || 0) + 12) % 12 : pr;
        const off = (parseFloat(tekstZ(el, "offset")) || 0) / dziel;
        out.push({q: t + off, pryma: pr, bas, iv: KIND[tekstZ(el, "kind")] || KIND.major});
      } else if (el.tagName === "note") {
        if (pierwsze(el, "grace") || pierwsze(el, "chord")) continue;
        t += (parseFloat(tekstZ(el, "duration")) || 0) / dziel; maks = Math.max(maks, t);
      }
    }
    t = maks; koniec = t;
  }
  out.sort((a, b) => a.q - b.q);
  out.forEach((a, i) => a.doQ = i + 1 < out.length ? out[i + 1].q : koniec);
  return out.filter(a => a.doQ > a.q);
}

/** MIDI głosów rozdzielonych wg zapisu (z bieżącą transpozycją) – do odsłuchu i kursora. */
function midiGlosy() {
  if (!tk) return;
  // osobny toolkit: nuty na ekranie (i ich identyfikatory dla kursora) zostają nietknięte
  const o = opcje();
  const t = Math.max(-6, Math.min(6, o.transpozycja | 0));
  if (!tkM) tkM = new verovio.toolkit();
  if (xmlGlosy === null) xmlGlosy = dok ? podzielone(dok) : xmlCaly;
  tkM.setOptions({transpose: t === 0 ? "" : (t < 0 ? "-" : "") + INTERWAL[Math.abs(t)]});
  tkM.loadData(xmlGlosy);
  const m = tkM.renderToMIDI();
  // głos „Akordy” z symboli akordów (w ms – mapa czasów), gdy w nutach nie ma partii akompaniamentu
  let akordy = [];
  if (!nazwyGlosow.includes("Akordy")) {
    let mapaT = [];
    try { mapaT = tkM.renderToTimemap() || []; } catch (e) { mapaT = []; }
    const pk = mapaT.filter(w => typeof w.qstamp === "number" && typeof w.tstamp === "number").map(w => [w.qstamp, w.tstamp]);
    const naMs = q => {
      if (!pk.length) return q * 500;
      let a = pk[0];
      for (const b of pk) { if (b[0] >= q) return b[0] === a[0] ? b[1] : a[1] + (b[1] - a[1]) * (q - a[0]) / (b[0] - a[0]); a = b; }
      const z = pk[pk.length - 1]; return z[1] + (q - z[0]) * 500;
    };
    akordy = symboleAkordow().map(a => ({od: Math.round(naMs(a.q)), do: Math.round(naMs(a.doQ)),
      nuty: [36 + ((a.bas + t + 24) % 12)].concat(a.iv.map(i => 48 + ((a.pryma + t + 24) % 12) + i))}));
  }
  LC.akordy(JSON.stringify(akordy));
  LC.glosy(m);
}

/** Takty i repetycje w ms (tempo z pliku): {miary: [...], repetycje: [...]} – do skoków w odtwarzaczu. */
function takty() {
  if (!tk || !dok) { LC.takty("{}"); return; }
  let mapaT = [];
  try { mapaT = tk.renderToTimemap({includeMeasures: true}) || []; } catch (e) { mapaT = []; }
  const punkty = mapaT.filter(w => typeof w.qstamp === "number" && typeof w.tstamp === "number").map(w => [w.qstamp, w.tstamp]);
  const naMs = q => {                          // ćwierćnuty → ms (interpolacja po mapie czasów)
    if (!punkty.length) return q * 500;
    let a = punkty[0];
    for (const b of punkty) { if (b[0] >= q) { if (b[0] === a[0]) return b[1]; return a[1] + (b[1] - a[1]) * (q - a[0]) / (b[0] - a[0]); } a = b; }
    const z = punkty[punkty.length - 1]; return z[1] + (q - z[0]) * 500;
  };
  const p0 = dok.getElementsByTagName("part")[0];
  if (!p0) { LC.takty("{}"); return; }
  const {takty: tt} = czasy(p0);
  const miary = tt.map(t => Math.round(naMs(t.start)));
  const rep = new Set([0]);
  dzieci(p0, "measure").forEach((m, i) => {
    dzieci(m, "barline").forEach(b => {
      const r = pierwsze(b, "repeat"), e = pierwsze(b, "ending");
      if (r && r.getAttribute("direction") === "forward") rep.add(i);
      if (r && r.getAttribute("direction") === "backward" && i + 1 < tt.length) rep.add(i + 1);
      if (e && e.getAttribute("type") === "start") rep.add(i);
    });
    if (m.querySelector("direction-type > segno, direction-type > coda")) rep.add(i);
  });
  LC.takty(JSON.stringify({miary, repetycje: [...rep].sort((a, b) => a - b).map(i => miary[i]).filter(x => x !== undefined)}));
}

/** Kursor: podświetla nuty grające w chwili [ms] (czas utworu w tempie z pliku) i przewija do nich. */
let grajace = [], mapa = null;
function nutyZMapy(ms) {
  if (mapa === null) { try { mapa = tk.renderToTimemap({includeMeasures: false}) || []; } catch (e) { mapa = []; } }
  const teraz = new Set();
  for (const w of mapa) {
    if ((w.tstamp || w.qstamp || 0) > ms) break;
    (w.on || []).forEach(id => teraz.add(id));
    (w.off || []).forEach(id => teraz.delete(id));
  }
  return [...teraz];
}
function kursor(ms) {
  if (!tk) return;
  grajace.forEach(e => e.classList.remove("gra"));
  grajace = [];
  if (ms < 0) return;
  let ids = [];
  try { ids = (tk.getElementsAtTime(Math.round(ms)) || {}).notes || []; } catch (e) { ids = []; }
  let el = ids.map(id => document.getElementById(id)).filter(Boolean);
  if (!el.length) el = nutyZMapy(ms).map(id => document.getElementById(id)).filter(Boolean);
  el.forEach(e => { e.classList.add("gra"); grajace.push(e); });
  const pierwsza = grajace[0];
  if (pierwsza) {
    const r = pierwsza.getBoundingClientRect(), h = window.innerHeight;
    if (r.top < h * 0.15 || r.bottom > h * 0.85) window.scrollBy({ top: r.top - h * 0.3, behavior: "smooth" });
  }
}

verovio.module.onRuntimeInitialized = function () {
  try {
    tk = new verovio.toolkit();
    xmlCaly = LC.xml();
    dok = parsuj(xmlCaly);
    rysuj();
  } catch (e) { info("Błąd: " + e); LC.blad(String(e)); }
};
window.addEventListener("resize", () => { clearTimeout(window._r); window._r = setTimeout(rysuj, 250); });

// gesty: podwójne dotknięcie – pełny ekran; przesunięcie od górnej / dolnej krawędzi – panele;
// w lewo / w prawo – następny / poprzedni utwór (gdy nuty nie są powiększone ani szersze niż ekran)
let dotyk = null;
document.addEventListener("dblclick", e => { e.preventDefault(); LC.gest("dwuklik"); });
document.addEventListener("touchstart", e => {
  dotyk = e.touches.length === 1 ? {x: e.touches[0].clientX, y: e.touches[0].clientY, t: Date.now()} : null;
}, {passive: true});
document.addEventListener("touchend", e => {
  if (!dotyk || e.changedTouches.length !== 1) { dotyk = null; return; }
  const dx = e.changedTouches[0].clientX - dotyk.x, dy = e.changedTouches[0].clientY - dotyk.y, dt = Date.now() - dotyk.t;
  const h = window.innerHeight, start = dotyk.y;
  dotyk = null;
  if (dt > 700) return;
  const skala = window.visualViewport ? window.visualViewport.scale : 1;
  if (Math.abs(dx) > 90 && Math.abs(dx) > 2.2 * Math.abs(dy) && skala <= 1.05 &&
      document.documentElement.scrollWidth <= window.innerWidth + 8) LC.gest(dx < 0 ? "lewo" : "prawo");
  else if (Math.abs(dy) > 70 && Math.abs(dy) > 2 * Math.abs(dx)) {
    if (start < 48 && dy > 0) LC.gest("zgory");
    else if (start > h - 48 && dy < 0) LC.gest("zdolu");
  }
}, {passive: true});
