#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Owner-operated periodic read-only native map refresh.

This is a foreground HA/Linux terminal worker, not a Core service or daemon
installed by the integration. No movement, remote writes or cloud requests.
Every published map is an archive with unverified current floor/pose identity.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tarfile
import tempfile
import time
import zipfile

if __package__:
    from . import native_capture as capture
    from . import publish_native_preview as publisher
else:
    import native_capture as capture
    import publish_native_preview as publisher

preview = publisher.preview
MIN_INTERVAL = 120
DEFAULT_INTERVAL = 300
MAX_INTERVAL = 86400
ERRORS = (ValueError, KeyError, TypeError, OSError, RuntimeError,
          subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile)

def stamp():
    return datetime.now(timezone.utc).isoformat()

def check_interval(seconds):
    preview.require(type(seconds) is int and MIN_INTERVAL <= seconds <= MAX_INTERVAL,
                    "Interval must be 120..86400 seconds")
    return seconds

def prepare_args(args):
    preview.require(args.config_dir.is_dir() and not args.config_dir.is_symlink(),
                    "Use the existing HA configuration directory")
    args.mac = preview.normalize_mac(args.mac)
    preview.require(capture.ENTITY.fullmatch(args.entity), "Invalid HA vacuum entity")
    preview.require(not args.watch or args.replace, "Watch mode requires explicit --replace")
    check_interval(args.interval)
    return capture.ssh_args(args.host, args.port, capture.key_path(args.key, True),
                            capture.key_path(args.known_hosts), args.legacy_v8)

def attempt(args, ssh, work_dir):
    """Return a fixed result code and optional successful publication revision."""
    try:
        # A stale/invalid existing preview is never silently replaced.
        old = preview.current_revision(args.config_dir, args.mac)
        if old is not None and not args.replace:
            return "publication_refused", None
    except ERRORS:
        return "publication_refused", None

    try:
        capture.check_ha(args.entity, args.mac, args.ha_url)
    except ERRORS:
        # Not docked, stale, unavailable, wrong device/firmware, or API failure:
        # there is no SSH read unless a fresh eligible HA state is available.
        return "not_ready", None

    try:
        first = capture.read_ssh(ssh, args.mac)
        capture.check_ha(args.entity, args.mac, args.ha_url)
        second = capture.read_ssh(ssh, args.mac)
        capture.check_ha(args.entity, args.mac, args.ha_url)
        capture.confirm_same(first, second)
    except ERRORS:
        return "capture_failed", None

    try:
        with tempfile.TemporaryDirectory(prefix="capture-", dir=work_dir) as d:
            archive = Path(d)/"snapshot.zip"
            # Do not reuse the previous floor label: the device may have moved.
            capture.save_archive(archive, first, second, "unverified_floor", device_mac=args.mac)
            try:
                if args.render == "rooms":
                    metadata, cells, labels = publisher.prepare_rooms(archive, args.mac)
                else:
                    metadata, cells = publisher.prepare(archive, args.mac, args.render)
                    labels = None
            except ERRORS:
                return "validation_failed", None
            try:
                capture.check_ha(args.entity, args.mac, args.ha_url)
            except ERRORS:
                return "capture_failed", None
            try:
                # Detect another publisher replacing the old preview during our
                # capture. No fallback to a blind overwrite.
                preview.publish(args.config_dir, metadata, cells, args.mac,
                                replace=args.replace, labels=labels, expected_revision=old)
            except preview.PreviewConflict:
                return "publication_refused", None
            except ERRORS:
                # An I/O error after atomic rename can leave the new preview
                # visible but not durably confirmed. Do not claim rollback.
                try:
                    unchanged = preview.current_revision(args.config_dir, args.mac) == old
                except ERRORS:
                    unchanged = False
                return ("publication_refused" if unchanged else "publication_uncertain"), None
            return "published", preview.sha(preview.canonical(metadata))
    except ERRORS:
        return "local_failure", None

def cycle(args, ssh, work_dir):
    started = stamp()
    result, revision = attempt(args, ssh, work_dir)
    status = {"format":"viomi-native-refresh-v1", "attempt_started_at":started,
              "attempt_finished_at":stamp(), "result":result, "published_revision":revision}
    try:
        preview.write_refresh_status(args.config_dir, args.mac, status)
    except ERRORS:
        # Publication may have completed; do not report a rollback that did
        # not happen. The image's actual archive timestamp remains authoritative.
        print("STATUS_WRITE_FAILED; publication result: "+result, flush=True)
        return "status_write_failed"
    print("Native archive refresh: "+result+" at "+status["attempt_finished_at"], flush=True)
    return result

def run(args):
    ssh = prepare_args(args)
    root = preview.refresh_path(args.config_dir, args.mac).parent
    preview.private_directory(root, create=True)
    lock = preview.refresh_path(args.config_dir, args.mac, ".worker.lock")
    work_dir = preview.refresh_path(args.config_dir, args.mac, ".work")
    with preview.exclusive_file_lock(lock):
        preview.private_directory(work_dir, create=True)
        # Aborted processes can leave a private scratch directory behind.
        # Refuse to accumulate or automatically delete unknown user files.
        preview.require(not any(work_dir.iterdir()),
                        "Refresh scratch directory is not empty; inspect private leftovers")
        while True:
            result = cycle(args, ssh, work_dir)
            if not args.watch:
                return 0 if result == "published" else 2 if result == "not_ready" else 1
            if result in ("status_write_failed", "local_failure", "publication_uncertain"):
                return 1
            # Delay after completion, never overlap or catch up on missed runs.
            time.sleep(args.interval)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="Owner's robot IPv4")
    parser.add_argument("--mac", required=True, help="Verified robot Wi-Fi MAC")
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--known-hosts", required=True, type=Path)
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--entity", required=True, help="Configured local HA vacuum entity")
    parser.add_argument("--ha-url", help="Authorized HTTPS HA API base, or default Supervisor API")
    parser.add_argument("--config-dir", type=Path, default=Path("/config"))
    parser.add_argument("--legacy-v8", action="store_true")
    parser.add_argument("--render", choices=("mrpt-reference", "rooms"), default="mrpt-reference")
    parser.add_argument("--replace", action="store_true", help="Allow replacing an existing valid preview")
    parser.add_argument("--watch", action="store_true", help="Repeat in this foreground process")
    parser.add_argument("--interval", type=int, default=DEFAULT_INTERVAL, help="Seconds after each attempt")
    args = parser.parse_args()
    try:
        return run(args)
    except KeyboardInterrupt:
        print("Native archive refresh stopped.", flush=True)
        return 130
    except ERRORS:
        # Never output paths, device identifiers, API tokens or remote output.
        print("ERROR: invalid setup, another worker, or private local operation refused.", flush=True)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
