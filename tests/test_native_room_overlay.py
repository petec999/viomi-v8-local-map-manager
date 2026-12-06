"""Synthetic room-boundary corroboration and private diagnostic SVG tests."""
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from tools import native_capture as capture
from tools import native_mrpt as mrpt
from tools import native_room_overlay as overlay
from test_native_inspect import p,obj,name,grid,BOOT,MID,SCHEME,GRID,CATALOG

def fixture(rid=10, area_id=10, anchor=(.5,.5), area_anchor=(.5,.5),
            points=((-0.5,-0.5),(1.5,0.5)), packed=((0,0,-1),(2,1,2)), index=0):
    def pose(x,y):
        return obj("CRobotPose2D",0,obj("CPose2D",1,p("3d",x,y,0.0)))
    room=obj("CCleanRoom",0,p("2B",rid,0)+name(b"Fixture")+p("B2f",0,*anchor))
    plan=obj("CCustomerPlan",0,p("BI",1,MID)+name(b"Ground")+p("HB2I",0,0,0,1)+room+p("B",0))
    listing=obj("CCustomerMapList",0,b"\0"+plan+p("I",1)+plan)
    cells=b"\x00\x01\x7f\x80\xfe\xff"
    finished=grid(cells)
    area=obj("CAreaGeneration",1,p("2I",index,area_id)+pose(*area_anchor)
             +p("I",len(points))+b"".join(pose(*pt) for pt in points)
             +p("5I",0,0,0,0,0)+p("I",len(packed))
             +b"".join(p("hhb",*record) for record in packed))
    scheme=obj("CSchemeData",1,p("2I",0,0)+finished+pose(0,0)+pose(0,0)
               +p("2I",0,1)+area+p("3I",0,0,0))
    return {CATALOG:listing,GRID:finished,SCHEME:scheme,"log/resume_data.info":b"opaque fixture",
            "config/memory_map_specail.ini":b""}

class RoomOverlayTests(unittest.TestCase):
    def test_optional_cells_preserve_default_json_contract(self):
        files=fixture()
        plain=mrpt.scheme_file(files[SCHEME])
        rich=mrpt.scheme_file(files[SCHEME],include_area_cells=True)
        self.assertNotIn("raw",plain["areas"][0]["packed_cells"])
        self.assertEqual(len(rich["areas"][0]["packed_cells"]["raw"]),10)
        del rich["areas"][0]["packed_cells"]["raw"]
        self.assertEqual(plain,rich)
        json.dumps(plain)

    def test_matching_area_identity_and_y_down_points(self):
        report,grid_data,cells=overlay.inspect(fixture())
        self.assertEqual(report["rooms"],[{"room_id":10,"anchor_pixel":(1,0),
                     "candidate_pixels":[(0,1),(2,0)],"candidate_point_count":2,"packed_cell_count":2}])
        self.assertTrue(report["all_points_corroborated"])
        for flag in ("closed_polygons_verified","room_masks_verified","active_map_verified",
                     "calibrated_navigation_image","restore_verified"):
            self.assertFalse(report[flag])
        self.assertTrue(report["snapshot_only"])
        svg=overlay.render_svg(report,grid_data,cells)
        root=ET.fromstring(svg)
        self.assertEqual(root.attrib["viewBox"],"0 0 3 2")
        ns="{http://www.w3.org/2000/svg}"
        self.assertEqual(len(root.findall(ns+"polygon")),0)
        self.assertEqual(root.find(ns+"path").attrib["d"],"M0 1h1v1h-1zM2 0h1v1h-1z")
        self.assertEqual(root.find(ns+"text").text,"10")
        self.assertIn(b"data:image/png;base64,",svg)
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"rooms.svg"
            overlay.save_svg(output,svg)
            self.assertEqual(output.read_bytes(),svg)
            self.assertEqual(output.stat().st_mode & 0o077,0)
            with self.assertRaises(ValueError):
                overlay.save_svg(output,svg)

    def test_reject_ambiguous_or_inconsistent_area_data(self):
        for kwargs in ({"area_id":11},{"index":1},{"area_anchor":(1,0)},
                       {"packed":((0,0,-1),)},{"packed":((0,0,-1),(3,1,2))},
                       {"points":((-0.4,-0.5),(1.5,0.5))},{"points":()},
                       {"packed":()}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                overlay.inspect(fixture(**kwargs))
        files=fixture()
        files[GRID]=grid(b"x"*6)
        with self.assertRaisesRegex(ValueError,"inconsistent"):
            overlay.inspect(files)

    def test_archive_roundtrip_and_limit(self):
        from unittest.mock import patch
        files=fixture()
        with tempfile.TemporaryDirectory() as d:
            archive=Path(d)/"archive.zip"
            first=(BOOT,files)
            capture.save_archive(archive,first,first,"ground")
            _,loaded=overlay.native_inspect.read_snapshot(archive)
            report,_,_=overlay.inspect(loaded)
            self.assertEqual(report["map_id"],MID)
            with patch.object(overlay,"MAX_PACKED",1),self.assertRaises(ValueError):
                overlay.inspect(loaded)
            with patch.object(overlay,"MAX_POINTS",1),self.assertRaises(ValueError):
                overlay.inspect(loaded)

if __name__=="__main__":
    unittest.main()
