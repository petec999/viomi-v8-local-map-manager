# SPDX-License-Identifier: Apache-2.0
"""Shared Lovelace view builder. Only entity IDs go into the card config."""
DOMAIN = "viomi_v8_local"
URL = "/local/viomi-native-map-card.js?v=0.2.0-beta.3"
REQUIRED = {"native_archive": "image", "saved_floor_archive": "image",
            "floor_view": "select", "battery_level": "sensor"}
GROUPS = {
    "Cleaning": ("battery_level", "charging", "cleaning_time", "cleaned_area",
                 "cleaning_mode", "bin_type", "mop_attached", "do_not_disturb"),
    "Consumables · hours remaining": ("main_brush_left", "side_brush_left",
                                      "filter_left", "mop_left"),
    "Diagnostics": ("firmware", "error_code", "error_message", "has_map", "remember_map"),
}


class Refused(ValueError):
    """Stop without replacing user data."""


class Rejected(Refused):
    """An explicit negative response from HA, not a transport timeout."""


def need(ok, message):
    if not ok:
        raise Refused(message)


def discover(rows, vacuum=None):
    rows = [r for r in rows if r.get("platform") == DOMAIN and not r.get("disabled_by")]
    candidates = [r for r in rows if r["entity_id"].startswith("vacuum.")
                  and (not vacuum or r["entity_id"] == vacuum)]
    need(len(candidates) == 1, "Expected one enabled Viomi. Add the integration or use --vacuum.")
    root = candidates[0]
    entry, uid = root.get("config_entry_id"), root.get("unique_id")
    need(entry and uid and root.get("device_id"), "Vacuum has no registry identity")
    result = {"vacuum": root["entity_id"]}
    for row in rows:
        if row.get("config_entry_id") != entry or row.get("device_id") != root.get("device_id"):
            continue
        key = row.get("unique_id", "")
        if not key.startswith(uid + "_"):
            continue
        key = key[len(uid) + 1:]
        domain = REQUIRED.get(key, "sensor")
        need(row["entity_id"].startswith(domain + ".") and key not in result,
             "Unexpected or ambiguous entity in the Viomi registry")
        result[key] = row["entity_id"]
    need(REQUIRED.keys() <= result.keys(), "Missing or disabled map, selector or battery entities")
    return result


def view(title, path, icon, cards):
    return {"title": title, "path": path, "icon": "mdi:" + icon, "cards": cards}


def dashboard(ids):
    vacuum = ids["vacuum"]

    def group(title):
        return {"type": "entities", "title": title, "show_header_toggle": False,
                "entities": [ids[k] for k in GROUPS[title] if k in ids]}

    def button(action, label, icon):
        tap = {"action": "perform-action", "perform_action": "vacuum." + action,
               "target": {"entity_id": vacuum}, "confirmation": {"text": label + "?"}}
        return {"type": "button", "name": label, "icon": "mdi:" + icon,
                "tap_action": tap, "hold_action": {"action": "none"}}

    def archive(key):
        return {"type": "conditional",
                "conditions": [{"condition": "state", "entity": ids[key], "state_not": state}
                               for state in ("unknown", "unavailable")],
                "card": {"type": "custom:viomi-native-map-card",
                         "map_entity": ids[key], "vacuum_entity": vacuum}}

    controls = {"type": "grid", "columns": 4, "square": False, "cards": [
        button("start", "Start", "play"), button("pause", "Pause", "pause"),
        button("stop", "Stop", "stop"), button("return_to_base", "Dock", "home-import-outline")]}
    service = [group(key) for key in list(GROUPS)[1:]]
    return {"title": "Viomi V8", "views": [
        view("Robot", "robot", "robot-vacuum", [
            {"type": "tile", "entity": vacuum, "tap_action": {"action": "more-info"},
             "icon_tap_action": {"action": "more-info"}},
            controls, group("Cleaning")]),
        view("Maps", "maps", "map-outline", [
            {"type": "custom:viomi-operations", "entity": vacuum},
            {"type": "markdown", "content": "### Archive viewer\nSnapshots only. Selecting a floor "
             "changes the preview. It never loads a map on the robot. Images appear after a private import."},
            {"type": "entities", "title": "Saved floors", "entities": [ids["floor_view"]]},
            archive("saved_floor_archive"),
            {"type": "markdown", "content": "### Latest capture"},
            archive("native_archive")]),
        view("Service", "service", "wrench-outline", [g for g in service if g["entities"]])
    ]}
