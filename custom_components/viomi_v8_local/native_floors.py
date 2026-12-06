# SPDX-License-Identifier: Apache-2.0
"""Immutable, private, per-device named floor archives and display previews."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import zipfile

from . import native_preview as preview

ROOT = "viomi-native-floors"
NONE = "(none)"
SLOT = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}\Z")
MAX_SLOTS = 12
MAX_ARCHIVE = 50*1024*1024
MAX_INDEX = 4096
READ_ERRORS = (OSError, ValueError, TypeError, KeyError, RuntimeError, zipfile.BadZipFile)

def require(ok, message):
    if not ok:
        raise ValueError(message)

def slot_name(slot):
    require(isinstance(slot,str) and SLOT.fullmatch(slot),"Invalid floor name")
    return slot

def root_path(config_dir, mac, create=False):
    base = Path(config_dir)/ROOT
    preview.private_directory(base,create=create)
    path = base/preview.normalize_mac(mac).replace(":","")
    preview.private_directory(path,create=create)
    return path

def slot_path(config_dir,mac,slot):
    path=root_path(config_dir,mac)/slot_name(slot)
    preview.private_directory(path)
    return path

def regular_file(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode)&0o077==0
                and 0<info.st_size<=limit,"Expected bounded private regular file")
        return fd,info.st_size
    except BaseException:
        os.close(fd)
        raise

def file_hash(path,limit=MAX_ARCHIVE):
    fd,size=regular_file(path,limit)
    digest=hashlib.sha256()
    remaining=size
    with os.fdopen(fd,"rb") as f:
        while remaining:
            block=f.read(min(65536,remaining))
            require(bool(block),"Truncated private file")
            digest.update(block)
            remaining-=len(block)
        require(not f.read(1),"Private file grew during read")
    return digest.hexdigest()

def read_index(path):
    fd,size=regular_file(path/"slot.json",MAX_INDEX)
    with os.fdopen(fd,"rb") as f:
        raw=f.read(MAX_INDEX+1)
    require(len(raw)==size,"Invalid index length")
    data=json.loads(raw,object_pairs_hook=preview.unique_pairs,parse_constant=preview.reject_constant)
    require(isinstance(data,dict) and set(data)=={
        "format","slot","archive_sha256","preview_revision"} and
        data["format"]=="viomi-native-floor-v1" and data["slot"]==path.name and
        all(isinstance(data[k],str) and preview.SHA.fullmatch(data[k])
            for k in ("archive_sha256","preview_revision")),"Invalid floor index")
    return data

def list_slots(config_dir,mac):
    """Bounded enumeration only; each actual image load validates its bundle."""
    base=Path(config_dir)/ROOT
    dev=base/preview.normalize_mac(mac).replace(":","")
    if not base.exists() and not base.is_symlink():
        return []
    preview.private_directory(base)
    if not dev.exists() and not dev.is_symlink():
        return []
    root=root_path(config_dir,mac)
    names=[]
    # Refuse unexpected entries rather than treat a corrupt catalog as empty.
    # Known lock and temporary import directories are not selectable slots.
    with os.scandir(root) as entries:
        for i,entry in enumerate(entries):
            require(i<MAX_SLOTS+16,"Excessive floor directory entries")
            if entry.name==".import.lock" or entry.name.startswith(".floor-import-"):
                continue
            slot_name(entry.name)
            require(entry.is_dir(follow_symlinks=False),"Invalid floor slot directory")
            preview.private_directory(Path(entry.path))
            names.append(entry.name)
    require(len(names)<=MAX_SLOTS,"Too many floor slots")
    return sorted(names)

def read_saved(config_dir,mac,slot,*,verify_archive=False):
    path=slot_path(config_dir,mac,slot)
    index=read_index(path)
    fd,_=regular_file(path/"archive.zip",MAX_ARCHIVE)
    os.close(fd)
    m,c,l=preview.read_bundle(path,mac,include_labels=True)
    require(m["floor_label"]==slot and index["preview_revision"]==preview.sha(preview.canonical(m)),
            "Saved preview does not match floor index")
    if verify_archive:
        require(file_hash(path/"archive.zip")==index["archive_sha256"],"Saved archive hash mismatch")
    return m,c,l

def check_distinct(config_dir,mac,metadata):
    """Reject duplicate saved map IDs or identical grid bytes/dimensions.

    This is only a collision check, not proof of distinct physical floors.
    """
    for slot in list_slots(config_dir,mac):
        old,_,_=read_saved(config_dir,mac,slot)
        require(old["map_id"]!=metadata["map_id"],"Native map ID already saved under another name")
        require((old["width"],old["height"],old["grid_sha256"])!=
                (metadata["width"],metadata["height"],metadata["grid_sha256"]),
                "Identical native grid already saved under another name")

class FloorView:
    """Event-loop-only ephemeral selection, independent from latest preview."""
    def __init__(self):
        self.selected=NONE
        self.generation=0
        self.listeners=set()

    def choose(self,slot):
        if slot!=NONE:
            slot_name(slot)
        if slot==self.selected:
            return
        self.selected=slot
        self.generation+=1
        for listener in tuple(self.listeners):
            listener()

    def listen(self,listener):
        self.listeners.add(listener)
        return lambda:self.listeners.discard(listener)

def view_for(coordinator):
    # Both platforms share the same per-config-entry object.
    if not hasattr(coordinator,"native_floor_view"):
        coordinator.native_floor_view=FloorView()
    return coordinator.native_floor_view
