# Native candidate room interiors

## Evidence and method

A private archived real stock V8 3.5.3_0017 sample was analyzed locally on 2026-12-06. Packed area records contain boundary and shared passage candidates, not a complete room mask. The last signed byte is not the SLAM cell's log-odds value. The room reference points lie in the free interior, not in those packed records.

The new offline tool first invokes the rc.9 native room-boundary corroboration. It treats all packed coordinates, including shared passage candidates, as barriers. With the original signed MRPT cell values it identifies four-connected components from the verified room reference points at three thresholds: strictly greater than 0, 16, and 32. No contours are closed, no barriers are dilated, and no free cells are assigned to a room merely because it is the closest seed. The middle threshold is displayed only if all three threshold results keep seeds in separate components, the stronger component is a subset of the weaker component, and each stronger/relaxed size ratio is at least 90%. Ambiguity causes refusal rather than forced segmentation. The thresholds and stability rule are engineering diagnostics, not documented vendor room semantics or safety thresholds.

In the private reference sample, all three seeded components remained distinct at all tested thresholds. At the middle threshold the inferred interiors totaled approximately 44.6 square metres; about 8.6 square metres of candidate free space remained unassigned, plus excluded boundary cells. These values depend on threshold and are not measurements of usable room area. This demonstrates feasibility on one archived sample, not that the reconstructed masks are the vendor's exact masks. The real map, room IDs, individual geometry, coordinates and private archives are not distributed. The older archive lacks resume_data.info and cannot be fed directly to the complete portable capture ZIP workflow. The analysis used the existing map-list, scheme and grid bytes without fabricating missing files.

## Usage

Use a private, complete archive produced by the portable collector:

```sh
python3 tools/native_room_masks.py /config/viomi-private/ground-native.zip
python3 tools/native_room_masks.py /config/viomi-private/ground-native.zip --svg /config/viomi-private/ground-interiors.svg
```

The report includes candidate area in square metres, cell counts, stability ratios and unassigned/boundary free-space counts. Optional SVG draws translucent cell runs on the MRPT-reference image and preserves the earlier boundary overlay. Unassigned space is not filled. The file is private, not served from HA's public www directory, and never overwrites an existing file. The tool does not write robot files, change HA, send commands, invent native room polygons or attach click actions. In rc.11 the HA archive entity/card were unchanged. rc.12 adds explicit private publication of these candidate interiors; see [NATIVE-CARD.md](NATIVE-CARD.md#colored-candidate-rooms).

The portable algorithm limits the grid to two million cells; each seed must lie in an eligible region; packed record and room counts are bounded by the preceding room-boundary tool. It explicitly reports candidate_interiors_only=true, room_masks_verified=false, snapshot_only=true, active_map_verified=false, calibrated_navigation_image=false, restore_verified=false.

## Remaining qualification

Compare independent archived floors, validate interior boundaries and door semantics against the physical reference and live identity, and assess areas with no assigned seed. A later interactive UI may display these masks as candidates; they must never be treated as an authoritative target for movement, virtual walls, native map writes or floor switching without separate qualification. The card's 5% crop and 15-second position handling remain separate; publishing colored interiors does not enable its live dot.
