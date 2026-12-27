# Martinez IPTV 1.2.0

Odtwarzacz IPTV dla Enigma2 z Pythonem 3 i opkg. Obsługuje własną listę M3U lub M3U8, program TV z XMLTV i XMLTV.GZ, picony oraz archiwum u dostawców obsługujących zgodne formaty catch-up. Pakiet nie zawiera listy kanałów ani danych dostępowych.

## Instalacja

1. W **Polish Channels Updater Martinez 1.9.0** otwórz **Moje wtyczki → Martinez IPTV**.
2. Przeczytaj opis wydania i potwierdź instalację. Po zakończeniu zrestartuj interfejs Enigma2.
3. Wejdź w **Wtyczki → Martinez IPTV** i wybierz własne źródło.

Możesz też [pobrać pakiet IPK](https://raw.githubusercontent.com/Marcinek831125/PolishChannelsUpdaterMartinez/main/iptv/enigma2-plugin-extensions-martineziptv_1.2.0_all.ipk), skopiować go do katalogu `/tmp` i wykonać na dekoderze polecenie

```sh
opkg install /tmp/enigma2-plugin-extensions-martineziptv_1.2.0_all.ipk
```

Po instalacji zrestartuj interfejs Enigma2. Wersje 1.1.0 i 1.1.1 można zaktualizować w menu **Niebieski → Sprawdź aktualizacje**.

## Lista i EPG

Wpisz adres listy pilotem albo wklej go w pierwszym wierszu pliku `/etc/enigma2/martinez-iptv.txt`. Drugi wiersz może zawierać własny adres EPG. Pusty drugi wiersz oznacza automatyczne wykrywanie. Plik przechowuj prywatnie. Możesz także wgrać listę do `/etc/enigma2/martinez.m3u`. Wybieraj zaufane źródła.

Picony są wyszukiwane lokalnie, w polu `tvg-logo` listy i w XMLTV. Archiwum wymaga nagrań udostępnianych przez operatora. Sam wpis w EPG nie gwarantuje obecności nagrania.

## Pilot

| Przycisk | Działanie |
| --- | --- |
| OK podczas oglądania | Otwiera pełną listę kanałów, EPG i opis audycji. Oglądany program pozostaje w prawym dolnym rogu na odbiornikach obsługujących skalowanie obrazu. |
| Góra i dół | Wybór kanału na liście. Ponowne OK przełącza na wskazany kanał. |
| EXIT na liście kanałów | Powrót do oglądania bez przełączenia kanału. |
| INFO podczas oglądania | Wyświetlenie lub ukrycie paska informacji. |
| Lewo lub prawo na liście głównej | Wczorajsza lub dzisiejsza ramówka. |
| Lewo lub prawo w EPG | Zmiana dnia. OK uruchamia dostępną emisję. |
| Żółty w menu | Szukanie kanału lub audycji. |
| Niebieski w menu | Ustawienia i sprawdzanie aktualizacji. |

Podgląd korzysta z głównego dekodera obrazu. Nie otwiera dodatkowej sesji IPTV. Przewijanie listy zmienia wyświetlaną ramówkę. OK na innej stacji przełącza kanał, a na oglądanej przywraca pełny ekran. W archiwum zielony przycisk przełącza na transmisję na żywo.

## Budowanie

W katalogu `iptv` uruchom `sh build.sh` na Linuksie z Pythonem 3, dpkg-deb i sha256sum. Skrypt tworzy IPK w podkatalogu `dist`. Plik `version.json` zawiera numer wydania, sumę SHA-256 opublikowanego pakietu i opis zmian.
