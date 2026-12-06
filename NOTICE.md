# Credits and licensing review

This work is part of the Viomi V8 research project maintained in petec999/home-iot-telemetry.

- Map section and grid interpretation are based on [Piotr Machowski's Viomi map parser](https://github.com/PiotrMachowski/Python-package-vacuum-map-parser-viomi), which credits halfbakery's original Xiaomi Cloud Map Extractor implementation. The upstream [package metadata](https://pypi.org/project/vacuum-map-parser-viomi/) identifies Apache-2.0. Preserve upstream copyright and license notices and verify the exact source revisions and applicable notices before redistribution.
- The legacy HA integration uses python-miio and retains an embedded MIT license from Artem Poliukhovych's implementation. It is not included in this offline candidate.
- The public renderer, defensive parsing, regression fixtures and release tooling have been modified in this repository. Do not attribute all upstream code or protocol knowledge to this project.

A standalone distribution needs an explicit license for the repository's own contributions and the full applicable third-party license/notice texts. The repository root had no LICENSE at the source baseline. No license grant is inferred from public visibility alone. This is a release-blocking review item; no external package or release is being published by this checkpoint.
