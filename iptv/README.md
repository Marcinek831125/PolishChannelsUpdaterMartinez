# Martinez IPTV 1.2.1

Odtwarzacz IPTV dla Enigma2 z Pythonem 3 i opkg. Obsługuje własną listę M3U lub M3U8, program TV z XMLTV i XMLTV.GZ, picony oraz archiwum u dostawców obsługujących zgodne formaty catch-up. Pakiet nie zawiera listy kanałów ani danych dostępowych.

## Instalacja

1. W **[Polish Channels Updater Martinez 1.11.0](../enigma2-plugin-extensions-martinezupdater_1.11.0_all.ipk)** otwórz **Moje wtyczki → Martinez IPTV**.
2. Przeczytaj opis wydania i potwierdź instalację. Po zakończeniu zrestartuj interfejs Enigma2.
3. Wejdź w **Wtyczki → Martinez IPTV** i wybierz własne źródło.

Możesz też [pobrać pakiet IPK](https://raw.githubusercontent.com/Marcinek831125/PolishChannelsUpdaterMartinez/main/iptv/enigma2-plugin-extensions-martineziptv_1.2.1_all.ipk), skopiować go do katalogu `/tmp` i wykonać na dekoderze polecenie

```sh
opkg install /tmp/enigma2-plugin-extensions-martineziptv_1.2.1_all.ipk
```

Po instalacji zrestartuj interfejs Enigma2. Wersje 1.1.0, 1.1.1 i 1.2.0 można zaktualizować w menu **Niebieski → Sprawdź aktualizacje**.

## Lista i EPG

Wpisz adres listy pilotem albo wklej go w pierwszym wierszu pliku `/etc/enigma2/martinez-iptv.txt`. Drugi wiersz może zawierać własny adres EPG. Pusty drugi wiersz oznacza automatyczne wykrywanie. Plik przechowuj prywatnie. Możesz także wgrać listę do `/etc/enigma2/martinez.m3u`. Wybieraj zaufane źródła.

Picony są wyszukiwane lokalnie, w polu `tvg-logo` listy i w XMLTV. Archiwum wymaga nagrań udostępnianych przez operatora. Sam wpis w EPG nie gwarantuje obecności nagrania.

## Pasek EPG w wersji 1.2.1

Po włączeniu lub zmianie kanału przez 4,5 sekundy widać tytuł audycji, godziny emisji, czas do końca i krótki opis. Jeśli brakuje opisu, pasek pokazuje kolejną zaplanowaną audycję, o ile jest dostępna. Gdy w EPG nie ma bieżącego programu, pojawia się informacja o braku danych. W archiwum pasek pokazuje tytuł, datę, godziny emisji i dostępny opis wybranego nagrania.

## Pilot

| Przycisk | Działanie |
| --- | --- |
| OK podczas oglądania | Otwiera pełną listę kanałów, EPG i opis audycji. Oglądany program pozostaje w prawym dolnym rogu na odbiornikach obsługujących skalowanie obrazu. |
| Góra i dół podczas oglądania na żywo | Przełączenie kanału. |
| Góra i dół na liście | Wybór kanału na liście. Ponowne OK przełącza na wskazany kanał. |
| EXIT na liście kanałów | Powrót do oglądania bez przełączenia kanału. |
| INFO podczas oglądania | Pokazuje lub ukrywa pasek EPG. |
| Lewo lub prawo na liście głównej | Wczorajsza lub dzisiejsza ramówka. |
| Lewo lub prawo w EPG | Zmiana dnia. OK uruchamia dostępną emisję. |
| Żółty w menu | Szukanie kanału lub audycji. |
| Niebieski w menu | Ustawienia i sprawdzanie aktualizacji. |

Podgląd korzysta z głównego dekodera obrazu. Nie otwiera dodatkowej sesji IPTV. Przewijanie listy zmienia wyświetlaną ramówkę. OK na innej stacji przełącza kanał, a na oglądanej przywraca pełny ekran. W archiwum zielony przycisk przełącza na transmisję na żywo.

## Budowanie

W katalogu `iptv` uruchom `sh build.sh` na Linuksie z Pythonem 3, dpkg-deb i sha256sum. Skrypt tworzy IPK w podkatalogu `dist`. Plik `version.json` zawiera numer wydania, sumę SHA-256 opublikowanego pakietu i opis zmian.
