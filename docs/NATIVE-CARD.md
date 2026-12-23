# Dashboard cards for Viomi V8

**[Marketplace · PL / EN](MARKETPLACE.md)** — The automatic dashboard is included. Use the manual installation instructions below only for a separate installation.

One JavaScript module registers two cards. The archive viewer below is read-only. The separate [operations card](#manual-operations-card) can issue robot commands. The [automated installer](TESTERS.md) sets up both cards for storage mode.

The public card reproduces the display-only 5% padding convention and red position marker design from the household implementation. The native archive provider and the qualified live-map interface are intentionally separate.

## Install

Use the complete standalone component (current manifest version 0.2.0-beta.3) from the same pinned toolkit. The toolkit release number is independent of the component and card resource version. Copy only `www/viomi-native-map-card.js` from this repository into the HA configuration directory's `www/viomi-native-map-card.js`. This is static code only: never copy real map files, credentials, or previews into www.

From the candidate root in the HA terminal, back up an existing static resource before replacing it. For a first installation only:

```sh
CFG="$(readlink -f /config)"
test -d "$CFG" &&
test ! -e "$CFG/www/viomi-native-map-card.js" &&
test ! -L "$CFG/www/viomi-native-map-card.js" &&
mkdir -p "$CFG/www" &&
cp www/viomi-native-map-card.js "$CFG/www/viomi-native-map-card.js"
```

In Settings > Dashboards > Resources (enable advanced mode if necessary), add `/local/viomi-native-map-card.js?v=0.2.0-beta.3` as a JavaScript module. Create a manual card using the actual entity IDs:

```yaml
type: custom:viomi-native-map-card
map_entity: image.your_native_archive
vacuum_entity: vacuum.your_viomi
full_map: false
```

The example IDs are placeholders. The entity must be the configured native image entity. No room actions, arbitrary URLs, or service calls are included. Roll back a first installation by removing the added resource and card. For an update, restore the backed-up matching static resource and dashboard configuration. The card does not modify original archive files or send robot commands.

## Manual operations card

For YAML-managed resources, merge the following entry into the existing Lovelace resource list, preserving other entries. Use this only when HA already manages resources through YAML. With storage resources use the UI or `panels.py`. Register the module once.

```yaml
lovelace:
  resource_mode: yaml
  resources:
    - url: /local/viomi-native-map-card.js?v=0.2.0-beta.3
      type: module
```

Add the following **separate** manual card on an administrator dashboard after installing the matching component and resource. Replace the vacuum entity. Omit `room_names` until you have verified actual IDs. Never copy a floor plan or secret into the card. The [local bridge](OPERATIONS.md) must be running for inspection and room control. Physical transfer requires a separate opt-in.

**Po polsku.** W edytorze pulpitu dodaj kartę ręczną lub edytuj istniejącą kartę operacji. Wpisz własną encję. Poniższe numery pokoi to przykład. Zastąp je potwierdzonymi numerami z odczytu albo pomiń cały blok `room_names`. Nazwa `ground` lub `upper` musi odpowiadać nazwie archiwum. Po ręcznej edycji `panels.py` wykryje zmianę i ochroni pulpit przed nadpisaniem.

```yaml
type: custom:viomi-operations
entity: vacuum.your_viomi
room_names:
  ground:
    "10": Gabinet
    "11": Salon
  upper:
    "10": Sypialnia
```

The same ID can mean different rooms on different maps. Labels affect display only. For the archive viewer use `map_entity` and `vacuum_entity` as shown above. The operations card uses `entity`.

## Content crop

The image entity computes half-open content bounds from the signed MRPT grid. Reference and colored images prefer cells with absolute signed log-odds value at least 16, retaining all disconnected strong regions. If none qualify, fall back to nonzero cells, then the full frame. Raw mode retains its original nonzero crop. Weak cells are not deleted from the source image. It accounts for the chosen renderer's row orientation. On each side, pad by ceil(0.05 * max(content width, content height)), at least two cells, clipped to the original frame. Empty content falls back to the full frame. The card displays this rectangle without rewriting the image or changing coordinates. Use the Full frame / Fit map button or set full_map: true as the initial view. This matches the household card's 5% longer-side rule, but derives content from native cells rather than dominant image-border color. A neutral cell is not proof of unseen space; this is a display crop, not a room segmentation mask.

## Colored candidate rooms

The default publication mode remains the grayscale MRPT reference. For a new, complete, MAC-bound capture, explicitly request the diagnostic room-color format:

```sh
python3 tools/publish_native_preview.py /config/viomi-private/ground-native.zip \
    --mac 02:00:00:00:00:01 --config-dir /config --render rooms --replace
```

Replace the example MAC and archive path with the owner's actual values. Omit --replace for the first publication. The existing native interior reconstruction must pass all identity, anchor, boundary, connectivity and threshold checks. An ambiguous room reconstruction is refused, leaving the previous preview untouched. Choose --render mrpt-reference explicitly for grayscale.

The private v3 bundle contains the original grid, candidate label bytes and bounded metadata with SHA-256 integrity checks, room counts and unassigned/boundary accounting. HA renders RGB from those bytes; the legend displays numeric room IDs and estimated areas. Unassigned and barrier cells remain grayscale. A changed preview revision refreshes the image even if the original capture timestamp is unchanged. The source archive is not modified.

Candidate room interiors are not verified native masks, and the archive is never treated as current floor identity. No click-to-clean, movement, room editing or restore action is attached. For downgrade to rc.11 republish with --render mrpt-reference first or move the v3 preview to a private backup. Older v1 and v2 preview bundles remain readable in rc.12. Never publish map images or preview bundles in www.

On one private archived reference grid, the strong-cell crop plus 5% padding reduced the displayed extent from 365 by 380 pixels to 227 by 261 pixels. That is a display-quality observation, not a physical map measurement; other grids may differ.

## Automatic refresh status

The optional [local archive refresh worker](NATIVE-REFRESH.md) can publish validated docked snapshots periodically. The card displays the last completed attempt separately from the archive capture time, including whether a successful publication matches the displayed preview. A skipped or failed attempt does not make the older archive live, and a past success is not a worker heartbeat.

## Position

The local MiIO coordinator already requests get_curpos during cleaning and return to dock with a 15-second target update interval (30-second regular polling when inactive). The actual sampling timestamp is attached to each fresh success; failed position reads clear it. A slow or unreachable device can delay samples. There is no path approximation, extrapolation or extra browser-side robot RPC.

The red 13-pixel marker projects the latest matching pose into the same cropped image coordinate system. It is intentionally withheld for every current native archive, even if a recent pose exists. The card instead displays the age of the available local pose and explains why the marker is withheld. A new live provider must establish current native map identity and verified pose-frame registration before the marker is enabled. No manual YAML override disables this guard.

The future live-provider contract tested in synthetic fixtures requires a native_live image, snapshot_only=false, active_map_verified=true, calibrated_navigation_image=true, MRPT-reference bounds and display, the same nonempty HA registry device ID on the image and vacuum, a matching positive map ID, matching map_identity / position_map_identity fingerprints, confirmed position_frame=mrpt-reference and position_source=get_curpos, map_conflict=false, and recent identity and pose timestamps (each at most 45 seconds old, with at most 30 seconds between observations). Missing, mismatched, stale or out-of-frame values hide the marker. These fields are **not produced by rc.15**, and tests do not attest a physical live source. Do not populate them manually to bypass qualification.

The browser checks freshness periodically and reprojects on normal HA state updates. Only HA's matching local image proxy URL is accepted. No private map is served from the public static resource. No household installation or robot is changed by this release.

## Recorded pose diagnostic

[Native pose observation](NATIVE-POSE.md) can collect a private candidate red-point SVG and timed report during an existing supervised run. It requires matching persisted native hashes and a new get_curpos sample. It does not feed the card or set its live verification flags. This observation workflow remains separate from the HA component.

## Saved floors

The [named floor library](NATIVE-FLOORS.md) adds a separate HA select and image. Use that image in another native card with the select above it. Saved-floor selection changes display only, and the marker remains absent. The latest automatically refreshed archive remains independent.

## Remaining work

Qualify matched native identity and MiIO pose coordinates on the physical reference robot; add a verified read-only live producer before enabling the red marker on native data. Integrate the native boundary overlay and validated room interiors separately. Neither room-targeted navigation nor floor switching is qualified by this card.
