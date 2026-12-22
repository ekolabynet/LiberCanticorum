#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Liber Canticorum – instalacja w systemie (Linux).
#
#   ./install.sh                  instalacja dla wszystkich użytkowników (/opt, pyta o hasło sudo)
#   ./install.sh --uzytkownik     instalacja tylko dla mnie (~/.local, bez sudo)
#   ./install.sh --sprawdz        tylko sprawdź system i ewentualną instalację (niczego nie zmienia)
#   ./install.sh --zaleznosci     doinstaluj pakiety systemowe (python3-venv, tk, libxcb-cursor, portaudio) – pyta o zgodę
#   ./install.sh --przywroc       wróć do poprzednio zainstalowanej wersji
#   ./install.sh --usun           odinstaluj program (baza pieśni i ustawienia zostają nietknięte)
#   --tak                         nie pytaj o potwierdzenie (np. w skryptach)
#   --uzytkownik można łączyć z --sprawdz, --przywroc i --usun.
#
# Zasady bezpieczeństwa:
#   * instalator kopiuje tylko pliki programu; bazy pieśni (*.db), środowiska .venv i kopie „.cofnij_*”
#     z folderu źródłowego są pomijane – Twoje dane zostają tam, gdzie są,
#   * pakiety Pythona NIE są pobierane z uprawnieniami administratora: każdy użytkownik dostaje je przy
#     pierwszym uruchomieniu do ~/.local/share/LiberCanticorum/venv (tak jak w wersji do rozpakowania),
#   * pliki w /opt należą do roota i są tylko do odczytu dla użytkowników,
#   * przy każdej wersji zapisywane są sumy SHA-256 plików (sprawdzisz je przez --sprawdz),
#   * poprzednia wersja zostaje obok – można do niej wrócić przez --przywroc.
set -euo pipefail
umask 022

NAZWA="Liber Canticorum"
ID="liber-canticorum"
ZRODLO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"

TRYB="system"; AKCJA="instaluj"; TAK=0
for a in "$@"; do
    case "$a" in
        --uzytkownik|--user)   TRYB="uzytkownik" ;;
        --sprawdz|--check)     AKCJA="sprawdz" ;;
        --zaleznosci|--deps)   AKCJA="zaleznosci" ;;
        --przywroc|--rollback) AKCJA="przywroc" ;;
        --usun|--uninstall)    AKCJA="usun" ;;
        --tak|--yes|-y)        TAK=1 ;;
        -h|--help|--pomoc)     sed -n '3,22p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Nieznana opcja: $a (pomoc: ./install.sh --pomoc)" >&2; exit 2 ;;
    esac
done

info()  { printf '  %s\n' "$*"; }
ok()    { printf '  ✓ %s\n' "$*"; }
uwaga() { printf '  ! %s\n' "$*"; }
blad()  { printf '\nBłąd: %s\n' "$*" >&2; exit 1; }
pytaj() {   # pytaj "Pytanie" -> 0 = tak
    [ "$TAK" = 1 ] && return 0
    [ -t 0 ] || blad "brak terminala do potwierdzenia – uruchom z opcją --tak"
    local odp; read -r -p "  $1 [t/N] " odp
    case "$odp" in t|T|tak|TAK|y|Y|yes) return 0 ;; *) return 1 ;; esac
}

# ---------------------------------------------------------------- położenie instalacji
if [ "$TRYB" = system ]; then
    BAZA="/opt/$ID"
    BIN="/usr/local/bin"
    APPS="/usr/local/share/applications"
    IKONY="/usr/local/share/icons/hicolor"
else
    [ "$(id -u)" = 0 ] && blad "instalację --uzytkownik uruchom bez sudo, jako zwykły użytkownik"
    DANE="${XDG_DATA_HOME:-$HOME/.local/share}"
    BAZA="$DANE/LiberCanticorum/aplikacja"
    BIN="$HOME/.local/bin"
    APPS="$DANE/applications"
    IKONY="$DANE/icons/hicolor"
fi
WERSJE="$BAZA/wersje"
BIEZACA="$BAZA/biezaca"
POPRZEDNIA="$BAZA/poprzednia"
MANIFEST="$BAZA/.pliki-poza-folderem"
ROZMIARY="16 24 32 48 64 128 256 512"

wersja_z() {   # wersja_z <folder z program/> -> numer wersji
    sed -n 's/^VERSION *= *"\([0-9][0-9.]*\)".*/\1/p' "$1/program/liber_canticorum.py" 2>/dev/null | head -n 1
}

wymagaj_roota() {   # dla trybu systemowego: uruchom się ponownie przez sudo
    if [ "$TRYB" = system ] && [ "$(id -u)" != 0 ]; then
        command -v sudo >/dev/null 2>&1 || blad "brak sudo – uruchom jako root albo użyj --uzytkownik"
        echo "Potrzebne są uprawnienia administratora (instalacja w /opt i /usr/local)."
        exec sudo -- bash "$ZRODLO/$(basename "${BASH_SOURCE[0]}")" "$@"
    fi
}

odswiez_menu() {
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q "$APPS" 2>/dev/null || true
    command -v gtk-update-icon-cache  >/dev/null 2>&1 && gtk-update-icon-cache -q -t -f "$IKONY" 2>/dev/null || true
}

# ---------------------------------------------------------------- sprawdzanie systemu (tylko odczyt)
sprawdz_system() {
    local braki=0
    echo "System:"
    if command -v python3 >/dev/null 2>&1; then
        local v; v="$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
        if python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
            ok "Python $v"
        else
            uwaga "Python $v – potrzebny co najmniej 3.10"; braki=1
        fi
        if python3 -c 'import venv, ensurepip' 2>/dev/null; then ok "moduł venv"; else uwaga "brak modułu venv/ensurepip (pakiet python3-venv)"; braki=1; fi
        if python3 -c 'import tkinter' 2>/dev/null; then ok "Tkinter (okienko postępu przy pierwszym starcie)"
        else info "– brak Tkintera: pierwsze uruchomienie pokaże postęp w terminalu (pakiet python3-tk, opcjonalnie)"; fi
    else
        uwaga "brak python3"; braki=1
    fi
    if command -v ldconfig >/dev/null 2>&1; then
        if grep -q 'libxcb-cursor\.so\.0' <<< "$(ldconfig -p 2>/dev/null)"; then ok "libxcb-cursor (wymagana przez Qt 6 w X11)"
        else uwaga "brak libxcb-cursor – w sesji X11 okno może się nie otworzyć (pakiet libxcb-cursor0 / xcb-util-cursor)"; fi
        if grep -q 'libportaudio\.so\.2' <<< "$(ldconfig -p 2>/dev/null)"; then ok "PortAudio (odtwarzacz głosów)"
        else uwaga "brak PortAudio – odtwarzacz głosów nie zagra (pakiet libportaudio2 / portaudio)"; fi
    fi
    if [ "$braki" = 1 ]; then
        echo; info "Brakujące pakiety doinstalujesz poleceniem:  ./install.sh --zaleznosci"
    fi
    return "$braki"
}

polecenie_pakietow() {   # wypisuje polecenie menedżera pakietów albo nic
    if command -v apt-get >/dev/null 2>&1; then
        echo "apt-get install -y python3 python3-venv python3-tk libxcb-cursor0 libportaudio2"
    elif command -v dnf >/dev/null 2>&1; then
        echo "dnf install -y python3 python3-tkinter xcb-util-cursor portaudio"
    elif command -v zypper >/dev/null 2>&1; then
        echo "zypper --non-interactive install python3 python3-tk libxcb-cursor0 libportaudio2"
    elif command -v pacman >/dev/null 2>&1; then
        echo "pacman -S --needed --noconfirm python tk xcb-util-cursor portaudio"
    fi
}

zaleznosci() {
    local cmd; cmd="$(polecenie_pakietow)"
    [ -n "$cmd" ] || blad "nie rozpoznaję menedżera pakietów – zainstaluj ręcznie: Python 3.10+, venv, tkinter, libxcb-cursor, portaudio"
    echo "Zostanie wykonane (jako administrator):"
    info "$cmd"
    pytaj "Zainstalować?" || { echo "Przerwano – nic nie zmieniono."; exit 0; }
    if [ "$(id -u)" = 0 ]; then $cmd; else sudo $cmd; fi
    echo; sprawdz_system || true
}

sprawdz_instalacje() {
    echo; echo "Instalacja ($TRYB): $BAZA"
    if [ ! -L "$BIEZACA" ]; then info "– brak"; return 0; fi
    local cel; cel="$(readlink "$BIEZACA")"
    ok "bieżąca wersja: $(basename "$cel")"
    [ -L "$POPRZEDNIA" ] && info "  poprzednia:     $(basename "$(readlink "$POPRZEDNIA")")"
    if [ -f "$BIEZACA/.sumy-sha256" ]; then
        if (cd "$BIEZACA" && sha256sum --quiet -c .sumy-sha256 >/dev/null 2>&1); then
            ok "sumy kontrolne plików się zgadzają"
        else
            uwaga "sumy kontrolne się NIE zgadzają – pliki zmieniono po instalacji:"
            (cd "$BIEZACA" && sha256sum --quiet -c .sumy-sha256 2>/dev/null | head -n 10) || true
        fi
    fi
    [ -x "$BIN/$ID" ] && ok "polecenie: $BIN/$ID" || uwaga "brak polecenia $BIN/$ID"
    [ -f "$APPS/$ID.desktop" ] && ok "skrót w menu: $APPS/$ID.desktop" || uwaga "brak skrótu w menu"
}

# ---------------------------------------------------------------- instalacja
instaluj() {
    [ -f "$ZRODLO/program/liber_canticorum.py" ] && [ -f "$ZRODLO/program/uruchom.py" ] \
        || blad "uruchom install.sh z rozpakowanego folderu LiberCanticorum_… (brak program/liber_canticorum.py)"
    local WER; WER="$(wersja_z "$ZRODLO")"
    [[ "$WER" =~ ^[0-9]+(\.[0-9]+)*$ ]] || blad "nie mogę odczytać numeru wersji z program/liber_canticorum.py"
    local NOWA="$WERSJE/LiberCanticorum_$WER"

    echo "Instalacja $NAZWA $WER ($([ "$TRYB" = system ] && echo 'dla wszystkich użytkowników' || echo 'tylko dla Ciebie'))"
    info "program:      $NOWA"
    info "polecenie:    $BIN/$ID"
    info "skrót w menu: $APPS/$ID.desktop"
    if [ -L "$BIEZACA" ]; then info "obecnie:      $(basename "$(readlink "$BIEZACA")") – zostanie zachowana jako poprzednia"; fi
    echo
    sprawdz_system || uwaga "program się zainstaluje, ale przed pierwszym uruchomieniem doinstaluj brakujące pakiety"
    echo
    pytaj "Kontynuować?" || { echo "Przerwano – nic nie zmieniono."; exit 0; }

    mkdir -p "$WERSJE"
    # 1) kopia do folderu tymczasowego – bez danych użytkownika i plików roboczych
    local TMP; TMP="$(mktemp -d "$WERSJE/.instalacja.XXXXXX")"
    trap 'rm -rf -- "$TMP"' EXIT
    tar -C "$ZRODLO" \
        --exclude='*.db' --exclude='*.db-journal' --exclude='*.db-wal' --exclude='*.db-shm' \
        --exclude='.cofnij_*' --exclude='.venv' --exclude='venv' --exclude='__pycache__' \
        --exclude='*.pyc' --exclude='*.log' --exclude='.git' --exclude='.hidden' \
        --exclude='*.lnk' --exclude='install.sh' \
        -cf - . | tar -C "$TMP" -xf -
    local POMINIETE; POMINIETE="$(cd "$ZRODLO" && find . -name '*.db' -not -path './.git/*' 2>/dev/null | head -n 5)"
    # 2) prekompilacja (użytkownicy nie mogą pisać do /opt) i sumy kontrolne
    python3 -m compileall -q "$TMP/program" >/dev/null 2>&1 || true
    (cd "$TMP" && find . -type f ! -name '.sumy-sha256' ! -path '*/__pycache__/*' -print0 | sort -z \
        | xargs -0 sha256sum > .sumy-sha256)
    touch "$TMP/program/.instalacja-systemowa"
    if [ "$TRYB" = system ]; then chown -R root:root "$TMP"; fi
    chmod -R u=rwX,go=rX "$TMP"
    # 3) podmiana wersji: nowa -> bieżąca, dotychczasowa -> poprzednia
    local STARA=""
    [ -L "$BIEZACA" ] && STARA="$(readlink "$BIEZACA")"
    if [ -e "$NOWA" ]; then
        if [ "$STARA" = "$NOWA" ] || [ "$STARA" = "wersje/$(basename "$NOWA")" ]; then STARA=""; fi
        rm -rf -- "$NOWA"                     # ponowna instalacja tej samej wersji
    fi
    mv -- "$TMP" "$NOWA"
    trap - EXIT
    ln -sfn "wersje/$(basename "$NOWA")" "$BAZA/.biezaca.tmp" && mv -T -- "$BAZA/.biezaca.tmp" "$BIEZACA"
    if [ -n "$STARA" ]; then
        ln -sfn "wersje/$(basename "$STARA")" "$BAZA/.poprzednia.tmp" && mv -T -- "$BAZA/.poprzednia.tmp" "$POPRZEDNIA"
    fi
    # 4) starsze wersje (poza bieżącą i poprzednią) usuwamy – tylko wewnątrz $WERSJE
    local zostaw1 zostaw2 d
    zostaw1="$(basename "$(readlink "$BIEZACA")")"
    zostaw2="$([ -L "$POPRZEDNIA" ] && basename "$(readlink "$POPRZEDNIA")" || true)"
    for d in "$WERSJE"/LiberCanticorum_*; do
        [ -d "$d" ] || continue
        case "$(basename "$d")" in "$zostaw1"|"$zostaw2") ;; *) info "usuwam starszą wersję: $(basename "$d")"; rm -rf -- "$d" ;; esac
    done

    # 5) polecenie, ikony, skrót w menu
    mkdir -p "$BIN" "$APPS"
    : > "$MANIFEST"
    cat > "$BIN/$ID" <<EOF
#!/bin/sh
# $NAZWA – uruchamianie z instalacji w $BAZA (install.sh).
# Opcje: --odtwarzacz (wbudowany odtwarzacz YouTube), --konsola (postęp pierwszej instalacji w terminalu).
exec python3 "$BIEZACA/program/uruchom.py" "\$@"
EOF
    chmod 755 "$BIN/$ID"; echo "$BIN/$ID" >> "$MANIFEST"
    local s src
    for s in $ROZMIARY; do
        src="$BIEZACA/program/ikony/liber_canticorum_$s.png"
        [ -f "$src" ] || continue
        mkdir -p "$IKONY/${s}x${s}/apps"
        install -m 644 "$src" "$IKONY/${s}x${s}/apps/$ID.png"; echo "$IKONY/${s}x${s}/apps/$ID.png" >> "$MANIFEST"
    done
    if [ -f "$BIEZACA/program/ikony/liber_canticorum.svg" ]; then
        mkdir -p "$IKONY/scalable/apps"
        install -m 644 "$BIEZACA/program/ikony/liber_canticorum.svg" "$IKONY/scalable/apps/$ID.svg"
        echo "$IKONY/scalable/apps/$ID.svg" >> "$MANIFEST"
    fi
    cat > "$APPS/$ID.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=$NAZWA
GenericName=Śpiewnik i slajdy z pieśniami
GenericName[en]=Songbook and song slides
Comment=Wolny śpiewnik dla wspólnot – slajdy, nuty, pilot w telefonie
Comment[en]=Free songbook for communities – slides, sheet music, phone remote
Exec=$BIN/$ID
Icon=$ID
Terminal=false
StartupWMClass=liber_canticorum
Categories=Office;Presentation;AudioVideo;
Keywords=śpiewnik;pieśni;slajdy;rzutnik;nuty;kościół;songbook;hymns;slides;
EOF
    chmod 644 "$APPS/$ID.desktop"; echo "$APPS/$ID.desktop" >> "$MANIFEST"
    chmod 644 "$MANIFEST"
    odswiez_menu

    echo
    ok "Zainstalowano $NAZWA $WER."
    info "Uruchom z menu programów albo poleceniem:  $ID"
    info "Przy pierwszym uruchomieniu każdy użytkownik pobiera biblioteki (ok. 600 MB, kilka minut) do"
    # shellcheck disable=SC2088  # napis dla człowieka, ~ ma zostać dosłownie
    info "~/.local/share/LiberCanticorum/venv – to samo środowisko, którego używa wersja do rozpakowania."
    info "Wbudowany odtwarzacz YouTube (opcjonalnie):  $ID --odtwarzacz"
    if [ -n "$POMINIETE" ]; then
        info "Bazy pieśni z folderu źródłowego NIE zostały skopiowane do instalacji (zostają na miejscu):"
        printf '%s\n' "$POMINIETE" | sed 's/^/      /'
        info "Program przy pierwszym starcie sam znajdzie najnowszą bazę i zrobi jej kopię u Ciebie."
    fi
    if [ "$TRYB" = uzytkownik ]; then
        case ":$PATH:" in *":$BIN:"*) ;; *) uwaga "$BIN nie jest w PATH – po ponownym zalogowaniu zwykle będzie; do tego czasu: $BIN/$ID" ;; esac
    fi
}

# ---------------------------------------------------------------- przywracanie i usuwanie
przywroc() {
    [ -L "$POPRZEDNIA" ] || blad "brak poprzedniej wersji do przywrócenia ($BAZA)"
    local b p; b="$(readlink "$BIEZACA")"; p="$(readlink "$POPRZEDNIA")"
    [ -d "$BAZA/$p" ] || blad "folder poprzedniej wersji nie istnieje: $BAZA/$p"
    echo "Bieżąca:    $(basename "$b")"
    echo "Poprzednia: $(basename "$p")"
    pytaj "Przełączyć na $(basename "$p")?" || { echo "Przerwano – nic nie zmieniono."; exit 0; }
    ln -sfn "$p" "$BAZA/.biezaca.tmp" && mv -T -- "$BAZA/.biezaca.tmp" "$BIEZACA"
    ln -sfn "$b" "$BAZA/.poprzednia.tmp" && mv -T -- "$BAZA/.poprzednia.tmp" "$POPRZEDNIA"
    ok "Przywrócono $(basename "$p"). (Ponowne --przywroc wraca do $(basename "$b").)"
}

usun() {
    [ -d "$BAZA" ] || blad "nie znaleziono instalacji w $BAZA"
    echo "Zostaną usunięte pliki programu:"
    info "$BAZA"
    [ -f "$MANIFEST" ] && sed 's/^/    /' "$MANIFEST"
    echo "Zostają nietknięte: baza pieśni, ustawienia i biblioteki w katalogach domowych"
    info "(~/.local/share/LiberCanticorum, ~/.config/LiberCanticorum, bazy *.db)."
    pytaj "Odinstalować?" || { echo "Przerwano – nic nie zmieniono."; exit 0; }
    local f
    if [ -f "$MANIFEST" ]; then
        while IFS= read -r f; do
            case "$f" in "$BIN/$ID"|"$APPS/$ID.desktop"|"$IKONY"/*/apps/"$ID".png|"$IKONY"/scalable/apps/"$ID".svg) rm -f -- "$f" ;; esac
        done < "$MANIFEST"
    fi
    case "$BAZA" in */liber-canticorum|*/LiberCanticorum/aplikacja) rm -rf -- "$BAZA" ;; *) blad "nieoczekiwana ścieżka $BAZA" ;; esac
    odswiez_menu
    ok "Odinstalowano $NAZWA."
}

case "$AKCJA" in
    sprawdz)    sprawdz_system || true; sprawdz_instalacje ;;
    zaleznosci) zaleznosci ;;
    instaluj)   wymagaj_roota "$@"; instaluj ;;
    przywroc)   wymagaj_roota "$@"; przywroc ;;
    usun)       wymagaj_roota "$@"; usun ;;
esac
