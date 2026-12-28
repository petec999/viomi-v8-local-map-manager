# Viomi V8 Local Map Manager for Home Assistant

## Marketplace · 0.2.0

> **Wydanie 0.2.0.** Do czasu przyjęcia do domyślnego katalogu HACS dodaj repozytorium ręcznie. Alternatywnie użyj [instalacji ręcznej](docs/TESTERS.md#instalacja-po-polsku). Nie łącz obu metod.
>
> **Release 0.2.0.** Until accepted into the default HACS catalog, add the repository as a custom repository. Alternatively, use the [manual installation](docs/TESTERS.md). Choose one installation method.

[Otwórz w Marketplace / Open in Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=petec999&repository=viomi-v8-local-map-manager&category=integration) · [Instrukcja PL / EN](docs/MARKETPLACE.md) · [Zgłoś wynik / Report results](https://github.com/petec999/viomi-v8-local-map-manager/issues/new?template=viomi-beta.yml)

**Home Assistant 2026.12+ · Viomi V8 · 3.5.3_0017.** Zainstaluj **0.2.0**, dodaj robota i otwórz na swoim HA **`/viomi-v8/robot`**. Pulpit i karty są w pakiecie. Nie uruchamiaj dodatkowo skryptów instalacyjnych. Mostek do map i pokoi jest opcjonalny. Testy na niezależnym urządzeniu pozostają do wykonania.

Install **0.2.0**, [add your robot](https://my.home-assistant.io/redirect/config_flow_start/?domain=viomi_v8_local) and open **`/viomi-v8/robot`** in HA. The integration serves both cards and manages its own dashboard. Basic use needs no terminal. [Advanced map control](docs/OPERATIONS.md) requires a separate SSH companion and independent hardware validation.

## Alternative manual installation

**[Instalacja ręczna krok po kroku](docs/TESTERS.md#instalacja-po-polsku)** · [Archiwa i pokoje](docs/OPERATIONS.md#po-polsku) · [Zmiana piętra](docs/OPERATIONS.md#5-test-zmiany-mapy) · [Odzyskiwanie](docs/OPERATIONS.md#6-odzyskiwanie) · [Raport testera](docs/TESTERS.md#raport-testera)

Na początek wystarczy instalacja integracji i panelu. Program tworzy trzy zakładki bez dodawania skrótu w lewym menu. Dostęp SSH do robota jest potrzebny dopiero do wykonania kopii lub uruchomienia mostka. Jeśli masz dwie mapy, sprawdź przełączenie w obie strony przed jazdą. Zmiana plików podczas sprzątania może zablokować powrót.

**[Download 0.2.0 source](https://github.com/petec999/viomi-v8-local-map-manager/archive/refs/tags/0.2.0.zip)** · **[Install from scratch](docs/TESTERS.md)**

Install the integration and create a dedicated HA dashboard with three tabs. **Robot** controls the vacuum, **Maps** displays private archives and **Service** shows maintenance and diagnostics. Both installers preview changes by default. Existing dashboards stay intact. The separate [home branch](https://github.com/petec999/viomi-v8-local-map-manager/tree/home) is for maintaining an existing household installation.

**[Rooms and physical map changes](docs/OPERATIONS.md)** — The optional local bridge enables supervised cleaning of selected rooms. Physical transfer requires a separate opt-in and two robot restarts. Read the recovery procedure first. Use the [test checklist](docs/TESTERS.md#test-report).

[![Offline checks](https://github.com/petec999/viomi-v8-local-map-manager/actions/workflows/viomi-public.yml/badge.svg?branch=main)](https://github.com/petec999/viomi-v8-local-map-manager/actions/workflows/viomi-public.yml)

**Release: 0.2.0.** Packaged HA component: **0.2.0**. Independent project for the stock Viomi V8 (model viomi.vacuum.v8), firmware 3.5.3_0017. Regular, non-prerelease distribution of the portable component and toolkit. Independent physical installation, upgrade and control/capture qualification remain pending; this is not a qualified native-map restoration tool.

Local MiIO telemetry and basic vacuum control, private native-map capture over owner-authorized SSH, and offline MRPT analysis and archive views. Routine local operation does not use Xiaomi Cloud credentials; initial pairing and authorized token acquisition may require the vendor app. Basic controls and offline inspection do not require root SSH.

## Start here: user manual

The [complete user manual](docs/USER-GUIDE.md) is organized by what you want to do, rather than by historical release numbers. Read the relevant chapters in order; each describes prerequisites, expected results and where to stop.

| Chapter | Topic |
| --- | --- |
| [1. Preparation](docs/USER-GUIDE.md#1-scope-and-preparation) | Device compatibility, prerequisites, backups, which terminal to use |
| [2. Get the software](docs/USER-GUIDE.md#2-get-a-verified-candidate) | Pinned checkpoint, ZIP/Git, manifest and integrity check |
| [3. ADB and SSH](docs/USER-GUIDE.md#3-optional-native-access-and-ssh-keys) | Optional native access, password persistence, client key enrollment and host verification |
| [4. HA installation](docs/USER-GUIDE.md#4-install-and-configure-home-assistant) | Local token, component installation, entity checks |
| [5. Native map capture](docs/USER-GUIDE.md#5-collect-and-inspect-a-native-map) | Two matching reads, private ZIP, decoder |
| [6. Map dashboard](docs/USER-GUIDE.md#6-display-maps-and-candidate-rooms) | MRPT image, card, candidate room colors and 5% crop |
| [7. Floors and refresh](docs/USER-GUIDE.md#7-named-floors-and-automatic-refresh) | Private named archives, display-only selection, optional refresh |
| [8. Daily use](docs/USER-GUIDE.md#8-daily-use-and-troubleshooting) | Known status and recovery actions |
| [9. Updates and rollback](docs/USER-GUIDE.md#9-updates-and-rollback) | Preserve configuration, entities, matching versions and backups |
| [10. Advanced work](docs/USER-GUIDE.md#10-advanced-diagnostics-and-experiments) | Separate diagnostic/experimental procedures, not normal installation |
| [11. Compatibility and development](docs/USER-GUIDE.md#11-compatibility-and-development) | Evidence, migration backlog, release policy and contributions |

## Choose your route

- **New HA installation:** [standalone HA guide](docs/HOME-ASSISTANT.md). For basic local control, use your existing MiIO token; SSH is optional. For native capture, follow [ADB/SSH and key enrollment](docs/ADB-SSH.md) only if authorized access is not already configured.
- **Existing reference installation:** retain the working xiaomi_viomi integration. Do not install a second local poller or overwrite it with the standalone viomi_v8_local domain. See [feature parity and migration priorities](docs/FEATURE-PARITY.md).
- **Offline only:** use existing private archives or visualization exports. No device access or HA installation is necessary.

## Capabilities and limits

| Capability | Current public status |
| --- | --- |
| Basic local MiIO controls and fresh telemetry | Implemented; HA runtime smoke tests, independent physical installation pending |
| Native SSH capture, structural validation | Implemented; reference hardware capture succeeded |
| Native archive image, 5% crop, candidate room colors | Implemented; archive only, not a calibrated live map |
| Named floor library and optional docked refresh | Implemented; select changes display only |
| Selected rooms | Experimental admin card and optional local companion |
| Zones, wall editing, cleaning history | [Parity backlog](docs/FEATURE-PARITY.md) |
| Native floor switch/restore | Experimental opt-in, exact archive match, physical validation pending |
| Off-dock map acquisition | Reference-only [experiment](docs/NO-DOCK-ACQUISITION.md), not part of portable component |

The red position marker is withheld on native archives. Current map identity, physical floor and pose calibration must be verified before enabling map-directed navigation. A saved map does not prove that the robot is currently using it.

## Offline toolkit quick start

Requirements: Python 3.10 or later on Linux (CI verified on 3.10 and 3.13), and a local exported **zlib-compressed visualization map**. The output directory must support hard links for atomic publication. Other platforms are not yet qualified. Clone this standalone repository or check out a pinned candidate checkpoint. All commands below run from the repository root.

```sh
python3 audit-map-sections.py --self-test
python3 audit-wall-readback.py --self-test
python3 -m unittest discover -s tests -v
python3 audit-map-sections.py floor.bin
python3 audit-map-sections.py --strict floor.bin
python3 audit-map-sections.py --preview-dir ./previews floor.bin
python3 audit-wall-readback.py floor.bin
```

Normal inspection may return partial results with explicit warnings. Strict mode is conservative, not a proof of format correctness. Overlays use the reference 800 × 800 grid (0.05 m/cell); other grid sizes omit overlays. PNG/SVG are visualization files, not a navigation backup. The tools do not overwrite existing conflicting preview files. Identical previews can be reused. Input streams are capped at 32 MiB (compressed and decompressed), list records at 10,000, map names at 256 and history points at 1,000,000. These are toolkit resource limits, not claims about firmware capabilities.

## Compatibility and evidence

[Reference hardware observations](docs/REFERENCE-HARDWARE.md) describe the successful 16 KiB scratch SSH roundtrip, complete native source capture and rc.22 normal-service observation on one reference V8. The earlier reference same-map replay does not establish different-floor restoration. The upstairs-labelled historical archive was rejected as duplicate ground-floor geometry. The read-only waiting-map query returned zero. These observations are distinct from CI, which uses synthetic fixtures and mocked HA/device behavior. Independent clean installation, physical localization, map acquisition without a dock and distinct-floor restoration remain unqualified.

Check [current Actions runs](https://github.com/petec999/viomi-v8-local-map-manager/actions) for the release you install. CI verifies software contracts and mocked device behavior, not independent physical hardware.

## Development and privacy

See the [technical diagnostic index](docs/USER-GUIDE.md#10-advanced-diagnostics-and-experiments), [feature parity](docs/FEATURE-PARITY.md), [release gates](RELEASE.md), [changelog](CHANGELOG.md) and [third-party attribution](NOTICE.md). The reference project and public implementation are not interchangeable installers. Do not publish real maps, device identifiers, passwords, tokens, private keys or full HA logs/configuration. Use redacted or synthetic examples for bug reports. No firmware or private maps are bundled.

## Internal packaging

Obtain the pinned source as described in [chapter 2](docs/USER-GUIDE.md#2-get-a-verified-candidate). To validate and build a deterministic local review ZIP:

```sh
python3 build_candidate.py --self-test
python3 build_candidate.py --output /tmp/viomi-0.2.0.zip
```

The [manifest](candidate-manifest.json) pins allowlisted files. Existing output paths are not overwritten. This deterministic review ZIP is separate from the published GitHub release.

Licensed under [Apache-2.0](LICENSE), with preserved upstream notices. See [NOTICE](NOTICE.md).
