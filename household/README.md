# Household maintenance • 2026-12-22

This public branch tracks the existing xiaomi_viomi installation separately from the clean-install build. Keep the actual runtime, private dashboard configuration, robot archives, host keys and device bindings in a private HA backup. Branches of a public repository share visibility. No reference household data should be uploaded.

## Read-only checks

Use a Linux terminal from the root of this checkout. The first two commands use temporary files only. The last reads seven code fingerprints on the existing HA host. Use the actual config directory if it is mounted elsewhere.

```sh
python3 household/test_resume.py
python3 household/test_install.py
python3 household/check_install.py --config /config
```

The check compares the integration entry point and manifest, the floor bridge, its controller, the preview helper and both JavaScript assets. It stops on a pending transfer or a standalone component directory. A mismatch calls for review. It does not repair or replace files, inspect maps, check every dependency, or prove that a worker is running.

The offline resume fixture reproduces the startup decision with synthetic IDs, fake HA states and temporary locks. It cannot reach the robot. The local and secondary vacuum reports must both advance after the refresh. Identical docked values may leave last_updated unchanged. A valid preceding manual confirmation, matching floor and scan, charging, valid firmware, recent status and clear transaction guards are required. The station must remain on the ground floor. Never copy the test fixture to the running bridge.

## Operator checklist

1. Preserve an encrypted HA backup, add-on settings and private robot archives before maintenance. Record the current versions locally. Keep this checkout separate from the HA configuration directory.
2. Keep the existing poller, dashboard and bridge. Do not copy the portable custom component from the repository into the household instance. Do not enable a second poller.
3. After a bridge restart, compare the two fresh dock reports, scan, prior confirmation, heartbeat and transaction state. If review is required, verify physical location and map manually. Never write the status helper directly.
4. The earlier physical round trip predates the latest room split. The new layout has passed an offline round trip. A repeat on the hardware is deferred. Do not infer the physical floor from the idle state or an archive preview.
5. Roll back from the matching private backup only after checking transaction state. Preserve any pending journal and recovery copy. This public branch contains no robot transfer installer.

The earlier public candidate remains in the parent tree for history. Its manifest covers the portable toolkit, excluding this household directory.

## Vacuum privacy

The installed household component uses the xiaomi_viomi domain. Check its current state in **Developer tools → Template** after an integration update. This read-only check shows counts only. Expect at least one local vacuum and zero for all other counters. Review flagged attributes privately. A missing, unavailable or unbound entity makes the check inconclusive. The check covers the current vacuum attributes only. It does not certify old exports, logs, backups or archives.

```jinja
{# Read-only. Only counters leave the template. #}
{% set ns = namespace(found=0, unavailable=0, flagged=0, unbound=0) %}
{% for e in states.vacuum %}
  {% if config_entry_attr(config_entry_id(e.entity_id), 'domain') == 'xiaomi_viomi' %}
    {% set ns.found = ns.found + 1 %}
    {% if e.state in ['unknown','unavailable'] %}
      {% set ns.unavailable = ns.unavailable + 1 %}
    {% endif %}
    {% if not device_id(e.entity_id) %}
      {% set ns.unbound = ns.unbound + 1 %}
    {% endif %}
    {% set a = e.attributes | string | lower %}
    {% if 'device_mac' in a or 'mac_address' in a or a | regex_search('(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}') %}
      {% set ns.flagged = ns.flagged + 1 %}
    {% endif %}
  {% endif %}
{% endfor %}
{{ dict(found=ns.found, unavailable=ns.unavailable, unbound=ns.unbound, flagged=ns.flagged) | to_json }}
```

The portable reference on this branch omits device_mac from new vacuum states and verifies the registry binding separately. Never install it alongside the household component. Keep the existing private registry, map bindings and local bridge intact. Do not copy raw registry output into an issue.
