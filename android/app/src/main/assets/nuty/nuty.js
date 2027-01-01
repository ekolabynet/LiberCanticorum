// SPDX-License-Identifier: GPL-3.0-or-later
// Liber Canticorum: nuty z MusicXML (Verovio, lokalnie, bez internetu). Dane i ustawienia przez most LC.
"use strict";
let tk = null, xmlCaly = "", xmlMelodia = "";
const INTERWAL = {1:"m2",2:"M2",3:"m3",4:"M3",5:"P4",6:"A4"};
const BEMOL = [0xEA64, 0xE260, 0xED60];

function info(t) { const e = document.getElementById("info"); e.textContent = t || ""; e.style.display = t ? "block" : "none"; }

/** Tylko pierwszy głos (zwykle sopran – melodia z akordami i zwrotkami). */
function melodia(xml) {
  try {
    const d = new DOMParser().parseFromString(xml, "application/xml");
    if (d.getElementsByTagName("parsererror").length) return xml;
    const czesci = [...d.getElementsByTagName("part")];
    const spis = [...d.getElementsByTagName("score-part")];
    if (czesci.length < 2) return xml;
    czesci.slice(1).forEach(p => p.remove());
    spis.slice(1).forEach(p => p.remove());
    [...d.getElementsByTagName("part-group")].forEach(p => p.remove());
    return new XMLSerializer().serializeToString(d);
  } catch (e) { return xml; }
}

/** Polskie nazwy akordów: B → H, B♭ (znak albo „Bb”) → B. Także bas po ukośniku (C/B → C/H). */
function polskie(kontener) {
  kontener.querySelectorAll("g.harm tspan").forEach(t => {
    if (t.children.length || t.getAttribute("font-family")) return;
    const s = t.textContent;
    if (!/(^|\/)B/.test(s)) return;
    const nast = t.nextElementSibling;
    const bemol = !!(nast && nast.getAttribute("font-family") && BEMOL.includes((nast.textContent || " ").codePointAt(0)));
    t.textContent = s.replace(/(^|\/)B(b?)/g, (m, p, b, off) => {
      if (b) return p + "B";                                   // „Bb” zapisane literą
      if (bemol && off + m.length === s.length) { nast.remove(); return p + "B"; }  // B + znak bemola
      return p + "H";
    });
  });
}

function opcje() { try { return JSON.parse(LC.opcje()); } catch (e) { return {}; } }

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
  const xml = o.melodia ? xmlMelodia : xmlCaly;
  if (!tk.loadData(xml)) { info("Nie udało się odczytać tego pliku MusicXML."); LC.blad("wczytanie"); return; }
  const n = tk.getPageCount(), k = document.getElementById("nuty");
  let html = "";
  for (let i = 1; i <= n; i++) html += tk.renderToSVG(i);
  k.innerHTML = html;
  if (o.polskie !== false) polskie(k);
  info("");
  LC.narysowano(n, document.querySelectorAll("g.harm").length, document.querySelectorAll("g.staff").length);
}

/** MIDI z bieżącą transpozycją i widokiem (melodia / wszystkie głosy) – base64 do aplikacji. */
function midi() { if (tk) LC.midi(tk.renderToMIDI()); }

/** MIDI wszystkich głosów z bieżącą transpozycją – do nauki głosów (okno Próba). */
function midiGlosy() {
  if (!tk) return;
  const o = opcje();
  if (o.melodia) tk.loadData(xmlCaly);
  const m = tk.renderToMIDI();
  if (o.melodia) tk.loadData(xmlMelodia);
  tk.renderToTimemap();             // czasy nut widocznego widoku – do kursora
  LC.glosy(m);
}

/** Kursor: podświetla nuty grające w chwili [ms] (czas utworu w tempie z pliku) i przewija do nich. */
let grajace = [];
function kursor(ms) {
  if (!tk) return;
  grajace.forEach(e => e.classList.remove("gra"));
  grajace = [];
  if (ms < 0) return;
  let el = {};
  try { el = tk.getElementsAtTime(Math.round(ms)) || {}; } catch (e) { return; }
  (el.notes || []).forEach(id => { const e = document.getElementById(id); if (e) { e.classList.add("gra"); grajace.push(e); } });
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
    xmlMelodia = melodia(xmlCaly);
    rysuj();
  } catch (e) { info("Błąd: " + e); LC.blad(String(e)); }
};
window.addEventListener("resize", () => { clearTimeout(window._r); window._r = setTimeout(rysuj, 250); });
