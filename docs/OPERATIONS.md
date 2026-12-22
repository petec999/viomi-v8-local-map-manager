# Viomi V8 • rooms and physical map changes

[Polska instrukcja](#po-polsku) · [First installation](TESTERS.md) · [Recovery](#recovery)

**Experimental, supervised use only.** This code can move the robot, replace its native files, change service autostart and reboot it twice. A failed transfer can leave the robot in maintenance mode. The installation itself does none of these things. The portable path has synthetic tests only. Use a separate test installation, a stock V8 on 3.5.3_0017, verified backups and an operator who can recover the unit locally. Skip transfer if any prerequisite is missing.

## Setup

1. Complete [installation and panel creation](TESTERS.md). Use the same literal IPv4 address for MiIO and SSH. Only one integration may control the device. Stop other writers, automatic cleaning, schedules and archive jobs. Do not proceed during updates. Keep the robot charged, supervised, stationary, clear of stairs and on stable Wi-Fi.
2. Follow [capture](HOME-ASSISTANT.md) and [named floors](NATIVE-FLOORS.md). Use two matching reads per capture and your own verified SSH host key. Keep personal archives and secrets out of Git and www. One archive matching the robot is enough for room control. Switching requires a second, genuinely distinct saved map from this device. The bridge cannot create a new floor by copying or renaming an archive.
3. Start the bridge in a trusted Linux terminal with OpenSSH, Python 3.10+, the same numeric user as HA Core and a shared local config filesystem supporting Unix sockets. A container sharing files may still block socket access. No TCP listener or HA token is needed. Use the same environment variables as in the capture guide. Set CFG to the config directory, DATA to your private archive directory, HOST to the robot address, PORT to the SSH port, MAC to the Wi-Fi MAC, KEY to the private key and KNOWN to the verified known_hosts file. Substitute your floor labels. Here ground is the floor with the station.

Only import missing slots. Use the second save only if you really have a second archive.

```sh
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" save ground "$DATA/ground.zip" --render rooms
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" save upper "$DATA/upper.zip" --render rooms
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" list
```

Start in the foreground. Keep this terminal open. Add --legacy only if previously required for authorized capture.

```sh
python3 tools/floor_bridge.py --config-dir "$CFG" --host "$HOST" --port "$PORT" --mac "$MAC" --key "$KEY" --known-hosts "$KNOWN" --dock ground
```

## Supervised checks

- **Inspect** with Maps → Read robot map. This reads the robot twice over SSH. Exactly one saved slot must match all five native files byte for byte. Any changed grid, pose, resume data or inventory can block subsequent operations, including the return transfer after a run. Keep both backups and inspect changes offline. Do not relabel a different map. If inspection fails, stop. The saved floor selector only changes the image.
- **Clean** after verifying physical localization and the room IDs against the correct saved map. Limit the first run to one known room. Use vacuum mode with no mop or repeat. Choose IDs and confirm. The panel sends a single normal cleaning request after fresh checks, with no whole-home fallback. An acknowledgement does not prove correct navigation. Observe the actual route and keep physical stop accessible. Optional private card property `room_names: {ground: {10: Office}}` supplies labels only. The numeric IDs remain visible.
- **Transfer test** before any cleaning on another floor. Stop the idle bridge with Ctrl+C and restart the same command with `--allow-transfer`. Leave the station in place. Move the robot first, physically block stairs and verify idle with charging off on the other floor. For the station floor put it on the charging contacts and verify charging. Use Read robot map → Load the destination → confirm. Never use Start during transfer. Do not move the robot, restart HA, cut power or resend. Wait for both restarts, normal service, byte comparison and fresh MiIO. Inspect again and check location manually. Try a supervised round trip without cleaning first. No automatic cleaning follows a transfer.
- **Scope** is one robot, one dock floor, strict reference service layout, matching MAC, firmware and at least 30% battery. An admin inspection grants one action for 120 seconds. New inspection invalidates the previous ticket. The archive, boot and device must still match. Idle and charging cannot establish physical location. External apps, schedules and buttons are outside the coordinator lock. When idle with no pending transaction, stop the bridge to disable these extra commands.

## Recovery

If a command times out, check the physical robot, terminal and private `viomi-ops/<mac-without-colons>/pending.json` under the HA config directory. Do not repeat a start or a switch. Never delete or edit the journal. Keep the directory containing both private backup ZIPs. If a transfer is still running, wait. If pending remains, stop the idle bridge and inspect the hardware first. A robot with autostart disabled can have SSH but no MiIO.

Use the same bridge command with `--allow-transfer --recover source` to restore the original floor or `--allow-transfer --recover target` to finish an interrupted transfer. Confirm the correct physical floor and stationary state in person before entering its label. Recovery is an explicit terminal operation. It verifies the backup digests and accepts only known byte states. It can write files and reboot. Type VERIFIED only after checking service, location and charging state. Unknown files or boot/service mismatches require manual diagnosis. Preserve any interrupted staging directory and consult a qualified maintainer before further changes. HA rollback alone does not restore robot data. Each completed transfer keeps a private backup pair on the controller. Check free space before further tests.

## Po polsku

1. Po [instalacji](TESTERS.md#instalacja-po-polsku) przygotuj własne archiwa zgodnie z [instrukcją](NATIVE-FLOORS.md). Polecenia powyżej zakładają, że ground oznacza kondygnację ze stacją. Dla sprzątania wystarczy jedna zgodna mapa. Do przełączenia potrzebne są dwie różne mapy tego samego robota. Kopia pod inną nazwą nie wystarczy.
2. Uruchom mostek z przykładu w terminalu Linux z dostępem do katalogu HA i takim samym identyfikatorem użytkownika jak HA Core. Użyj własnego klucza SSH, sprawdzonego klucza hosta i tego samego adresu IPv4 co w integracji. Wyłącz inne sterowanie, harmonogramy i odświeżanie archiwum. Zapewnij nadzór, stabilne zasilanie i zapas baterii. Zabezpiecz schody fizycznie.
3. W **Maps → Odczytaj mapę robota** sprawdź kondygnację i numery pokoi. Wybierz pokój i potwierdź start tylko po sprawdzeniu pozycji. Pierwszą jazdę obserwuj z bliska. Wymagany jest tryb odkurzania bez mopa i powtarzania. Potwierdzenie komendy nie dowodzi poprawnej lokalizacji.
4. Najpierw przetestuj zmianę mapy w obie strony bez sprzątania. Zatrzymaj bezczynny mostek i dodaj do polecenia `--allow-transfer`. Przenieś samego robota, pozostaw stację na miejscu. Poza stacją wymagany jest bezruch i wyłączone ładowanie. Przy powrocie postaw robota w stacji i potwierdź ładowanie. Odczytaj mapę, użyj **Wczytaj** dla mapy docelowej i potwierdź. Zapis zmienia pliki i dwukrotnie restartuje robota. Nie ponawiaj operacji. Po zakończeniu ponownie odczytaj mapę i sprawdź fizyczną pozycję. Sprzątanie uruchamia się osobno.
5. Mostek wymaga dokładnej zgodności plików. Zmiany po jeździe mogą zablokować także powrót. Przy błędzie zachowaj kopie i dziennik. Odzyskiwanie opisano [powyżej](#recovery). Parametr `--recover source` przywraca mapę źródłową, a `--recover target` kończy zapis docelowej. Używaj tylko po zatrzymaniu poprzedniej operacji, sprawdzeniu stanu robota i ustawieniu go na odpowiedniej kondygnacji. Nie usuwaj dziennika ręcznie. Przy nierozpoznanym stanie przerwij próbę.
