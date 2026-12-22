# Viomi V8 • first installation for testers

[Polska instrukcja](#instalacja-po-polsku) · [Test report](#test-report) · [Rollback](#rollback)

Use an isolated Home Assistant **2026.12** test instance and one stock **viomi.vacuum.v8**, firmware **3.5.3_0017**. Back up HA first. This branch is a manual test candidate. Skip it on systems with the household adapter or another local poller for this robot. Keep the robot docked during setup.

The installer creates the integration files and a separate admin dashboard with **Robot**, **Maps**, and **Service** tabs. Setup sends no vacuum commands. The [optional bridge](OPERATIONS.md) enables room selection and separately gated map changes. Normal control buttons can move the robot.

## 1. Install the files

Download the [testers ZIP](https://github.com/petec999/viomi-v8-local-map-manager/archive/refs/heads/testers.zip) or clone the branch. Extract outside www. Use a Linux terminal with Python 3.10+ and write access to the actual HA configuration directory. For HA OS this can be a terminal add-on with /config mounted. For a container, substitute the host path mounted as /config. Use a filesystem with hard links. Run commands from the extracted root. For repeatability record the commit from GitHub and use that same checkout for both stages.

```sh
python3 build_candidate.py --self-test
python3 install.py --config /config
python3 install.py --config /config --apply
```

The first install command only lists missing files. The second publishes the standalone component and one public JavaScript asset. It checks readback, refuses conflicts and leaves configuration.yaml, .storage, archives and other integrations alone. Identical files are skipped. A failure during copying removes the files created by the current run. If a link or conflict is reported, inspect the target before proceeding. Never delete an existing integration just to make the check pass.

Restart **Home Assistant Core once** after installing new files. In Settings → Devices & services → Add integration, choose **Viomi V8 Local Map Manager**. Supply your robot's LAN address, its own 32-digit hexadecimal MiIO token and a name. The MiIO token belongs only in the HA integration form. Check that the vacuum and battery entities appear and have a plausible state. See [device preparation](HOME-ASSISTANT.md#1-prepare-the-device) if necessary. Robot SSH and cloud credentials are unnecessary for basic control.

## 2. Create and verify the dashboard

Use a private interactive terminal on a computer that can reach HA. Install the client in a separate environment, outside the HA Core Python environment. Use the same source revision as step 1. Use a trusted HTTPS origin with a valid certificate. For a local HTTP-only HA, forward a loopback port using a trusted SSH tunnel to a machine that can reach HA, or run the client on the HA host where 127.0.0.1 reaches Core. An isolated add-on container may have its own loopback.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'websockets==16.0'
.venv/bin/python panels.py --ha https://ha.example.org
.venv/bin/python panels.py --ha https://ha.example.org --apply
```

Replace the example origin in both commands. For a local tunnel use `http://127.0.0.1:8123`. Generate a temporary long-lived access token in the HA administrator profile under Security. Paste it at the hidden prompt only. Revoke it after verification. Never paste the robot token here. Do not send either token to the project.

The first run lists the selected vacuum and planned changes. The second uses the HA WebSocket API to discover entities, register the map module, create a storage dashboard and verify the saved configuration. This requires HA-managed resources in storage mode. For YAML resources follow the [manual map card guide](NATIVE-CARD.md). No direct storage edits.

- Open **/viomi-v8/robot** at your HA origin. Reload the browser after the first resource registration. Bookmark the page. The default dashboard and sidebar stay unchanged. For a sidebar shortcut add `--sidebar` to both commands before creation.
- For multiple robots specify the actual entity and a distinct path, e.g. `--vacuum vacuum.my_robot --path viomi-second`. The dashboard binds to the matching config entry and device. An identical rerun creates nothing. An edited dashboard is protected. Choose another path for a separate installation.
- **Robot** shows status, battery, charging, time and area. Start, pause, stop and return to dock require confirmation. Test movement only under supervision in a clear area.
- **Maps** shows the saved floor selector, selected snapshot and most recent capture. Empty maps are expected on a new install. For real data use the [capture guide](HOME-ASSISTANT.md), [archive import](NATIVE-FLOORS.md) and optional [refresh](NATIVE-REFRESH.md). Only use your own authorized access. Keep captures and keys outside www and Git.
- **Service** shows accessory hours, firmware and error details. Optional disabled sensors are omitted. Missing battery, archive images or selector entries stop creation. Enable them and retry.

## Instalacja po polsku

1. Zrób kopię HA. Użyj osobnej instalacji testowej HA 2026.12. Sprawdź model i firmware podane wyżej. Nie uruchamiaj drugiej integracji odpytującej tego samego robota.
2. Pobierz [ZIP gałęzi testers](https://github.com/petec999/viomi-v8-local-map-manager/archive/refs/heads/testers.zip). Rozpakuj poza katalogiem www. W terminalu z dostępem do katalogu konfiguracyjnego HA wykonaj trzy komendy z punktu 1. Sprawdź plan przed użyciem `--apply`. Instalator wymaga Linuksa, Pythona 3.10+ i obsługi dowiązań twardych.
3. Uruchom ponownie HA Core. W Ustawienia → Urządzenia i usługi → Dodaj integrację wybierz **Viomi V8 Local Map Manager**. Wpisz lokalny adres i token MiIO swojego robota. Sprawdź, czy HA pokazuje stan i poziom baterii.
4. Na komputerze z dostępem do HA użyj komend z punktu 2. Zastąp przykładowy adres własnym adresem HTTPS albo użyj lokalnego tunelu i `http://127.0.0.1:8123`. Przygotuj osobny token administratora HA w profilu użytkownika, w sekcji Bezpieczeństwo. Wklej go tylko w ukrytym polu terminala. Po weryfikacji unieważnij token. Dla kilku robotów dodaj `--vacuum vacuum.twoj_robot` i odrębną ścieżkę `--path viomi-drugi`.
5. Otwórz **/viomi-v8/robot** pod adresem swojego HA i odśwież przeglądarkę. Panel jest dostępny dla administratora. Górne zakładki obejmują sterowanie, archiwa map oraz diagnostykę. Opcja `--sidebar` dodaje skrót z lewej. Bez niej zachowasz dotychczasowe menu. Po świeżej instalacji mapy pojawią się dopiero po imporcie własnych danych. Wybór piętra zmienia podgląd bez wgrywania mapy do robota.
6. Powtórz wykonanie z identycznymi opcjami. Oba pola tworzenia powinny mieć wartość false. Jeśli przerwano połączenie, najpierw sprawdź stan w HA. Przy wycofaniu usuń wyłącznie utworzony panel, nieużywany zasób, wpis testowej integracji i jej własne pliki. Szczegóły poniżej.

7. [Sprzątanie pokoi i zmiana mapy](OPERATIONS.md#po-polsku) wymagają osobnego mostka. Zapis mapy restartuje robota.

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

A rejected creation or save triggers cleanup of new objects from this run only. A timeout or failed readback has an uncertain outcome. Inspect Settings → Dashboards and Resources before retrying. Never delete an unrelated item. Remove only your test dashboard. Remove the module registration only if it was added for this trial and no other board uses it. Remove the test config entry through Devices & services. With Core stopped remove only the newly installed files listed by the plan under `custom_components/viomi_v8_local` and `www/viomi-native-map-card.js`. Start Core again. Keep private archives separately. Restore the HA backup if needed.
