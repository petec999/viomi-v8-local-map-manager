# Viomi V8 • rooms and physical map changes

**[Po polsku](#po-polsku)** · [Kopie](#2-zapis-i-import-mapy) · [Pokoje](#4-test-pokoi) · [Przełączanie](#5-test-zmiany-mapy) · [Odzyskiwanie](#6-odzyskiwanie) · [First installation](TESTERS.md) · [Recovery](#recovery)

**Experimental, supervised use only.** This code can move the robot, replace its native files, change service autostart and reboot it twice. A failed transfer can leave the robot in maintenance mode. The installation itself does none of these things. The portable path has synthetic tests only. Use a separate test installation, a stock V8 on 3.5.3_0017, verified backups and an operator who can recover the unit locally. Skip transfer if any prerequisite is missing.

## Setup

1. Complete [Marketplace setup](MARKETPLACE.md) or the separate [manual setup](TESTERS.md). Use the same literal IPv4 address for MiIO and SSH. Only one integration may control the device. Stop other writers, automatic cleaning, schedules and archive jobs. Do not proceed during updates. Keep the robot charged, supervised, stationary, clear of stairs and on stable Wi-Fi.
2. Follow [capture](HOME-ASSISTANT.md) and [named floors](NATIVE-FLOORS.md). Use two matching reads per capture and your own verified SSH host key. Keep personal archives and secrets out of Git and www. One archive matching the robot is enough for room control. Switching requires a second, genuinely distinct saved map from this device. The bridge cannot create a new floor by copying or renaming an archive.
3. Start the bridge in a trusted Linux terminal with OpenSSH, Python 3.10+, the same numeric user as HA Core and a shared local config filesystem supporting Unix sockets. A container sharing files may still block socket access. No TCP listener or HA token is needed. Set the [shell variables and private paths](USER-GUIDE.md#3-optional-native-access-and-ssh-keys) in this terminal. Confirm the access check and the [docked capture](USER-GUIDE.md#5-collect-and-inspect-a-native-map) before continuing. Substitute your floor labels. Here ground is the floor with the station.

Only import missing slots. Run each step separately and stop on failure. Confirm `consistent_map_set` is true in the inspection report. After import, check the selected snapshot against the actual floor in Maps → Saved floors.

```sh
python3 tools/native_inspect.py "$DATA/ground-native.zip"
```

```sh
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" save ground "$DATA/ground-native.zip" --render rooms
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" verify ground
```

For an optional second floor, follow the [stationary capture instructions](NATIVE-FLOORS.md#capture-an-upper-floor-without-a-dock-rc16) only after the robot has actually saved a second map. Check the report for a distinct ID and grid. A second label alone is insufficient.

```sh
python3 tools/native_inspect.py "$DATA/upper-native.zip"
```

```sh
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" save upper "$DATA/upper-native.zip" --render rooms
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" verify upper
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" list
```

Start in the foreground. Keep this terminal open.

```sh
python3 tools/floor_bridge.py --config-dir "$CFG" --host "$HOST" --port "$PORT" --mac "$MAC" --key "$KEY" --known-hosts "$KNOWN" --dock ground
```

Expect `Transfer enabled: False`. This still enables room cleaning. The bridge runs in the foreground and must be started again after a restart. If a checked stock device requires legacy SSH settings, use `--legacy-v8` for access checks and capture, `--legacy` for this bridge.

## Supervised checks

**If testing two floors, complete the round trip before the first cleaning run.** With only one floor, skip the transfer test.

| Actual robot location | Expected state | Map before | Select | Verify after |
| --- | --- | --- | --- | --- |
| Upstairs, away from stairs | Idle, charging off | ground | Load upper | upper and its room IDs |
| Back on charging contacts | Docked, charging on | upper | Load ground | ground and its room IDs |

Check the robot location yourself each time. If the correct map is already active, skip writing. Cancelling the confirmation should cause no movement or restart.

- **Inspect** with Maps → Read robot map. This reads the robot twice over SSH. Exactly one saved slot must match all five native files byte for byte. Any changed grid, pose, resume data or inventory can block subsequent operations, including the return transfer after a run. Keep both backups and inspect changes offline. Do not relabel a different map. If inspection fails, stop. The saved floor selector only changes the image.
- **Clean** after verifying physical localization and the room IDs against the correct saved map. Limit the first run to one known room. Use vacuum mode with no mop or repeat. Choose IDs and confirm. The panel sends a single normal cleaning request after fresh checks, with no whole-home fallback. An acknowledgement does not prove correct navigation. Observe the actual route and keep physical stop accessible. Optional private card property `room_names: {ground: {10: Office}}` supplies labels only. The numeric IDs remain visible.
- **Transfer test** before any cleaning on another floor. Stop the idle bridge with Ctrl+C and restart the same command with `--allow-transfer`. Leave the station in place. Move the robot first, physically block stairs and verify idle with charging off on the other floor. For the station floor put it on the charging contacts and verify charging. Use Read robot map → Load the destination → confirm. Never use Start during transfer. Do not move the robot, restart HA, cut power or resend. Wait for both restarts, normal service, byte comparison and fresh MiIO. Inspect again and check location manually. Try a supervised round trip without cleaning first. No automatic cleaning follows a transfer.
- **Scope** is one robot, one dock floor, strict reference service layout, matching MAC, firmware and at least 30% battery. An admin inspection grants one action for 120 seconds. New inspection invalidates the previous ticket. The archive, boot and device must still match. Idle and charging cannot establish physical location. External apps, schedules and buttons are outside the coordinator lock. When idle with no pending transaction, stop the bridge to disable these extra commands.

## Troubleshooting

| Observation | Next check |
| --- | --- |
| Bridge missing or socket refused | Check config mount, numeric UID, MAC, socket visibility and permissions. Keep directories at 0700 and the socket at 0600. |
| No destination button | Check the transfer flag, a fresh inspection and the presence of two distinct valid slots. |
| Live bytes differ | Preserve the old archive. Capture under a new filename and compare offline. Do not overwrite or relabel the old slot. |
| Wrong dock or idle state | Check physical placement, the configured dock slot and fresh charging telemetry. |
| Unknown result | Check the robot and terminal first. Do not retry blindly. |

## Recovery

If a command times out, check the physical robot, terminal and private `viomi-ops/<mac-without-colons>/pending.json` under the HA config directory. Do not repeat a start or a switch. Never delete or edit the journal. Keep the directory containing both private backup ZIPs. If a transfer is still running, wait. If pending remains, stop the idle bridge and inspect the hardware first. A robot with autostart disabled can have SSH but no MiIO.

Use the same bridge command with `--allow-transfer --recover source` to restore the original floor or `--allow-transfer --recover target` to finish an interrupted transfer. Confirm the correct physical floor and stationary state in person before entering its label. Recovery is an explicit terminal operation. It verifies the backup digests and accepts only known byte states. It can write files and reboot. Type VERIFIED only after checking service, location and charging state. Unknown files or boot/service mismatches require manual diagnosis. Preserve any interrupted staging directory and consult a qualified maintainer before further changes. HA rollback alone does not restore robot data. Each completed transfer keeps a private backup pair on the controller. Check free space before further tests.

## Po polsku

**Najpierw zainstaluj integrację przez [Marketplace](MARKETPLACE.md) lub [ręcznie](TESTERS.md#instalacja-po-polsku).** Po instalacji z Marketplace otwórz terminal z dostępem do katalogu konfiguracyjnego HA i rozpakuj źródła tej wersji poza www. Pomiń instalatory. Instrukcja dotyczy opcjonalnych, eksperymentalnych operacji map w wydaniu 0.2.0. Pierwszą próbę zmiany mapy wykonaj pod nadzorem w obie strony **przed sprzątaniem**. Po jeździe robot może zmienić pliki, a mostek odmówi wtedy także powrotu do poprzedniej mapy. Przy jednej mapie pomiń przełączanie.

| Co widzisz w Maps | Co to znaczy |
| --- | --- |
| **Saved floors** | Wybierasz obraz z archiwum HA. Ten wybór nie wysyła polecenia do odkurzacza. |
| **Latest capture** | Ostatni opublikowany zrzut. Może być starszy lub pusty, nawet gdy zapisane piętra już działają. |
| **Odczytaj mapę robota** | Mostek dwukrotnie sprawdza aktualne pliki przez SSH. Wynik pokazuje nazwę pasującego archiwum, ID mapy, kondygnację ze stacją i numery pokoi. |
| **Sprzątaj wybrane pokoje** | Po potwierdzeniu robot może ruszyć. Przycisk wymaga wyboru co najmniej jednego pokoju. |
| **Wczytaj** | Zmienia pliki mapy na robocie i wymaga dwóch restartów robota. Pojawia się tylko po zezwoleniu na transfer i wykryciu innej zapisanej mapy. |

**Przykład.** Stacja stoi na parterze (`ground`). Po przeniesieniu odkurzacza na piętro (`upper`) odczyt może nadal pokazywać `ground`. To informacja o plikach w robocie. Nie uruchamiaj wtedy sprzątania. Najpierw dopasuj mapę do miejsca, w którym faktycznie stoi urządzenie.

### 1. Dane do poleceń

W terminalu A otwórz katalog z `install.py`. Potrzebujesz Linuksa, Pythona od 3.10, klienta OpenSSH i uprawnionego dostępu do własnego robota. Użyj klucza z prywatnymi uprawnieniami i zweryfikowanego klucza hosta. Zobacz [przygotowanie SSH](HOME-ASSISTANT.md#3-ssh-setup-for-native-capture). Przykładowy adres i MAC są fikcyjne. Zastąp wartości swoimi. Po otwarciu nowej sesji ustaw zmienne ponownie.

```sh
CFG="$(readlink -f /config)"
HOST=192.0.2.10
PORT=22
MAC=02:00:00:00:00:01
VAC=vacuum.your_viomi
KEY="$CFG/.viomi-ssh/id_rsa"
KNOWN="$CFG/.viomi-ssh/known_hosts"
DATA="$CFG/viomi-private"
test -f "$CFG/configuration.yaml" && echo "HA OK"
```

Jeżeli nie widzisz `HA OK`, popraw ścieżkę przed dalszą pracą. `HOST` to dokładny adres IPv4 wpisany w integracji, `MAC` to adres Wi-Fi odkurzacza, a `VAC` to identyfikator encji z panelu. `KEY` oraz `KNOWN` wskazują pliki w terminalu A. Przechowuj je poza `www` i poza repozytorium.

```sh
umask 077
mkdir -p "$DATA"
python3 tools/check-ha-access.py --host "$HOST" --port "$PORT" --mac "$MAC" \
    --key "$KEY" --known-hosts "$KNOWN"
```

Oczekuj `PASS` dla klucza hosta, uprawnionego użytkownika root i adresu MAC. Katalog `DATA` musi być prywatny (0700), bez dowiązania symbolicznego. Jeśli sprawdzony robot wymaga starszych algorytmów SSH, opcja dla `check-ha-access.py` i `native_capture.py` nazywa się `--legacy-v8`, a dla `floor_bridge.py` to `--legacy`. Nie wyłączaj kontroli klucza hosta.

### 2. Zapis i import mapy

**Jeżeli masz już archiwum**, pomiń wykonanie kopii i zacznij od `native_inspect.py` ze swoją ścieżką. Potrzebny jest natywny ZIP przypisany do tego robota. Zrzut ekranu, obraz z aplikacji ani plik podglądu nie wystarczą. Jeżeli mapa jest już w bibliotece, użyj `list` i `verify` zamiast ponownego `save`.

**Wykonanie kopii w stacji.** Robot ma być nieruchomy, zadokowany, z potwierdzonym ładowaniem i zapisaną mapą. Poniższe przykłady odczytu korzystają z `SUPERVISOR_TOKEN`, jeśli udostępnia go dodatek. Przy zewnętrznym dostępie do HA podaj skryptowi `native_capture.py` dodatkowo `--ha-url https://ha.example.org/api` z własnym adresem i ustaw prywatnie zmienną środowiskową `HA_TOKEN` zgodnie z [instrukcją przechwytywania](HOME-ASSISTANT.md#4-capture-native-map-files-read-only). Mostek nie potrzebuje tego tokenu.

```sh
python3 tools/native_capture.py --host "$HOST" --port "$PORT" --mac "$MAC" \
    --key "$KEY" --known-hosts "$KNOWN" --entity "$VAC" \
    --label ground --output "$DATA/ground-native.zip"
```

`PASS: two matching reads` potwierdza zgodne odczyty. Do sprawdzenia struktury użyj osobnego polecenia.

```sh
python3 tools/native_inspect.py "$DATA/ground-native.zip"
```

Sprawdź `consistent_map_set: true`, ID mapy i liczbę pokoi. W razie błędu zatrzymaj się. Zgodność struktury nie potwierdza położenia robota. Przed importem zachowaj oddzielną kopię ZIP.

```sh
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" save ground "$DATA/ground-native.zip" --render rooms
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" verify ground
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" list
```

Oczekuj `PASS` po zapisie i kontroli oraz `ground` na liście. W HA poczekaj na odświeżenie listy. Wybierz `ground` w **Maps → Saved floors**. Porównaj kształt i układ pokoi ze znanym planem. Kolory są rekonstrukcją. Gdy nie potrafisz przypisać numeru pokoju do pomieszczenia, pomiń jazdę.

**Druga kondygnacja.** Ten krok ma sens tylko wtedy, gdy robot rzeczywiście zapisał inną mapę. Przeniesienie odkurzacza nie tworzy mapy piętra. Jeśli masz drugi ZIP, zacznij od jego kontroli. Jeżeli po zakończonym sprzątaniu na piętrze robot stoi nieruchomo, a mapa została już zapisana, możesz wykonać [odczyt poza stacją](NATIVE-FLOORS.md#capture-an-upper-floor-without-a-dock-rc16). Po każdym z dwóch odczytów skrypt czeka do 45 sekund na nową próbkę z HA. Nie ruszaj w tym czasie robota. Wymagane są `idle`, `charging: off`, `has_map: on`, kod błędu 0 i świeże próbki HA.

```sh
python3 tools/native_capture.py --host "$HOST" --port "$PORT" --mac "$MAC" \
    --key "$KEY" --known-hosts "$KNOWN" --entity "$VAC" \
    --label upper --stationary-off-dock --confirm-floor upper \
    --output "$DATA/upper-native.zip"
```

```sh
python3 tools/native_inspect.py "$DATA/upper-native.zip"
```

Porównaj wynik z parterem. Dopiero przy spójnym zestawie, innym ID i innej geometrii zaimportuj piętro.

```sh
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" save upper "$DATA/upper-native.zip" --render rooms
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" verify upper
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" list
```

Sprawdź oba podglądy w HA. Biblioteka nie nadpisuje zapisanych pozycji i odrzuca duplikaty ID lub siatki mapy. Zmiana nazwy ZIP niczego tu nie rozwiąże. Nazwy pozycji mają od 1 do 40 znaków, zaczynają się małą literą ASCII lub cyfrą i mogą zawierać również `-` oraz `_`.

### 3. Mostek i pierwszy odczyt

Wstrzymaj inne sterowanie, harmonogramy sprzątania i procesy odświeżania map. Wyklucz trwającą aktualizację robota. Mostek i HA Core muszą korzystać z tego samego katalogu konfiguracji, tego samego numerycznego UID oraz systemu plików obsługującego lokalne gniazda Unix. Widoczność plików w dodatku HA nie gwarantuje dostępu do gniazda.

```sh
python3 tools/floor_bridge.py --config-dir "$CFG" --host "$HOST" --port "$PORT" \
    --mac "$MAC" --key "$KEY" --known-hosts "$KNOWN" --dock ground
```

Oczekuj `Viomi bridge ready. Transfer enabled: False`. Pozostaw terminal otwarty. Ten tryb pozwala odczytać mapę **i uruchomić sprzątanie pokoi**. Blokuje zapis innej mapy. Instalator nie uruchamia mostka w tle ani po restarcie.

W HA wybierz **Maps → Odczytaj mapę robota**. Przy sukcesie zobaczysz nazwę mapy, jej ID i numery pokoi. Sprawdź zgodność z tą samą pozycją w **Saved floors**. Mostek wymaga dopasowania wszystkich pięciu plików do dokładnie jednej pozycji w bibliotece. Weryfikuje katalog map, siatkę, dane wznowienia, plik schematu i pusty znacznik mapy.

Odczyt pozwala na **jedną operację w ciągu 120 sekund**. Nowy odczyt unieważnia poprzedni, także gdy wykona go drugi administrator. Po odmowie sprawdź przyczynę, a następnie odczytaj mapę od nowa. Przy nieznanym wyniku najpierw ustal stan urządzenia.

### 4. Test pokoi

Jeżeli planujesz też test dwóch map, zacznij od [przełączenia bez jazdy](#5-test-zmiany-mapy). Do pierwszej próby sprzątania wybierz jeden dobrze rozpoznany pokój.

1. Zabezpiecz schody fizycznie i zapewnij sobie dostęp do przycisku zatrzymania. Potwierdź pozycję robota, aktywną mapę i numer pokoju. Sprawdź zapamiętywanie map, poziom baterii co najmniej 30%, brak błędów, tryb odkurzania, zdjęty mop oraz wyłączone powtarzanie.
2. Na kondygnacji ze stacją przed startem sprawdź, czy robot jest zadokowany i ładuje się. Na innej kondygnacji wymagany jest bezruch bez ładowania. W obu przypadkach potwierdź fizyczną lokalizację samodzielnie.
3. Po odczycie wybierz numer pokoju, naciśnij **Sprzątaj wybrane pokoje** i najpierw anuluj. Robot ma pozostać na miejscu. Bez wyboru pokoju przycisk powinien być nieaktywny.
4. Jeśli wszystko się zgadza, potwierdź pojedynczą próbę. Obserwuj, czy robot rzeczywiście jedzie do wskazanego pokoju. W razie błędnego kierunku zatrzymaj go. Zapisz osobno przyjęcie polecenia, przejazd, wynik sprzątania i zachowanie po zakończeniu.
5. Przy braku potwierdzenia nie wysyłaj polecenia ponownie. Sprawdź stan robota i HA. Po zakończeniu jazdy ponownie odczytaj mapę przed kolejną operacją.

Na ręcznie edytowanym pulpicie przyciski mogą wyświetlać [własne nazwy pomieszczeń](NATIVE-CARD.md#manual-operations-card). Nazwy są lokalnymi etykietami. Polecenie używa numerów pokoi z konkretnej mapy.

### 5. Test zmiany mapy

**Zapis zmienia pliki na robocie, przełącza autostart usługi i dwukrotnie restartuje robota.** Użyj go tylko z kopiami obu map, sprawnym dostępem serwisowym i możliwością odzyskania urządzenia. Zapewnij stabilne połączenie, zasilanie i wolne miejsce. Przy braku któregokolwiek warunku zakończ test na odczycie.

Zatrzymaj bezczynny mostek przez Ctrl+C. W tym samym terminalu uruchom go z dodatkową opcją.

```sh
python3 tools/floor_bridge.py --config-dir "$CFG" --host "$HOST" --port "$PORT" \
    --mac "$MAC" --key "$KEY" --known-hosts "$KNOWN" --dock ground --allow-transfer
```

Oczekuj `Transfer enabled: True`. Sama opcja nie wgrywa mapy. Poniższa kolejność zakłada aktywną mapę parteru. Gdy aktywna jest mapa piętra, zacznij od kierunku powrotnego. Jeżeli robot ma już właściwą mapę, nie wykonuj zbędnego zapisu.

| Kierunek | Co zrobić przed odczytem | Wynik przed zmianą | Przycisk | Oczekiwany nowy odczyt |
| --- | --- | --- | --- | --- |
| Parter → piętro | Zostaw stację na parterze. Przenieś robota na piętro z dala od schodów. Poczekaj na `idle` i ładowanie `off`. | `ground` | **Wczytaj upper** | `upper`, ID i pokoje piętra |
| Piętro → parter | Po zakończeniu operacji przenieś robota do stacji. Poczekaj na `docked` i ładowanie `on`. | `upper` | **Wczytaj ground** | `ground`, ID i pokoje parteru |

1. Po przeniesieniu naciśnij **Odczytaj mapę robota**. Sprawdź wynik i proponowaną mapę docelową. Za pierwszym razem anuluj potwierdzenie. Nie powinno być restartu.
2. Po sprawdzeniu warunków potwierdź zapis raz. Nie przenoś robota, nie odłączaj zasilania, nie zamykaj mostka, nie restartuj HA i nie klikaj Start. W czasie restartów telemetria może być chwilowo niedostępna.
3. Mostek zachowuje prywatną kopię źródła i celu oraz dziennik. Po restarcie serwisowym sprawdza zatrzymanie znanych procesów, zapisuje zmiany i weryfikuje bajty. Potem przywraca autostart i sprawdza normalną pracę po drugim restarcie. HA ponownie odczytuje stan MiIO.
4. Po komunikacie **Sprawdzono zapis mapy** ponownie odczytaj mapę, porównaj jej ID i pokoje, sprawdź właściwy podgląd, fizyczne położenie oraz brak `pending.json`. Sprzątanie wymaga oddzielnej decyzji. Bez jazdy przeprowadź próbę w przeciwnym kierunku.
5. Po zakończeniu i upewnieniu się, że brak oczekującej operacji, zatrzymaj mostek. Do kolejnych testów pokoi uruchom go ponownie bez `--allow-transfer`.

### 6. Odzyskiwanie

**Przy utracie połączenia wynik jest nieznany.** Sprawdź robota i terminal. Nie uruchamiaj drugiego mostka, nie ponawiaj zapisu i nie kasuj dziennika. Jeżeli poprzedni proces nadal pracuje, poczekaj. Gdy autostart robota jest wyłączony, SSH może działać mimo niedostępnego MiIO.

W osobnej sesji z ustawionymi `CFG` i `MAC` możesz sprawdzić obecność dziennika bez wypisywania zawartości prywatnych plików.

```sh
DEVICE_DIR="$CFG/viomi-ops/$(printf '%s' "$MAC" | tr '[:upper:]' '[:lower:]' | tr -d ':')"
if test -f "$DEVICE_DIR/pending.json"; then
    echo "STOP - pending.json"
else
    echo "Sprawdz dostep do katalogu, stan robota i aktywna mape"
fi
```

| Stan | Następny krok |
| --- | --- |
| Brak dziennika lub brak dostępu do katalogu | Zweryfikuj ścieżkę, uprawnienia, działanie usług i mapę. Sam brak pliku nie dowodzi sukcesu. |
| `pending.json` i zakończony proces | Zachowaj cały katalog urządzenia wraz z obiema kopiami ZIP. Ustal kierunek ostatniej transakcji i rzeczywistą pozycję robota. |
| Nieznane pliki, inny robot, zmieniona kopia lub niewłaściwy stan usług | Przerwij. Zachowaj kopie i dane diagnostyczne do analizy lokalnej. Nie omijaj kontroli i nie usuwaj pozostałości zapisu ręcznie. |

**Wybierz tylko jeden wariant.** Zatrzymaj poprzedni bezczynny mostek. Dopiero po ustaleniu stanu i umieszczeniu nieruchomego robota na odpowiedniej kondygnacji uruchom polecenie mostka z punktu 5 z jedną dodatkową opcją.

| Dopisek do polecenia | Znaczenie | Przy przerwanym `ground → upper` | Przy przerwanym `upper → ground` |
| --- | --- | --- | --- |
| `--recover source` | Przywróć stan początkowy | Parter | Piętro |
| `--recover target` | Dokończ zapis celu | Piętro | Parter |

Tryb odzyskiwania może zapisać pliki i zrestartować robota. W terminalu porównaj wyświetloną nazwę z fizycznym położeniem. Wpisz ją tylko po sprawdzeniu zasilania, bezruchu i braku aktualizacji. Program akceptuje jedynie znane stany plików. Po zakończeniu weryfikacji wpisz `VERIFIED` dopiero po osobistej kontroli robota, miejsca i ładowania. Następnie uruchom zwykły mostek bez transferu, odczytaj mapę i sprawdź brak oczekującej operacji. Po udanej operacji kopie pozostają w prywatnym katalogu. Kontroluj wolne miejsce.

### 7. Diagnostyka

| Objaw | Co sprawdzić |
| --- | --- |
| `Start the optional local floor bridge first` | Uruchom mostek w terminalu A. Sprawdź katalog HA, MAC i widoczność `bridge.sock`. |
| `Invalid bridge socket` lub odmowa dostępu | Porównaj numeryczny UID procesów i sposób montowania katalogów. Katalogi mają pozostać prywatne (0700), gniazdo ma mieć 0600. Nie rozszerzaj uprawnień dla wszystkich użytkowników. |
| `Request refused` | Przeczytaj dokładną przyczynę w terminalu mostka. Sprawdź, czy nie ma `pending.json`. |
| `Live files must exactly match a unique saved floor` | Zachowaj poprzedni ZIP. Wykonaj nowy odczyt do innego pliku i porównaj dane poza robotem. Po jeździe wystarczy zmiana jednego pliku. Nie podmieniaj starego archiwum. |
| `Invalid approval` lub `Map or boot changed` | Jeśli nie trwa operacja, ponów odczyt i sprawdź nazwę, ID, stan i cel. |
| `Wrong dock or idle state for this floor` | Zweryfikuj `--dock` oraz ładowanie i aktywność. Nie zmieniaj nazwy stacji, by ominąć kontrolę. |
| Brak przycisku **Wczytaj** | Sprawdź `--allow-transfer`, wynik nowego odczytu i listę odrębnych zaimportowanych pięter. |
| `Unknown start result` | Skontroluj rzeczywisty ruch. Nie ponawiaj startu w ciemno. |

Wyniki zapisz w [formularzu testu](TESTERS.md#raport-testera).
