# Plan: maskotka zamiast przycisku „+”

## Kontekst
Przycisk dodawania zadania (FAB w prawym dolnym rogu listy) ma stać się żywą maskotką: obecny
przycisk „+” zostaje brzuchem, dostaje głowę z oczami, ręce i nogi. Docelowo skacze, tańczy
i przypomina o zadaniach. **Etap 1 (do wykonania teraz): dwa stany – `idle` i `joy`.**

Po akceptacji: nowa gałąź → zapis planu w `docs/mascot-plan.md` → implementacja etapu 1.

```
      .-----.
      | o o |      głowa z oczami (mruga)
      |  ‿  |
   \ .-------. /   ręce
    `|       |'
     |   +   |     dotychczasowy przycisk = brzuch (56 px, mobile 52 px)
     '-------'
       d   b       nogi
```

## Decyzje
- **Technika: CSS + SVG, bez nowych bibliotek** (wybór użytkownika; Rive odrzucone, bo pliku
  `.riv` nie da się stworzyć w kodzie). Interfejs komponentu pozwala później podmienić środek na Rive.
- **Idle: spokojne, z wybrykami** (wybór użytkownika).
- **Radość: po ukończeniu zadania** (wybór użytkownika).
- **Przełącznik „Maskotka” w menu użytkownika** (moja propozycja): domyślnie włączona; po
  wyłączeniu zostaje zwykły przycisk „+”. Ruch trwający stale obok listy powinien dać się
  zatrzymać (WCAG 2.2.2).

## Stany

| Stan | Ruch | Czas / krzywa |
| --- | --- | --- |
| `idle` – oddech | tułów i głowa lekko w górę i w dół | pętla 4 s, `ease-in-out` |
| `idle` – mruganie | `scaleY` oczu | krótki ruch w pętli 5 s |
| `idle` – wybryk | machnięcie ręką, mały podskok | pętla 14 s, ruch tylko w ostatnich ~1,2 s (same keyframes, bez timerów JS) |
| `joy` | przysiad → podskok, obie ręce w górę, nogi na boki, oczy „^ ^”, szerszy uśmiech | jednorazowo ~700 ms, sprężysta krzywa z obecnego FAB `cubic-bezier(0.34, 1.56, 0.64, 1)` |

Zasady ruchu: tylko `transform` i `opacity`, bez `filter`; ruchome warstwy to elementy HTML
(rysunek SVG w środku), każda z `transform-origin` w swoim stawie. Pole kliknięcia (`button`)
stoi w miejscu – skacze tylko zawartość.

## Zmiany

1. **Nowy `features/todos/components/todo-mascot/`** (`.ts`, `.html`, `.scss`)
   - OnPush; inputy `celebrationTick: number` i `enabled: boolean`; atrybut `data-state="idle|joy"`;
     całość `aria-hidden="true"`.
   - Wartość ticka zastana przy utworzeniu nie uruchamia radości (przycisk jest odtwarzany po
     zamknięciu dialogu, nie może świętować drugi raz).
   - Zmiana ticka: `joy`, po ~700 ms powrót do `idle`; kolejne ukończenie restartuje animację
     (warstwa kluczowana tickiem przez `@for … track`), timer czyszczony w `DestroyRef`.
   - Kolory wyłącznie z `--p-primary-*`, `--p-primary-contrast-color`, `--p-surface-*`;
     rozmiary i promienie z `_tokens.scss`.

2. **`todo-list.html` / `.scss`**
   - `<button class="fab">` zostaje bez zmian w zachowaniu: `#addButton` (używa go
     `#restoreFocus`), `aria-label` `TODOS.ADD_BUTTON`, tooltip, `disabled`, warunek `@if`,
     skrót `n`. Ikona `pi-plus` i wygląd tułowia przechodzą do komponentu.
   - Głowa i tułów są klikalne (kliknięcie w głowę nie może trafić w wiersz pod spodem);
     ręce i nogi mają `pointer-events: none`.
   - `bottom` przycisku podniesiony o wysokość nóg, `padding-bottom` w `.scrollable-area`
     z `6rem` na ok. `8.5rem`; na mobile sprawdzić safe area.
   - Hover tylko w `@media (hover: hover) and (pointer: fine)`; `focus-visible` obrysowuje tułów.
   - Wyłączony przycisk (offline bez sesji): maskotka przygaszona i bez ruchu.

3. **Sygnał radości – `todos/store/todo.store.ts`**
   - Nowy readonly sygnał `completedTick`, zwiększany w `toggleTodo()` gdy `!todo.completed`.
     Obejmuje checkbox, skrót `x`, paletę komend (`command-palette.service.ts`) i zmiany
     w kolejce offline. Reakcja jest optymistyczna (nie czeka na serwer).
   - Nie liczymy z `completedTodos().length` – zmienia się też przy ładowaniu i filtrach.

4. **Ustawienie**
   - `core/services/mascot.service.ts` na wzór `app-badge.service.ts` (sygnał + `localStorage`).
   - Przełącznik w `layout/auth-nav/components/user-profile/` obok ustawienia plakietki;
     `p-toggleswitch` stylować przez `class`.
   - i18n `NAV.MASCOT`, `NAV.MASCOT_HINT` w `en.json` i `pl.json`.

5. **Reduced motion**: bez ruchu ciała i kończyn (także `::before`/`::after`); w `joy` zmienia
   się tylko mina z łagodnym przejściem `opacity`.

6. **E2E i dokumentacja**
   - Test: po ukończeniu zadania maskotka ma `data-state="joy"` i wraca do `idle`;
     wyłączenie w ustawieniach zostawia działający przycisk „Add task”.
     Selektory w `e2e/pages/todos.page.ts`.
   - `README.md` (maskotka i ustawienie; liczba testów, jeśli ją podaje),
     nowe zrzuty w `public/screenshots/`.

## Później (poza etapem 1)
- `remind`: dymek i machanie, gdy są zadania na dziś lub zaległe (`dueStatus` z
  `todos/utils/due-date.util.ts`, zegar `now` z listy), z limitem częstotliwości i zamykaniem.
- `dance`: po ukończeniu ostatniego otwartego zadania.
- `sleep`: wieczorem lub offline.

## Kolejność i Git
1. `git switch -c feat/todo-mascot develop`
2. `docs(todos): add mascot design plan`
3. Commity `feat(todos): …` (komponent, sygnał, ustawienie), `test(e2e): …`, `docs(readme): …`.
4. PR do `develop` tylko po Twoim potwierdzeniu; merge = wdrożenie na produkcję.

## Weryfikacja
- `make lint-frontend`, `npm run format:check`, `ng build`, `npm run typecheck` w `e2e/`,
  `make test-e2e` (po zatrzymaniu stacku dev).
- W przeglądarce (`make dev`): jasny i ciemny motyw, zmiana koloru wiodącego, desktop i 360 px,
  ostatni wiersz listy nie jest zasłonięty, szybkie odhaczenie kilku zadań, zamknięcie dialogu
  (fokus wraca na maskotkę), emulacja `prefers-reduced-motion`.
- Wyczucie ruchu: obejrzeć w panelu Animations w DevTools przy 0,25× i dostroić wychylenia.
