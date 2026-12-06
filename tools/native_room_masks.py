#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline candidate room interiors from native boundaries and SLAM freeness.

Never closes gaps, modifies the robot, or claims native room masks. Refuses
ambiguous connectivity and unstable candidate interiors. All coordinates in
the output are image-frame coordinates; keep the output private.
"""
import argparse
from collections import deque
import json
import math
from pathlib import Path
import struct
import zipfile

if __package__:
    from . import native_inspect, native_mrpt, native_room_overlay as overlay
else:
    import native_inspect
    import native_mrpt
    import native_room_overlay as overlay

MAX_GRID = 2_000_000
THRESHOLDS = (0, 16, 32)
MIN_STABILITY = 0.90
# Signed byte values above the chosen threshold are candidate free cells.
# Neutral zero and negative/occupied values remain unassigned.

def require(ok, message):
    if not ok:
        raise ValueError(message)

def flood(cells, blocked, w, h, seeds, threshold):
    """4-connected seeded components. Any shared component is ambiguous."""
    n = w*h
    require(0 < n <= MAX_GRID and len(cells)==len(blocked)==n,
            "Unexpected or excessive grid dimensions")
    require(0 < len(seeds) <= overlay.MAX_ROOMS and len(set(seeds))==len(seeds),
            "Duplicate or missing room anchors")
    labels = bytearray(n)
    counts = []
    eligible = 0
    boundary_free = 0
    for i, value in enumerate(cells):
        if threshold < value < 128:
            eligible += 1
            if blocked[i]:
                boundary_free += 1
    for rid, seed in enumerate(seeds,1):
        require(type(seed) is int and 0 <= seed < n and not blocked[seed] and
                threshold < cells[seed] < 128, "Room anchor is not in candidate free interior")
        require(not labels[seed], "Room anchors share one connected free component")
        labels[seed] = rid
        q = deque([seed])
        count = 0
        while q:
            i = q.popleft()
            count += 1
            x = i%w
            candidates = (i-1 if x else -1, i+1 if x+1<w else -1,
                          i-w if i>=w else -1, i+w if i+w<n else -1)
            for j in candidates:
                if j>=0 and not labels[j] and not blocked[j] and threshold<cells[j]<128:
                    labels[j]=rid
                    q.append(j)
        counts.append(count)
    return labels, counts, eligible, boundary_free

def candidate_interiors(report, scheme, grid, cells):
    w,h=grid["width"],grid["height"]
    require(type(w) is int and type(h) is int and 0<w*h<=MAX_GRID and
            len(cells)==w*h and overlay.preview.sha(cells)==grid["cells_sha256"],
            "Unexpected grid dimensions or source bytes")
    require(report["all_points_corroborated"] and not report["room_masks_verified"] and
            report["map_id"]>0 and (w,h)==(report["width"],report["height"]),
            "Native room corroboration required")
    _,_,_,_,res=overlay.preview.validate_frame(
        {"format":overlay.preview.REFERENCE_FORMAT,"width":w,"height":h,
         "bounds_and_resolution":grid["bounds_and_resolution_raw"]})
    # Retain ALL corroborated packed boundary records, including shared door
    # candidates. Do not interpret the record's final signed value as freeness.
    blocked=bytearray(w*h)
    records=0
    for area in scheme["areas"]:
        packed=area["packed_cells"]
        raw=packed.get("raw")
        records+=packed["count"]
        require(type(raw) is bytes and len(raw)==packed["count"]*5 and records<=overlay.MAX_PACKED,
                "Invalid packed records")
        for x,y,_ in struct.iter_unpack("<hhb",raw):
            require(0<=x<w and 0<=y<h,"Boundary outside grid")
            blocked[y*w+x]=1
    seeds=[]
    for room in report["rooms"]:
        x,r=room["anchor_pixel"]
        require(0<=x<w and 0<=r<h,"Room anchor outside grid")
        seeds.append((h-1-r)*w+x)
    weak, wc, we, wb = flood(cells,blocked,w,h,seeds,THRESHOLDS[0])
    mid, mc, me, mb = flood(cells,blocked,w,h,seeds,THRESHOLDS[1])
    strong, sc, se, sb = flood(cells,blocked,w,h,seeds,THRESHOLDS[2])
    rooms=[]
    for i,room in enumerate(report["rooms"]):
        require(0<sc[i]<=mc[i]<=wc[i] and sc[i]/wc[i]>=MIN_STABILITY,
                "Candidate interior unstable across freeness thresholds")
        rooms.append({"room_id":room["room_id"],"cells":mc[i],
                      "area_m2":round(mc[i]*res*res,3),
                      "weak_cells":wc[i],"strong_cells":sc[i],
                      "stability_ratio":round(sc[i]/wc[i],6)})
    # Monotonic membership under stricter thresholds, not just equal counts.
    require(all((not s or s==m) and (not m or m==v)
                for v,m,s in zip(weak,mid,strong)),"Threshold memberships inconsistent")
    summary={"map_id":report["map_id"],"width":w,"height":h,
             "resolution_m":res,"thresholds":list(THRESHOLDS),
             "selected_threshold":THRESHOLDS[1],"minimum_stability":MIN_STABILITY,
             "rooms":rooms,"assigned_cells":sum(mc),
             "unassigned_free_cells":me-mb-sum(mc),"boundary_free_cells":mb,
             "candidate_free_cells":me,"weak_unassigned_free_cells":we-wb-sum(wc),
             "strong_unassigned_free_cells":se-sb-sum(sc),
             "candidate_interiors_only":True,"room_masks_verified":False,
             "snapshot_only":True,"active_map_verified":False,
             "calibrated_navigation_image":False,"restore_verified":False}
    return summary,mid

def inspect(files):
    boundaries,grid,cells=overlay.inspect(files)
    scheme=native_mrpt.scheme_file(files["log/scheme_data.info"+str(boundaries["map_id"])],
                                  include_area_cells=True)
    summary,labels=candidate_interiors(boundaries,scheme,grid,cells)
    return summary,labels,boundaries,grid,cells

def render_svg(summary, labels, boundaries, grid, cells):
    w,h=summary["width"],summary["height"]
    require(0<w*h<=MAX_GRID and len(labels)==w*h,"Invalid labels")
    # Overlay run-length rectangles, not inferred closed polygons. The
    # unassigned and barrier cells retain their original image values.
    paths=[[] for _ in summary["rooms"]]
    require(all(v<=len(paths) for v in labels),"Unknown candidate label")
    for row in range(h):
        y=h-1-row
        data=labels[y*w:(y+1)*w]
        x=0
        while x<w:
            v=data[x]
            if not v:
                x+=1
                continue
            end=x+1
            while end<w and data[end]==v:
                end+=1
            paths[v-1].append(f"M{x} {row}h{end-x}v1h-{end-x}z")
            x=end
    base=overlay.render_svg(boundaries,grid,cells).decode("utf-8")
    mark=base.index("<path ")
    layers=[]
    for i,p in enumerate(paths):
        color=overlay.PALETTE[i%len(overlay.PALETTE)]
        layers.append(f'<path fill="{color}" fill-opacity="0.44" d="{"".join(p)}"/>')
    return (base[:mark]+'\n'.join(layers)+'\n'+base[mark:]).replace(
        "Archived native room boundary candidates - no navigation calibration",
        "Inferred room interior candidates - archive only; not verified native masks").encode("utf-8")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--svg",type=Path,help="New private SVG")
    args=parser.parse_args()
    _,files=native_inspect.read_snapshot(args.archive)
    report,labels,boundaries,grid,cells=inspect(files)
    if args.svg:
        overlay.save_svg(args.svg,render_svg(report,labels,boundaries,grid,cells))
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,zipfile.BadZipFile,RuntimeError) as err:
        raise SystemExit("ERROR: "+(str(err) if isinstance(err,ValueError) else "Invalid private archive or masks")) from None
