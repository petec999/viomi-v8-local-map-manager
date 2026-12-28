# Viomi V8 Local Map Manager · 0.2.0

> **Wydanie 0.2.0.** Do czasu przyjęcia do domyślnego katalogu HACS dodaj repozytorium ręcznie. Alternatywnie [instalacja ręczna](TESTERS.md#instalacja-po-polsku). Nie łącz obu metod.
>
> **Release 0.2.0.** Until accepted into the default HACS catalog, add the custom repository. Alternatively, use the [manual route](TESTERS.md). Choose one installation method.

[Otwórz Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=petec999&repository=viomi-v8-local-map-manager&category=integration) · [Dodaj integrację po instalacji](https://my.home-assistant.io/redirect/config_flow_start/?domain=viomi_v8_local) · [English](#english) · [Zgłoś wynik](https://github.com/petec999/viomi-v8-local-map-manager/issues/new?template=viomi-beta.yml)

## Instalacja

Wydanie standardowe; niezależna weryfikacja sprzętowa nadal oczekuje na wykonanie. Wymaga **Home Assistant od 2026.12.0**, konta administratora, własnego **Viomi V8** (`viomi.vacuum.v8`, firmware `3.5.3_0017`), adresu IPv4 i lokalnego tokenu MiIO robota. Pulpit i sterowanie podstawowe działają bez terminala, kluczy SSH i osobnego tokenu administratora HA. Przygotowanie tokenu MiIO może wymagać dodatkowych kroków. [Przygotowanie urządzenia](HOME-ASSISTANT.md#1-prepare-the-device).

Zrób kopię HA. Na czas konfiguracji pozostaw robota w stacji. Użyj testowego HA bez drugiej integracji odpytującej ten sam odkurzacz. Nie instaluj tego pakietu na ręcznie zainstalowanym komponencie lub działającej konfiguracji domowej.

1. Kliknij [Otwórz Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=petec999&repository=viomi-v8-local-map-manager&category=integration). Jeżeli link nie otworzy Twojego HA, wejdź w **Ustawienia → Marketplace → Dodaj z linku**.
2. Połącz konto GitHub, jeśli HA o to poprosi. Podaj `petec999/viomi-v8-local-map-manager`. W razie pytania wybierz typ **Integracja**. Dodajesz własne repozytorium. Do czasu przyjęcia do katalogu dodaj repozytorium jako niestandardowe w HACS. W HACS wybierz Integrations → menu → Custom repositories.
3. Na stronie repozytorium zainstaluj **`0.2.0`**. Nie trzeba włączać wydań przedpremierowych. Jeśli widzisz jedynie starszą wersję lub inną gałąź, zatrzymaj się i sprawdź [wydania na GitHubie](https://github.com/petec999/viomi-v8-local-map-manager/releases). Zatwierdź instalację po przeczytaniu ostrzeżenia HA.
4. Wybierz [Dodaj Viomi](https://my.home-assistant.io/redirect/config_flow_start/?domain=viomi_v8_local) lub **Ustawienia → Urządzenia i usługi → Dodaj integrację → Viomi V8 Local Map Manager**. Wykonaj restart Core, jeżeli HA go wymaga.
5. Podaj adres IPv4 robota, token MiIO (32 znaki szesnastkowe) i nazwę. Pozostaw zaznaczone **Utwórz panel z trzema zakładkami**. Opcja skrótu w menu bocznym jest domyślnie wyłączona. Włącz ją, jeśli chcesz mieć bezpośredni skrót, szczególnie przy kilku odkurzaczach.
6. Zalogowany jako administrator otwórz na swoim HA ścieżkę **`/viomi-v8/robot`**. Jeśli adres jest zajęty, integracja dodaje do `viomi-v8-` ostatnie 10 znaków identyfikatora wpisu zapisane małymi literami. Odszukaj pulpit w ustawieniach pulpitów lub skorzystaj z wybranego skrótu. Po pierwszej instalacji odśwież przeglądarkę.

| Zakładka | Pierwsza kontrola |
| --- | --- |
| Robot | Porównaj stan i baterię z robotem w stacji. Wybierz Start i anuluj. Robot ma pozostać na miejscu. |
| Maps | Sprawdź listę zapisanych map i kartę operacji. Po świeżej instalacji pusta lista i brak obrazów są prawidłowe. |
| Service | Sprawdź wersję firmware, kod błędu i liczniki. |

Pulpit powstaje w pamięci HA przy ładowaniu wpisu. Integracja odtwarza go po restarcie i usuwa przy wyładowaniu. Układ jest generowany z aktualnych identyfikatorów encji. Nie podmieniamy pulpitów użytkownika. Jeśli zależy Ci na edytowalnym pulpicie, użyj osobnej [ścieżki ręcznej](TESTERS.md#instalacja-po-polsku) na czystej instalacji. W trybie Marketplace nie uruchamiaj `install.py` ani `panels.py` i nie dodawaj ręcznie zasobu JavaScript.

## Aktualizacja z beta.2 lub starszych wersji

W 0.2.0 adres MAC znika z nowych atrybutów odkurzacza. Po aktualizacji sprawdź w **Narzędzia deweloperskie → Stany**, czy po odświeżeniu encji nie ma pola `device_mac`. Nazwa encji i przypisanie do urządzenia pozostają bez zmian. Starsze wpisy historii, kopie zapasowe, rejestr urządzeń i prywatne archiwa mogą nadal zawierać adres. Nie udostępniaj ich publicznie.

Jeśli korzystasz z narzędzi do map, zaktualizuj również te skrypty do 0.2.0. Starsze skrypty oczekują pola `device_mac`. Nowe sprawdzają przypisanie encji przez uwierzytelniony odczyt szablonu HA. Brak uprawnień lub niejednoznaczny wpis zatrzymuje operację. Nie usuwaj zabezpieczeń ani nie dopisuj MAC do stanu encji.

## Co wymaga dodatkowej konfiguracji

Marketplace dostarcza integrację, obie karty i automatyczny pulpit. Narzędzia do archiwizacji i lokalny mostek są opcjonalne i uruchamia się je osobno. Pobierz **Source code (zip)** dla [wersji 0.2.0](https://github.com/petec999/viomi-v8-local-map-manager/releases) do prywatnego katalogu poza `www` i przejdź wprost do [przygotowania map i mostka](OPERATIONS.md#po-polsku). Nie instaluj integracji drugi raz.

- Do sprzątania pokoi potrzebujesz sprawdzonej mapy, potwierdzonych numerów pokoi i działającego mostka.
- Transfer jest domyślnie wyłączony. Wymaga dwóch różnych map tego samego robota. Zapis zmienia pliki i restartuje robota dwukrotnie. Przed jazdą przetestuj oba kierunki pod nadzorem. Zmiana plików po sprzątaniu może uniemożliwić ponowne dopasowanie.
- Przy nieznanym wyniku nie powtarzaj zapisu. Sprawdź [odzyskiwanie](OPERATIONS.md#6-odzyskiwanie).

## Problemy i wycofanie

- **Brak panelu.** Sprawdź wersję, konto administratora i opcję pulpitu w konfiguracji. W starszych wpisach brak tej opcji zachowuje dotychczasowe zachowanie. Przy konflikcie obu adresów HA zapisze ostrzeżenie.
- **Brak kart.** Odśwież widok. Sprawdź, czy przeglądarka załadowała moduł integracji i czy nie pozostała starsza ręczna kopia. Nie usuwaj zasobów potrzebnych innym pulpitom.
- **Komunikat o encjach.** Sprawdź, czy włączone są odkurzacz, bateria, wybór piętra i obie encje obrazu. Odśwież pulpit po ich przywróceniu.
- **Wycofanie.** Najpierw rozwiąż ewentualną oczekującą transakcję mapy. Zatrzymaj bezczynny mostek. Usuń wpis Viomi w Urządzeniach i usługach, potem odinstaluj pakiet w Marketplace i wykonaj wymagany restart. Zachowaj prywatne archiwa. Usunięcie integracji nie cofa zapisu na robocie.

[Formularz testera](https://github.com/petec999/viomi-v8-local-map-manager/issues/new?template=viomi-beta.yml) jest publiczny. Wpisz wersje, etapy testu, oczekiwany i faktyczny wynik. Pomiń tokeny, klucze, adresy IP i MAC, nazwy pokoi, zdjęcia, mapy, konfigurację HA i pełne logi.

## English

**Regular release; independent physical qualification pending.** Back up a separate Home Assistant 2026.12.0 or newer instance. Use a stock Viomi V8 on firmware 3.5.3_0017 and one local poller. Do not mix with manual installs. Leave the robot docked.

1. [Open Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=petec999&repository=viomi-v8-local-map-manager&category=integration) as admin or choose Settings → Marketplace → Add from link. Connect GitHub if prompted. Enter `petec999/viomi-v8-local-map-manager` and select Integration.
2. If using HACS before default catalog acceptance, add the repository via Integrations → menu → Custom repositories, category Integration. Install **0.2.0**; no prerelease opt-in is needed. Follow any Core restart prompt.
3. [Add the integration](https://my.home-assistant.io/redirect/config_flow_start/?domain=viomi_v8_local). Enter your robot's IPv4 address, 32-hex-character local MiIO token and a name. Keep the dashboard option enabled. The sidebar shortcut is optional and off by default.
4. Open `/viomi-v8/robot` on your HA as admin. An occupied path results in a suffix based on the entry ID. Check Robot, Maps and Service. Cancel the first Start confirmation. Empty snapshots are expected. Refresh your browser after installing.
5. The generated view is read-only in the dashboard editor. It follows the integration lifecycle. The controls can move the robot. Do not run the manual installers or add resources separately.

**Upgrading from beta.2 or earlier.** Check the refreshed vacuum in Developer Tools → States. New states no longer include `device_mac`. The registry identity and private archives stay intact. Old history, backups and exports can still contain the address. Upgrade the optional map tools together with the integration. They now require authorized HA template access to verify the device registry. Missing or ambiguous identities stop the operation.

For optional native archives and supervised room control, use **Source code (zip)** from [release 0.2.0](https://github.com/petec999/viomi-v8-local-map-manager/releases) outside www and follow the [bridge instructions](OPERATIONS.md). SSH and a separate worker are required for these operations. Physical transfer is disabled by default. It writes files and reboots the robot twice. Check a round trip before any cleaning test. Resolve pending recovery before stopping the bridge, uninstalling or upgrading. Remove the entry before removing the package. Protect your private backups.

[Report results](https://github.com/petec999/viomi-v8-local-map-manager/issues/new?template=viomi-beta.yml) without credentials, network identifiers, maps, full logs or household details.
