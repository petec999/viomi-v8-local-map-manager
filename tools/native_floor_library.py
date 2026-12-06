#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Import immutable named native floor archives and previews. Local files only."""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import sys
import tempfile
import types
import zipfile

if __package__:
    from . import publish_native_preview as publisher
else:
    import publish_native_preview as publisher

# Load the shared pure-Python floor helper without importing HA itself.
PACKAGE="_viomi_floor_offline"
package=types.ModuleType(PACKAGE)
package.__path__=[str(publisher.MODULE_PATH.parent)]
sys.modules[PACKAGE]=package
sys.modules[PACKAGE+".native_preview"]=publisher.preview
spec=importlib.util.spec_from_file_location(PACKAGE+".native_floors",
    publisher.MODULE_PATH.parent/"native_floors.py")
floors=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=floors
spec.loader.exec_module(floors)
preview=publisher.preview

def copy_private(source,target):
    # Read a bounded regular private source via a single descriptor.
    fd,size=floors.regular_file(source,floors.MAX_ARCHIVE)
    digest=hashlib.sha256()
    with os.fdopen(fd,"rb") as src:
        out=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(out,"wb") as dst:
            remaining=size
            while remaining:
                block=src.read(min(65536,remaining))
                floors.require(bool(block),"Truncated source archive")
                dst.write(block); digest.update(block)
                remaining-=len(block)
            floors.require(not src.read(1),"Source archive grew")
            dst.flush();os.fsync(dst.fileno())
    return digest.hexdigest()

def save(config_dir,mac,slot,archive,render="mrpt-reference"):
    floors.slot_name(slot)
    mac=preview.normalize_mac(mac)
    floors.require(Path(config_dir).is_dir() and not Path(config_dir).is_symlink(),
                   "Use the existing HA configuration directory")
    floors.require(render in ("mrpt-reference","rooms"),"Invalid rendering mode")
    root=floors.root_path(config_dir,mac,create=True)
    with preview.exclusive_file_lock(root/".import.lock"):
        names=floors.list_slots(config_dir,mac)
        floors.require(len(names)<floors.MAX_SLOTS,"Floor catalog is full")
        target=root/slot
        floors.require(not target.exists() and not target.is_symlink(),
                       "Floor already exists; choose a different name")
        # A previous interrupted import is left private; do not accumulate.
        floors.require(not any(p.name.startswith(".floor-import-") for p in root.iterdir()),
                       "Inspect private incomplete import before retrying")
        work=Path(tempfile.mkdtemp(prefix=".floor-import-",dir=root))
        try:
            checksum=copy_private(archive,work/"archive.zip")
            if render=="rooms":
                metadata,cells,labels=publisher.prepare_rooms(work/"archive.zip",mac)
            else:
                metadata,cells=publisher.prepare(work/"archive.zip",mac,render)
                labels=None
            floors.check_distinct(config_dir,mac,metadata)
            # Label is only an owner's display name, not a physical floor attestation.
            metadata=dict(metadata,floor_label=slot)
            preview.publish(work,metadata,cells,mac,labels=labels)
            index={"format":"viomi-native-floor-v1","slot":slot,
                   "archive_sha256":checksum,
                   "preview_revision":preview.sha(preview.canonical(metadata))}
            fd=os.open(work/"slot.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"wb") as f:
                f.write(preview.canonical(index));f.flush();os.fsync(f.fileno())
            fd=os.open(work,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
            floors.require(not target.exists() and not target.is_symlink(),
                           "Floor name appeared during import")
            os.rename(work,target)
            fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
        finally:
            if work.is_dir():
                shutil.rmtree(work)
    return index

def verify(config_dir,mac,slot):
    m,c,l=floors.read_saved(config_dir,mac,slot,verify_archive=True)
    path=floors.slot_path(config_dir,mac,slot)
    if m["format"]==preview.ROOM_FORMAT:
        expected,ec,el=publisher.prepare_rooms(path/"archive.zip",mac)
    else:
        expected,ec=publisher.prepare(path/"archive.zip",mac,
                            "raw" if m["format"]==preview.FORMAT else "mrpt-reference")
        el=None
    expected=dict(expected,floor_label=slot)
    floors.require((m,c,l)==(expected,ec,el),"Saved preview differs from archive reconstruction")
    return m

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config-dir",type=Path,default=Path("/config"))
    p.add_argument("--mac",required=True)
    sub=p.add_subparsers(dest="action",required=True)
    add=sub.add_parser("save");add.add_argument("slot");add.add_argument("archive",type=Path)
    add.add_argument("--render",choices=("mrpt-reference","rooms"),default="mrpt-reference")
    sub.add_parser("list")
    check=sub.add_parser("verify");check.add_argument("slot")
    a=p.parse_args()
    try:
        if a.action=="save":
            save(a.config_dir,a.mac,a.slot,a.archive,a.render)
            print("PASS: named floor archive saved. Display only; no robot changes.")
        elif a.action=="list":
            for slot in floors.list_slots(a.config_dir,a.mac):
                print(slot)
        else:
            verify(a.config_dir,a.mac,a.slot)
            print("PASS: private archive and derived preview agree.")
    except floors.READ_ERRORS:
        print("Floor operation refused or incomplete; inspect private catalog and prerequisites. No robot commands sent.",file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
