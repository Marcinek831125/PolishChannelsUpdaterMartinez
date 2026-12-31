# Polish Channels Updater Martinez 1.10.0

Aktualizator polskiej listy kanałów Enigma2. Otwórz **Wtyczka → OK**, potwierdź aktualizację i zrestartuj GUI. Dostępny jest też [pakiet IPK](./enigma2-plugin-extensions-martinezupdater_1.10.0_all.ipk).

## Skiny → Martinez Aurora – OpenPLi / OpenATV

Pozycja pod **Moje wtyczki**. Naciśnij OK, wybierz **Włącz lub odśwież**, potwierdź i zrestartuj GUI. W tym samym menu możesz usunąć pasek. Wyłącz go przed odinstalowaniem wtyczki lub zmianą rozdzielczości interfejsu.

Aurora zastępuje tylko InfoBar. Pokazuje numer i nazwę kanału, lokalny picon, bieżącą i następną audycję, postęp, czas, rozdzielczość i SNR. Dostępność informacji zależy od sygnału, EPG i konfiguracji odbiornika. Menu i lista kanałów zachowują dotychczasowy wygląd.

Wersja dla interfejsów 1280×720 i 1920×1080. Wykorzystuje plik skin_user_NAZWA.xml w /etc/enigma2, a przy zagnieżdżonej ścieżce skórki skin_user.xml. Istniejące własne ustawienia użytkownika mogą uniemożliwić włączenie paska. W razie problemu z uruchomieniem GUI przenieś poza /etc/enigma2 tylko utworzony plik XML zaczynający się od `<!-- Martinez Aurora v1` i zrestartuj GUI. Testy lokalne z symulacją Enigma2, bez testu sprzętowego.

## Moje wtyczki

Tutaj zainstalujesz lub zaktualizujesz [Martinez IPTV](iptv/). Potrzebujesz własnej listy IPTV. Usunięto powtórzony wpis Polish Channels. Aktualizacja wtyczki nie zmienia listy satelitarnej.
