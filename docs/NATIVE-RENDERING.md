# Native MRPT reference rendering

## Reference implementation (not vendor calibration)

MRPT 1.5.7 uses signed 8-bit cells in an 8-bit occupancy grid. The reference log-odds lookup uses scale 16, a range of -127..127, and clamps -128 to -127. Given signed cell value L, the freeness estimate is 1/(1+exp(-L/16)); the grayscale display is the truncated 8-bit result of multiplying the probability by 255, following the reference floating-point rounding. Zero maps to middle gray, positive values toward white, negative toward black.

Sources reviewed at tag 1.5.7:
- [CLogOddsGridMap2D.h](https://github.com/MRPT/mrpt/blob/1.5.7/libs/maps/include/mrpt/maps/CLogOddsGridMap2D.h) (lookup scale and signed values).
- [COccupancyGridMap2D.h](https://github.com/MRPT/mrpt/blob/1.5.7/libs/maps/include/mrpt/maps/COccupancyGridMap2D.h) (row storage, metric bounds and cell-center convention; landmark projection reverses y for top-left-origin images).
- [MRPT occupancy grid background](https://www.mrpt.org/tutorials/programming/maps-for-localization-slam-map-building/occupancy_grids/).

The implementation is a Python reference renderer, not vendor library code. It reads original bytes, maps them via a 256-entry lookup, reverses storage rows for the y-down image, and checks that the reconstructed bounds and resolution agree with image dimensions. The full frame is retained (no hidden cropping, scaling, rotation or translation). For a column c and image row r, the reference metric center is x_min+(c+0.5)*resolution, y_min+(height-r-0.5)*resolution. This is a grid frame, not proof that MiIO robot pose coordinates use that frame.

## Evidence on the reference V8

On 2026-12-06, a previously archived real stock 3.5.3_0017 native sample was reopened locally. The reconstructed decoder consumed the entire map list, scheme and finished grid; no catalog warnings; the scheme and finished-grid geometry and cell hash agreed. Grid dimensions: 800 by 800, resolution approximately 0.05 m. The data contained many zero and saturated positive/negative signed values, consistent with the MRPT reference model. A private rendering using the reference formula and reversed rows showed a recognizable plan with free areas light and walls dark. Visual comparison with an earlier HA map screenshot showed the same distinctive outline and orientation. Neither the real map, screenshot, device identifiers, map ID nor geometry hashes are published here.

This is offline evidence from one reference unit, not an independent hardware reproduction. The screenshot is not an authoritative simultaneous pose reference; exact image registration, vendor-specific log-odds modifications, physical orientation/pose and room masks remain unqualified. The older archive lacks the current capture MAC binding and resume file, so it was inspected only; it was not published as a device-bound preview or used for restoration.

## Preview format and operation

- v1 remains the original raw-byte, storage-order diagnostic. It requires the same metadata as rc.7.
- v2 adds bounds_and_resolution from the inspected finished grid, and uses the MRPT-reference grayscale/y-down display. The original cell bytes and hash are preserved. Bounds inconsistent with dimensions/resolution are refused. The new publisher defaults to v2; use --render raw to emit v1 instead.
- Both formats explicitly retain snapshot_only=true, active_map_verified=false and calibrated_navigation_image=false. The HA image attribute display_model identifies the renderer; there are no navigation calibration points, click actions, motion or restore commands.
- Use the HA installation and publishing procedure in [HOME-ASSISTANT.md](HOME-ASSISTANT.md). The offline native_inspect.py --preview option continues to produce a raw storage-order diagnostic. Republish a valid rc.7+ archive to use the reference renderer in HA.
- Before adding any coordinate-based controls, obtain independent matched physical landmarks, prove the current native map identity, compare the live robot position with known points, and independently validate room masks/restrictions. Do not infer this from a plausible static image alone.

## Tests

Synthetic tests check the signed lookup across all byte values, y-axis reversal on a rectangular fixture, metric cell-center round trips and boundary rejection, inconsistent-frame rejection, raw-format compatibility and v1/v2 publication, plus the HA runtime image contract. CI is entirely offline with synthetic map fixtures. No proprietary firmware, private archive or live device is contacted by tests.
