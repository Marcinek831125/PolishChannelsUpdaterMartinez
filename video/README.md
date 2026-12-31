# Martinez Video 1.0.0

Biblioteka multimediów dla Enigma2, przygotowana dla OpenPLi 10 na Zgemmie H7. Aplikacja korzysta z odtwarzacza dekodera i istniejących udziałów sieciowych.

## Instalacja i aktualizacja

W Polish Channels Updater Martinez 1.11.0 otwórz **Moje wtyczki → Martinez Video → OK**. Po instalacji zrestartuj interfejs Enigma2. Dostępny jest też [pakiet IPK](./enigma2-plugin-extensions-martinezvideo_1.0.0_all.ipk). Wersję testową można zaktualizować bez odinstalowywania. Kolejne wydania sprawdzisz przez **Ustawienia → Sprawdź aktualizacje**.

## Biblioteka

W ustawieniach wybierz Filmy, Bajki lub Prywatne. Zielony przycisk dodaje folder i potwierdza wybór w przeglądarce. Czerwony usuwa wybraną ścieżkę z listy. Używaj rozłącznych folderów. W bibliotece strzałki w bok zmieniają film, góra i dół przewijają strony, OK odtwarza, a zielony ponawia skanowanie.

Lokalne grafiki mogą mieć nazwę filmu z rozszerzeniem JPG lub PNG. Przy jednym filmie w folderze działają też poster.jpg i folder.jpg. Aby pobrać brakujące plakaty i opisy, ustaw miejsce zapisu na dysku lub NAS, wpisz własny klucz TMDB i użyj żółtego przycisku w Filmach albo Bajkach. Po potwierdzeniu do TMDB trafiają tytuły i lata wydań. Sekcja Prywatne pomija TMDB i nie ma blokady PIN.

## Kopia ustawień

Wskaż prywatny folder na USB lub NAS przy eksporcie i ten sam folder przy imporcie. Plik MartinezVideo-ustawienia.json zawiera ścieżki i jawny klucz TMDB, jeśli został wpisany. Okładki pozostają w oddzielnym katalogu. Nie udostępniaj kopii publicznie.

This product uses the TMDB API but is not endorsed or certified by TMDB. [TMDB](https://www.themoviedb.org/)
