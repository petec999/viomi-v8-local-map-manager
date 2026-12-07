# Marketplace publication and community testing

Status: preparation only, 2026-12-07. Baseline: toolkit rc.28, HA component 0.1.0rc15, HA runtime smoke tests on 2026.12.0. The rc.28 checkpoint and main branch remain unchanged.

## Distribution gates

- [x] Public repository and portable integration manifest with domain, version, documentation, issue tracker and code owner.
- [x] Stage root hacs.json on the preparation branch. Initially target HA 2026.12.0, the runtime tested in CI; qualify older versions separately.
- [ ] Verify every dependency and runtime resource is installed correctly by Marketplace; distinguish optional manual SSH and card setup.
- [ ] Add and pass HACS Action and hassfest without skipped checks; verify repository description, topics, issues and brand requirements.
- [ ] Test installation, config flow, upgrade, removal and rollback on a clean HA instance and an independent physical V8. Avoid a second poller for an already managed robot.
- [ ] Rebuild and verify the candidate manifest and align component versions, release notes and packaged assets before tagging. Publish a GitHub prerelease only after qualification.
- [ ] Verify installation by custom repository in Marketplace, then consider catalog submission to hacs/default.

Official guidance: https://contributors.home-assistant.io/marketplace/guides/integrations/ and https://contributors.home-assistant.io/marketplace/guides/catalog/. HACS is built into Home Assistant as Marketplace since 2026.11; legacy HACS compatibility is not yet qualified.

## Outreach sequence

1. Prepare concise English README introduction, synthetic example maps and a short Polish summary. Use no household maps, IDs, logs or credentials.
2. Invite 3–5 independent V8 owners through relevant Home Assistant Community discussions. Start with read-only telemetry and native capture; publish no claim of verified multifloor restoration.
3. Collect firmware, HA version, installation results, anonymized error reports and rollback outcomes using an issue template.
4. Iterate and publish a beta only when its advertised scope is independently reproducible.
5. Once ready, announce on Home Assistant Community and relevant Reddit communities; consider a LinkedIn technical case study. Respect forum rules and do not duplicate posts.

## Product claims

Supported target: stock Viomi V8 (viomi.vacuum.v8), firmware 3.5.3_0017. Local controls, telemetry, optional owner-authorized SSH native capture, offline archive inspection and display-only floor selection. Initial vendor pairing/token acquisition may still be necessary. Basic control does not require SSH.

Do not claim independent hardware validation, live map navigation, two-floor native restoration, universal device compatibility, zero cloud setup, or stable Marketplace distribution until separately demonstrated. No automatic map acceptance or remote restore experiment is part of the portable release.

No announcement, catalog submission or release has been published by this preparation step.
