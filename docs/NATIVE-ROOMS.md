# Native room boundary candidates — diagnostic overlay

## Evidence from the reference stock V8

The private archived 3.5.3_0017 sample previously inspected for rc.8 contains three CAreaGeneration v1 objects and three catalog rooms. Offline checks on the actual archived bytes on 2026-12-06 established:

- The second unsigned integer of each area object matched the catalog room's first byte (candidate room identifier); the first unsigned integer was a distinct zero-based area index.
- Each area's reference pose (x,y) matched its catalog room's two floating-point coordinates within a small fraction of a cell.
- The first pose lists contained 402, 654 and 296 points (1352 total). Every point mapped to a corresponding coordinate pair in its area's packed int16/int16/int8 cell records. The maximum absolute deviation from a reference cell center was below 0.000001 m.
- The lists contain gaps and are not proven closed polygons. The third signed field of the packed record and the other lists/arrays remain incompletely understood. No inferred fill, polygon closure, room mask, physical navigation or room-targeted cleaning is justified by these observations.

These are archive-based observations from one reference unit, not universal firmware guarantees. Neither the real room names, coordinates, grid, map ID, hashes, screenshots nor files are distributed.

## Diagnostic tool

On a private complete native-capture ZIP from the portable collector:

```sh
python3 tools/native_room_overlay.py /config/viomi-private/ground-native.zip
python3 tools/native_room_overlay.py /config/viomi-private/ground-native.zip --svg /config/viomi-private/ground-boundaries.svg
```

The existing native inspector first verifies hashes, the single-map catalog, and scheme/finished-grid consistency. The new opt-in decoder retains the exact packed-cell bytes for this check only; its default JSON report is unchanged. The tool requires a bijective room/area identifier match, matching anchors, in-bounds packed cells, cell-centered points and corroboration for every point. It refuses ambiguous or incomplete evidence. Resource limits apply to all decoded data. The SVG embeds a local MRPT-reference image and isolated colored unit-cell marks with candidate numeric room IDs and anchors. It does not join or fill the contours. No external images, commands, scripts, live state or device access are used. The output is a private file and will not overwrite an existing one. The earlier reference archive lacks resume_data.info and cannot be fed directly to the complete portable ZIP workflow; the observations above were made directly on its existing map-list, scheme and grid bytes. Do not invent missing files or modify an old archive manifest to pass the portable checks.

## Next qualification gates

Derive room interior masks only after corroborating boundary topology, doors and unassigned free-space areas; independently compare the results against known physical rooms. Prove the current map identity and pose-frame registration before any live overlay. Keep room masks, live-map identity and navigation calibration explicitly unverified until demonstrated. The HA archive image remains unchanged; this diagnostic CLI is a precursor to the interactive card, not a room-editing or control feature.

All public tests use synthetic fixtures. A successful test does not qualify navigation or restoration.
