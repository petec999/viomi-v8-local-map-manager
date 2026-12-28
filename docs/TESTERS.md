# Viomi V8 • manual installation and test checklist

**[Marketplace · PL / EN](MARKETPLACE.md)** — The automatic dashboard is included. Use the manual installation instructions below only for a separate installation.

**[Instalacja po polsku](#instalacja-po-polsku)** · [Mapy i pokoje](OPERATIONS.md#po-polsku) · [Raport testera](#raport-testera) · [Test report](#test-report) · [Rollback](#rollback)

Use Home Assistant **2026.12 or newer** and stock **viomi.vacuum.v8**, firmware **3.5.3_0017**. Back up HA first. This is the alternative manual installation route. If another local integration controls the same robot, disable it first. The installer refuses conflicting files and an existing legacy component; use the documented migration/rollback procedure. Keep the robot docked during setup. **For this manual storage dashboard, uncheck Create the three-tab dashboard** in the integration form. Never run both routes together.

`install.py` installs the component and card module. After HA setup, `panels.py` creates a separate admin dashboard with **Robot**, **Maps**, and **Service** tabs. Setup sends no vacuum commands. The [optional bridge](OPERATIONS.md) enables room selection and separately gated map changes. Normal control buttons can move the robot.

## 1. Install the files

Download the [0.2.0 ZIP](https://github.com/petec999/viomi-v8-local-map-manager/archive/refs/tags/0.2.0.zip) or check out the 0.2.0 tag. Extract outside www. Use a Linux terminal with Python 3.10+ and write access to the actual HA configuration directory. For HA OS this can be a terminal add-on with /config mounted. For a container, substitute the host path mounted as /config. Use a filesystem with hard links. Run commands from the extracted root. For repeatability record the commit from GitHub and use that same checkout for both stages.

```sh
python3 build_candidate.py --self-test
python3 install.py --config /config
```

Review and keep the list of missing files. Only then run the write step and check the new plan.

```sh
python3 install.py --config /config --apply
python3 install.py --config /config
```

Expect `Installed and verified` followed by `Plan only 0 new files`. The write step publishes the standalone component and one public JavaScript asset. It checks readback, refuses conflicts and leaves configuration.yaml, .storage, archives and other integrations alone. Identical files are skipped. A failure during copying removes the files created by the current run. If a link or conflict is reported, inspect the target before proceeding. Never delete an existing integration just to make the check pass.

Restart **Home Assistant Core once** after installing new files. In Settings → Devices & services → Add integration, choose **Viomi V8 Local Map Manager**. Supply your robot's LAN address, its own 32-digit hexadecimal MiIO token and a name. The MiIO token belongs only in the HA integration form. Check that the vacuum and battery entities appear and have a plausible state. See [device preparation](HOME-ASSISTANT.md#1-prepare-the-device) if necessary. Robot SSH and cloud credentials are unnecessary for basic control.

## 2. Create and verify the dashboard

Use a private interactive terminal on a computer that can reach HA. Install the client in a separate environment, outside the HA Core Python environment. Use the same source revision as step 1. Use a trusted HTTPS origin with a valid certificate. For a local HTTP-only HA, forward a loopback port using a trusted SSH tunnel to a machine that can reach HA, or run the client on the HA host where 127.0.0.1 reaches Core. An isolated add-on container may have its own loopback.

Replace the example origin in all three panels.py commands. For a local tunnel use `http://127.0.0.1:8123`. Generate a temporary long-lived access token in the HA administrator profile under Security. Paste it at the hidden prompt only. Revoke it after verification. Never paste the robot token here. Do not send either token to the project.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'websockets==16.0'
.venv/bin/python panels.py --ha https://ha.example.org
```

Review `vacuum` and `open` before proceeding. Use the same options for the write and the final dry run.

```sh
.venv/bin/python panels.py --ha https://ha.example.org --apply
.venv/bin/python panels.py --ha https://ha.example.org
```

The first run lists the selected vacuum and planned changes. The second uses the HA WebSocket API to discover entities, register the map module, create a storage dashboard and verify the saved configuration. This requires HA-managed resources in storage mode. For YAML resources follow the [manual map card guide](NATIVE-CARD.md). The final plan should show `create_dashboard` and `register_module` both false. Keep edited boards and resolve conflicts through the UI. Never edit .storage directly.

- Open **/viomi-v8/robot** at your HA origin. Reload the browser after the first resource registration. Bookmark the page. The default dashboard and sidebar stay unchanged. For a sidebar shortcut add `--sidebar` to all panel commands from the start.
- For multiple robots specify the actual entity and a distinct path, e.g. `--vacuum vacuum.my_robot --path viomi-second`. The dashboard binds to the matching config entry and device. An identical rerun creates nothing. An edited dashboard is protected. Choose another path for a separate installation.
- **Robot** shows status, battery, charging, time and area. Start, pause, stop and return to dock require confirmation. Test movement only under supervision in a clear area.
- **Maps** includes [supervised operations](OPERATIONS.md) and shows the saved floor selector, selected snapshot and most recent capture. Empty maps are expected on a new install. For real data use the [capture guide](HOME-ASSISTANT.md), [archive import](NATIVE-FLOORS.md) and optional [refresh](NATIVE-REFRESH.md). Only use your own authorized access. Keep captures and keys outside www and Git.
- **Service** shows accessory hours, firmware and error details. Optional disabled sensors are omitted. Missing battery, archive images or selector entries stop creation. Enable them and retry.

## Instalacja po polsku

**Viomi V8 · tag `0.2.0` · pakiet `0.2.0` · integracja `0.2.0`**

Zacznij z robotem w stacji. Pierwszą część można ukończyć bez jazdy i bez dostępu SSH do odkurzacza. Na koniec uzyskasz osobny panel administratora z trzema górnymi zakładkami. Istniejący pulpit HA i jego zakładki pozostaną bez zmian.

| Cel | Czego potrzebujesz | Gdzie zakończyć |
| --- | --- | --- |
| Stan, bateria, sterowanie, diagnostyka | Token MiIO robota, dostęp do plików HA i konto administratora | [Kontrola panelu](#4-kontrola-panelu) |
| Kolorowa mapa i archiwa | Własny zapis mapy lub uprawniony dostęp SSH do robota do wykonania kopii | [Import mapy](OPERATIONS.md#2-zapis-i-import-mapy) |
| Sprzątanie wybranych pokoi | Lokalny mostek, zgodna mapa w robocie i potwierdzone numery pokoi | [Test pokoi](OPERATIONS.md#4-test-pokoi) |
| Zmiana kondygnacji | Dwie różne mapy tego robota, dostęp serwisowy i możliwość odzyskania urządzenia | [Test zmiany mapy](OPERATIONS.md#5-test-zmiany-mapy) |

### 1. Przygotowanie

Użyj **Home Assistant 2026.12 lub nowszego** i robota **`viomi.vacuum.v8`** z fabrycznym oprogramowaniem **`3.5.3_0017`**. Zrób kopię HA. Jeżeli w katalogu jest już `custom_components/xiaomi_viomi`, instalator odmówi zapisu. Jeżeli inna integracja odpytuje tego samego robota, wyłącz ją przed konfiguracją. Zachowaj kopię na potrzeby migracji i wycofania zmian.

1. Pobierz [ZIP wydania 0.2.0](https://github.com/petec999/viomi-v8-local-map-manager/archive/refs/tags/0.2.0.zip). Zanotuj identyfikator commitu z [GitHuba](https://github.com/petec999/viomi-v8-local-map-manager/releases/tag/0.2.0). Używaj tej samej kopii w obu terminalach.
2. Rozpakuj ZIP poza `www`. Wszystkie komendy uruchamiaj z katalogu, w którym leżą `install.py`, `panels.py` i `candidate-manifest.json`. Przy instalacji z Git skorzystaj z [instrukcji pobrania](USER-GUIDE.md#2-get-a-verified-candidate).
3. Przygotuj dane według tabeli. Nie wklejaj ich do zgłoszeń, kodu ani plików pulpitu.

| Dane | Zastosowanie |
| --- | --- |
| Adres IPv4 robota i jego lokalny token MiIO, 32 znaki szesnastkowe | Formularz dodawania integracji. Jeżeli brakuje tokenu, sprawdź [przygotowanie urządzenia](HOME-ASSISTANT.md#1-prepare-the-device). |
| Adres HA i tymczasowy token dostępu administratora HA | Wyłącznie konfiguracja pulpitu. Skrypt zapyta o token w ukrytym polu. |
| Klucz SSH i sprawdzony plik `known_hosts` | Opcjonalne wykonanie kopii i praca mostka. Klucz prywatny zostaje na zaufanym hoście. |

### 2. Integracja

**Terminal A** musi widzieć katalog konfiguracyjny HA z plikiem `configuration.yaml`. W HA OS może to być terminal dodatku z dostępem do `/config`. W HA Container na hoście podstaw katalog zamontowany w kontenerze jako `/config`. Wymagany jest Linux, Python od 3.10, prawo zapisu i obsługa dowiązań twardych.

Najpierw sprawdź pakiet i wyświetl plan.

```sh
CFG=/config
python3 build_candidate.py --self-test
python3 install.py --config "$CFG"
```

Oczekuj `PASS`, a następnie `Plan only` i listy plików. Powinny dotyczyć wyłącznie `custom_components/viomi_v8_local/` i `www/viomi-native-map-card.js`. Zachowaj listę do wycofania instalacji. Przy błędzie sumy kontrolnej pobierz cały pakiet ponownie. Nie poprawiaj ręcznie manifestu.

Jeśli plan się zgadza, wykonaj w tym samym terminalu kolejno zapis i kontrolę.

```sh
python3 install.py --config "$CFG" --apply
python3 install.py --config "$CFG"
```

Oczekuj `Installed and verified` i `Plan only 0 new files`. Instalator pomija identyczne pliki i zatrzymuje się przy konflikcie. Nie edytuje `configuration.yaml` ani `.storage`.

1. Po pierwszym skopiowaniu plików zrestartuj raz **HA Core** przez Ustawienia → System. Robot pozostaje w stacji.
2. Wybierz **Ustawienia → Urządzenia i usługi → Dodaj integrację → Viomi V8 Local Map Manager**.
3. Podaj stały adres IPv4 robota, token MiIO i nazwę. **W tej ręcznej ścieżce odznacz Utwórz panel z trzema zakładkami** przed zatwierdzeniem. Pulpit utworzy skrypt w następnym kroku. Przy późniejszej konfiguracji mostka użyj dokładnie tego adresu.
4. Na stronie urządzenia sprawdź stan i baterię. Zapisz identyfikator encji `vacuum.…`. Przy starcie w stacji oczekuj `docked` i `charging: on`. Porównaj stan z rzeczywistym położeniem robota.

### 3. Utworzenie panelu

**Terminal B** może być na innym komputerze. Potrzebuje interaktywnej konsoli, Pythona z `venv` i połączenia z HA. Nie instaluj pakietów w środowisku Pythona używanym przez HA Core.

W profilu administratora HA przejdź do **Bezpieczeństwo → Długoterminowe tokeny dostępu**. Wygeneruj osobny token na czas tworzenia i kontroli pulpitu. Zastąp `https://ha.example.org` własnym adresem bez ścieżki, parametrów i danych logowania. Przy HTTP użyj `http://127.0.0.1:8123` tylko tam, gdzie adres lokalny prowadzi do Core lub zaufanego tunelu. Skrypt odrzuca zwykły adres HTTP w sieci LAN. W dodatku HA adres lokalny może wskazywać sam dodatek.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'websockets==16.0'
.venv/bin/python panels.py --ha https://ha.example.org
```

Sprawdź pole `vacuum` i adres `open`. Przy pierwszej instalacji bez wcześniejszego modułu typowy wynik wygląda tak.

```text
Plan only {"vacuum": "vacuum.example", "open": "/viomi-v8/robot", "create_dashboard": true, "register_module": true}
```

- Przy kilku odkurzaczach do każdej komendy `panels.py` dodaj np. `--vacuum vacuum.twoj_robot --path viomi-drugi`. Ścieżka musi zawierać łącznik.
- Domyślnie panel nie pojawia się w lewym menu. Jeżeli chcesz tam skrót, dopisz `--sidebar` już przy planowaniu i zachowaj tę opcję w następnych wywołaniach.
- Automatyczne utworzenie wymaga zasobów zarządzanych w HA w trybie `storage`. Dla YAML skorzystaj z [ręcznej konfiguracji kart](NATIVE-CARD.md#manual-operations-card).

Po potwierdzeniu właściwej encji i adresu wykonaj zapis. Potem ponownie wyświetl plan, zachowując te same opcje.

```sh
.venv/bin/python panels.py --ha https://ha.example.org --apply
.venv/bin/python panels.py --ha https://ha.example.org
```

Pierwszy wynik `Verified` opisuje wykonany plan. Dopiero drugi powinien pokazać `create_dashboard: false` i `register_module: false`. Unieważnij tymczasowy token administratora po kontroli. Panel działa w zalogowanej sesji HA.

### 4. Kontrola panelu

Jako administrator otwórz na swoim serwerze ścieżkę z pola `open`. Domyślnie będzie to `/viomi-v8/robot`. Odśwież przeglądarkę po pierwszej rejestracji modułu. Dodaj stronę do zakładek.

| Zakładka | Co sprawdzić bez uruchamiania sprzątania |
| --- | --- |
| **Robot** | Porównaj stan, baterię i ładowanie. Dotknij Start i wybierz **Anuluj**. Robot powinien pozostać na miejscu. |
| **Maps** | Sprawdź obecność karty operacji i listy zapisanych map. Po świeżej instalacji `(none)` i brak obrazów są prawidłowe. Obraz wybranej mapy oraz ostatni zrzut mają osobne źródła. |
| **Service** | Sprawdź wersję firmware, status błędów i dostępne liczniki materiałów eksploatacyjnych. Panel pomija wyłączone czujniki opcjonalne. |

Tu można zakończyć instalację podstawową. Dalsze kroki znajdziesz w [instrukcji map i pokoi](OPERATIONS.md#po-polsku).

### 5. Problemy i wycofanie

| Objaw | Co sprawdzić |
| --- | --- |
| `Expected an HA configuration directory` | W terminalu A znajdź katalog z faktycznym `configuration.yaml` i ustaw `CFG`. |
| `Conflict, no overwrite` lub `Unrecognized installation` | Zabezpiecz istniejące pliki. To instalator pierwszego wdrożenia. Przy aktualizacji użyj [procedury wymiany całego komponentu](HOME-ASSISTANT.md#2-install-the-standalone-ha-component). |
| Brak integracji po restarcie | Sprawdź ścieżkę `custom_components/viomi_v8_local/manifest.json`, wersję Core oraz dziennik ładowania integracji. |
| `Expected one enabled Viomi` | Sprawdź wpis integracji i rzeczywistą encję. Podaj `--vacuum`, gdy dostępnych jest kilka robotów. |
| `Missing or disabled map, selector or battery entities` | Włącz obie encje obrazu, wybór kondygnacji i czujnik baterii przypisane do tego samego urządzenia. Obrazy mogą nie mieć jeszcze zawartości. |
| `Dashboard conflict` | Porównaj ścieżkę, ustawienie skrótu i zmiany w kartach. Zachowaj własne poprawki. Nowej ścieżki użyj tylko dla świadomie tworzonego drugiego panelu. |
| `Conflicting map card resource` lub brak karty | Sprawdź, czy istnieje dokładnie jeden moduł `/local/viomi-native-map-card.js?v=0.2.0` i plik z tego samego pakietu. Odśwież pamięć przeglądarki. |
| Utrata połączenia po `--apply` | Najpierw obejrzyj pulpity i zasoby HA. Uruchom sam plan. Nie zakładaj, że zapis się nie wykonał. |

**Wycofanie** zacznij od sprawdzenia, czy mostek jest bezczynny. Jeżeli istnieje `pending.json`, najpierw przejdź do [odzyskiwania mapy](OPERATIONS.md#6-odzyskiwanie). Zatrzymaj bezczynny mostek. Usuń tylko pulpit utworzony przez instalator i wyłącznie nieużywany moduł dodany podczas instalacji. Usuń wpis tej integracji w HA. Po zatrzymaniu Core usuń tylko nowe pliki zapisane w pierwszym planie, zachowaj prywatne archiwa, uruchom Core i sprawdź pozostałe pulpity. Kopia HA nie cofa zapisu w robocie.

### Kontrola prywatności i pozycji w 0.2.0

1. Po odświeżeniu stanu sprawdź, czy atrybuty odkurzacza nie zawierają `device_mac`. W identyfikacji sprzętu HA nadal używa rejestru urządzeń. Podczas aktualizacji nie usuwaj wpisu integracji.
2. Przy najbliższym zwykłym sprzątaniu odnotuj, czy pierwsza pozycja jest wiarygodna. Jeśli pierwszy poprawny odczyt to dokładnie `(0, 0)`, integracja poczeka na następny. Przejście ze sprzątania do powrotu nie uruchamia filtra ponownie. Nie wymuszaj dodatkowego przejazdu.
3. Do zgłoszenia wystarczy wynik i wersja. Nie wysyłaj stanów, map ani współrzędnych. Stare eksporty i kopie zapasowe mogą zawierać adres MAC.

## Raport testera

Do zgłoszenia skopiuj tylko poniższe pola. Oznacz każdy punkt jako **OK**, **BŁĄD** lub **POMINIĘTO**. Przy błędzie wpisz pierwszy krok, w którym wynik odbiegł od oczekiwanego, i krótki komunikat po usunięciu danych prywatnych. Nie wywołuj celowo awarii ani przerwy zasilania.

| Pole | Wynik |
| --- | --- |
| Gałąź, commit, wersja integracji | |
| Typ instalacji i wersja HA, model i firmware robota | |
| Kopiowanie plików i ponowny plan bez zmian | |
| Trzy zakładki, brak duplikatów, anulowanie Start | |
| Odczyt archiwum, zgodność z robotem, właściwe numery pokoi | |
| Przejście na drugą mapę i osobno powrót bez jazdy | |
| Sprzątanie jednego pokoju, rzeczywisty przebieg i zakończenie | |
| Czy pozostał oczekujący dziennik, czy potrzebne było odzyskiwanie | |
| Pierwsza rozbieżność, oczekiwany i rzeczywisty wynik | |

Nie załączaj tokenów, kluczy, adresów IP ani MAC, nazw pokoi, map, zdjęć domu, konfiguracji HA, dziennika transakcji ani pełnych logów. Do odtwarzania błędu użyj danych syntetycznych.

## Test report

Record the branch and commit, HA version and installation type, robot model and firmware. Give PASS, FAIL or SKIP for each item. Include a short sanitized error and expected result for failures.

- [ ] Manifest verification, file plan and readback
- [ ] Config flow, telemetry, absence of duplicate entities
- [ ] Three tabs and unchanged existing dashboards
- [ ] Button confirmation cancelled without movement
- [ ] Empty archive and optional private snapshot display
- [ ] Service values, reload and repeat installation without duplicates
- [ ] Optional bridge, room ID check, cancellation, supervised single room and separate map round trip
- [ ] Removal or restore from backup

Do not attach full logs, HA exports, tokens, MAC addresses, IPs, room names, maps, keys or camera images. Use synthetic data when reproducing issues.

## Rollback

Before uninstalling, resolve any [pending transfer](OPERATIONS.md#recovery) and stop the idle bridge. A rejected creation or save triggers cleanup of new objects from this run only. A timeout or failed readback has an uncertain outcome. Inspect Settings → Dashboards and Resources before retrying. Never delete an unrelated item. Remove only the dashboard created by this installation. Remove the module registration only if it was added by this installation and no other board uses it. Remove the integration config entry through Devices & services. With Core stopped remove only the newly installed files listed by the plan under `custom_components/viomi_v8_local` and `www/viomi-native-map-card.js`. Start Core again. Keep private archives separately. Restore the HA backup if needed.
