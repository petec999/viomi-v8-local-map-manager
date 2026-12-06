# Changelog

## 0.1.0-rc.1 — 2026-12-06

First independently qualified public offline-toolkit candidate, derived from source checkpoint 2026.12.06-1.

- Separate portable directory; no dependency on a household HA configuration.
- English user-facing SVG labels and documentation.
- Bounded compressed/decompressed input and section record counts; strict audit mode for incomplete or inferred layouts.
- Read-only restriction audit retaining duplicate and opaque metadata.
- Regression tests for PNG/SVG orientation, escaping, output conflicts, partial map layouts and malformed input limits.
- GitHub Actions matrix: Python 3.10 and 3.13, both passed compilation, two self-tests and 15 unittest cases at commit 87105afa3d27cd201eca1d27fb8f76a9ec106293.
- No changes to home HA, device firmware, vacuum state or native archives.

Known limits: synthetic test data; real-map qualification, licensing review and packaging verification pending. No HA installation, navigation control or native multi-floor restore in this candidate.
