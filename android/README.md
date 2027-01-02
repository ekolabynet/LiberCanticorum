# Liber Canticorum na Androida

Telefon i tablet **organisty i chórzysty**: ta sama baza co w programie na komputerze, tylko z interfejsem do grania
i nauki. Działa bez internetu.

## Aktualizacja

Kolejne wersje z GitHuba instalują się na poprzednią bez odinstalowywania (od budowania ze stałym kluczem, styczeń 2027).
Odcisk klucza jest w podsumowaniu każdego budowania w zakładce Actions.

## Wersja 0.16.1: bez przeszukiwania paczek w głównym wątku (poprawka wieszania)

- **Utwory:** baza i paczki wczytują się w tle („Wczytuję bazę i paczki…”), okno od razu reaguje.
- **Ekran startowy:** ulubione, pieśni na dzień liturgiczny i występy liczone w tle.
- **Otwieranie pieśni** (z listy, ekranu startowego, występu) nie czyta już plików nut, żeby wybrać aranżację:
  układ głosów jest w pamięci podręcznej – zapisany w tle przy pierwszym otwarciu nut.
- **Aranżacje z innych paczek – na żądanie:** w oknie pieśni przycisk „Szukaj w innych paczkach (aranżacje,
  teksty, pliki)”, w tle; wynik zostaje w pamięci podręcznej (okno pieśni, wybór aranżacji, dodawanie do występu).
- **Dodawanie do występu** nie przeszukuje paczek – dołącza aranżacje znane z pamięci podręcznej.

## Wersja 0.16.0: Music PDF

- **Music PDF** (tworzy program na komputerze 0.65.6): nuty PDF z MusicXML, MIDI i nagraniami MP3 głosów w środku.
- Dodanie Music PDF z telefonu (do nowej albo istniejącej pieśni) wyjmuje od razu z jego środka nuty MusicXML,
  MIDI i nagrania – są w Pobranych przy tej pieśni: aranżacja MXL z głosami, odsłuch całości i każdego głosu.
- Music PDF z paczki: w oknie pieśni, blok Pliki → ⋮ → „Music PDF: wyjmij nuty MusicXML i nagrania”.
- Czytnik załączników PDF jest mały i ostrożny: tylko zwykły zapis obiektów, bez sieci, z limitami wielkości.
  PDF, którego nie umie przeczytać, pozostaje zwykłymi nutami.

## Wersja 0.15.0: aranżacje, ponowne rozpoznanie głosów, pełne okno pieśni w blokach

- **Nazwy i podział głosów zapamiętane dla pliku nut** (po sumie kontrolnej), a nie dla tytułu – stare nazwy
  z innego pliku już się nie przenoszą.
- **⋮ w oknie nut:** „Ponownie rozpoznaj głosy” (zapomina nazwy i podział tego pliku) i „Ponownie nazwij głosy”
  (po kolei: Sopran, Alt, Tenor, Bas, Akordy).
- **Aranżacje:** każda wersja nut MusicXML tej samej pieśni – z bazy, paczek, pobranych i występów; symbol **MXL**.
  Domyślna: wybrana ręcznie, a bez wyboru – z osobną pięciolinią dla każdego głosu. Wybór w ⋮ „Aranżacja…”
  i w zakładce Utwór; po wyborze głosy przydzielają się i nazywają od nowa.
- **Do występu:** aranżacje z osobną pięciolinią dla każdego głosu (także z innych paczek) dołączają się
  do pieśni same; przycisk „Do występu” przy aranżacji dołącza też ją i wpisuje jej nazwę w polu Aranżacja.
- **Pełne okno pieśni w blokach:** Aranżacje (domyślna i ostatnio używane na wierzchu, reszta w rozwijanych
  listach wg źródła), Nuty PDF i odsłuch, Na ten występ, Tekst (inne wersje w rozwijanej liście), Pliki,
  Szukaj i dodaj. Zamiast „Otwórz” i „Do pobranych” – „⋮”: Ustaw jako domyślną, Otwórz w innej aplikacji,
  Zapisz w telefonie (Pobrane).

## Wersja 0.14.1: głosy SATB i „Akordy”, domyślnie fortepian, powtórzenia „| x2”

- **Rozpoznawanie głosów w nutach z połączonymi głosami:** głosy z pięciolinii wiolinowej to Sopran i Alt, z basowej –
  Tenor i Bas (3 głosy: S, A, B; 2: S, A); gdy liczba wyraźnie się nie zgadza – nazwy z pliku.
- **„Akordy” – zawsze najniższy (ostatni) głos:** partia akompaniamentu w akordach, a gdy jej nie ma – głos z symboli
  akordów z nut albo ułożonych z czterogłosu (z transpozycją). Dyrygent: przycisk „Ak” z podpisem „akordy”.
- **Domyślne brzmienie: fortepian** (zmiana w ⚙, zapamiętana).
- **Tabela akordów (samo MIDI):** powtórzony zaraz po sobie wiersz taktów – raz, z dopiskiem „| x2”.

## Wersja 0.14.0: okno dnia liturgicznego, wersje z paczek, zakładka Utwór, pełny ekran i przesunięcia

- **Dzień liturgiczny** (karta na ekranie startowym): osobne okno z ◀ ▶ i wyborem dnia – okres, rok, kolor,
  **teksty liturgii** z paczek z komputera (program 0.65.5+; antyfony, czytania, psalm z refrenem, aklamacja,
  Ewangelia – dotknięcie rozwija tekst), **występy tego dnia** i **pieśni dobrane** do okresu i słów liturgii (＋ – do występu).
- **Wersje z paczek zbiorczo:** na liście Utworów jeden wiersz na utwór („+2 wersje z paczek”, ikony wszystkich wersji;
  ustawienie „Łącz wersje z paczek”); w oknie pieśni sekcje „Wersja z paczki” – tekst, nuty z akordami, MIDI, pliki
  z „Otwórz” i **„⤓ Do pobranych”** (jedna wersja nut), „Tę wersję do występu…”.
- **Okno nut – zakładka „📄 Utwór”** (przed Organistą): tekst, pliki, uwagi, pełne okno pieśni, dodaj do występu.
- **Pełny ekran:** podwójne dotknięcie nut – same nuty; panele wracają po przesunięciu od górnej albo dolnej krawędzi
  (albo „wstecz”). **Przesunięcie w lewo / w prawo** – następny / poprzedni utwór zestawu (pełny ekran zostaje).
- Transpozycja organisty: **duże strzałki w dół i w górę** z podpisami „niżej”, „wyżej”.
- Nuty PDF: jeden **okrągły przycisk PDF** w rogu – przeglądarka PDF (przewijanie, powiększanie).

## Wersja 0.13.0: utwory z paczek, ulubione, dzień liturgiczny, dodawanie do występu wszędzie

- **Utwory z zaimportowanych paczek** na liście Utworów (ustawienie „Pokazuj utwory z paczek”, domyślnie włączone):
  bez scalania z bazą – różne wersje i aranżacje nut zostają osobno; pod tytułem podpis paczki. Grupowanie także
  „według paczki”.
- **Ulubione:** ☆ / ★ w oknie pieśni i w oknie nut; sekcja „★ Ulubione” na ekranie startowym; filtr „★ Ulubione”.
- **Dzień liturgiczny** na ekranie startowym (bez internetu, jak w programie na komputerze): okres, rok A/B/C i I/II;
  dotknięcie karty – inny dzień; obok **pieśni pasujące do okresu** (z kategorii), „Wszystkie” – lista z tym filtrem.
- **Dodawanie do występu wszędzie:** w zestawie „➕ Dodaj do tego występu” (pieśń z bazy i paczek, plik z telefonu,
  z paczki – cały występ albo pieśń); w oknie zmiany występu „➕ Plik z telefonu” i „➕ Z paczki”; w oknie paczek –
  „Występ … do innego występu” i „Pieśń z tej paczki – do występu”; przy imporcie paczki „Do występu…”.
- Karta występu: data bez nakładania na ikonę.

## Wersja 0.12.0: ekran startowy z miniaturami, utwór otwiera nuty, poprawki dodawania do występu

- **Ekran startowy – przewijane sekcje z miniaturami** (jak w aplikacji MuseScore): **ostatnio otwierane utwory**
  (miniatura – pierwsza strona nut PDF), **najbliższe występy** (data na karcie), **liturgia dnia** (teksty dnia
  z najbliższego występu: psalm, aklamacja…), **zestawy** (ułożone w telefonie i minione). Nad nimi – Utwory i Kalendarz.
- **Dotknięcie utworu otwiera okno nut** (z listy Utworów i z ekranu startowego); bez MusicXML i MIDI – okno pieśni.
- **Nuty PDF w oknie nut:** „Przewijaj i powiększaj w przeglądarce PDF” (i dotknięcie strony) – otwiera PDF w innej
  aplikacji; także w menu.
- **Dodawanie do występu – poprawki:** w oknie zmiany występu „➕ Pieśń” szuka we **wszystkich paczkach** w telefonie
  (wcześniej tylko w bazie i pobranych – pieśni z paczek występów i zwykłych paczek były niewidoczne); w oknie nut
  jest teraz „Dodaj do występu…”.

## Wersja 0.11.0: kategorie, nuty zestawu bez strony „Występ”, import do występu

- **Utwory – grupowanie do wyboru** (menu „Grupuj według…”): **Kategorie** (domyślnie; zwijane drzewo: Części stałe,
  Okresy liturgiczne w kolejności roku, Pieśni, Śpiewniki – z pól kategoria i śpiewnik z programu na komputerze),
  tagi, śpiewnik pochodzenia, alfabet. Filtry obejmują też kategorie.
- **Bez strony „Występ”:** pieśń w zestawie otwiera **okno nut** (organista, chórzysta, dyrygent) – z MusicXML,
  a gdy go nie ma: MIDI z nutami PDF; u góry **◀ ▶ – poprzednia i następna pieśń zestawu** (teksty pomijane) i numer
  pozycji z częścią Mszy. Pieśń bez MusicXML i MIDI – okno pieśni (też z ◀ ▶). „▶ Nuty” – od pierwszej pieśni.
- **Import do występu:** pobrany plik (MusicXML, PDF, MIDI…) – „Nowa pieśń i do występu…”; paczka z występami –
  „Do występu…”; w oknie pieśni – „Dodaj do występu…”. Do **istniejącego** występu z kalendarza (z paczki z komputera –
  do jego kopii) albo do **nowego**; potem wybór części i okno zmiany występu.

## Wersja 0.10.0: ekran startowy – Utwory i Kalendarz; zwięzła lista utworów

- **Ekran startowy: dwa działy** – **Utwory** (baza, teksty, nuty, pobrane) i **Kalendarz** (terminy, zestawy,
  występy); pod nimi skróty: **najbliższy występ** (zestaw i „▶ Nuty na występ”) i **ostatnio otwarta pieśń**.
  Otwórz paczkę, pobrane i paczki, ustawienia, O aplikacji – w menu ⋮.
- **Utwory – zwięzła lista:** jeden wiersz na pieśń, po prawej **symbole wyposażenia** (nuty z akordami, PDF, MIDI,
  nagrania, tekst, pobrane) z objaśnieniem pod wyszukiwaniem; **zwijane grupy według tagów** z bazy (pieśń z kilkoma
  tagami – w kilku grupach; „Bez tagu”, „Pobrane na telefonie”). Szukanie pokazuje płaską listę wyników.
  Menu: filtry, rozwiń / zwiń wszystkie, pobrane i paczki.

## Wersja 0.9.0: zmiana występów w telefonie – na próbie i bez komputera

- **W zestawie: „✎ Zmień występ”.** Występ z paczki z komputera – telefon robi jego kopię i ją zmieniasz
  (oryginał w kalendarzu zastępuje kopia). Występ ułożony w telefonie – od razu do zmiany.
- **Okno zmiany:** dane występu (nazwa, data, godzina, miejsce), kolejność (▲ ▼), **➕ Pieśń** (wyszukiwanie w bazie
  i pobranych), **➕ Tekst** (czytany, uwaga dla muzyków, ogłoszenie, do nauki), dotknięcie pozycji – **część Mszy,
  tonacja, wykonawca, aranżacja, uwagi, na co zwrócić uwagę** albo usunięcie. Zmiany zapisują się same.
- **„✔ Gotowe”** zapisuje występ jako zwykłą paczkę występu (pieśni z plikami skopiowane z bazy) – działa w niej
  wszystko: nuty, próba, plan, występ.
- **Kalendarz → „➕ Nowy występ”** – występ od zera, z pieśni z bazy w telefonie (dla osób bez komputera).
- **„Wyślij do komputera”** (w zestawie i w oknie zmiany): paczka występu przez mail, Dysk, komunikator; program
  na komputerze 0.65.4+ przy imporcie dodaje pieśni i występ do zapisanych występów.

## Wersja 0.8.0: ikony, pięciolinie złączone / rozłączone, akordy wszędzie, skoki o takt

- **Ikony** (monochromatyczne, Font Awesome Free – CC BY 4.0): chórzysta (mój głos, mój głośniej, tylko mój,
  bez mojego, SATB) i odtwarzacz (panel, na początek, graj / pauza, stop, ustawienia, pętla).
- **Zakładki widoków u góry w kolorach ich przycisków** (organista złoty, chórzysta morski, dyrygent bordo).
- **Odtwarzacz:** ◁rep · <<T · <T · pętla · T> · T>> · rep▷ – skok o N taktów (<<T, T>>), o jeden takt (<T, T>)
  i do repetycji.
- **Chórzysta i dyrygent: pięciolinie** – **2** złączone (2 głosy na pięciolinii: S+A, T+B) albo **1** rozłączone
  (1 głos na pięciolinii); w Ustawieniach także „jak w nutach” i jedna linia.
- **Organista – akordy wszędzie:** w całych nutach (nad pierwszą partią śpiewaną), w jednej linii i **dla samego
  MIDI**: tabela akordów takt po takcie nad nutami PDF, z transpozycją ♭ / ♯ (transpozycja zmienia też odsłuch MIDI).

## Wersja 0.7.2: pętla, skoki o takty i do repetycji

- Drugi rząd przycisków odtwarzacza: **◁ rep.** · **−N** · **↻ pętla** · **+N** · **rep. ▷**
  - **−N / +N** – skok o N taktów (N ustawisz w ⚙ Ustawieniach, 1–16; domyślnie 4);
  - **◁ rep. / rep. ▷** – do poprzedniego / następnego powtarzanego fragmentu (znaki repetycji, volty, segno i coda
    w nutach MusicXML; dotknięte dwa razy cofa dalej);
  - **pętla** – utwór gra w kółko (zapamiętane).
- W samym MIDI takty liczone z metrum i tempa z początku pliku; repetycji tam nie ma.

## Wersja 0.7.1: symbole z podpisami, 1 linia w nutach wielopięcioliniowych, filtry

- Okrągłe przyciski we wszystkich widokach: **symbol i mały podpis pod spodem**, pasek wyśrodkowany.
  - Organista: ♭ niżej · tonacja (dotknij – z powrotem do nut) · ♯ wyżej · 1 – 1 linia · ≡ – całość · C⁷ – akordy.
  - Chórzysta: mój głos · 🔊 mój głośniej · 🎯 tylko mój · 🔇 bez mojego · SATB.
  - Dyrygent: S A T B Ak · SATB, z podpisami sopran, alt, tenor, bas, akomp., wszystkie.
- **1 linia** działa także w nutach z klamrą grupującą partie i gdy pierwszą partią są organy (melodia – pierwsza
  partia śpiewana).
- **Kursor:** gdy Verovio nie poda nut dla danej chwili, aplikacja bierze je z mapy czasów nut.
- **Filtry w wyszukiwaniu** (Teksty, Nuty, Próba – przycisk „Filtry”): nuty z akordami, PDF, MIDI, nagrania,
  z tekstem, pobrane na telefonie oraz tagi z bazy. Zapamiętane dla każdego kafla.

## Wersja 0.7.0: trzy widoki – Organista, Chórzysta, Dyrygent; akordy z czterogłosu

- **Jedno okno, trzy rozłączne widoki** (przełącznik u góry). Każdy ma swój kolor i swoje **okrągłe przyciski**
  na pasku nad odtwarzaczem, a panele boczne pokazują tylko to, co w nim potrzebne:
  - **Organista** (złoty): ♭ / ♯ transpozycja, **1 linia** (melodia ze zwrotkami) albo całość, **akordy** –
    z nut, a gdy ich nie ma – **ułożone z czterogłosu** (na każdą miarę, gdy zmienia się harmonia; z basem po ukośniku);
  - **Chórzysta** (morski): mój głos, Mój ↑, Tylko, Bez, SATB;
  - **Dyrygent** (bordo): S, A, T, B (i Ak – akompaniament) – jeden głos; SATB – wszystkie. Bez „mojego głosu”.
- **Głosy z nut MusicXML rozdzielane według zapisu w pliku** (partia, pięciolinia, numer głosu) – czterogłos na dwóch
  pięcioliniach daje dokładnie Sopran, Alt, Tenor, Bas.
- **Akompaniament** (partia w akordach: organy, fortepian) zostaje **jednym głosem** – brzmi jak organy albo fortepian.
  O podziale decyduje treść: dwudźwięki to dwa głosy śpiewane, pełne akordy to akompaniament.
- **Wielkość przycisków** 80–150% (Ustawienia). Przycisk „Wszystkie” → **SATB**.

## Wersja 0.6.1: dane występu, nuty PDF w próbie

- Występ pokazuje datę, godzinę i miejsce (paczki z programu 0.65.4+). Gdy czegoś brakuje – w zestawie przycisk
  **„➕ Dodaj dane występu”** (kalendarz, zegar, miejsce); dopisane dane zostają w telefonie. Kalendarz układa
  występy według tych dat.
- Próba z pliku MIDI pokazuje na środku **nuty PDF** tej pieśni (bez kursora). Gdy pieśń ma MusicXML – przycisk
  Próby otwiera nuty z kursorem.
- Dwa głosy o tej samej nazwie mają etykiety S1, S2.

## Wersja 0.6.0: jedno okno nut i próby – nuty na środku, panele z boków, kursor

- **Na środku nuty** (MusicXML), **na dole odtwarzacz**: 🎚 ⏮ ▶/⏸ ⏹ ⚙ i pasek miejsca w utworze.
- **Kursor:** podczas odtwarzania grające nuty (i sylaby) są podświetlone, nuty przewijają się same.
- **Panel Głosy (z lewej, 🎚 albo przesunięcie od lewej krawędzi):** mój głos, tryby, dyrygent, głośność,
  **rozdzielanie głosów z pięciolinii** (dwa głosy w akordach na jednej pięciolinii → S + A, T + B) i **zmiana nazw**
  głosów (Sopran, Alt, Tenor, Bas) – zapamiętane dla pieśni.
- **Panel Ustawienia (z prawej, ⚙):** transpozycja, sama melodia, polskie nazwy akordów, wielkość nut, brzmienie,
  tempo, metronom.
- **Brzmienia – zestawy:** chór „aaa”; flet, puzon i kontrabas (S i A flet, T puzon, B kontrabas); organy kościelne;
  fortepian. Do tego pojedyncze brzmienia (także puzon i kontrabas) i osobne brzmienie mojego głosu.
- Bez pętli A–B (zastąpił ją kursor). Sam plik MIDI: na środku duże przyciski głosów.

## Wersja 0.5.0: Próba – nauka głosów, brzmienia, kontrola paczek

- **🎚 Próba – nauka głosów** (okno pieśni, przy każdym pliku MIDI; w nutach MusicXML przycisk 🎚):
  - **Mój głos** (S, A, T, B – zapamiętany) i tryby: mój głośniej, tylko mój, bez mojego, wszystkie równo;
  - **Dyrygent – jeden głos:** duże przyciski S / A / T / B / Wszystkie – na próbie jednym dotknięciem;
  - głośność każdego głosu osobno, **tempo** 50–150%, **metronom**, **pętla A–B** (dotknij „A” na początku
    fragmentu i „B” na końcu);
  - **brzmienie** wszystkich głosów i osobno mojego: chór „aaa” i „ooo”, organy kościelne, fisharmonia, fortepian,
    smyczki, skrzypce, wiolonczela, flet, obój, klarnet, waltornia, trąbka, tuba (wbudowane w telefon).
  - Głosy rozpoznaje po nazwach ścieżek (Sopran, Alto, Tenore, Bass…), a bez nazw – po wysokości.
    Każdy głos dostaje osobny kanał, także gdy w pliku wszystkie grają na jednym.
- **Po wczytaniu paczki** okno pokazuje: ile pieśni i występów ma paczka i z jakiego programu pochodzi.
  Gdy paczka nie ma występów – podpowiada, jak je zapisać na komputerze.

## Wersja 0.4.1: nuty z akordami także z plików MuseScore

- Pieśni z plikiem MuseScore (`.mscz`) z paczki programu 0.65.3 lub nowszego mają przycisk **🎼 Nuty z akordami
  i zwrotkami**. MusicXML przelicza wcześniej MuseScore na komputerze.

## Wersja 0.4.0: nuty z akordami z MusicXML, rysowane w aplikacji

- Pieśń z plikiem **MusicXML** (`.musicxml`, `.mxl`, `.xml` – z bazy albo pobrany z MuseScore) ma w oknie pieśni
  przycisk **🎼 Nuty z akordami i zwrotkami**. Nuty rysuje aplikacja, bez internetu.
- Pasek pod nutami:
  - **♭ − / + ♯** – transpozycja o półton (−6…+6), zapamiętana dla pieśni;
  - **Melodia / Głosy** – sama melodia (pierwszy głos) z akordami i wszystkimi zwrotkami albo wszystkie głosy;
  - **A− / A+** – wielkość nut (układ na nowo do szerokości ekranu); rozsuwanie dwoma palcami też działa;
  - **▶** – odsłuch MIDI z bieżącą transpozycją i widokiem.
- Akordy po polsku (H zamiast B, B zamiast B♭) – do wyłączenia w menu ⋮.
- Pliki MuseScore (`.mscz`) nadal otwierasz przyciskiem „Otwórz w…”. W kolejnym kroku program na komputerze sam
  dołoży do paczki na telefon MusicXML i PDF z plików MuseScore.
- Nuty rysuje **Verovio 6.5.0** (GNU LGPL 3.0, https://github.com/rism-digital/verovio), dołączone bez zmian
  w `app/src/main/assets/nuty/` – opis w `LICENCJE.txt` obok.

## Wersja 0.3.0: kafle jak zakładki na komputerze, nuty z MuseScore, prostsze przepływy

- **Ekran startowy – kafle w kolejności zakładek programu na komputerze:** Teksty, Slajdy (wkrótce), Nuty, Kalendarz,
  Zestaw, Próba, Występ, Zaawansowane, a do tego Otwórz paczkę i Ustawienia. Bez tego, co wymaga komputera
  (rozpoznawanie nut, edycja w MuseScore).
- **Nuty z MuseScore:**
  1. W oknie pieśni dotknij „Szukaj nut w MuseScore” i pobierz plik (PDF, MIDI, MusicXML, MuseScore).
  2. Otwórz go w Liber Canticorum (z powiadomienia o pobraniu albo z „Pobranych”).
  3. Aplikacja zaproponuje dołączenie go do tej pieśni.

  Pliki są w **📥 Pobranych na telefonie** – widać je w oknie pieśni i w wyszukiwaniu. **Zaawansowane → Wyślij
  pobrane do komputera** robi z nich paczkę `.lcpak`. Na komputerze „Import paczki pieśni” dołączy je do pieśni
  o tym samym tytule. Pliki MuseScore i MusicXML otworzysz przyciskiem „Otwórz w…” (np. w aplikacji MuseScore).
- **Jedna zasada:** dotknięcie pieśni zawsze otwiera okno pieśni (nuty, odsłuch, tekst, pliki, MuseScore).
  Dotknięcie występu otwiera zestaw z przyciskiem ▶ Występ. Żadnych ukrytych przytrzymań do ważnych czynności.

## Wersja 0.2.0: Material 3, menu i okna, powiększanie nut

- **Wygląd Material 3:** kolory Liber Canticorum (pergamin, brąz, złoto; turkus jako dodatkowy), wersja ciemna razem
  z ciemnym motywem telefonu. W ustawieniach można włączyć kolory z tapety telefonu (Material You, Android 12+).
- **Ekran startowy:** kafelki – Ostatni występ, Szukaj pieśni, Otwórz paczkę, Ustawienia; pod nimi występy z paczek.
- **Okna:**
  - zestaw – menu ▶ Występ i 📄 Plan;
  - okno pieśni – nuty, odsłuch MIDI i nagrań, tekst dnia, fragmenty, tekst, szukanie w MuseScore;
  - plan występu – teksty i uwagi, z tekstami pieśni do pokazania na życzenie;
  - ustawienia.
- **Nuty:**
  - pasek przycisków: ⏮ ◀ 📋 🔍 ▶ ⏭ ⋮;
  - powiększanie dwoma palcami, przesuwanie palcem, dwuklik zmienia dopasowanie;
  - przy dopasowaniu do szerokości „dalej” najpierw przewija stronę w dół – wygodne dla pedału.

## Krok 1 (wersja 0.1.0): nuty na występ i cała baza dla organisty

- **Biblioteka paczek.** Na komputerze w Liber Canticorum (od 0.65.2):
  - **Plik → „📱 Paczka na telefon”** – bieżący występ: kolejność, części, uwagi, tekst dnia, fragmenty, nuty, MIDI, nagrania;
  - **Plik → „📱 Cała baza na telefon”** – wszystkie pieśni i wszystkie zapisane występy. W telefonie nowa paczka
    bazy zastępuje poprzednią.
- **Wczytanie:** przenieś plik `.lcpak` na telefon (Dysk Google, mail, komunikator, kabel USB) i otwórz go
  w aplikacji: „Otwórz w… → Liber Canticorum” albo w aplikacji przycisk **Otwórz paczkę**.
- **Występ:** lista w kolejności (części Mszy, uwagi, 📜 tekst dnia, fragmenty). **▶ Występ** pokazuje nuty na cały
  ekran przez cały zestaw: po ostatniej stronie pieśni przychodzi następna. Tekst dnia (antyfona, psalm, aklamacja)
  jest stroną zaraz po nutach melodii.
- **Przewracanie stron:**
  - dotknięcie prawej części ekranu (dalej) albo lewej (wstecz), przesunięcie palcem;
  - pedał Bluetooth: strzałki, Page Up/Down, spacja, Enter, klawisze multimediów, głośność.

  Środek ekranu pokazuje lub chowa pasek z tytułem. Ekran nie gaśnie.
- **🔎 Wszystkie pieśni:** wyszukiwanie po tytule i słowach, bez polskich znaków („zdrowas badz”), i nuty jednej pieśni.
- **Szukaj w MuseScore:** przycisk w wyszukiwaniu (bieżące zapytanie) albo przytrzymanie pieśni na liście (jej tytuł)
  otwiera wyszukiwanie nut na musescore.com. Link przejmuje aplikacja MuseScore, jeśli jest zainstalowana, a jeśli
  nie – przeglądarka. Nasza aplikacja sama się z internetem nie łączy.

**Uprawnienia: żadne.** Aplikacja nie ma dostępu do internetu, plików, kontaktów ani niczego innego. Widzi tylko
paczki, które sam otworzysz. Paczki zostają w prywatnej pamięci aplikacji i nie trafiają do kopii zapasowej w chmurze
(nuty i nagrania bywają chronione prawem autorskim). W tym repozytorium nie ma żadnych pieśni.

## Jak zdobyć APK

**Z GitHuba (bez instalowania czegokolwiek na komputerze):**
1. W repozytorium wejdź w zakładkę **Actions**, otwórz najnowsze **„Android APK”** z zielonym znaczkiem.
2. Na dole, w **Artifacts**, pobierz **LiberCanticorum-android** (plik ZIP; trzeba być zalogowanym w GitHubie).
3. Rozpakuj ZIP. W środku jest `app-debug.apk`. Przenieś go na telefon i otwórz.
4. Android zapyta o zgodę na instalację z tego źródła (np. z menedżera plików albo z Chrome). Zgódź się tylko dla
   tej instalacji, potem możesz ją znów wyłączyć w ustawieniach.

To wersja testowa, podpisana kluczem debug serwera GitHub. Każde budowanie może mieć inny klucz, więc przy
aktualizacji Android może kazać najpierw odinstalować poprzednią wersję. Odinstalowanie usuwa też wczytane paczki,
więc trzeba je otworzyć ponownie. Stały klucz wydania dojdzie w kolejnym kroku.

**Na swoim komputerze:** zainstaluj Android Studio i otwórz folder `android` jako projekt. Poczekaj, aż pobierze
narzędzia, potem **Build → Build App Bundle(s) / APK(s) → Build APK(s)**. Z wiersza poleceń, z zainstalowanym
Android SDK:

```
cd android
./gradlew :core:test :app:assembleDebug
```

APK: `android/app/build/outputs/apk/debug/app-debug.apk`.

## Budowa

- `core/` – rdzeń w czystym Kotlinie, bez Androida: paczka `.lcpak` (sumy SHA-256, limity rozmiaru, tylko pliki
  wymienione w manifeście), zestawy, teksty (znaczniki stylów z programu), wyszukiwanie. Testy: `./gradlew :core:test`.
- `app/` – ekrany Androida: Material 3 (biblioteka Material Components i AppCompat, Apache 2.0) – bez usług
  Google Play i bez uprawnień; nuty przez wbudowany PdfRenderer, odsłuch przez wbudowany MediaPlayer.

## Plan kolejnych kroków

1. ✅ Nuty na występ, cała baza, wyszukiwanie (0.1.0); Material 3, okna, powiększanie (0.2.0); kafle, nuty
   z MuseScore, pobrane na telefonie (0.3.0).
2. **Nuty z akordami dla organisty:**
   - ✅ na telefonie – nuty z MusicXML: melodia z akordami i zwrotkami, transpozycja (0.4.0);
   - ✅ na komputerze – MusicXML i PDF z plików MuseScore dokładane do paczki na telefon (program 0.65.3);
   - akordy nad tekstem (zapis akordów z programu) dla pieśni bez nut.
3. **Okno Slajdy:** slajdy na drugim ekranie – telewizor albo rzutnik przez przejściówkę USB-C → HDMI albo
   Miracast (Smart View). Na telefonie pilot z podglądem następnego slajdu. Również awaryjnie w czasie Mszy.
4. ✅ (0.5.0–0.6.0) **Samodzielna nauka głosów z MIDI** – dla chórzystów w domu i dla dyrygenta scholi w czasie próby:
   - mój głos głośniej, sam albo bez mojego;
   - tempo, pętla fragmentu;
   - tryb próby z dużymi przyciskami S / A / T / B / wszystkie.
5. Nagrania (MP3 głosów i wykonań) z tempem i pętlą.
6. W drugą stronę: układanie i poprawianie występów na telefonie, notatki, eksport do programu na komputerze.
7. ✅ (0.16.0, komputer 0.65.6) **Music PDF:** nuty PDF z MusicXML, MIDI i nagraniami MP3 głosów w środku.
   Dalej: nagrania głosów w oknie nut (przełączanie MIDI / MP3), Music PDF całego występu.
8. Miniatury aranżacji w oknie pieśni.
9. **Koło kwintowe:** okno z kołem kwintowym, akordami w wybranej tonacji (stopnie I–VII) i klawiaturą pokazującą dźwięki akordu.
10. Prosty edytor melodii, z wpisywaniem jak w MuseScore (litery C D E F G A H, cyfry to długości) – zapis MusicXML do komputera.
11. Opcjonalnie, w osobnej wersji: pobieranie paczek z prywatnego repozytorium GitHub albo z folderu Dysku Google.
   Tylko ta wersja będzie miała dostęp do internetu.
