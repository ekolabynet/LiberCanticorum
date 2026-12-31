# Liber Canticorum na Androida

Telefon i tablet **organisty i chórzysty**: ta sama baza co w programie na komputerze, tylko z interfejsem do grania
i nauki. Działa bez internetu.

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

1. ✅ Nuty na występ, cała baza, wyszukiwanie; ✅ Material 3, okna, powiększanie nut (0.2.0).
2. Teksty i plan występu ze stylami (akcent, tłumaczenie…), uwagi dla muzyków, dwie strony obok siebie na tablecie.
3. Nauka głosów z MIDI: mój głos głośniej, sam albo bez mojego; tempo; pętla fragmentu.
4. Nagrania (MP3 głosów i wykonań) z tempem i pętlą.
5. W drugą stronę: układanie i poprawianie występów na telefonie, notatki, eksport do programu na komputerze.
6. Prosty edytor melodii na telefonie, z wpisywaniem jak w MuseScore: litery C D E F G A H to wysokość, cyfry to
   długość (5 – ćwierćnuta, 6 – półnuta…), strzałki zmieniają oktawę, „.” dodaje kropkę, 0 wstawia pauzę. Melodia
   od razu brzmi, a zapis (MusicXML) wraca do programu na komputerze.
7. Awaryjnie w czasie Mszy: slajdy na rzutniku z telefonu (HDMI, Miracast), telefon jako pilot.
8. Opcjonalnie, w osobnej wersji: pobieranie paczek z prywatnego repozytorium GitHub albo z folderu Dysku Google.
   Tylko ta wersja będzie miała dostęp do internetu.
