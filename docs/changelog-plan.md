# Plan wersjonowania aplikacji i banera nowości

> **Status:** wdrożone. To zapis decyzji z etapu planowania; aktualny opis jest w [README](../README.md#release-notes-and-versioning) i w [`frontend/AGENTS.md`](../frontend/AGENTS.md#release-notes-and-app-version).

## Proces wydań (decyzja: wariant A — ręcznie w PR)

Merge do `develop` wdraża produkcję, więc wpis i numer wersji trafiają do tego samego PR co zmiana. Nie ma automatu z commitów ani osobnego commita „release”.

1. **Źródło prawdy:** `frontend/src/app/core/changelog/releases.json` (najnowszy wpis na górze). Wpis: `version`, `date`, `title` i `highlights` (do 3) oraz `changes` (pełna lista), każde jako `{ "pl": "...", "en": "..." }`.
2. **`CHANGELOG.md` jest generowany** z tego pliku (`npm run generate-changelog`); nie edytuje się go ręcznie. Archiwum sprzed numeracji trafia do katalogu jednorazowo jako wpisy bez numeru.
3. **Kontrola w CI:** `npm run check-releases` (skrypt Node, bo frontend nie ma runnera testów) sprawdza unikalność i malejącą kolejność wersji, daty, komplet tekstów PL/EN, limit trzech wyróżnień oraz zgodność wygenerowanego `CHANGELOG.md` z katalogiem.
4. **Reguła dla agentów** (w `AGENTS.md`, krok „Workflow — before you finish a task”): PR ze zmianą widoczną dla użytkownika dodaje wpis i podnosi wersję: nowa funkcja to MINOR, poprawka to PATCH, zmiana łamiąca kompatybilność to MAJOR. PR czysto techniczny (refactor, testy, CI, docs, zależności) nie dodaje wpisu. Opisy mówią o efekcie dla użytkownika; poprawki bezpieczeństwa opisujemy ogólnie.
5. **Konflikt wersji:** gdy dwa PR-y podnoszą ten sam numer, drugi po rebase przenosi swój wpis na kolejny numer.

## Wydania i treść

1. Pierwsze wydanie z historią zmian otrzyma proponowaną wersję produktu `1.0.0`. Starsze funkcje pozostaną datowanym archiwum z `CHANGELOG.md`. Obecne numery w metadanych API i paczkach npm mają własne znaczenie.
2. W frontendzie dodać katalog wydań dołączany do kompilacji. Każdy wpis ma unikalną wersję, datę, tłumaczony tytuł, do trzech wyróżnionych zmian i pełną listę. Najnowszy wpis określa wersję widoczną w ustawieniach. Archiwum przenieść jednorazowo do tego katalogu jako datowane wpisy bez numerów. Jeśli zachowamy plik Markdown w repozytorium, generować go z tych samych danych.
3. Numer nadaje autor wydania. Nowa funkcja podnosi MINOR, poprawka PATCH, a zmiana łamiąca kompatybilność MAJOR. Wydanie zawiera krótkie opisy efektów dla użytkownika po polsku i angielsku. Zmiany czysto techniczne mogą trafić na produkcję bez podnoszenia wersji produktu i bez banera. Wpisy dotyczące bezpieczeństwa publikować wyłącznie w ogólnym brzmieniu.

## Zachowanie po aktualizacji

1. Przy pierwszym otwarciu aplikacji bez zapisanej wersji zapisać numer aktualnie uruchomionego frontendu jako punkt startowy. Pełna historia będzie od początku dostępna przez „Co nowego” w ustawieniach. Pierwsze wdrożenie mechanizmu ustali ten punkt również dla dotychczasowych użytkowników.
2. Po uruchomieniu nowszej wersji pokazać nad treścią niemodalny baner z numerem, datą i wyróżnieniami. „Zobacz zmiany” otworzy historię od ostatnio potwierdzonego wydania. „Zamknij” lub otwarcie historii potwierdza bieżącą wersję. Przy pominięciu kilku wydań pokazać jeden baner.
3. Potwierdzenie przechowywać w localStorage dla danej przeglądarki. Synchronizować zamknięcie między kartami, a po cofnięciu wdrożenia zachować najwyższy potwierdzony numer. Porównywać numery składowe wersji liczbowo. Niedostępny zapis ma pozwalać na zamknięcie banera przynajmniej do końca sesji w karcie.
4. W Angularze odczytać stan dopiero w przeglądarce po hydratacji. Obecny AppUpdateService nadal proponuje przeładowanie po pobraniu nowej wersji PWA. Baner opisuje funkcje dopiero po uruchomieniu nowego kodu. Treść dołączona do kompilacji działa również offline.
5. Baner ma działać na telefonie, z klawiatury i z czytnikiem ekranu. Nie przejmuje fokusu i nie zasłania formularza ani informacji o pracy offline.

## Przykład banera

Treść oparta na zmianach z 6 grudnia. Przy wydaniu nagłówek otrzyma numer wersji.

> **Co nowego w Todo?**
>
> Kliknij zadanie dwukrotnie, aby je edytować. Wszystkie preferencje znajdziesz teraz w oknie ustawień.
>
> **Zobacz zmiany** · **Zamknij**

## Sprawdzenie przed wydaniem

Na izolowanym stacku sprawdzić pierwszą wizytę, aktualizację o jedno i kilka wydań, zamknięcie i ponowne otwarcie strony, dwie karty, cofnięcie wersji, zablokowany localStorage i przełączanie PL/EN. Sprawdzić również przejście z 1.9.0 na 1.10.0. Dla PWA uruchomić dwie kolejne lokalne kompilacje produkcyjne na tym samym originie i sprawdzić kolejno propozycję przeładowania, baner i otwarcie historii bez internetu. W testach sprawdzać kompletność tłumaczeń, unikalność i kolejność wersji, lint i build frontendu oraz scenariusz użytkownika w Playwright.
